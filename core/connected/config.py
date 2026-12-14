"""Connection configuration for the connected package.

Resolution order (first wins):
1. Explicit constructor argument
2. ``MARWANA_CONNECTED_BASE_URL`` environment variable
3. ``connected.base_url`` in the app config (config.json)
4. Default ``http://localhost:8000`` (local dev backend)

The desktop app NEVER hardcodes a production URL — there is none yet.
"""

from __future__ import annotations

import os
from dataclasses import dataclass, field

DEFAULT_BASE_URL = "http://localhost:8000"
DEFAULT_TIMEOUT = 8.0
HEALTH_TIMEOUT = 3.0


@dataclass(frozen=True)
class ConnectedConfig:
    base_url: str = DEFAULT_BASE_URL
    timeout: float = DEFAULT_TIMEOUT
    health_timeout: float = HEALTH_TIMEOUT
    api_prefix: str = "/api/v1"
    user_agent: str = "MarwanaOS-Desktop/1.0"
    # Bounded retry for idempotent GET/HEAD only — rides out hosted
    # cold starts (Render free spin-down ~30-60s) without ever
    # duplicating writes. Set retry_budget_seconds <= 0 to disable.
    retry_budget_seconds: float = 45.0
    retry_initial_delay: float = 2.0
    retry_max_delay: float = 15.0
    retry_max_attempts: int = 8

    @property
    def api_base(self) -> str:
        return self.base_url.rstrip("/") + self.api_prefix

    def endpoint(self, path: str) -> str:
        return self.api_base + "/" + path.lstrip("/")


def get_config(base_url: str | None = None) -> ConnectedConfig:
    """Build config from env/config.json without raising."""
    url = base_url or os.environ.get("MARWANA_CONNECTED_BASE_URL")
    section: dict = {}
    if not url:
        try:
            from core.config import load_config
            cfg = load_config()
            section = cfg.get("connected") or {}
            url = section.get("base_url")
        except Exception:
            url = None
            section = {}
    kwargs: dict = {"base_url": (url or DEFAULT_BASE_URL).rstrip("/")}
    try:
        kwargs["timeout"] = float(section.get("timeout_seconds")
                                  or DEFAULT_TIMEOUT)
        kwargs["retry_budget_seconds"] = float(
            section.get("retry_budget_seconds") or 45.0)
    except (TypeError, ValueError):
        pass
    return ConnectedConfig(**kwargs)
