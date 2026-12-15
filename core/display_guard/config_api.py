"""Central, controlled access to Display Guard configuration.

Fase 1.1 keeps full compatibility with the existing
``display_guard.json`` (keys: privacy_enabled, power_guard_enabled,
auto_extend, blocked_apps). Engine settings live under an ``engine``
sub-object so the legacy flat keys remain untouched for the existing
UI and tests.

Fase 1.2A adds validated getters for the UI-exposed engine settings
(enabled, watcher interval/debounce, snapshot history limit) with
safe min/max clamps. Read-modify-write preserves unknown keys — no
second config source.
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from core.config import data_root
from core.storage import atomic_write, read_json

LEGACY_CONFIG_PATH = Path.home() / "MarwanaOS_DisplayGuard.json"


def _config_path() -> Path:
    return Path(data_root()) / "display_guard.json"


def __getattr__(name: str):
    # ``CONFIG_PATH`` stays import-compatible but resolves against the
    # ACTIVE data root on every access, so sandboxed/test profiles that
    # switch MARWANAOS_DATA_DIR after import still isolate correctly.
    if name == "CONFIG_PATH":
        return _config_path()
    raise AttributeError(name)

CONFIG_SCHEMA_VERSION = 1

# Bounds for UI-editable engine settings (spec §6).
MIN_WATCHER_INTERVAL = 0.5
MAX_WATCHER_INTERVAL = 60.0
MIN_DEBOUNCE = 0.1
MAX_DEBOUNCE = 10.0
MIN_HISTORY_LIMIT = 1
MAX_HISTORY_LIMIT = 200

DEFAULT_ENGINE_CONFIG: dict[str, Any] = {
    "enabled": True,
    "watcher_enabled": True,
    "watcher_interval": 2.5,
    "debounce_seconds": 0.8,
    "snapshot_history_limit": 20,
    "persist_snapshots": True,
    "show_monitor_panel": True,
}


def load_raw() -> dict[str, Any]:
    """Load the whole config dict (legacy fallback aware)."""
    path = _config_path() if _config_path().exists() else LEGACY_CONFIG_PATH
    if not path.exists():
        return {}
    data = read_json(path)
    return data if isinstance(data, dict) else {}


def load_engine_config() -> dict[str, Any]:
    """Engine settings with defaults; never mutates stored data."""
    raw = load_raw()
    engine = raw.get("engine")
    cfg = dict(DEFAULT_ENGINE_CONFIG)
    if isinstance(engine, dict):
        for key in DEFAULT_ENGINE_CONFIG:
            if key in engine:
                cfg[key] = engine[key]
    return cfg


def save_engine_config(engine: dict[str, Any]) -> bool:
    """Merge validated engine settings into the config file atomically.

    Only known keys are written; values are clamped to safe bounds.
    """
    raw = load_raw()
    merged_engine = dict(DEFAULT_ENGINE_CONFIG)
    existing = raw.get("engine")
    if isinstance(existing, dict):
        merged_engine.update(existing)
    merged_engine.update(sanitize_engine_config(engine))
    raw["engine"] = merged_engine
    raw.setdefault("config_schema_version", CONFIG_SCHEMA_VERSION)
    try:
        return atomic_write(
            _config_path(),
            json.dumps(raw, indent=4, ensure_ascii=False))
    except Exception:
        return False


def sanitize_engine_config(engine: dict[str, Any]) -> dict[str, Any]:
    """Validate + clamp engine settings; drop unknown keys.

    Returns only keys present in DEFAULT_ENGINE_CONFIG, coerced to
    their expected types with safe fallbacks.
    """
    out: dict[str, Any] = {}
    src = engine if isinstance(engine, dict) else {}

    def _bool(key: str) -> bool | None:
        if key not in src:
            return None
        v = src[key]
        if isinstance(v, bool):
            return v
        if isinstance(v, (int, float)):
            return bool(v)
        if isinstance(v, str):
            low = v.strip().lower()
            if low in ("1", "true", "yes", "on"):
                return True
            if low in ("0", "false", "no", "off"):
                return False
        return bool(v)

    def _float(key: str, lo: float, hi: float,
               default: float) -> float | None:
        if key not in src:
            return None
        try:
            v = float(src[key])
        except (TypeError, ValueError):
            return default
        if v != v or v in (float("inf"), float("-inf")):  # NaN/inf
            return default
        return max(lo, min(hi, v))

    def _int(key: str, lo: int, hi: int, default: int) -> int | None:
        if key not in src:
            return None
        try:
            v = int(float(src[key]))
        except (TypeError, ValueError):
            return default
        return max(lo, min(hi, v))

    for key in ("enabled", "watcher_enabled", "persist_snapshots",
                "show_monitor_panel"):
        v = _bool(key)
        if v is not None:
            out[key] = v
    v = _float("watcher_interval", MIN_WATCHER_INTERVAL,
               MAX_WATCHER_INTERVAL, DEFAULT_ENGINE_CONFIG["watcher_interval"])
    if v is not None:
        out["watcher_interval"] = round(v, 2)
    v = _float("debounce_seconds", MIN_DEBOUNCE, MAX_DEBOUNCE,
               DEFAULT_ENGINE_CONFIG["debounce_seconds"])
    if v is not None:
        out["debounce_seconds"] = round(v, 2)
    v = _int("snapshot_history_limit", MIN_HISTORY_LIMIT,
             MAX_HISTORY_LIMIT,
             DEFAULT_ENGINE_CONFIG["snapshot_history_limit"])
    if v is not None:
        out["snapshot_history_limit"] = v
    return out


def engine_enabled() -> bool:
    return bool(load_engine_config().get("enabled", True))


def watcher_enabled() -> bool:
    return bool(load_engine_config().get("watcher_enabled", True))


def watcher_interval() -> float:
    try:
        v = float(load_engine_config().get("watcher_interval", 2.5))
        return max(MIN_WATCHER_INTERVAL,
                   min(MAX_WATCHER_INTERVAL, v))
    except (TypeError, ValueError):
        return 2.5


def debounce_seconds() -> float:
    try:
        v = float(load_engine_config().get("debounce_seconds", 0.8))
        return max(MIN_DEBOUNCE, min(MAX_DEBOUNCE, v))
    except (TypeError, ValueError):
        return 0.8


def snapshot_history_limit() -> int:
    try:
        v = int(float(load_engine_config().get(
            "snapshot_history_limit", 20)))
        return max(MIN_HISTORY_LIMIT, min(MAX_HISTORY_LIMIT, v))
    except (TypeError, ValueError):
        return 20


def persist_snapshots() -> bool:
    return bool(load_engine_config().get("persist_snapshots", True))


def show_monitor_panel() -> bool:
    return bool(load_engine_config().get("show_monitor_panel", True))
