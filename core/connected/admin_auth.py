"""High-level administrator authentication facade (Phase C).

Mirrors ``auth.AccountAuthService`` but for the separate admin identity.
Worker-thread only; returns plain data or ConnectedError subclasses.
"""

from __future__ import annotations

import threading
from dataclasses import dataclass
from typing import Any

from core.connected.admin_client import AdminClient, AdminTokenPair
from core.connected.admin_session import (
    AdminSession, AdminSessionManager, admin_session_manager,
)
from core.connected.errors import AuthError, ConnectedError, OfflineError


@dataclass
class AdminAuthOutcome:
    ok: bool
    code: str = ""
    message: str = ""
    admin: dict[str, Any] | None = None
    offline: bool = False


class AdminAuthService:
    """Facade used by Owner Console UI. Thread-safe; no Tkinter."""

    def __init__(self, client: AdminClient | None = None,
                 sessions: AdminSessionManager | None = None) -> None:
        self._client = client or AdminClient()
        self._sessions = sessions or admin_session_manager
        self._lock = threading.RLock()

    # ------------------------------------------------------------ login
    def login(self, email: str, password: str) -> AdminAuthOutcome:
        try:
            tokens = self._client.login(email, password)
        except OfflineError as err:
            return AdminAuthOutcome(False, "offline", err.message,
                                    offline=True)
        except ConnectedError as err:
            return AdminAuthOutcome(False, err.code, err.message)
        return self._accept_tokens(tokens)

    def _accept_tokens(self, tokens: AdminTokenPair) -> AdminAuthOutcome:
        admin_info: dict[str, Any] = {
            "admin_id": tokens.admin_id,
            "display_name": tokens.display_name,
        }
        try:
            me = self._client.me(tokens.access_token)
            admin_info = {
                "admin_id": me.admin_id, "display_name": me.display_name,
                "email": me.email, "status": me.status,
            }
        except ConnectedError:
            pass  # best-effort profile fetch
        with self._lock:
            self._sessions.set_tokens(
                tokens.access_token, tokens.refresh_token,
                tokens.expires_in, admin=admin_info)
        return AdminAuthOutcome(True, "ok", "", admin=admin_info)

    # --------------------------------------------------- session restore
    def restore_session(self) -> AdminAuthOutcome:
        session = self._sessions.get()
        if not session.is_authenticated:
            return AdminAuthOutcome(False, "no_session", "Not signed in.")
        if session.access_valid():
            me = self._fetch_me(session)
            if me is not None:
                return AdminAuthOutcome(True, "ok", "", admin=me)
        return self._try_refresh(session)

    def _fetch_me(self, session: AdminSession) -> dict | None:
        try:
            me = self._client.me(session.access_token)
            info = {"admin_id": me.admin_id,
                    "display_name": me.display_name,
                    "email": me.email, "status": me.status}
            self._sessions.set_admin(info)
            return info
        except ConnectedError:
            return None

    def _try_refresh(self, session: AdminSession) -> AdminAuthOutcome:
        try:
            tokens = self._client.refresh(session.refresh_token)
        except OfflineError as err:
            return AdminAuthOutcome(False, "offline", err.message,
                                    offline=True)
        except AuthError as err:
            self._sessions.clear()
            return AdminAuthOutcome(False, err.code, err.message)
        except ConnectedError as err:
            return AdminAuthOutcome(False, err.code, err.message)
        return self._accept_tokens(tokens)

    # ------------------------------------------------------------ logout
    def logout(self) -> AdminAuthOutcome:
        session = self._sessions.get()
        if session.is_authenticated:
            try:
                self._client.logout(session.access_token)
                self._client.logout_all(session.access_token)
            except ConnectedError:
                pass
        self._sessions.clear()
        return AdminAuthOutcome(True, "ok", "Signed out.")

    # ------------------------------------------------------------ status
    def current_session(self) -> AdminSession:
        return self._sessions.get()

    def is_signed_in(self) -> bool:
        return self._sessions.get().is_authenticated

    def access_token(self) -> str:
        session = self._sessions.get()
        return session.access_token if session.access_valid() else ""


admin_auth = AdminAuthService()
