"""Regression tests — taskbar Lesson Assistant (◈) empty-state feedback.

Round 27 fix: clicking the taskbar assistant button with zero open
recommendations used to be a silent no-op (``_render`` reset
``_taskbar_open`` and hid the panel). The button now shows a transient
toast, keeps normal open/close behaviour when items exist, logs and
reports failures instead of swallowing them, and never writes to the
notification history.

Headless: Desktop methods are invoked unbound on stub ``self`` objects;
the real ``RecommendationPanel`` is exercised with a fake adapter.
"""
import os
import sys
import tempfile
import types
import unittest
from pathlib import Path
from types import SimpleNamespace

_TMP = tempfile.mkdtemp(prefix="tla_")
os.environ["MARWANAOS_DATA_DIR"] = _TMP
os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from ui.desktop import Desktop  # noqa: E402
from ui.recommendation_panel import RecommendationPanel  # noqa: E402
from core.notification_service import (  # noqa: E402
    NotificationPriority, notification_service)


class FakeAdapter:
    """Minimal adapter stand-in for RecommendationPanel."""

    def __init__(self, items):
        self._items = list(items)

    def add_change_listener(self, fn):
        return lambda: None

    def items(self):
        return list(self._items)

    def refresh(self):
        pass

    def mark_shown(self, rid):
        pass


class FakeMaster:
    def __init__(self):
        self.jobs = []

    def after(self, ms, fn):
        self.jobs.append(fn)


class ToastRecorder:
    def __init__(self):
        self.shown = []

    def show_toast(self, notification):
        self.shown.append(notification)


class StubPanel:
    """Desktop-level stand-in for RecommendationPanel."""

    def __init__(self, items=(), fail=False):
        self._items = list(items)
        self.fail = fail
        self.toggled = 0
        self._open = False

    def has_open_items(self):
        return bool(self._items)

    def is_open(self):
        return self._open

    def toggle_taskbar(self):
        if self.fail:
            raise RuntimeError("boom")
        self.toggled += 1
        self._open = not self._open


def _desktop_self(panel, toasts):
    """Unbound-method host exposing only what the fix touches."""
    self_ = SimpleNamespace(
        recommendation_panel=panel,
        toast_manager=toasts,
        _siblings_closed=[],
    )
    self_._close_sibling_panels = lambda keep: self_._siblings_closed.append(keep)
    self_._lesson_assistant_toast = types.MethodType(
        Desktop._lesson_assistant_toast, self_)
    return self_


class TestHasOpenItems(unittest.TestCase):
    def test_empty_adapter_reports_false(self):
        master = FakeMaster()
        rp = RecommendationPanel(master, adapter=FakeAdapter([]))
        self.assertFalse(rp.has_open_items())
        rp.close()

    def test_items_adapter_reports_true(self):
        master = FakeMaster()
        rec = SimpleNamespace(recommendation_id="r1")
        rp = RecommendationPanel(master, adapter=FakeAdapter([rec]))
        self.assertTrue(rp.has_open_items())
        rp.close()


class TestToggleEmptyState(unittest.TestCase):
    def test_zero_items_shows_toast_and_does_not_toggle(self):
        panel = StubPanel(items=[])
        toasts = ToastRecorder()
        self_ = _desktop_self(panel, toasts)

        Desktop.toggle_lesson_assistant(self_)

        self.assertEqual(panel.toggled, 0)
        self.assertEqual(len(toasts.shown), 1)
        n = toasts.shown[0]
        self.assertEqual(n.title, "Lesassistent")
        self.assertEqual(n.message, "Er zijn nu geen suggesties.")
        self.assertFalse(n.persistent)
        self.assertEqual(n.priority, NotificationPriority.LOW.value)

    def test_items_present_toggles_panel_without_toast(self):
        panel = StubPanel(items=["rec-1"])
        toasts = ToastRecorder()
        self_ = _desktop_self(panel, toasts)

        Desktop.toggle_lesson_assistant(self_)
        self.assertEqual(panel.toggled, 1)
        self.assertEqual(self_._siblings_closed, ["lesson"])
        self.assertEqual(toasts.shown, [])

        # second click closes again — normal toggle preserved
        Desktop.toggle_lesson_assistant(self_)
        self.assertEqual(panel.toggled, 2)
        self.assertFalse(panel.is_open())

    def test_panel_none_shows_unavailable_toast(self):
        toasts = ToastRecorder()
        self_ = _desktop_self(None, toasts)
        Desktop.toggle_lesson_assistant(self_)
        self.assertEqual(len(toasts.shown), 1)
        self.assertIn("niet beschikbaar", toasts.shown[0].message)


class TestFailureHandling(unittest.TestCase):
    def test_toggle_exception_is_logged_and_reported(self):
        panel = StubPanel(items=["rec-1"], fail=True)
        toasts = ToastRecorder()
        self_ = _desktop_self(panel, toasts)

        Desktop.toggle_lesson_assistant(self_)  # must not raise

        self.assertEqual(len(toasts.shown), 1)
        self.assertIn("kon niet worden geopend",
                      toasts.shown[0].message)


class TestNoHistoryPollution(unittest.TestCase):
    def test_empty_state_toast_never_touches_history(self):
        before = len(notification_service._notifications)
        panel = StubPanel(items=[])
        toasts = ToastRecorder()
        self_ = _desktop_self(panel, toasts)

        Desktop.toggle_lesson_assistant(self_)

        self.assertEqual(len(toasts.shown), 1)
        self.assertEqual(len(notification_service._notifications), before)


class TestExistingPanelBehaviour(unittest.TestCase):
    def test_toggle_taskbar_with_no_items_stays_closed(self):
        """Existing contract: empty panel never opens a window."""
        master = FakeMaster()
        rp = RecommendationPanel(master, adapter=FakeAdapter([]))
        rp.taskbar_embedded = True
        rp.toggle_taskbar()
        self.assertFalse(rp._taskbar_open)
        self.assertIsNone(rp._win)
        rp.close()


if __name__ == "__main__":
    unittest.main(verbosity=2)
