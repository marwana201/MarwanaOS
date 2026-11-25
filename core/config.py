from pathlib import Path
import copy
import json
import threading


PROJECT_ROOT = Path(__file__).resolve().parent.parent

# Data must never be written next to the executable: a normal Windows install
# lives in Program Files, where the user does not have write access.
APP_DATA_DIR = Path.home() / "AppData" / "Local" / "MarwanaOS"
CONFIG_DIR = APP_DATA_DIR
CONFIG_FILE = CONFIG_DIR / "marwanaos.json"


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
    "palette_hotkey": "<Control-space>",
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
        "chat_font_size": 13,
        "chat_diagnostics": True,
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
        "accent_color": "#58D6E8",
    },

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


_NESTED_KEYS = ("motion", "personalization", "boot", "ai", "chat", "notifications", "updates", "accessibility")
_cache_lock = threading.RLock()
_cached_config = None
_cached_mtime_ns = None
_last_load_error = None


def last_config_error():
    """Return the last config load error, or None when the file is healthy."""
    return _last_load_error


def accent_color():
    """Return the configured UI accent color (applies on next app start)."""
    return load_config().get("personalization", {}).get("accent_color", "#58D6E8")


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
    return config


def load_config():
    """Return the user configuration, reading disk only when the file changed."""
    global _cached_config, _cached_mtime_ns, _last_load_error

    with _cache_lock:
        CONFIG_DIR.mkdir(
            parents=True,
            exist_ok=True
        )

        if not CONFIG_FILE.exists():
            _last_load_error = None
            save_config(copy.deepcopy(DEFAULT_CONFIG))
            return copy.deepcopy(_cached_config)

        try:
            mtime_ns = CONFIG_FILE.stat().st_mtime_ns
        except OSError:
            mtime_ns = None

        if _cached_config is not None and mtime_ns == _cached_mtime_ns:
            return copy.deepcopy(_cached_config)

        try:
            with open(
                CONFIG_FILE,
                "r",
                encoding="utf-8"
            ) as file:
                data = json.load(file)
            _cached_config = _merge_config(data)
            _cached_mtime_ns = mtime_ns
            _last_load_error = None
            return copy.deepcopy(_cached_config)
        except Exception as error:
            from core.logger import get_logger
            get_logger("Config").error("Config load error: %s", error)
            _last_load_error = str(error)
            # Keep retrying a damaged file instead of caching the fallback.
            return copy.deepcopy(DEFAULT_CONFIG)


def save_config(config):
    """Write configuration atomically and refresh the cache from the same merged result."""
    global _cached_config, _cached_mtime_ns

    with _cache_lock:
        from core.storage import write_json
        write_json(CONFIG_FILE, config, indent=4)

        try:
            _cached_mtime_ns = CONFIG_FILE.stat().st_mtime_ns
        except OSError:
            _cached_mtime_ns = None
        _cached_config = _merge_config(config)
