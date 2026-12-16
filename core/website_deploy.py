"""Cloudflare Pages website deployment for the MarwanaOS Release Center.

Deployment strategy: **git-push**. The website repository
(``marwanaos-website``) is connected to Cloudflare Pages, which builds
and deploys automatically on push to the production branch. This module
therefore:

1. Commits pending website changes in the LOCAL website clone
   (dedicated repo — ``git add -A`` is scoped to it only).
2. Pushes to the remote production branch.
3. Polls the production URL until the expected release marker appears
   (Cloudflare Pages build + propagation takes tens of seconds).

Everything is injectable (git runner, HTTP fetcher, sleep) so tests never
touch the network or a real repository. No Cloudflare API token is
required — the existing Git-connected Pages pipeline does the deploy.
"""

from __future__ import annotations

import json
import subprocess
import time
import urllib.request
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable

GitRunner = Callable[[list[str], Path, float], "subprocess.CompletedProcess"]
Fetcher = Callable[[str, float], tuple[int, str]]


def _default_runner(cmd: list[str], cwd: Path, timeout: float):
    return subprocess.run(cmd, cwd=str(cwd), capture_output=True,
                          text=True, timeout=timeout, check=False)


def _default_fetch(url: str, timeout: float) -> tuple[int, str]:
    request = urllib.request.Request(
        url, headers={"User-Agent": "MarwanaOS-ReleaseCenter/1.0"})
    try:
        with urllib.request.urlopen(request, timeout=timeout) as resp:
            return resp.status, resp.read().decode("utf-8", "replace")
    except urllib.error.HTTPError as exc:
        return exc.code, ""
    except Exception:
        return 0, ""


class WebsiteDeployError(RuntimeError):
    pass


@dataclass
class WebsiteDeployResult:
    ok: bool
    committed: bool = False
    pushed: bool = False
    verified: bool = False
    commit: str = ""
    detail: str = ""
    attempts: int = 0

    def to_dict(self) -> dict:
        return {
            "ok": self.ok, "committed": self.committed,
            "pushed": self.pushed, "verified": self.verified,
            "commit": self.commit, "detail": self.detail,
            "attempts": self.attempts,
        }


class WebsiteDeployer:
    """Deploy the website via git push + live-URL verification."""

    def __init__(
        self,
        *,
        repo_path: str | Path,
        production_url: str,
        expected_marker: str = "",
        branch: str = "main",
        remote: str = "origin",
        include_paths: tuple[str, ...] | list[str] = (),
        runner: GitRunner | None = None,
        fetcher: Fetcher | None = None,
        sleep: Callable[[float], None] = time.sleep,
        verify_timeout: float = 180.0,
        verify_interval: float = 10.0,
    ):
        self._repo = Path(repo_path)
        self._url = production_url.rstrip("/") + "/"
        self._marker = expected_marker
        self._branch = branch
        self._remote = remote
        # Explicitly approved extra paths that may be staged on top of
        # tracked modifications (e.g. a new content file). Everything else
        # untracked — functions/, screenshots, scratch docs — stays out of
        # the deployment commit.
        self._include_paths = tuple(include_paths or ())
        self._runner = runner or _default_runner
        self._fetch = fetcher or _default_fetch
        self._sleep = sleep
        self._verify_timeout = verify_timeout
        self._verify_interval = verify_interval

    # ------------------------------------------------------------- git ---
    def _git(self, *args: str, timeout: float = 60.0):
        proc = self._runner(["git", *args], self._repo, timeout)
        return proc

    def repo_status(self) -> dict:
        """Safe, read-only status for the Release Center overview."""
        if not self._repo.is_dir():
            return {"available": False, "reason": f"repo not found: {self._repo}"}
        head = self._git("rev-parse", "HEAD")
        if head.returncode != 0:
            return {"available": False,
                    "reason": f"not a git repository: {self._repo}"}
        porcelain = self._git("status", "--porcelain")
        dirty = len([l for l in porcelain.stdout.splitlines() if l.strip()]) \
            if porcelain.returncode == 0 else -1
        remote = self._git("remote", "get-url", self._remote)
        return {
            "available": True,
            "repo": str(self._repo),
            "head": head.stdout.strip()[:12],
            "dirty_entries": dirty,
            "remote": remote.stdout.strip() if remote.returncode == 0 else "",
            "production_url": self._url,
        }

    # ----------------------------------------------------------- deploy --
    def deploy(self, version: str) -> WebsiteDeployResult:
        """Commit pending changes, push, then verify the live site."""
        if not self._repo.is_dir():
            return WebsiteDeployResult(
                ok=False, detail=f"website repo not found: {self._repo}")

        # 1. commit pending changes — explicit selection only.
        # `git add -u` stages tracked modifications/deletions; untracked
        # files enter the deploy commit solely via include_paths. This keeps
        # dormant code (functions/ Share proxy), bulky screenshots and
        # scratch docs out of the stable website publication.
        porcelain = self._git("status", "--porcelain")
        if porcelain.returncode != 0:
            return WebsiteDeployResult(
                ok=False, detail="git status failed in website repo")
        dirty = [l for l in porcelain.stdout.splitlines() if l.strip()]
        committed = False
        commit = ""
        if dirty:
            add = self._git("add", "-u")
            if add.returncode != 0:
                return WebsiteDeployResult(
                    ok=False, detail=f"git add -u failed: {add.stderr.strip()[:200]}")
            for path in self._include_paths:
                inc = self._git("add", "--", path)
                if inc.returncode != 0:
                    return WebsiteDeployResult(
                        ok=False,
                        detail=f"git add {path} failed: {inc.stderr.strip()[:200]}")
            commit_proc = self._git(
                "commit", "-m",
                f"release: website content for v{version}", timeout=120)
            if commit_proc.returncode != 0:
                # nothing to commit is fine (e.g. hook produced no change)
                if "nothing to commit" not in (commit_proc.stdout + commit_proc.stderr):
                    return WebsiteDeployResult(
                        ok=False,
                        detail=f"git commit failed: "
                               f"{(commit_proc.stderr or commit_proc.stdout).strip()[:200]}")
            else:
                committed = True
                head = self._git("rev-parse", "HEAD")
                commit = head.stdout.strip()[:12] if head.returncode == 0 else ""

        # 2. push to the production branch
        push = self._git("push", self._remote,
                         f"HEAD:refs/heads/{self._branch}", timeout=300)
        if push.returncode != 0:
            return WebsiteDeployResult(
                ok=False, committed=committed, commit=commit,
                detail=f"git push failed: {(push.stderr or push.stdout).strip()[:300]}")

        # 3. verify the live site serves the release marker
        verified, attempts = self._verify_live(version)
        return WebsiteDeployResult(
            ok=verified, committed=committed, pushed=True,
            verified=verified, commit=commit, attempts=attempts,
            detail="" if verified else
                   "push succeeded but production URL did not show the "
                   "release marker within the timeout")

    def _verify_live(self, version: str) -> tuple[bool, int]:
        marker = self._marker or version
        deadline = time.monotonic() + self._verify_timeout
        attempts = 0
        while True:
            attempts += 1
            status, body = self._fetch(self._url, 20.0)
            if status == 200 and marker and marker in body:
                return True, attempts
            if time.monotonic() >= deadline:
                return False, attempts
            self._sleep(self._verify_interval)
