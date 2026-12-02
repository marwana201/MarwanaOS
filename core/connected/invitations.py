"""Invitation Center service for the desktop app (Phase F).

Wraps the /invitations endpoints on top of AccountClient + the
persisted account session. All calls are synchronous and must run on
worker threads — never the GUI thread. The server is authoritative for
invitation state and recipient binding.
"""

from __future__ import annotations

import threading
from dataclasses import dataclass
from typing import Any, Callable

from core.connected.client import AccountClient
from core.connected.errors import AuthError, ConnectedError, OfflineError
from core.connected.session import session_manager
from core.connected.auth import account_auth


@dataclass
class InvitationResult:
    ok: bool
    code: str = ""
    message: str = ""
    data: Any = None
    offline: bool = False


class InvitationService:
    """Facade used by the Invitations window."""

    def __init__(self, client: AccountClient | None = None,
                 auth=None, sessions=None) -> None:
        self._client = client or AccountClient()
        self._auth = auth or account_auth
        self._sessions = sessions or session_manager
        self._lock = threading.RLock()

    # ---------------------------------------------------------- plumbing
    def _session(self):
        return self._sessions.get()

    def _valid_token(self) -> str | None:
        session = self._session()
        return session.access_token if session.access_valid() else None

    def _token_or_refresh(self):
        session = self._session()
        if not session.is_authenticated:
            return None, InvitationResult(False, "no_session",
                                          "Not signed in.")
        token = self._valid_token()
        if token:
            return token, None
        outcome = self._auth.restore_session()
        if not outcome.ok:
            return None, InvitationResult(
                False, outcome.code, outcome.message,
                offline=outcome.offline)
        token = self._valid_token()
        if not token:
            return None, InvitationResult(False, "no_session",
                                          "Account session unavailable.")
        return token, None

    def _call(self, fn: Callable, *args, **kwargs) -> InvitationResult:
        token, err = self._token_or_refresh()
        if err:
            return err
        try:
            data = fn(token, *args, **kwargs)
            return InvitationResult(True, "ok", "", data=data)
        except AuthError:
            session = self._session()
            try:
                tokens = self._client.refresh(session.refresh_token)
            except OfflineError as e:
                return InvitationResult(False, "offline", e.message,
                                        offline=True)
            except AuthError as e:
                self._sessions.clear()
                return InvitationResult(False, e.code, e.message)
            except ConnectedError as e:
                return InvitationResult(False, e.code, e.message)
            self._auth._accept_tokens(tokens)
            new_token = self._valid_token()
            if not new_token:
                return InvitationResult(False, "no_session",
                                        "Account session unavailable.")
            try:
                data = fn(new_token, *args, **kwargs)
                return InvitationResult(True, "ok", "", data=data)
            except ConnectedError as e:
                return InvitationResult(
                    False, e.code, e.message,
                    offline=isinstance(e, OfflineError))
        except OfflineError as e:
            return InvitationResult(False, "offline", e.message,
                                    offline=True)
        except ConnectedError as e:
            return InvitationResult(False, e.code, e.message)

    # ------------------------------------------------------------- reads
    def is_available(self) -> bool:
        return self._session().is_authenticated

    def received(self, *, include_closed: bool = False) -> InvitationResult:
        return self._call(
            lambda t: self._client.invitations_received(
                t, include_closed=include_closed))

    def sent(self) -> InvitationResult:
        return self._call(self._client.invitations_sent)

    def detail(self, invitation_id: str) -> InvitationResult:
        return self._call(
            lambda t: self._client.invitation_detail(t, invitation_id))

    # ------------------------------------------------------------ writes
    def create(self, *, invitation_type: str, recipient_email: str,
               recipient: str | None = None,
               target_type: str | None = None,
               target_id: str | None = None,
               permission: str | None = None,
               expires_at: str | None = None) -> InvitationResult:
        return self._call(
            lambda t: self._client.invitation_create(
                t, invitation_type=invitation_type,
                recipient_email=recipient_email, recipient=recipient,
                target_type=target_type, target_id=target_id,
                permission=permission, expires_at=expires_at))

    def accept(self, invitation_id: str) -> InvitationResult:
        return self._call(
            lambda t: self._client.invitation_accept(t, invitation_id))

    def decline(self, invitation_id: str) -> InvitationResult:
        return self._call(
            lambda t: self._client.invitation_decline(t, invitation_id))

    def revoke(self, invitation_id: str) -> InvitationResult:
        return self._call(
            lambda t: self._client.invitation_revoke(t, invitation_id))


# Module-level singleton for app use.
invitation_center = InvitationService()
