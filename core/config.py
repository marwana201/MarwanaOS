from pathlib import Path
import copy
import json
import os
import threading


PROJECT_ROOT = Path(__file__).resolve().parent.parent

# Data must never be written next to the executable: a normal Windows install
# lives in Program Files, where the user does not have write access.
# MARWANAOS_DATA_DIR allows tests/sandboxed runs to use an isolated profile.
APP_DATA_DIR = Path(
    os.environ.get("MARWANAOS_DATA_DIR",
                   str(Path.home() / "AppData" / "Local" / "MarwanaOS"))
)
CONFIG_DIR = APP_DATA_DIR
CONFIG_FILE = CONFIG_DIR / "marwanaos.json"


def data_root() -> Path:
    """Active profile root.

    ``MARWANAOS_DATA_DIR`` is honored at call time, not only at import:
    sandboxed runs and tests may switch profiles after ``core.config``
    was already imported (e.g. several test modules each isolating
    themselves).  In production the variable never changes at runtime,
    so this resolves to ``APP_DATA_DIR`` every call.
    """
    env = os.environ.get("MARWANAOS_DATA_DIR")
    return Path(env) if env else APP_DATA_DIR


# Sentinel for the import-time config path.  ``config_file()`` honors a
# reassigned ``CONFIG_FILE`` (the long-standing test/embedding override
# seam); otherwise it resolves against the ACTIVE data root so
# MARWANAOS_DATA_DIR switches after import are honored too.
_IMPORT_CONFIG_FILE = CONFIG_FILE


def config_file() -> Path:
    """Active ``marwanaos.json`` path.

    A patched/reassigned ``CONFIG_FILE`` wins (legacy override seam);
    otherwise the path follows :func:`data_root` at call time.
    """
    if CONFIG_FILE != _IMPORT_CONFIG_FILE:
        return CONFIG_FILE
    return data_root() / "marwanaos.json"


def resource_path(*parts):
    """Return a bundled resource path in source and PyInstaller builds."""
    import sys
    base = Path(getattr(sys, "_MEIPASS", PROJECT_ROOT))
    return base.joinpath(*parts)


ASSETS_DIR = resource_path("assets")
WALLPAPER_PATH = ASSETS_DIR / "wallpaper.png"


DEFAULT_CONFIG = {
    "appearance": "dark",
    "language": "nl",

    "wallpaper": "wallpaper.png",

    "hotkey": "<Alt-a>",
    "palette_hotkey": "<Control-k>",
    "favorites": [],
    "recent_apps": [],
    "updates": {"auto_check_on_startup": True, "channel": "stable"},
    "backups": {"auto": "off"},
    "logging": {"level": "info"},
    "accessibility": {"text_scale": 1.0},
    "motion": {"enabled": True, "speed": "normal"},
    "boot": {"enabled": True, "reduced_motion": False},
    "ai": {
        "context_size": 2048,
        "keep_alive": "5m",
        "history_token_budget": 1600,
        "auto_start_runtime": True,
        "ollama_path": "",
        "preload_model": False,
        "last_mode": "Balanced+ Mode",
        "vision_model": "",
        "vision_think": None,
        "live_progress": True,
        "chat_font_size": 13,
        "chat_diagnostics": True,
        # G3.2 — cloud provider (all defaults fail-closed / local-only)
        "cloud_enabled": False,
        "provider_mode": "local_only",
        "cloud_provider": "gemini",
        "cloud_model": "",
        "cloud_ask_before": True,
        "cloud_consent_persistent": False,
        "cloud_free_tier_only": False,
        "cloud_allow_fallback": True,
        "cloud_include_identity": False,
        "cloud_vision": False,
        "cloud_max_tokens_per_request": 1024,
        "cloud_daily_request_limit": 50,
        "cloud_monthly_budget_usd": 0.0,
        "cloud_price_in_per_mtok": 0.10,
        "cloud_price_out_per_mtok": 0.40,
        "cloud_max_context_messages": 12,
    },
    "chat": {
        "theme": "scientific_dark",
        "font_family": "Segoe UI",
        "font_size": 13,
        "code_font_size": 11,
        "show_timestamps": True,
        "code_line_numbers": True,
        "compact_messages": False,
        "auto_scroll": True,
        "confirm_delete": True,
        "enter_sends": False,
        "math_rendering": True,
        "emoji_display": True,
        "show_diagnostics": True,
        "recent_emoji": [],
        "favorite_emoji": [],
    },
    "personalization": {
        "wallpaper_path": "",
        "wallpaper_mode": "fill",
        "accent_color": "#568DD1",
        "ambient_light": {
            "enabled": False,
            "style": "horizon",
            "intensity": 0.35,
        },
    },
    "taskbar": {"acrylic_glass": True},
    # E-04R.4 D-2: Floating Glass intensity for ECLIPSE panels.
    # {"preset": off|soft|balanced|deep|custom, "value": 0..100|null}
    # Resolved by ui.eclipse_desktop.material; missing/malformed data
    # falls back to "balanced". No settings UI in this phase.
    "desktop": {"glass_intensity": {"preset": "balanced", "value": None}},

    "notifications": {
        "enabled": True,
        "sound": False,
        "display_duration_seconds": 4.0,
        "keep_history": True,
        "max_history": 100,
        "retention_days": 7,
        "app_filters": {},
        "max_visible_toasts": 4,
        "position": "top-right",
        "min_priority": "low",
        "classroom_quiet": True,
        "sound_type": "SystemNotification",
        "sound_file": "",
        "quiet_hours": {
            "enabled": False,
            "start": "08:00",
            "end": "15:15",
            "weekdays_only": True,
            "follow_schedule": False
        }
    }
}


