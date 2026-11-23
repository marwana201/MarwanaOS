"""End-to-end update orchestration for the standalone updater process.

Pipeline: verified manifest -> HTTPS download -> SHA-256 -> safe extract ->
backup -> atomic-ish directory swap -> post-install verification -> relaunch
-> rollback on any failure.  User data under %LOCALAPPDATA% is never touched.
"""

from __future__ import annotations

import json
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.request
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

from .download_manager import DownloadManager, DownloadError
from .integrity import verify_sha256
from .manifest import ReleaseManifest
from .package import PackageError, extract_package, package_version, validate_archive
from .rollback import RollbackError, create_backup, restore_backup
from .update_checker import normalized_architecture, newer_than


class UpdateEngineError(RuntimeError):
    """Raised when an update cannot be applied safely."""


@dataclass(frozen=True)
class EngineResult:
    success: bool
    message: str
    version: str | None = None


def _default_download(url: str, destination: Path) -> Path:
    return DownloadManager().download(url, destination)


def _wait_for_pid_exit(pid: int, timeout: float = 60.0, poll: float = 0.25) -> bool:
    """Wait until a process id is gone.  Windows-only helper via ctypes."""
    if pid <= 0:
        return True
    try:
        import ctypes

        kernel32 = ctypes.windll.kernel32
        handle = kernel32.OpenProcess(0x00100000, False, pid)  # SYNCHRONIZE
        if not handle:
            return True  # already gone or inaccessible -> treat as exited
        try:
            result = kernel32.WaitForSingleObject(handle, int(timeout * 1000))
            return result == 0  # WAIT_OBJECT_0
        finally:
            kernel32.CloseHandle(handle)
    except Exception:
        # Fallback: crude liveness probe is not possible portably; assume gone.
        return True


def _launch_app(executable: Path) -> subprocess.Popen | None:
    try:
        return subprocess.Popen([str(executable)], cwd=str(executable.parent))
    except OSError:
        return None


