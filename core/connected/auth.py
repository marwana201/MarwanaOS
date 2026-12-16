"""High-level account authentication for the desktop app.

Orchestrates login / session-restore / refresh / logout on top of
AccountClient + SessionManager + ConnectionStatus. Designed to be called
from worker threads; results are plain data or ConnectedError subclasses.
"""

from __future__ import annotations

import threading
from dataclasses import dataclass
from typing import Any

from core.connected.client import AccountClient, TokenPair
from core.connected.errors import (
    AuthError, ConnectedError, OfflineError,
)
from core.connected.session import AccountSession, SessionManager, session_manager
from core.connected.status import ConnectionStatus, connection_status


@dataclass
class AuthOutcome:
    ok: bool
    code: str = ""
    message: str = ""
    user: dict[str, Any] | None = None
    offline: bool = False


class AccountAuthService:
    """Facade used by UI code. Thread-safe; never touches Tkinter."""

    def __init__(
        self,
        client: AccountClient | None = None,
        sessions: SessionManager | None = None,
        status: ConnectionStatus | None = None,
    ) -> None:
        self._client = client or AccountClient()
        self._sessions = sessions or session_manager
        self._status = status or connection_status
        self._lock = threading.RLock()
        self._listeners: list = []
        self._listeners_lock = threading.Lock()
        self._restoring = False
        self._restore_started = False
        # Single-flight refresh state. The backend ROTATES refresh tokens
        # and treats a replayed token as reuse → revokes ALL sessions.
        # Every connected service used to call /auth/refresh on its own
        # 401, so two services presenting the same refresh token raced:
        # the loser triggered reuse-detection and the user was logged
        # out "sometimes". ``_refresh_done`` lets concurrent callers
        # share ONE refresh attempt instead.
        self._refreshing = False
        self._refresh_done = threading.Event()
        self._refresh_done.set()
        self._last_refresh_outcome: AuthOutcome | None = None

    # ------------------------------------------- auth-state listeners
    def add_listener(self, fn) -> None:
        """Register fn(signed_in: bool); called on GUI-safe caller side."""
        with self._listeners_lock:
            if fn not in self._listeners:
                self._listeners.append(fn)

    def remove_listener(self, fn) -> None:
        with self._listeners_lock:
            if fn in self._listeners:
                self._listeners.remove(fn)

    def _notify(self) -> None:
        signed_in = self._sessions.get().is_authenticated
        with self._listeners_lock:
            cbs = list(self._listeners)
        for fn in cbs:
            try:
                fn(signed_in)
            except Exception:
                pass

    # ------------------------------------------------------------ login
    def login(self, email: str, password: str) -> AuthOutcome:
        self._ensure_backend()
        try:
            tokens = self._client.login(email, password)
        except OfflineError as err:
            return AuthOutcome(False, "offline", err.message, offline=True)
        except AuthError as err:
            return AuthOutcome(False, err.code, err.message)
        except ConnectedError as err:
            return AuthOutcome(False, err.code, err.message)
        return self._accept_tokens(tokens)

    def register(self, email: str, password: str, display_name: str,
                 username: str, age: int) -> AuthOutcome:
        self._ensure_backend()
        try:
            tokens = self._client.register(
                email, password, display_name, username, age)
        except OfflineError as err:
            return AuthOutcome(False, "offline", err.message, offline=True)
        except ConnectedError as err:
            return AuthOutcome(False, err.code, err.message)
        return self._accept_tokens(tokens)

    def _ensure_backend(self) -> None:
        """Give the local dev backend a bounded chance to come up.

        No-op for remote URLs, packaged builds without the backend tree,
        and test runs — ``backend_host`` decides and never raises.
        """
        try:
            from core.connected import backend_host
            backend_host.ensure_ready()
        except Exception:
            pass

    def _accept_tokens(self, tokens: TokenPair) -> AuthOutcome:
        # Een response zonder refresh_token zou is_authenticated=False
        # maken — functioneel uitloggen. Weiger zo'n half-paar.
        if not tokens.access_token or not tokens.refresh_token:
            return AuthOutcome(
                False, "bad_response",
                "Token response incomplete (missing token pair).")
        user = {}
        try:
            user = self._client.me(tokens.access_token)
        except ConnectedError:
            pass  # profile fetch is best-effort at login time
        with self._lock:
            self._sessions.set_tokens(
                tokens.access_token, tokens.refresh_token,
                tokens.expires_in, user=user)
        self._notify()
        return AuthOutcome(True, "ok", "", user=user or None)

    # --------------------------------------------------- session restore
    def is_restoring(self) -> bool:
        """True while a background session restore is in flight."""
        return self._restoring

    def kickoff_restore(self) -> None:
        """Restore the persisted session once, off the calling thread.

        Called once at desktop startup so the access token is validated
        (and refreshed when expired) before account-dependent components
        need it. Safe to call repeatedly — only the first call starts
        work. Listeners are notified when the attempt finishes so UI
        can leave any "restoring" state.
        """
        with self._lock:
            if self._restore_started:
                return
            self._restore_started = True
        threading.Thread(target=self._restore_worker, daemon=True,
                         name="account-restore").start()

    def _restore_worker(self) -> None:
        self._restoring = True
        self._notify()
        try:
            self._ensure_backend()
            if self._sessions.get().is_authenticated:
                self.restore_session()
        except Exception:
            pass
        finally:
            self._restoring = False
            self._notify()

    def restore_session(self) -> AuthOutcome:
        """Try to resume a persisted session. Returns ok=False + offline
        flag when the backend is unreachable — local state is untouched."""
        session = self._sessions.get()
        if not session.is_authenticated:
            return AuthOutcome(False, "no_session", "Not signed in.")
        if session.access_valid():
            user = self._fetch_profile(session)
            if user is not None:
                self._notify()
                return AuthOutcome(True, "ok", "", user=user)
        return self._try_refresh(session)

    def _fetch_profile(self, session: AccountSession) -> dict | None:
        try:
            user = self._client.me(session.access_token)
            self._sessions.set_user(user)
            return user
        except AuthError:
            return None
        except ConnectedError:
            return None

    def _try_refresh(self, session: AccountSession) -> AuthOutcome:
        # Gecoördineerd via refresh_session(): één /auth/refresh per
        # in-flight moment, gedeeld door alle services.
        return self.refresh_session()

    def refresh_session(self, rejected_token: str = "") -> AuthOutcome:
        """Refresh the access token exactly once, process-wide.

        Concurrent callers (chat/collab/notifications/… all hitting 401
        at the same time) wait for the in-flight attempt and receive
        its outcome — they never present the same refresh token twice,
        which the backend would classify as token reuse and answer by
        revoking every session (the random auto-logout users saw).

        ``rejected_token`` is the access token the caller's request was
        rejected with. A locally-valid token that the server refused
        (revoked early, clock skew) still triggers a refresh; a token
        that was ALREADY rotated by a concurrent refresh does not —
        the caller simply retries with the fresh one.
        """
        with self._lock:
            session = self._sessions.get()
            if not session.is_authenticated:
                return AuthOutcome(False, "no_session", "Not signed in.")
            fresh_enough = session.access_valid() and (
                not rejected_token
                or session.access_token != rejected_token)
            if fresh_enough:
                return AuthOutcome(True, "ok", "")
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
            # No recorded outcome (shouldn't happen) — re-check state.
            s2 = self._sessions.get()
            if s2.is_authenticated and s2.access_valid():
                return AuthOutcome(True, "ok", "")
            return AuthOutcome(False, "no_session",
                               "Account session unavailable.")
        outcome: AuthOutcome
        try:
            session = self._sessions.get()
            try:
                tokens = self._client.refresh(session.refresh_token)
            except OfflineError as err:
                outcome = AuthOutcome(
                    False, "offline", err.message, offline=True)
            except AuthError as err:
                # Refresh rejected — the session is genuinely dead.
                self._sessions.clear()
                self._notify()
                outcome = AuthOutcome(False, err.code, err.message)
            except ConnectedError as err:
                outcome = AuthOutcome(False, err.code, err.message)
            else:
                outcome = self._accept_tokens(tokens)
        finally:
            with self._lock:
                self._last_refresh_outcome = outcome
                self._refreshing = False
                self._refresh_done.set()
        return outcome

    # ------------------------------------------------------------ logout
    def logout(self) -> AuthOutcome:
        # Wacht op een lopende refresh — landt die ná de clear, dan
        # herschrijft _accept_tokens de sessie en lijkt de uitlog
        # mislukt te zijn.
        self._refresh_done.wait()
        session = self._sessions.get()
        if session.is_authenticated:
            try:
                # logout-all revokes every session server-side; a plain
                # logout first keeps semantics clear if that call fails.
                self._client.logout(session.access_token)
                self._client.logout_all(session.access_token)
            except ConnectedError:
                pass  # local logout proceeds regardless
        self._sessions.clear()
        self._notify()
        return AuthOutcome(True, "ok", "Signed out.")

    # ------------------------------------------------------------ status
    def current_session(self) -> AccountSession:
        return self._sessions.get()

    def is_signed_in(self) -> bool:
        return self._sessions.get().is_authenticated

    def connection(self):
        return self._status.probe()


# Module-level singleton for app use.
account_auth = AccountAuthService()