_NESTED_KEYS = ("motion", "personalization", "boot", "ai", "chat", "notifications", "updates", "accessibility", "desktop")
_cache_lock = threading.RLock()
_cached_config = None
_cached_mtime_ns = None
_cached_root = None
_last_load_error = None


def _active_config_file():
    """Config path for the CURRENT data root, invalidating the cache
    when the profile root changed since the last read/write."""
    global _cached_config, _cached_mtime_ns, _cached_root
    path = config_file()
    root = path.parent
    if _cached_root is not None and _cached_root != root:
        _cached_config = None
        _cached_mtime_ns = None
    _cached_root = root
    return path


def last_config_error():
    """Return the last config load error, or None when the file is healthy."""
    return _last_load_error


def accent_color():
    """Return the configured UI accent color (applies on next app start)."""
    return load_config().get("personalization", {}).get("accent_color", "#568DD1")


def _merge_config(data):
    """Apply stored values on top of the defaults without aliasing them."""
    config = copy.deepcopy(DEFAULT_CONFIG)
    if not isinstance(data, dict):
        return config
    extras = {
        key: value
        for key, value in data.items()
        if key not in _NESTED_KEYS
    }
    config.update(copy.deepcopy(extras))
    for key in _NESTED_KEYS:
        merged = copy.deepcopy(DEFAULT_CONFIG[key])
        nested = data.get(key, {})
        merged.update(nested)
        config[key] = merged

    # VLOEIENDHEID F-01: single motion authority. ``motion.enabled`` is
    # the canonical preference for ALL interface motion; the legacy
    # ``boot.reduced_motion`` flag folds into it deterministically —
    # reduced boot motion means reduced interface motion too. The raw
    # flag is preserved (normalized) so an unrelated save cannot
    # silently re-enable motion, and writers clear it on convergence.
    motion_cfg = config.get("motion", {})
    boot_cfg = config.get("boot", {})
    enabled = motion_cfg.get("enabled", True)
    if not isinstance(enabled, bool):
        enabled = True
    speed = motion_cfg.get("speed", "normal")
    if speed not in ("fast", "normal", "calm", "minimal"):
        speed = "normal"
    reduced = boot_cfg.get("reduced_motion", False)
    if not isinstance(reduced, bool):
        reduced = False
    config["motion"]["enabled"] = bool(enabled and not reduced)
    config["motion"]["speed"] = speed
    config["boot"]["reduced_motion"] = reduced

    # E-04R.2.2: legacy Command Palette shortcut migration. The owner
    # decision is Ctrl+K-only; a stored "<Control-space>" is the legacy
    # default persisted by ordinary save_config merges and cannot be
    # distinguished from a deliberate user choice — owner policy accepts
    # migrating it too. Idempotent: runs inside the pure merge, so the
    # effective value is Ctrl+K on every load and the file is rewritten
    # with the migrated value on the next ordinary save_config call.
    # No alias is created and no other key is touched.
    if config.get("palette_hotkey") == "<Control-space>":
        config["palette_hotkey"] = "<Control-k>"
    return config


