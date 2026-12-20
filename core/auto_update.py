"""Automated and Manual Update Service with Notification & Event Bus Integration.
Non-blocking background checks at boot, cryptographic manifest verification,
SHA-256 integrity confirmation, and desktop notification dispatch.
"""

from __future__ import annotations

from dataclasses import dataclass
import hashlib
import os
import shutil
import threading
import time
from pathlib import Path
from typing import Any, Callable

from core.event_bus import event_bus
from core.event_catalog import SystemEvents
from core.logger import get_logger
from core.notification_service import (
    NotificationCategory,
    NotificationPriority,
    notification_service,
)
from core.updater import compare_versions, get_latest_version
from core.i18n import tr
from core.version import get_version, parse_semver
from updater.manifest import ReleaseManifest
from updater.release_provider import (
    GitHubReleaseProvider,
    ManifestNotFoundError,
    ReleaseProviderError,
)
from updater.update_checker import UpdateChecker, UpdateResult

logger = get_logger("AutoUpdateService")

DEFAULT_MANIFEST_URL = "https://raw.githubusercontent.com/marwana20/MarwanaOS/main/updater_manifest.json"

UPDATER_RUNTIME_ENV = "MARWANAOS_UPDATER_RUNTIME_DIR"
UPDATER_RUNTIME_MAX_AGE_SECONDS = 300.0


def _updater_runtime_root() -> Path:
    """Root for staged updater runtimes (outside the installation)."""
    override = os.environ.get(UPDATER_RUNTIME_ENV)
    if override:
        return Path(override)
    local = os.environ.get("LOCALAPPDATA")
    base = Path(local) if local else Path.home() / "AppData" / "Local"
    return base / "MarwanaOS" / "updater-runtime"


def _sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _dir_signature(root: Path) -> tuple[int, int, tuple[str, ...]]:
    """Deterministic tree signature: (file count, total bytes, sorted
    relative entry paths including directories).  A renamed file yields a
    different signature even when count and sizes are unchanged."""
    entries: list[str] = []
    file_count = 0
    total = 0
    for dirpath, dirnames, filenames in os.walk(root):
        base = Path(dirpath)
        for name in dirnames:
            entries.append(
                (base / name).relative_to(root).as_posix()
            )
        for name in filenames:
            path = base / name
            entries.append(path.relative_to(root).as_posix())
            try:
                total += path.stat().st_size
                file_count += 1
            except OSError:
                continue
    return file_count, total, tuple(sorted(entries))


def _probe_remove_dir(path: Path) -> bool:
    """Best-effort removal guarded by a rename probe.

    A directory pinned by a running process (image/DLL handles or a process
    CWD inside it) cannot be renamed on Windows, so a failed probe means
    "possibly in use" and the directory is kept.  Never raises."""
    try:
        probe = path.with_name(path.name + ".probe")
        path.rename(probe)
    except Exception:
        return False
    try:
        shutil.rmtree(probe)
        return True
    except Exception:
        try:
            probe.rename(path)
        except Exception:
            pass
        return False


def cleanup_updater_runtimes() -> None:
    """Remove stale staged updater runtimes. Never raises; never touches
    directories that may belong to a running updater."""
    try:
        root = _updater_runtime_root()
        if not root.is_dir():
            return
        cutoff = time.time() - UPDATER_RUNTIME_MAX_AGE_SECONDS
        for child in root.iterdir():
            if not child.is_dir():
                continue
            try:
                if child.stat().st_mtime > cutoff:
                    continue
            except OSError:
                continue
            # Rename probe: a directory pinned by a running updater process
            # (image/DLL handles or a process CWD inside it) cannot be
            # renamed on Windows. Doubt means keep.
            _probe_remove_dir(child)
    except Exception as err:  # cleanup must never block app startup
        logger.debug("Updater runtime cleanup skipped: %s", err)


@dataclass
class UpdateCheckStatus:
    checked_at: str
    current_version: str
    latest_version: str | None
    is_available: bool
    release_notes: str = ""
    error_message: str | None = None
    # Phase A (Owner Console 2.0): signature/channel metadata for display.
    # manifest_verified is True only when the Ed25519-signed manifest path
    # produced this status; False for the unsigned legacy fallback; None
    # when no check has completed.
    manifest_verified: bool | None = None
    channel: str | None = None


