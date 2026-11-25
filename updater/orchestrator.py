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

try:
    from core.boot_marker import MARKER_DIR as _DEFAULT_MARKER_DIR
except Exception:  # pragma: no cover - core always ships with the updater
    _DEFAULT_MARKER_DIR = None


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
        startup_timeout: float = 60.0,
        marker_dir: Path | None = None,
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
        self.startup_timeout = startup_timeout
        self.marker_dir = Path(marker_dir) if marker_dir else (
            Path(_DEFAULT_MARKER_DIR)
            if _DEFAULT_MARKER_DIR is not None
            else Path.home() / "AppData" / "Local" / "MarwanaOS" / "boot-markers"
        )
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

            # 8. Relaunch and verify startup via the boot-marker handshake.
            #    Stale markers are cleared BEFORE launch so a recycled pid can
            #    never satisfy the check; the child then writes a fresh marker
            #    only after its desktop actually started.  A process that
            #    merely stays alive (e.g. on a modal error dialog) never
            #    writes a marker, so it cannot pass as success.
            try:
                for stale in self.marker_dir.glob("boot-ok-*.json"):
                    stale.unlink(missing_ok=True)
            except OSError:
                pass
            process = self._launch(self.app_exe)
            if process is None:
                raise UpdateEngineError("MarwanaOS could not be launched after update.")
            child_pid = getattr(process, "pid", None)
            if child_pid is None:
                raise UpdateEngineError("Launched process did not expose a pid.")
            expected_marker = self.marker_dir / f"boot-ok-{child_pid}.json"
            ok, startup_detail = self._wait_for_boot_marker(process, expected_marker)
            if not ok:
                raise UpdateEngineError(f"Startup verification failed: {startup_detail}")

            # 9. Success: clean staging leftovers, keep backup for safety.
            shutil.rmtree(staged, ignore_errors=True)
            package.unlink(missing_ok=True)
            if previous_dir and previous_dir.exists():
                shutil.rmtree(previous_dir, ignore_errors=True)
            return EngineResult(
                True, f"Updated to {manifest.version}. {startup_detail}", manifest.version
            )

        except Exception as error:
            return self._rollback(error, backup, previous_dir, package, staged,
                                  relaunch=parent_waited or previous_dir is not None)

    # ------------------------------------------------------------------
    def _wait_for_boot_marker(self, process, marker: Path) -> tuple[bool, str]:
        """Poll until the child writes its boot marker, exits, or times out."""
        deadline = time.monotonic() + max(0.0, self.startup_timeout)
        while True:
            exit_code = process.poll()
            if exit_code is not None:
                return False, f"MarwanaOS exited during startup (exit code {exit_code})."
            try:
                data = json.loads(marker.read_text(encoding="utf-8"))
            except (OSError, ValueError):
                data = None
            if isinstance(data, dict) and data.get("pid") == getattr(process, "pid", None):
                version = data.get("version", "unknown")
                return True, f"Boot marker received from pid {process.pid} (v{version})."
            if time.monotonic() >= deadline:
                return False, (
                    f"No boot marker within {self.startup_timeout:.0f}s; "
                    "the new installation did not reach a working desktop."
                )
            self._sleep(0.4)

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