# Thread-local reentrancy guard: the flag must only suppress NESTED
# load_config() calls on the SAME thread (the corrupt-config healing
# path).  A plain module global leaks across threads — any background
# service holding the flag makes unrelated UI threads receive factory
# defaults (e.g. language='nl' instead of the configured 'en').
_load_state = threading.local()


def load_config():
    """Guarded entry point.

    A nested ``load_config()`` — e.g. the logger reading the logging
    level while a *corrupt* config is being healed — must not re-enter
    the parse/quarantine path: that produced a recursion storm where
    every unwind level quarantined the just-healed file again
    (Increment 3.8, HW-02). Nested calls get factory defaults."""
    if getattr(_load_state, "active", False):
        return copy.deepcopy(DEFAULT_CONFIG)
    _load_state.active = True
    try:
        return _load_config()
    finally:
        _load_state.active = False


def _load_config():
    """Return the user configuration, reading disk only when the file changed."""
    global _cached_config, _cached_mtime_ns, _last_load_error

    with _cache_lock:
        config_path = _active_config_file()
        config_path.parent.mkdir(
            parents=True,
            exist_ok=True
        )

        if not config_path.exists():
            _last_load_error = None
            save_config(copy.deepcopy(DEFAULT_CONFIG))
            return copy.deepcopy(_cached_config)

        try:
            mtime_ns = config_path.stat().st_mtime_ns
        except OSError:
            mtime_ns = None

        if _cached_config is not None and mtime_ns == _cached_mtime_ns:
            return copy.deepcopy(_cached_config)

        try:
            with open(
                config_path,
                "r",
                encoding="utf-8-sig"
            ) as file:
                data = json.load(file)
            if not isinstance(data, dict):
                raise ValueError("config root is not a JSON object")
            merged = _merge_config(data)
            _cached_config = merged
            _cached_mtime_ns = mtime_ns
            _last_load_error = None
            return copy.deepcopy(_cached_config)
        except Exception as error:
            from core.logger import get_logger
            get_logger("Config").error("Config load error: %s", error)
            _last_load_error = str(error)
            # Quarantine the corrupt file ONCE and heal it, instead of
            # re-parsing + re-logging on every load_config() call (the
            # retry-storm that filled the log and silently reset all
            # settings to defaults — PERFORMANCE_AUDIT_PHASE_0 B2).
            # The last-good in-memory config (if any) is written back so
            # user settings survive the repair.
            try:
                import time as _time
                quarantine = config_path.with_name(
                    f"marwanaos.corrupt-{_time.time_ns()}.json")
                config_path.replace(quarantine)
                from core.storage import atomic_write
                atomic_write(
                    config_path,
                    json.dumps(_cached_config or DEFAULT_CONFIG,
                               ensure_ascii=False, indent=2))
                _cached_mtime_ns = config_path.stat().st_mtime_ns
                get_logger("Config").warning(
                    "Corrupt config quarantined to %s; restored %s",
                    quarantine.name,
                    "last-good settings" if _cached_config
                    else "factory defaults")
            except Exception as heal_error:
                get_logger("Config").error(
                    "Config quarantine failed: %s", heal_error)
                # Keep retrying a damaged file instead of caching the
                # fallback when the repair itself failed.
                return copy.deepcopy(DEFAULT_CONFIG)
            if _cached_config is not None:
                return copy.deepcopy(_cached_config)
            return copy.deepcopy(DEFAULT_CONFIG)


def save_config(config):
    """Write configuration atomically and refresh the cache from the same merged result."""
    global _cached_config, _cached_mtime_ns

    from core.storage import write_json
    from core.data_lock import data_lock
    merged = _merge_config(config)

    with _cache_lock, data_lock():
        config_path = _active_config_file()
        # VLOEIENDHEID F-22: skip the disk write when the merged result is
        # identical to what is already cached — the file content is
        # semantically unchanged, so callers doing read-modify-write
        # no-ops (e.g. settings round-trips) stop paying an atomic write
        # each time.  Content that actually differs still persists
        # immediately; there is no debounce and no deferred write.
        if _cached_config is not None and merged == _cached_config:
            return
        write_json(config_path, config, indent=4)

        try:
            _cached_mtime_ns = config_path.stat().st_mtime_ns
        except OSError:
            _cached_mtime_ns = None
        _cached_config = merged
