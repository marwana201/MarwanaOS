"""Automated and Manual Update Service with Notification & Event Bus Integration.
Non-blocking background checks at boot, cryptographic manifest verification,
SHA-256 integrity confirmation, and desktop notification dispatch.
"""

from __future__ import annotations

from dataclasses import dataclass
import threading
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
from core.version import get_version, parse_semver
from updater.manifest import ReleaseManifest
from updater.release_provider import GitHubReleaseProvider, ReleaseProviderError
from updater.update_checker import UpdateChecker, UpdateResult

logger = get_logger("AutoUpdateService")

DEFAULT_MANIFEST_URL = "https://raw.githubusercontent.com/marwana20/MarwanaOS/main/updater_manifest.json"


@dataclass
class UpdateCheckStatus:
    checked_at: str
    current_version: str
    latest_version: str | None
    is_available: bool
    release_notes: str = ""
    error_message: str | None = None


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
        self._last_status: UpdateCheckStatus | None = None

    def is_checking(self) -> bool:
        with self._lock:
            return self._is_checking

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

        # Prefer the cryptographically signed release manifest.  Any failure
        # (missing manifest, invalid signature, network error) safely falls
        # back to the unsigned version-pointer check below.
        try:
            signed_status = self._check_signed_manifest(current_ver)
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
            notification_service.notify(
                title="MarwanaOS Update Available",
                message=f"Version {status.latest_version} is ready (current: {status.current_version}).",
                source_app="System Update",
                priority=NotificationPriority.HIGH,
                category=NotificationCategory.UPDATE,
                persistent=True,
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

    def _check_signed_manifest(self, current_ver: str) -> UpdateCheckStatus | None:
        """Check the Ed25519-signed release manifest.

        Returns a status when a verifiable manifest was retrieved, or None
        when no trustworthy manifest is available (caller falls back).
        """
        from datetime import datetime

        channel = "beta" if parse_semver(current_ver).prerelease else "stable"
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
            )

        return UpdateCheckStatus(
            checked_at=datetime.now().isoformat(),
            current_version=current_ver,
            latest_version=result.version,
            is_available=True,
            release_notes=(
                f"MarwanaOS v{result.version} is now available "
                f"({result.asset.filename if result.asset else 'signed release'})."
            ),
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
                )
            else:
                has_update = compare_versions(latest_ver, current_ver)
                status = UpdateCheckStatus(
                    checked_at=datetime.now().isoformat(),
                    current_version=current_ver,
                    latest_version=latest_ver,
                    is_available=has_update,
                    release_notes=f"MarwanaOS v{latest_ver} is now available.",
                )

        except Exception as err:
            logger.error("Exception during update check: %s", err, exc_info=True)
            status = UpdateCheckStatus(
                checked_at=datetime.now().isoformat(),
                current_version=current_ver,
                latest_version=None,
                is_available=False,
                error_message=str(err),
            )

        return status


# Global Singleton
auto_update_service = AutoUpdateService()
