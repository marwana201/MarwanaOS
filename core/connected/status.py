"""Backend connection status probing.

Cheap, cacheable liveness/readiness checks. Results are cached briefly so
UIs can poll without hammering the backend. Never raises.
"""

from __future__ import annotations

import threading
import time
from dataclasses import dataclass
from enum import Enum
from typing import Any

from core.connected.client import AccountClient
from core.connected.config import ConnectedConfig, get_config
from core.connected.errors import ConnectedError, OfflineError


class ConnectionState(str, Enum):
    UNKNOWN = "unknown"
    ONLINE = "online"
    OFFLINE = "offline"
    BACKEND_ERROR = "backend_error"


@dataclass
class StatusSnapshot:
    state: ConnectionState = ConnectionState.UNKNOWN
    checked_at: float = 0.0
    detail: str = ""
    ready: bool = False

    @property
    def online(self) -> bool:
        return self.state == ConnectionState.ONLINE


class ConnectionStatus:
    """Thread-safe status prober with a short TTL cache."""

    def __init__(self, client: AccountClient | None = None,
                 cache_seconds: float = 15.0) -> None:
        self._client = client or AccountClient()
        self._cache_seconds = cache_seconds
        self._lock = threading.Lock()
        self._snapshot = StatusSnapshot()

    def probe(self, force: bool = False) -> StatusSnapshot:
        """Return current status, refreshing if cache expired. Never raises."""
        with self._lock:
            fresh = (time.time() - self._snapshot.checked_at
                     < self._cache_seconds)
            if fresh and not force and self._snapshot.state != ConnectionState.UNKNOWN:
                return self._snapshot
        return self._refresh()

    def _refresh(self) -> StatusSnapshot:
        snap = StatusSnapshot(checked_at=time.time())
        try:
            health = self._client.health()
            if health.get("status") == "ok":
                try:
                    ready = self._client.ready().get("status") == "ready"
                except ConnectedError:
                    ready = False
                snap.state = (ConnectionState.ONLINE if ready
                              else ConnectionState.BACKEND_ERROR)
                snap.ready = ready
                snap.detail = "" if ready else "Backend up, database not ready."
            else:
                snap.state = ConnectionState.BACKEND_ERROR
                snap.detail = "Unexpected health response."
        except OfflineError as err:
            snap.state = ConnectionState.OFFLINE
            snap.detail = f"{err.code}: {err.message}"
        except ConnectedError as err:
            snap.state = ConnectionState.BACKEND_ERROR
            snap.detail = err.message
        except Exception as err:  # never propagate
            snap.state = ConnectionState.OFFLINE
            snap.detail = str(err)[:200]

        with self._lock:
            self._snapshot = snap
        return snap


# Module-level singleton.
connection_status = ConnectionStatus()
