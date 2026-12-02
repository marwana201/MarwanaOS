"""Regression tests for -DistPath validation in tools/build_release.ps1.

Each case runs the script with -ValidateOnly, which performs the full
path validation and exits before any build work. Rejects must exit
nonzero with a clear message; accepts must exit 0 and report the
resolved absolute MainDir.
"""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "tools" / "build_release.ps1"


def run_ps(*args: str) -> subprocess.CompletedProcess:
    return subprocess.run(
        ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass",
         "-File", str(SCRIPT), "-ValidateOnly", *args],
        cwd=str(ROOT), capture_output=True, text=True, timeout=120)


def out(cp: subprocess.CompletedProcess) -> str:
    return (cp.stdout or "") + (cp.stderr or "")


def test_relative_scratch_dir_accepted():
    cp = run_ps("-DistPath", "dist_phase5/RC11")
    assert cp.returncode == 0, out(cp)
    assert "MarwanaOS" in out(cp)
    assert "RC11" in out(cp)


def test_absolute_path_accepted(tmp_path):
    target = tmp_path / "abs dist"
    cp = run_ps("-DistPath", str(target))
    assert cp.returncode == 0, out(cp)
    assert str(target).lower() in out(cp).lower()


def test_path_with_spaces_accepted():
    cp = run_ps("-DistPath", "dist phase test/x")
    assert cp.returncode == 0, out(cp)


def test_dotdot_traversal_rejected():
    cp = run_ps("-DistPath", "dist_phase5/../../escape")
    assert cp.returncode != 0
    assert "outside the repository" in out(cp)


def test_empty_distpath_rejected():
    cp = run_ps("-DistPath", "")
    assert cp.returncode != 0
    assert "empty" in out(cp).lower()


def test_repo_root_rejected():
    cp = run_ps("-DistPath", ".")
    assert cp.returncode != 0


def test_filesystem_root_rejected():
    # 'C:\\' is absolute; must not be accepted as a build target.
    cp = run_ps("-DistPath", "C:\\")
    assert cp.returncode != 0


def test_explicit_dist_rejected():
    # dist\ is the protected real-release dir: only the DEFAULT
    # invocation (no -DistPath) may write there.
    cp = run_ps("-DistPath", "dist")
    assert cp.returncode != 0
    assert "protected release dir" in out(cp)


def test_default_dist_accepted_via_validate_only():
    # Omitting -DistPath keeps the documented real-release behaviour.
    cp = subprocess.run(
        ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass",
         "-File", str(SCRIPT), "-ValidateOnly"],
        cwd=str(ROOT), capture_output=True, text=True, timeout=120)
    assert cp.returncode == 0, out(cp)
    assert "dist" in out(cp)


if __name__ == "__main__":
    sys.exit(pytest.main([__file__, "-v"]))
