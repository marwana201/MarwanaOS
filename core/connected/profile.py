"""Own-account profile service for the desktop app (Phase C.1).

Orchestrates /auth/profile, username-availability and the email-change
flow on top of AccountClient + the persisted account session. All calls
are synchronous — invoke from worker threads only, never the GUI thread.
"""

from __future__ import annotations

import threading
from dataclasses import dataclass
from typing import Any

from core.connected.auth import AccountAuthService, account_auth
from core.connected.client import AccountClient
from core.connected.errors import AuthError, ConnectedError, OfflineError
from core.connected.session import AccountSession, session_manager


@dataclass
class ProfileResult:
    ok: bool
    code: str = ""
    message: str = ""
    data: Any = None
    offline: bool = False


class AccountProfileService:
    """Facade used by the My Account window."""

    def __init__(self, client: AccountClient | None = None,
                 auth: AccountAuthService | None = None,
                 sessions=None) -> None:
        self._client = client or AccountClient()
        self._auth = auth or account_auth
        self._sessions = sessions or session_manager
        self._lock = threading.RLock()

    # ---------------------------------------------------------- plumbing
    def _session(self) -> AccountSession:
        return self._sessions.get()

    def _valid_token(self) -> str | None:
        session = self._session()
        return session.access_token if session.access_valid() else None

    def _token_or_refresh(self) -> tuple[str | None, ProfileResult | None]:
        session = self._session()
        if not session.is_authenticated:
            return None, ProfileResult(False, "no_session",
                                       "Not signed in.")
        token = self._valid_token()
        if token:
            return token, None
        outcome = self._auth.restore_session()
        if not outcome.ok:
            return None, ProfileResult(
                False, outcome.code, outcome.message,
                offline=outcome.offline)
        token = self._valid_token()
        if not token:
            return None, ProfileResult(False, "no_session",
                                       "Account session unavailable.")
        return token, None

    def _call(self, fn, *args, **kwargs) -> ProfileResult:
        """Run one account API call; on AuthError refresh once + retry."""
        token, err = self._token_or_refresh()
        if err:
            return err
        try:
            data = fn(token, *args, **kwargs)
            return ProfileResult(True, "ok", "", data=data)
        except AuthError:
            session = self._session()
            try:
                tokens = self._client.refresh(session.refresh_token)
            except OfflineError as e:
                return ProfileResult(False, "offline", e.message,
                                     offline=True)
            except AuthError as e:
                self._sessions.clear()
                return ProfileResult(False, e.code, e.message)
            except ConnectedError as e:
                return ProfileResult(False, e.code, e.message)
            self._auth._accept_tokens(tokens)
            new_token = self._valid_token()
            if not new_token:
                return ProfileResult(False, "no_session",
                                     "Account session unavailable.")
            try:
                data = fn(new_token, *args, **kwargs)
                return ProfileResult(True, "ok", "", data=data)
            except ConnectedError as e:
                return ProfileResult(False, e.code, e.message,
                                     offline=isinstance(e, OfflineError))
        except OfflineError as e:
            return ProfileResult(False, "offline", e.message, offline=True)
        except ConnectedError as e:
            return ProfileResult(False, e.code, e.message)

    # ----------------------------------------------------------- reads
    def get_profile(self) -> ProfileResult:
        return self._call(self._client.get_profile)

    def username_availability(self, username: str) -> ProfileResult:
        # Public endpoint — no token needed, but go through _call anyway
        # so offline handling stays uniform? It needs no auth: call http
        # directly to avoid forcing a session.
        try:
            data = self._client.username_availability(username)
            return ProfileResult(True, "ok", "", data=data)
        except OfflineError as e:
            return ProfileResult(False, "offline", e.message, offline=True)
        except ConnectedError as e:
            return ProfileResult(False, e.code, e.message)

    # ---------------------------------------------------------- writes
    def update_profile(self, *, username: str | None = None,
                       display_name: str | None = None,
                       age: int | None = None) -> ProfileResult:
        def _fn(token):
            return self._client.update_profile(
                token, username=username, display_name=display_name,
                age=age)
        return self._call(_fn)

    def request_email_change(self, new_email: str) -> ProfileResult:
        def _fn(token):
            self._client.email_change_request(token, new_email)
            return {"detail": "queued"}
        return self._call(_fn)

    def confirm_email_change(self, token_value: str) -> ProfileResult:
        try:
            self._client.email_change_confirm(token_value)
            return ProfileResult(True, "ok", "")
        except OfflineError as e:
            return ProfileResult(False, "offline", e.message, offline=True)
        except ConnectedError as e:
            return ProfileResult(False, e.code, e.message)


# Module-level singleton for app use.
account_profile = AccountProfileService()
