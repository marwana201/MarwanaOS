"""Git remote helpers for the MarwanaOS Release Center.

Two narrow operations, both gated behind an approved publication:

- ``commit_on_remote`` — verify the approved ``source_commit`` exists on
  the GitHub remote (read-only, via the GitHub API).
- ``push_commit`` — push a local commit to a remote ref (WRITE; only
  invoked by the pipeline after owner approval, via subprocess ``git``).

All subprocess calls are injectable for tests; nothing here runs during
preparation or validation.
"""

from __future__ import annotations

import subprocess
from pathlib import Path
from typing import Any, Callable

from core.release_publication_client import PublicationClientError

GitRunner = Callable[[list[str], Path, float], "subprocess.CompletedProcess"]


def _default_runner(cmd: list[str], cwd: Path, timeout: float):
    return subprocess.run(cmd, cwd=str(cwd), capture_output=True,
                          text=True, timeout=timeout, check=False)


class GitRemoteError(RuntimeError):
    pass


class GitRemote:
    """Remote-state checks and ref pushes for one repository."""

    def __init__(self, repo_path: str | Path, *, runner: GitRunner | None = None):
        self._repo = Path(repo_path)
        self._runner = runner or _default_runner

    # -- read-only ---------------------------------------------------------
    def head_commit(self) -> str:
        proc = self._runner(["git", "rev-parse", "HEAD"], self._repo, 30)
        if proc.returncode != 0:
            raise GitRemoteError(f"git rev-parse failed: {proc.stderr.strip()[:200]}")
        return proc.stdout.strip()

    def is_ancestor_or_equal(self, commit: str, ref: str = "HEAD") -> bool:
        """True when ``commit`` is reachable from ``ref`` locally."""
        proc = self._runner(
            ["git", "merge-base", "--is-ancestor", commit, ref],
            self._repo, 30)
        return proc.returncode == 0

    def commit_exists(self, commit: str) -> bool:
        proc = self._runner(["git", "cat-file", "-e", f"{commit}^{{commit}}"],
                            self._repo, 30)
        return proc.returncode == 0

    # -- remote checks -------------------------------------------------------
    def remote_has_commit(self, api_client: Any, commit: str) -> bool:
        """Ask GitHub whether ``commit`` exists in the repository.

        ``api_client`` is any object with ``_request(method, path)`` —
        the live write client or a read client. Read-only GET.
        """
        owner_repo = getattr(api_client, "_repository", "")
        if not owner_repo:
            raise GitRemoteError("api client lacks repository identity")
        try:
            api_client._request(
                "GET", f"/repos/{owner_repo}/commits/{commit}")
            return True
        except PublicationClientError as exc:
            if "not found" in str(exc).lower() or "404" in str(exc):
                return False
            raise GitRemoteError(f"remote commit check failed: {exc}") from exc

    def tag_exists_remote(self, api_client: Any, tag: str) -> bool:
        finder = getattr(api_client, "inspect_release_by_tag", None)
        if finder is not None:
            try:
                return finder(tag) is not None
            except Exception:
                return False
        # fallback: git ls-remote (read-only)
        proc = self._runner(
            ["git", "ls-remote", "--tags", "origin", f"refs/tags/{tag}"],
            self._repo, 60)
        if proc.returncode != 0:
            raise GitRemoteError(f"ls-remote failed: {proc.stderr.strip()[:200]}")
        return bool(proc.stdout.strip())

    # -- writes (post-approval only) ------------------------------------------
    def push_commit(self, commit: str, remote_ref: str,
                    *, remote: str = "origin") -> str:
        """Push ``commit`` to ``remote_ref`` (e.g. ``refs/heads/main``).

        Uses ``git push <remote> <commit>:<remote_ref>`` — never pushes
        unrelated local state. Returns the pushed ref.
        """
        if not self.commit_exists(commit):
            raise GitRemoteError(f"local commit {commit[:12]} does not exist")
        ref = remote_ref if remote_ref.startswith("refs/") else f"refs/heads/{remote_ref}"
        proc = self._runner(
            ["git", "push", remote, f"{commit}:{ref}"], self._repo, 300)
        if proc.returncode != 0:
            raise GitRemoteError(
                f"git push failed: {(proc.stderr or proc.stdout).strip()[:300]}")
        return ref