class UpdateEngine:
    """Applies a verified release package to an installation directory."""

    def __init__(
        self,
        install_dir: Path,
        app_exe_name: str = "MarwanaOS.exe",
        backup_root: Path | None = None,
        work_root: Path | None = None,
        parent_pid: int | None = None,
        verify_delay: float = 10.0,
        download_fn=None,
        launch_fn=None,
        sleep_fn=time.sleep,
    ):
        self.install_dir = Path(install_dir)
        self.app_exe = self.install_dir / app_exe_name
        self.backup_root = Path(backup_root) if backup_root else (
            Path.home() / "AppData" / "Local" / "MarwanaOS" / "update-backups"
        )
        self.work_root = Path(work_root) if work_root else Path(tempfile.gettempdir()) / "marwanaos-updates"
        self.parent_pid = parent_pid
        self.verify_delay = verify_delay
        self._download = download_fn or _default_download
        self._launch = launch_fn or _launch_app
        self._sleep = sleep_fn

    # ------------------------------------------------------------------
    # Public entry point used by updater_app.py
    # ------------------------------------------------------------------
    def run(
        self,
        manifest: ReleaseManifest,
        asset_url: str,
        expected_sha256: str,
        current_version: str,
    ) -> EngineResult:
        """Download, verify and apply ``asset_url`` from a verified manifest."""
        if not newer_than(manifest.version, current_version):
            return EngineResult(False, "Refusing downgrade or same-version update.")

        self.work_root.mkdir(parents=True, exist_ok=True)
        stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
        package = self.work_root / f"marwanaos-{manifest.version}-{stamp}.zip"
        staged = self.work_root / f"staged-{stamp}"
        backup: Path | None = None
        previous_dir: Path | None = None
        parent_waited = False

        try:
            # 1. Download (HTTPS enforced inside DownloadManager).
            self._download(asset_url, package)

            # 2. SHA-256 verification of the downloaded artifact.
            if not package.is_file() or not verify_sha256(package, expected_sha256):
                raise UpdateEngineError("Downloaded package failed SHA-256 verification.")

            # 3. Safe extraction + archive sanity checks.
            staged.mkdir(parents=True, exist_ok=True)
            extract_package(package, staged)
            staged_version = package_version(staged)
            if staged_version and staged_version != manifest.version:
                raise UpdateEngineError(
                    f"Package version mismatch: manifest {manifest.version}, archive {staged_version}."
                )

            # 4. Wait for the main application to exit before touching files.
            if self.parent_pid:
                if not _wait_for_pid_exit(self.parent_pid):
                    raise UpdateEngineError("MarwanaOS did not exit in time; update aborted.")
                parent_waited = True

            # 5. Backup current installation (user data lives elsewhere and
            #    is never included).
            backup = create_backup(self.install_dir, self.backup_root)

            # 6. Directory swap on the same volume.
            previous_dir = self.install_dir.with_name(self.install_dir.name + f".old-{stamp}")
            if previous_dir.exists():
                shutil.rmtree(previous_dir)
            self.install_dir.rename(previous_dir)
            try:
                shutil.move(str(staged), str(self.install_dir))
            except Exception:
                # Roll the directory back immediately.
                previous_dir.rename(self.install_dir)
                raise

            # 7. Post-install verification.
            if not self.app_exe.is_file():
                raise UpdateEngineError("Installed package is missing MarwanaOS.exe.")
            installed_version = self._read_installed_version()
            if installed_version != manifest.version:
                raise UpdateEngineError(
                    f"Installed version mismatch: expected {manifest.version}, found {installed_version}."
                )

            # 8. Relaunch and verify the process stays alive.
            process = self._launch(self.app_exe)
            self._sleep(self.verify_delay)
            if process is not None and process.poll() is not None:
                raise UpdateEngineError("MarwanaOS exited immediately after update.")

            # 9. Success: clean staging leftovers, keep backup for safety.
            shutil.rmtree(staged, ignore_errors=True)
            package.unlink(missing_ok=True)
            if previous_dir and previous_dir.exists():
                shutil.rmtree(previous_dir, ignore_errors=True)
            return EngineResult(True, f"Updated to {manifest.version}.", manifest.version)

        except Exception as error:
            return self._rollback(error, backup, previous_dir, package, staged,
                                  relaunch=parent_waited or previous_dir is not None)

    # ------------------------------------------------------------------
    def _read_installed_version(self) -> str | None:
        for candidate in (
            self.install_dir / "_internal" / "version.json",
            self.install_dir / "version.json",
        ):
            try:
                return json.loads(candidate.read_text(encoding="utf-8")).get("version")
            except Exception:
                continue
        return None

    def _rollback(
        self,
        error: Exception,
        backup: Path | None,
        previous_dir: Path | None,
        package: Path,
        staged: Path,
        relaunch: bool = False,
    ) -> EngineResult:
        message = f"Update failed: {error}. Attempting rollback."
        try:
            if previous_dir and previous_dir.exists() and not self.install_dir.exists():
                previous_dir.rename(self.install_dir)
            elif backup and backup.exists():
                if self.install_dir.exists():
                    shutil.rmtree(self.install_dir, ignore_errors=True)
                restore_backup(backup, self.install_dir)
                if previous_dir and previous_dir.exists():
                    shutil.rmtree(previous_dir, ignore_errors=True)
            # Relaunch only when the parent actually exited or a swap was
            # attempted; otherwise the app is still running normally.
            if relaunch and self.app_exe.is_file():
                self._launch(self.app_exe)
        except Exception as rollback_error:
            message += f" Rollback also failed: {rollback_error}. Backup kept at {backup}."
        finally:
            shutil.rmtree(staged, ignore_errors=True)
            package.unlink(missing_ok=True)
        return EngineResult(False, message)
