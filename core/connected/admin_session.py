"""Administrator session state + persistence (Phase C).

Same design as ``session.SessionManager`` but a SEPARATE credential blob
(``admin_session.bin``) and a separate in-memory session. Admin tokens are
never mixed with normal account tokens.
"""

from __future__ import annotations

import json
import threading
import time
from dataclasses import dataclass, field
from typing import Any

from core.connected.credentials import (
    CredentialStore, create_credential_store, default_admin_credential_path,
)


@dataclass
class AdminSession:
    access_token: str = ""
    refresh_token: str = ""
    expires_at: float = 0.0
    admin: dict[str, Any] = field(default_factory=dict)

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
            "admin": self.admin,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "AdminSession":
        return cls(
            access_token=str(data.get("access_token", "")),
            refresh_token=str(data.get("refresh_token", "")),
            expires_at=float(data.get("expires_at", 0.0)),
            admin=dict(data.get("admin") or {}),
        )


class AdminSessionManager:
    """Thread-safe holder for the current admin session."""

    def __init__(self, store: CredentialStore | None = None) -> None:
        self._lock = threading.RLock()
        self._session = AdminSession()
        self._store = store if store is not None else create_credential_store(
            default_admin_credential_path())
        self._loaded = False

    def _ensure_loaded(self) -> None:
        if self._loaded:
            return
        self._loaded = True
        try:
            raw = self._store.load()
            if raw:
                data = json.loads(raw.decode("utf-8"))
                if isinstance(data, dict):
                    self._session = AdminSession.from_dict(data)
        except Exception:
            self._session = AdminSession()

    def get(self) -> AdminSession:
        with self._lock:
            self._ensure_loaded()
            return self._session

    def set_tokens(self, access_token: str, refresh_token: str,
                   expires_in: int,
                   admin: dict[str, Any] | None = None) -> None:
        with self._lock:
            self._session = AdminSession(
                access_token=access_token,
                refresh_token=refresh_token,
                expires_at=time.time() + max(0, expires_in),
                admin=admin or self._session.admin,
            )
            self._persist()

    def set_admin(self, admin: dict[str, Any]) -> None:
        with self._lock:
            self._session.admin = dict(admin)
            self._persist()

    def clear(self) -> None:
        with self._lock:
            self._session = AdminSession()
            try:
                self._store.clear()
            except Exception:
                pass

    def _persist(self) -> None:
        try:
            self._store.save(json.dumps(
                self._session.to_dict()).encode("utf-8"))
        except Exception:
            pass


admin_session_manager = AdminSessionManager()
