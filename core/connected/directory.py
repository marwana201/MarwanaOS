"""Notification Center service for the desktop app (WP-Connected-3).

Wraps the /directory endpoints on top of AccountClient + the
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
class DirectoryResult:
    ok: bool
    code: str = ""
    message: str = ""
    data: Any = None
    offline: bool = False


class DirectoryService:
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
            return None, DirectoryResult(False, "no_session",
                                            "Not signed in.")
        token = self._valid_token()
        if token:
            return token, None
        outcome = self._auth.restore_session()
        if not outcome.ok:
            return None, DirectoryResult(
                False, outcome.code, outcome.message,
                offline=outcome.offline)
        token = self._valid_token()
        if not token:
            return None, DirectoryResult(False, "no_session",
                                            "Account session unavailable.")
        return token, None

    def _call(self, fn, *args, **kwargs) -> DirectoryResult:
        token, err = self._token_or_refresh()
        if err:
            return err
        try:
            data = fn(token, *args, **kwargs)
            return DirectoryResult(True, "ok", "", data=data)
        except AuthError:
            session = self._session()
            try:
                tokens = self._client.refresh(session.refresh_token)
            except OfflineError as e:
                return DirectoryResult(False, "offline", e.message,
                                          offline=True)
            except AuthError as e:
                self._sessions.clear()
                return DirectoryResult(False, e.code, e.message)
            except ConnectedError as e:
                return DirectoryResult(False, e.code, e.message)
            self._auth._accept_tokens(tokens)
            new_token = self._valid_token()
            if not new_token:
                return DirectoryResult(False, "no_session",
                                          "Account session unavailable.")
            try:
                data = fn(new_token, *args, **kwargs)
                return DirectoryResult(True, "ok", "", data=data)
            except ConnectedError as e:
                return DirectoryResult(
                    False, e.code, e.message,
                    offline=isinstance(e, OfflineError))
        except OfflineError as e:
            return DirectoryResult(False, "offline", e.message,
                                      offline=True)
        except ConnectedError as e:
            return DirectoryResult(False, e.code, e.message)

    # ------------------------------------------------------------- reads
    def is_available(self) -> bool:
        """True when signed in — directory requires an account session."""
        return self._session().is_authenticated

    # ----------------------------------------------------------- reads
    def set_organization(self, name: str,
                         discoverable: bool = True) -> DirectoryResult:
        """Persist self-declared org + discoverability on the account
        profile (backend metadata_json). Grants no privileges."""
        return self._call(
            self._client.update_profile,
            organization=name, discoverable=discoverable)

    def colleagues(self, q: str | None = None) -> DirectoryResult:
        """Discoverable colleagues in the caller's organization.

        Server enforces: same normalized org + discoverable opt-in +
        active status. Returns only id/username/display_name.
        """
        return self._call(self._client.directory_colleagues, q=q)


directory_service = DirectoryService()
