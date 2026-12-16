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
        # Single-flight refresh — zelfde rotatie/reuse-detectie als de
        # user-auth: concurrent /auth/refresh-aanroepen met hetzelfde
        # token trumpen reuse-detectie uit en revoken alle sessies.
        self._refreshing = False
        self._refresh_done = threading.Event()
        self._refresh_done.set()
        self._last_refresh_outcome: AdminAuthOutcome | None = None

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
        # Half-paar (geen refresh_token) → weigeren i.p.v. stilletjes
        # uit te loggen.
        if not tokens.access_token or not tokens.refresh_token:
            return AdminAuthOutcome(
                False, "bad_response",
                "Token response incomplete (missing token pair).")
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
        return self.refresh_session()

    def refresh_session(self, rejected_token: str = "") -> AdminAuthOutcome:
        """Eén /auth/refresh per in-flight moment, proces-breed gedeeld.

        Zie ``AccountAuthService.refresh_session`` — zelfde race,
        zelfde fix: waiters krijgen het outcome van de lopende attempt
        i.p.v. het oude token opnieuw aan te bieden. ``rejected_token``
        markeert een server-side afgewezen (maar lokaal geldige) token
        zodat die tóch ververst wordt.
        """
        with self._lock:
            session = self._sessions.get()
            if not session.is_authenticated:
                return AdminAuthOutcome(False, "no_session",
                                        "Not signed in.")
            fresh_enough = session.access_valid() and (
                not rejected_token
                or session.access_token != rejected_token)
            if fresh_enough:
                return AdminAuthOutcome(True, "ok", "")
            if self._refreshing:
                waiter = True
            else:
                self._refreshing = True
                self._refresh_done.clear()
                self._last_refresh_outcome = None
                waiter = False
        if waiter:
            self._refresh_done.wait()
            with self._lock:
                outcome = self._last_refresh_outcome
            if outcome is not None:
                return outcome
            s2 = self._sessions.get()
            if s2.is_authenticated and s2.access_valid():
                return AdminAuthOutcome(True, "ok", "")
            return AdminAuthOutcome(False, "no_session",
                                    "Administrator session unavailable.")
        outcome: AdminAuthOutcome
        try:
            session = self._sessions.get()
            try:
                tokens = self._client.refresh(session.refresh_token)
            except OfflineError as err:
                outcome = AdminAuthOutcome(
                    False, "offline", err.message, offline=True)
            except AuthError as err:
                self._sessions.clear()
                outcome = AdminAuthOutcome(False, err.code, err.message)
            except ConnectedError as err:
                outcome = AdminAuthOutcome(False, err.code, err.message)
            else:
                outcome = self._accept_tokens(tokens)
        finally:
            with self._lock:
                self._last_refresh_outcome = outcome
                self._refreshing = False
                self._refresh_done.set()
        return outcome

    # ------------------------------------------------------------ logout
    def logout(self) -> AdminAuthOutcome:
        # Zie AccountAuthService.logout — serialiseer met een lopende
        # refresh zodat de nieuwe token-set de clear niet overleeft.
        self._refresh_done.wait()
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
