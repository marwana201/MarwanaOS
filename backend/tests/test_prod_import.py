"""Regression tests for the Render production import environment.

WP-Connected-7B: the Render image runs ``uvicorn app.main:app`` with the
backend directory as working directory (``/srv/backend`` in the
container). Two failure modes are guarded here:

1. ``import app.main`` must succeed from the backend directory via the
   same top-level module path the container uses — exercised in a
   subprocess so it is independent of pytest's ``sys.path`` setup.
2. Every local package the backend imports must be committable to git.
   ``backend/security/`` was silently swallowed by a blanket
   ``security/`` .gitignore rule (intended for user-secret dirs), so it
   never reached GitHub and the Render image failed with
   ``ModuleNotFoundError: No module named 'security'``.
"""

from __future__ import annotations

import shutil
import subprocess
import sys
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parents[1]
REPO_ROOT = BACKEND_DIR.parent

SECURITY_PACKAGE = BACKEND_DIR / "security"
SECURITY_FILES = [
    SECURITY_PACKAGE / "__init__.py",
    SECURITY_PACKAGE / "passwords.py",
    SECURITY_PACKAGE / "rate_limit.py",
    SECURITY_PACKAGE / "usernames.py",
]


def _git(*args: str) -> subprocess.CompletedProcess:
    return subprocess.run(
        ["git", *args], cwd=REPO_ROOT, capture_output=True, text=True)


def test_app_main_imports_from_backend_workdir():
    """Container parity: `uvicorn app.main:app` resolves `app` from the
    backend working directory. `python -c` puts the cwd on sys.path the
    same way uvicorn's app-dir handling does."""
    proc = subprocess.run(
        [sys.executable, "-c", "import app.main"],
        cwd=BACKEND_DIR, capture_output=True, text=True, timeout=120)
    assert proc.returncode == 0, (
        f"import app.main failed from {BACKEND_DIR}:\n{proc.stderr}")


def test_security_package_is_not_gitignored():
    """The `security` package must be committable — a blanket
    `security/` ignore rule once kept it out of the Render image."""
    if shutil.which("git") is None:
        import pytest
        pytest.skip("git not available")
    inside = _git("rev-parse", "--is-inside-work-tree")
    if inside.returncode != 0:
        import pytest
        pytest.skip("not a git work tree")
    for path in SECURITY_FILES:
        rel = path.relative_to(REPO_ROOT).as_posix()
        assert path.is_file(), f"missing required module: {rel}"
        ignored = _git("check-ignore", "-q", rel)
        assert ignored.returncode != 0, (
            f"{rel} is git-ignored — it will be missing from the "
            "Render image (see .gitignore `security/` rule)")
