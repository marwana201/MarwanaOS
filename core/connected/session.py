"""Account session state + persistence.

Holds the access/refresh token pair for the signed-in MarwanaOS account.
Refresh tokens are persisted ONLY through the CredentialStore (DPAPI on
Windows) — never in plaintext config files.
"""

from __future__ import annotations

import base64
import json
import threading
import time
from dataclasses import dataclass, field
from typing import Any

from core.connected.credentials import CredentialStore, create_credential_store


@dataclass
class AccountSession:
    access_token: str = ""
    refresh_token: str = ""
    expires_at: float = 0.0          # epoch seconds (access token expiry)
    user: dict[str, Any] = field(default_factory=dict)

    @property
    def is_authenticated(self) -> bool:
        return bool(self.access_token and self.refresh_token)

    def access_valid(self, skew: float = 30.0) -> bool:
        return bool(self.access_token) and time.time() < (
            self.expires_at - skew)

    def to_dict(self) -> dict[str, Any]:
        return {
            "access_token": self.access_token,
            "refresh_token": self.refresh_token,
            "expires_at": self.expires_at,
            "user": self.user,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "AccountSession":
        return cls(
            access_token=str(data.get("access_token", "")),
            refresh_token=str(data.get("refresh_token", "")),
            expires_at=float(data.get("expires_at", 0.0)),
            user=dict(data.get("user") or {}),
        )


class SessionManager:
    """Thread-safe holder for the current account session.

    ``store`` is a CredentialStore; pass ``MemoryCredentialStore`` in
    tests or when persistence is undesirable.
    """

    def __init__(self, store: CredentialStore | None = None) -> None:
        self._lock = threading.RLock()
        self._session = AccountSession()
        self._store = store if store is not None else create_credential_store()
        self._loaded = False

    # --------------------------------------------------------------
    def _ensure_loaded(self) -> None:
        if self._loaded:
            return
        self._loaded = True
        try:
            raw = self._store.load()
            if raw:
                data = json.loads(raw.decode("utf-8"))
                if isinstance(data, dict):
                    self._session = AccountSession.from_dict(data)
        except Exception:
            # Corrupt/foreign blob — start clean rather than crash.
            self._session = AccountSession()

    # --------------------------------------------------------------
    def get(self) -> AccountSession:
        with self._lock:
            self._ensure_loaded()
            return self._session

    def set_tokens(self, access_token: str, refresh_token: str,
                   expires_in: int, user: dict[str, Any] | None = None) -> None:
        with self._lock:
            self._session = AccountSession(
                access_token=access_token,
                refresh_token=refresh_token,
                expires_at=time.time() + max(0, expires_in),
                user=user or self._session.user,
            )
            self._persist()

    def set_user(self, user: dict[str, Any]) -> None:
        with self._lock:
            self._session.user = dict(user)
            self._persist()

    def clear(self) -> None:
        with self._lock:
            self._session = AccountSession()
            try:
                self._store.clear()
            except Exception:
                pass

    def _persist(self) -> None:
        try:
            self._store.save(json.dumps(
                self._session.to_dict()).encode("utf-8"))
        except Exception:
            pass  # persistence is best-effort; memory copy remains


# Module-level singleton used by the desktop app.
session_manager = SessionManager()
