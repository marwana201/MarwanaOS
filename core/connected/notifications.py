"""Notification Center service for the desktop app (Phase D).

Wraps the /notifications endpoints on top of AccountClient + the
persisted account session. All calls are synchronous and must run on
worker threads — never the GUI thread. The server-side inbox is the
source of truth; the desktop caches nothing authoritative.
"""

from __future__ import annotations

import threading
from dataclasses import dataclass
from typing import Any

from core.connected.client import AccountClient
from core.connected.errors import AuthError, ConnectedError, OfflineError
from core.connected.session import session_manager
from core.connected.auth import account_auth


@dataclass
class NotificationResult:
    ok: bool
    code: str = ""
    message: str = ""
    data: Any = None
    offline: bool = False


class NotificationService:
    """Facade used by the Notification Center window and taskbar badge."""

    POLL_INTERVAL_SECONDS = 60  # fallback cadence; SSE is preferred

    def __init__(self, client: AccountClient | None = None,
                 auth=None, sessions=None) -> None:
        self._client = client or AccountClient()
        self._auth = auth or account_auth
        self._sessions = sessions or session_manager
        self._lock = threading.RLock()
        self._last_unread: int | None = None

    # ---------------------------------------------------------- plumbing
    def _session(self):
        return self._sessions.get()

    def _valid_token(self) -> str | None:
        session = self._session()
        return session.access_token if session.access_valid() else None

    def _token_or_refresh(self):
        session = self._session()
        if not session.is_authenticated:
            return None, NotificationResult(False, "no_session",
                                            "Not signed in.")
        token = self._valid_token()
        if token:
            return token, None
        outcome = self._auth.restore_session()
        if not outcome.ok:
            return None, NotificationResult(
                False, outcome.code, outcome.message,
                offline=outcome.offline)
        token = self._valid_token()
        if not token:
            return None, NotificationResult(False, "no_session",
                                            "Account session unavailable.")
        return token, None

    def _call(self, fn, *args, **kwargs) -> NotificationResult:
        token, err = self._token_or_refresh()
        if err:
            return err
        try:
            data = fn(token, *args, **kwargs)
            return NotificationResult(True, "ok", "", data=data)
        except AuthError:
            session = self._session()
            try:
                tokens = self._client.refresh(session.refresh_token)
            except OfflineError as e:
                return NotificationResult(False, "offline", e.message,
                                          offline=True)
            except AuthError as e:
                self._sessions.clear()
                return NotificationResult(False, e.code, e.message)
            except ConnectedError as e:
                return NotificationResult(False, e.code, e.message)
            self._auth._accept_tokens(tokens)
            new_token = self._valid_token()
            if not new_token:
                return NotificationResult(False, "no_session",
                                          "Account session unavailable.")
            try:
                data = fn(new_token, *args, **kwargs)
                return NotificationResult(True, "ok", "", data=data)
            except ConnectedError as e:
                return NotificationResult(
                    False, e.code, e.message,
                    offline=isinstance(e, OfflineError))
        except OfflineError as e:
            return NotificationResult(False, "offline", e.message,
                                      offline=True)
        except ConnectedError as e:
            return NotificationResult(False, e.code, e.message)

    # ------------------------------------------------------------- reads
    def is_available(self) -> bool:
        """True when signed in — the inbox requires an account session."""
        return self._session().is_authenticated

    def inbox(self, *, unread_only=False, archived=False, category=None,
              status_filter=None, search=None, page=1,
              page_size=50) -> NotificationResult:
        return self._call(
            lambda t: self._client.notifications_inbox(
                t, unread_only=unread_only, archived=archived,
                category=category, status_filter=status_filter,
                search=search, page=page, page_size=page_size))

    def unread_count(self) -> NotificationResult:
        return self._call(self._client.notifications_unread_count)

    def detail(self, notification_id: str) -> NotificationResult:
        return self._call(
            lambda t: self._client.notification_detail(t, notification_id))

    def preferences(self) -> NotificationResult:
        return self._call(self._client.notification_preferences)

    # ------------------------------------------------------------ writes
    def mark_read(self, notification_id: str) -> NotificationResult:
        return self._call(
            lambda t: self._client.notification_mark_read(
                t, notification_id))

    def mark_unread(self, notification_id: str) -> NotificationResult:
        return self._call(
            lambda t: self._client.notification_mark_unread(
                t, notification_id))

    def archive(self, notification_id: str) -> NotificationResult:
        return self._call(
            lambda t: self._client.notification_archive(
                t, notification_id))

    def archive_all_read(self) -> NotificationResult:
        return self._call(self._client.notifications_archive_all_read)

    def update_preferences(self, enabled: dict[str, bool]
                           ) -> NotificationResult:
        return self._call(
            lambda t: self._client.notification_preferences_update(
                t, enabled))

    # --------------------------------------------------- badge support
    def poll_unread(self) -> int | None:
        """Fetch unread count for badge display; None when unavailable."""
        res = self.unread_count()
        if res.ok and isinstance(res.data, int):
            self._last_unread = res.data
            return res.data
        return self._last_unread


# Module-level singleton for app use.
notification_center = NotificationService()
