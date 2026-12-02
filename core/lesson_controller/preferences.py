"""Lesson Controller preferences — merge-only access to the existing
``marwanaos.json`` config under a dedicated ``lesson_controller``
sub-object. No second config file; unknown keys are preserved.
"""
from __future__ import annotations

from typing import Any

DEFAULT_PREFERENCES: dict[str, Any] = {
    "auto_suggest_environments": True,   # recommendations allowed (2.2+)
    "suggest_presentation": True,        # Rule A: external screen
    "suggest_interactive_board": True,   # Rule B: board likely
    "confirm_environment_changes": True, # env switch asks for consent
    "default_environment": "laptop",
    "minimum_display_confidence": "low",  # low|medium|high gate
    # Fase 2.5 — context-aware recommendation layer
    "context_aware_recommendations": True,   # use CombinedLessonContext
    "show_informational_recommendations": True,  # status/lesson notes
    "minimum_recommendation_priority": 0,   # int floor (0=all)
}

_KEY = "lesson_controller"


def load_preferences() -> dict[str, Any]:
    """Return preferences merged over defaults; never mutates stored data."""
    try:
        from core.config import load_config
        raw = load_config()
    except Exception:
        raw = {}
    stored = raw.get(_KEY)
    prefs = dict(DEFAULT_PREFERENCES)
    if isinstance(stored, dict):
        for key in DEFAULT_PREFERENCES:
            if key in stored:
                prefs[key] = stored[key]
    return prefs


def save_preferences(updates: dict[str, Any]) -> bool:
    """Merge validated preference updates into the main config.

    Only known keys are written; invalid values fall back to defaults.
    """
    try:
        from core.config import load_config, save_config
        config = load_config()
    except Exception:
        return False
    if not isinstance(config, dict):
        config = {}

    current = config.get(_KEY)
    merged = dict(current) if isinstance(current, dict) else {}

    for key, value in (updates or {}).items():
        if key not in DEFAULT_PREFERENCES:
            continue  # unknown keys are dropped, not stored
        default = DEFAULT_PREFERENCES[key]
        if isinstance(default, bool):
            merged[key] = bool(value)
        elif isinstance(default, (int, float)) and not isinstance(
                default, bool):
            try:
                merged[key] = type(default)(value)
            except (TypeError, ValueError):
                merged[key] = default
        else:
            merged[key] = str(value)

    config[_KEY] = merged
    try:
        save_config(config)
        return True
    except Exception:
        return False