class AutoUpdateService:
    """Orchestrates background update checks, event dispatch, and user notifications."""

    _instance: AutoUpdateService | None = None
    _lock = threading.RLock()

    def __new__(cls) -> AutoUpdateService:
        with cls._lock:
            if cls._instance is None:
                cls._instance = super().__new__(cls)
                cls._instance._initialized = False
            return cls._instance

    def __init__(self) -> None:
        if getattr(self, "_initialized", False):
            return
        self._initialized = True
        self._lock = threading.RLock()
        self._is_checking = False
        self._installing = False
        self._last_status: UpdateCheckStatus | None = None
        cleanup_updater_runtimes()

    def get_last_status(self) -> UpdateCheckStatus | None:
        with self._lock:
            return self._last_status

    def check_for_updates_async(
        self,
        manual: bool = False,
        on_complete: Callable[[UpdateCheckStatus], None] | None = None,
    ) -> bool:
        """Launch background update check thread."""
        with self._lock:
            if self._is_checking:
                logger.debug("Update check already in progress. Ignoring request.")
                return False
            self._is_checking = True

        thread = threading.Thread(
            target=self._run_check,
            args=(manual, on_complete),
            name="MarwanaOS-UpdateChecker",
            daemon=True,
        )
        thread.start()
        return True

    def _run_check(
        self,
        manual: bool,
        on_complete: Callable[[UpdateCheckStatus], None] | None,
    ) -> None:
        from datetime import datetime

        event_bus.publish(
            SystemEvents.UPDATE_CHECK_STARTED,
            data={"manual": manual},
            publisher="AutoUpdateService",
        )

        current_ver = get_version()
        status: UpdateCheckStatus

        # MS-06b: Store-packaged installs must never self-update via the
        # GitHub channel — the Store owns their updates. Detection is
        # fail-safe: "store" and "unknown" (packaged with unexpected
        # family, or contradictory signals) both deny the updater.
        # Unpackaged installs resolve to "github" and are unaffected.
        from core.distribution_channel import (
            detect_distribution_channel,
            updater_permitted,
        )
        dist_channel = detect_distribution_channel()
        if not updater_permitted(dist_channel):
            logger.info(
                "Update check skipped: distribution channel '%s' is not "
                "served by the GitHub updater.", dist_channel)
            status = UpdateCheckStatus(
                checked_at=datetime.now().isoformat(),
                current_version=current_ver,
                latest_version=None,
                is_available=False,
                error_message=(
                    "Updates for this installation are managed by the "
                    "Microsoft Store, not the GitHub updater."),
                manifest_verified=None,
                channel=dist_channel,
            )
            with self._lock:
                self._last_status = status
                self._is_checking = False
            event_bus.publish(
                SystemEvents.UPDATE_CHECK_COMPLETED,
                data={
                    "current_version": status.current_version,
                    "latest_version": status.latest_version,
                    "is_available": status.is_available,
                    "error": status.error_message,
                },
                publisher="AutoUpdateService",
            )
            if on_complete:
                try:
                    on_complete(status)
                except Exception as cb_err:
                    logger.error("Error in on_complete update callback: %s", cb_err)
            return

        # Prefer the cryptographically signed release manifest.  Any failure
        # (missing manifest, invalid signature, network error) safely falls
        # back to the unsigned version-pointer check below.
        try:
            signed_status = self._check_signed_manifest(current_ver)
        except ManifestNotFoundError:
            # Expected until the first signed manifest is published; the
            # unsigned version.json check below stays notification-only.
            logger.info("Signed release manifest not published yet; using notification fallback.")
            signed_status = None
        except Exception as err:
            logger.warning("Signed update manifest check failed: %s", err)
            signed_status = None

        if signed_status is not None:
            status = signed_status
        else:
            status = self._check_legacy(current_ver)

        if status.is_available and status.latest_version:
            event_bus.publish(
                SystemEvents.UPDATE_AVAILABLE,
                data={
                    "current_version": status.current_version,
                    "latest_version": status.latest_version,
                    "release_notes": status.release_notes,
                },
                publisher="AutoUpdateService",
            )
            self._notify_update_once(status)

        with self._lock:
            self._last_status = status
            self._is_checking = False

        event_bus.publish(
            SystemEvents.UPDATE_CHECK_COMPLETED,
            data={
                "current_version": status.current_version,
                "latest_version": status.latest_version,
                "is_available": status.is_available,
                "error": status.error_message,
            },
            publisher="AutoUpdateService",
        )

        if on_complete:
            try:
                on_complete(status)
            except Exception as cb_err:
                logger.error("Error in on_complete update callback: %s", cb_err)

    def _check_signed_manifest(self, current_ver: str) -> UpdateCheckStatus | None:
        """Check the Ed25519-signed release manifest.

        Returns a status when a verifiable manifest was retrieved, or None
        when no trustworthy manifest is available (caller falls back).
        """
        from datetime import datetime

        from core.config import load_config

        configured = str(load_config().get("updates", {}).get("channel", "") or "")
        channel = configured if configured in ("stable", "beta") else (
            "beta" if parse_semver(current_ver).prerelease else "stable")
        provider = GitHubReleaseProvider(DEFAULT_MANIFEST_URL)
        checker = UpdateChecker(provider, current_ver, channel=channel)
        result: UpdateResult = checker.check()

        if not result.available:
            # A verified manifest was read; trust its verdict.
            return UpdateCheckStatus(
                checked_at=datetime.now().isoformat(),
                current_version=current_ver,
                latest_version=result.version,
                is_available=False,
                manifest_verified=True,
                channel=channel,
            )

        return UpdateCheckStatus(
            checked_at=datetime.now().isoformat(),
            current_version=current_ver,
            latest_version=result.version,
            is_available=True,
            release_notes=result.release_notes or (
                f"MarwanaOS v{result.version} is now available "
                f"({result.asset.filename if result.asset else 'signed release'})."
            ),
            manifest_verified=True,
            channel=channel,
        )

    def _check_legacy(self, current_ver: str) -> UpdateCheckStatus:
        """Legacy unsigned version-pointer check (notification only)."""
        from datetime import datetime

        try:
            latest_ver = get_latest_version()

            if latest_ver is None:
                status = UpdateCheckStatus(
                    checked_at=datetime.now().isoformat(),
                    current_version=current_ver,
                    latest_version=None,
                    is_available=False,
                    error_message="Could not reach update server. Check network connection.",
                    manifest_verified=False,
                )
            else:
                has_update = compare_versions(latest_ver, current_ver)
                status = UpdateCheckStatus(
                    checked_at=datetime.now().isoformat(),
                    current_version=current_ver,
                    latest_version=latest_ver,
                    is_available=has_update,
                    release_notes=f"MarwanaOS v{latest_ver} is now available.",
                    manifest_verified=False,
                )

        except Exception as err:
            logger.error("Exception during update check: %s", err, exc_info=True)
            status = UpdateCheckStatus(
                checked_at=datetime.now().isoformat(),
                current_version=current_ver,
                latest_version=None,
                is_available=False,
                error_message=str(err),
                manifest_verified=False,
            )

        return status

    def _notify_update_once(self, status: UpdateCheckStatus) -> None:
        """Dispatch the persistent update notification once per version.

        Every check (startup + manual) used to fire a new persistent
        notification for the same release — notification spam on each
        boot. The last notified version is persisted under
        ``updates.notified_version``; a newer release notifies again.
        """
        try:
            from core.config import load_config, save_config
            config = load_config()
            updates = config.setdefault("updates", {})
            if updates.get("notified_version") == status.latest_version:
                return
            notification_service.notify(
                title=tr("auto_update.available_title"),
                message=f"Version {status.latest_version} is ready (current: {status.current_version}).",
                source_app="System Update",
                priority=NotificationPriority.HIGH,
                category=NotificationCategory.UPDATE,
                persistent=True,
            )
            updates["notified_version"] = status.latest_version
            save_config(config)
        except Exception as err:
            logger.debug("Update notification dedup failed: %s", err)
            # Never lose the alert over a config-write problem.
            try:
                notification_service.notify(
                    title=tr("auto_update.available_title"),
                    message=f"Version {status.latest_version} is ready (current: {status.current_version}).",
                    source_app="System Update",
                    priority=NotificationPriority.HIGH,
                    category=NotificationCategory.UPDATE,
                    persistent=True,
                )
            except Exception:
                pass

    # ------------------------------------------------------------------
    # Update installation hand-off to the standalone updater process
    # ------------------------------------------------------------------
    def install_update(self) -> bool:
        """Launch MarwanaOS-Updater.exe for the last verified update.

        The updater re-fetches and re-verifies the signed manifest itself;
        this method only passes pointers.  Returns True when the updater
        process was started — the caller must then exit the application.
        """
        import os
        import subprocess
        import sys

        # MS-06b: never hand off to the GitHub updater outside the github
        # distribution channel (Store installs update via the Store).
        from core.distribution_channel import updater_permitted
        if not updater_permitted():
            logger.warning(
                "install_update denied: distribution channel does not "
                "permit the GitHub updater.")
            return False

        status = self.get_last_status()
        if status is None or not status.is_available or not status.latest_version:
            logger.warning("install_update called without a verified available update.")
            return False

        with self._lock:
            if self._installing:
                # A hand-off is already underway — spawning a second
                # updater process would race the file swap.
                logger.info("install_update ignored: hand-off already in progress.")
                return True
            self._installing = True

        project_root = Path(__file__).resolve().parent.parent
        if getattr(sys, "frozen", False):
            install_dir = Path(sys.executable).resolve().parent
            app_dir = install_dir
        else:
            install_dir = project_root
            app_dir = project_root

        updater_exe = app_dir / "MarwanaOS-Updater.exe"
        args = [
            "--install-dir", str(install_dir),
            "--manifest-url", DEFAULT_MANIFEST_URL,
            "--parent-pid", str(os.getpid()),
            "--current-version", status.current_version,
        ]
        # Update Game Mode: MarwanaCraft tijdens de update, tenzij de
        # gebruiker updates.craft_game=False heeft gezet. De updater
        # valt automatisch terug op een regulier update-verloop als de
        # game niet kan starten of crasht.
        try:
            from core.config import load_config
            craft_enabled = bool(load_config().get("updates", {}).get("craft_game", True))
        except Exception:
            craft_enabled = True
        if not craft_enabled:
            args.append("--no-marwanacraft")

        try:
            if updater_exe.is_file():
                staged_exe = self._stage_updater_runtime(updater_exe, app_dir)
                if staged_exe is None:
                    logger.error(
                        "Update hand-off aborted: external updater runtime "
                        "could not be staged; installation left untouched."
                    )
                    with self._lock:
                        self._installing = False
                    return False
                try:
                    self._launch_elevated_if_needed(staged_exe, args, install_dir)
                except Exception:
                    # Launch failed: no updater process was started, so this
                    # attempt's runtime can be removed.  The probe keeps it
                    # if anything did manage to start using it.  Cleanup
                    # errors must not mask the original launch failure.
                    try:
                        _probe_remove_dir(staged_exe.parent)
                    except Exception:
                        pass
                    raise
            else:
                # Source-tree fallback for development.
                subprocess.Popen(
                    [sys.executable, str(app_dir / "updater_app.py"), *args],
                    cwd=str(app_dir),
                )
            logger.info("Update hand-off to MarwanaOS-Updater started for v%s.", status.latest_version)
            # The app normally exits right after hand-off; if the updater
            # fails and the app survives, allow a retry after a cooldown
            # instead of blocking installs for the rest of the session.
            timer = threading.Timer(120.0, self._reset_installing)
            timer.daemon = True
            timer.start()
            return True
        except Exception as err:
            with self._lock:
                self._installing = False
            logger.error("Could not launch updater process: %s", err, exc_info=True)
            return False

    def _reset_installing(self) -> None:
        with self._lock:
            self._installing = False

    @staticmethod
    def _stage_updater_runtime(updater_exe: Path, app_dir: Path) -> Path | None:
        """Copy the updater exe plus its full ``_internal`` tree into a fresh
        directory outside the installation.

        The updater must never run from inside the directory it replaces:
        its own image and loaded ``_internal`` binaries pin files there and
        Windows then denies the install-directory rename.  Real file copies
        only — junctions, symlinks and hardlinks would keep the pins inside
        the installation.  Returns the staged exe path, or None on any
        staging/validation failure (partial runtimes are removed)."""
        runtime_dir = (
            _updater_runtime_root()
            / f"run-{int(time.time())}-{os.getpid()}"
        )
        try:
            runtime_dir.mkdir(parents=True, exist_ok=False)
            staged_exe = runtime_dir / updater_exe.name
            shutil.copy2(updater_exe, staged_exe)

            internal_src = app_dir / "_internal"
            if not internal_src.is_dir():
                raise OSError(f"Missing updater runtime payload: {internal_src}")
            shutil.copytree(internal_src, runtime_dir / "_internal")

            src_size = updater_exe.stat().st_size
            dst_size = staged_exe.stat().st_size
            if src_size <= 0 or dst_size != src_size:
                raise OSError("Staged updater exe size mismatch.")
            if _sha256_file(staged_exe) != _sha256_file(updater_exe):
                raise OSError("Staged updater exe hash mismatch.")
            if _dir_signature(internal_src) != _dir_signature(runtime_dir / "_internal"):
                raise OSError("Staged _internal signature mismatch.")
            return staged_exe
        except Exception as err:
            logger.error("Updater runtime staging failed: %s", err)
            shutil.rmtree(runtime_dir, ignore_errors=True)
            return None

    @staticmethod
    def _launch_elevated_if_needed(updater_exe: Path, args: list, install_dir: Path) -> None:
        """Start the updater; elevate only when the install dir needs admin."""
        import os
        import subprocess
        import sys

        needs_admin = "program files" in str(install_dir).lower()
        if not needs_admin:
            subprocess.Popen([str(updater_exe), *args], cwd=str(updater_exe.parent))
            return

        # Elevate via ShellExecute "runas" so UAC prompts once per update.
        import ctypes

        verb = "runas"
        params = " ".join(f'"{a}"' if " " in a else a for a in args)
        result = ctypes.windll.shell32.ShellExecuteW(
            None, verb, str(updater_exe), params, str(updater_exe.parent), 0
        )
        # ShellExecute returns >32 on success.
        if result <= 32:
            raise OSError(f"ShellExecute failed with code {result}")


# Global Singleton
auto_update_service = AutoUpdateService()
