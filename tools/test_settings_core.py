"""Smoke tests for the settings overhaul core logic. Run: python tools/test_settings_core.py"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from core.notification_service import _meets_min_priority, _quiet_hours_active
from core.config import DEFAULT_CONFIG, _merge_config
from core.hotkeys import ShortcutManager


def test_min_priority():
    cfg = {"min_priority": "high"}
    assert _meets_min_priority(cfg, "low") is False
    assert _meets_min_priority(cfg, "normal") is False
    assert _meets_min_priority(cfg, "high") is True
    assert _meets_min_priority(cfg, "critical") is True
    assert _meets_min_priority({}, "low") is True
    print("min_priority OK")


def test_quiet_hours():
    # Disabled -> never active
    assert _quiet_hours_active({"quiet_hours": {"enabled": False}}, "low") is False
    # High priority always passes
    assert _quiet_hours_active(
        {"quiet_hours": {"enabled": True, "start": "00:00", "end": "23:59"}}, "high") is False
    # follow_schedule delegates to calendar check (no events -> False)
    assert _quiet_hours_active(
        {"quiet_hours": {"enabled": True, "follow_schedule": True}}, "low") is False
    print("quiet_hours OK")


def test_merge_config():
    merged = _merge_config({"notifications": {"enabled": False, "extra": 1}})
    assert merged["notifications"]["enabled"] is False
    assert merged["notifications"]["sound"] is False  # default preserved
    assert merged["notifications"]["extra"] == 1
    print("merge_config OK")


def test_shortcut_parse():
    sm = ShortcutManager(None, lambda *_a: None)
    assert sm.parse_shortcut("<Control-a>") is not None
    try:
        sm.parse_shortcut("invalid")
        raise AssertionError("expected ValueError")
    except ValueError:
        pass
    print("shortcut_parse OK")


def test_defaults_have_new_keys():
    assert "history_token_budget" in DEFAULT_CONFIG["ai"]
    assert "preload_model" in DEFAULT_CONFIG["ai"]
    assert "min_priority" in DEFAULT_CONFIG["notifications"]
    assert "sound_type" in DEFAULT_CONFIG["notifications"]
    assert DEFAULT_CONFIG["updates"]["channel"] == "stable"
    assert "follow_schedule" in DEFAULT_CONFIG["notifications"]["quiet_hours"]
    print("defaults OK")


if __name__ == "__main__":
    test_min_priority()
    test_quiet_hours()
    test_merge_config()
    test_shortcut_parse()
    test_defaults_have_new_keys()
    print("ALL TESTS PASSED")
