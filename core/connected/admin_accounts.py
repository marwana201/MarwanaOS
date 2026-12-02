"""Account administration service for the Owner Console (Phase C).

Thin orchestration layer over AdminClient: obtains a valid admin access
token (refreshing once on 401) and exposes typed account operations.
Worker-thread only — never call from the Tkinter main thread.
"""

from __future__ import annotations

import threading
from dataclasses import dataclass
from typing import Any

from core.connected.admin_auth import AdminAuthService, admin_auth
from core.connected.admin_client import AdminClient
from core.connected.admin_session import AdminSession
from core.connected.errors import AuthError, ConnectedError, OfflineError


@dataclass
class AdminResult:
    ok: bool
    code: str = ""
    message: str = ""
    data: Any = None
    offline: bool = False


class AdminAccountService:
    """Facade used by the Owner Console Accounts tab."""

    def __init__(self, client: AdminClient | None = None,
                 auth: AdminAuthService | None = None) -> None:
        self._client = client or AdminClient()
        self._auth = auth or admin_auth
        self._lock = threading.RLock()

    # ---------------------------------------------------------- plumbing
    def _session(self) -> AdminSession:
        return self._auth.current_session()

    def _valid_token(self) -> str | None:
        session = self._session()
        return session.access_token if session.access_valid() else None

    def _token_or_refresh(self) -> tuple[str | None, AdminResult | None]:
        """Return (token, None) or (None, error-result)."""
        session = self._session()
        if not session.is_authenticated:
            return None, AdminResult(False, "no_session",
                                     "Not signed in as administrator.")
        token = self._valid_token()
        if token:
            return token, None
        outcome = self._auth.restore_session()
        if not outcome.ok:
            return None, AdminResult(
                False, outcome.code, outcome.message,
                offline=outcome.offline)
        session = self._session()
        token = self._valid_token()
        if not token:
            return None, AdminResult(False, "no_session",
                                     "Administrator session unavailable.")
        return token, None

    def _call(self, fn, *args, **kwargs) -> AdminResult:
        """Run one admin API call; on AuthError retry once after refresh."""
        token, err = self._token_or_refresh()
        if err:
            return err
        try:
            data = fn(token, *args, **kwargs)
            return AdminResult(True, "ok", "", data=data)
        except AuthError:
            # Access token rejected — refresh once and retry once.
            session = self._session()
            try:
                tokens = self._client.refresh(session.refresh_token)
            except OfflineError as e:
                return AdminResult(False, "offline", e.message, offline=True)
            except AuthError as e:
                self._auth._sessions.clear()
                return AdminResult(False, e.code, e.message)
            except ConnectedError as e:
                return AdminResult(False, e.code, e.message)
            self._auth._accept_tokens(tokens)
            new_token = self._valid_token()
            if not new_token:
                return AdminResult(False, "no_session",
                                   "Administrator session unavailable.")
            try:
                data = fn(new_token, *args, **kwargs)
                return AdminResult(True, "ok", "", data=data)
            except ConnectedError as e:
                return AdminResult(False, e.code, e.message,
                                   offline=isinstance(e, OfflineError))
        except OfflineError as e:
            return AdminResult(False, "offline", e.message, offline=True)
        except ConnectedError as e:
            return AdminResult(False, e.code, e.message)

    # ----------------------------------------------------------- stats
    def stats(self) -> AdminResult:
        return self._call(self._client.stats)

    # --------------------------------------------------------- accounts
    def list_accounts(self, *, q=None, status=None, email_verified=None,
                      sort="created_at", order="desc", limit=50,
                      offset=0, created_after=None, created_before=None,
                      last_login_after=None, last_login_before=None
                      ) -> AdminResult:
        return self._call(
            self._client.list_accounts, q=q, status=status,
            email_verified=email_verified, sort=sort, order=order,
            limit=limit, offset=offset, created_after=created_after,
            created_before=created_before, last_login_after=last_login_after,
            last_login_before=last_login_before)

    def account_detail(self, user_id: str) -> AdminResult:
        return self._call(self._client.account_detail, user_id)

    def suspend_account(self, user_id: str, reason: str) -> AdminResult:
        return self._call(self._client.suspend_account, user_id, reason)

    def reactivate_account(self, user_id: str,
                           reason: str | None = None) -> AdminResult:
        return self._call(self._client.reactivate_account, user_id, reason)

    def delete_account(self, user_id: str, reason: str,
                       confirm: str) -> AdminResult:
        return self._call(self._client.delete_account, user_id,
                          reason, confirm)

    def update_profile(self, user_id: str, *, username: str | None = None,
                       display_name: str | None = None,
                       age: int | None = None) -> AdminResult:
        def _fn(token):
            return self._client.update_profile(
                token, user_id, username=username,
                display_name=display_name, age=age)
        return self._call(_fn)

    def revoke_sessions(self, user_id: str,
                        session_id: str | None = None) -> AdminResult:
        return self._call(self._client.revoke_sessions, user_id, session_id)

    # ---------------------------------------------------------- audit
    def audit_events(self, *, action=None, target_id=None, limit=100,
                     offset=0) -> AdminResult:
        return self._call(self._client.audit_events, action=action,
                          target_id=target_id, limit=limit, offset=offset)


admin_accounts = AdminAccountService()
