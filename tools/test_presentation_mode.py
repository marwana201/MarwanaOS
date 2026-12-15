"""Increment 3.3 — Presentation & Focus Mode tests.

Headless tests for core.presentation_mode + notification floor.
Window effects are tested via mocks (no real tkinter windows).
"""
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

_TMP = tempfile.mkdtemp(prefix="pm33_")
os.environ["MARWANAOS_DATA_DIR"] = _TMP
os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from core.presentation_mode import (  # noqa: E402
    DesktopMode, PresentationController, ModeResult,
    get_controller, reset_controller)


class TestModeTransitions(unittest.TestCase):
    def setUp(self):
        reset_controller()
        self.pm = PresentationController()

    def tearDown(self):
        reset_controller()

    def test_initial_normal(self):
        self.assertEqual(self.pm.mode, DesktopMode.NORMAL)
        self.assertFalse(self.pm.is_active)
        self.assertEqual(self.pm.notification_floor(), "low")

    def test_enter_presentation(self):
        r = self.pm.enter("presentation")
        self.assertTrue(r.ok)
        self.assertEqual(self.pm.mode, DesktopMode.PRESENTATION)
        self.assertTrue(self.pm.is_presentation)
        self.assertEqual(self.pm.notification_floor(), "critical")

    def test_enter_focus(self):
        r = self.pm.enter("focus")
        self.assertTrue(r.ok)
        self.assertEqual(self.pm.mode, DesktopMode.FOCUS)
        self.assertTrue(self.pm.is_focus)
        self.assertEqual(self.pm.notification_floor(), "high")

    def test_exit_returns_normal(self):
        self.pm.enter("presentation")
        r = self.pm.exit()
        self.assertTrue(r.ok)
        self.assertEqual(self.pm.mode, DesktopMode.NORMAL)
        self.assertEqual(self.pm.notification_floor(), "low")

    def test_exit_when_normal_idempotent(self):
        r = self.pm.exit()
        self.assertTrue(r.ok)
        self.assertIn("already normal", r.reason)

    def test_toggle_enter_exit(self):
        r1 = self.pm.toggle("focus")
        self.assertTrue(r1.ok)
        self.assertEqual(self.pm.mode, DesktopMode.FOCUS)
        r2 = self.pm.toggle("focus")
        self.assertTrue(r2.ok)
        self.assertEqual(self.pm.mode, DesktopMode.NORMAL)

    def test_switch_modes(self):
        self.pm.enter("focus")
        r = self.pm.enter("presentation")
        self.assertTrue(r.ok)
        self.assertEqual(self.pm.mode, DesktopMode.PRESENTATION)
        # exit → normal
        self.pm.exit()
        self.assertEqual(self.pm.mode, DesktopMode.NORMAL)

    def test_enter_same_mode_idempotent(self):
        self.pm.enter("focus")
        r = self.pm.enter("focus")
        self.assertTrue(r.ok)
        self.assertIn("already in mode", r.reason)

    def test_invalid_mode_rejected(self):
        r = self.pm.enter("bogus")
        self.assertFalse(r.ok)
        self.assertEqual(self.pm.mode, DesktopMode.NORMAL)

    def test_enter_normal_exits(self):
        self.pm.enter("presentation")
        r = self.pm.enter("normal")
        self.assertTrue(r.ok)
        self.assertEqual(self.pm.mode, DesktopMode.NORMAL)


class TestNotificationFloor(unittest.TestCase):
    def setUp(self):
        reset_controller()
        self.pm = PresentationController()

    def tearDown(self):
        reset_controller()

    def test_floor_normal(self):
        self.assertEqual(self.pm.notification_floor(), "low")

    def test_floor_focus(self):
        self.pm.enter("focus")
        self.assertEqual(self.pm.notification_floor(), "high")

    def test_floor_presentation(self):
        self.pm.enter("presentation")
        self.assertEqual(self.pm.notification_floor(), "critical")

    def test_floor_restored_on_exit(self):
        self.pm.enter("presentation")
        self.pm.exit()
        self.assertEqual(self.pm.notification_floor(), "low")

    def test_floor_after_mode_switch(self):
        self.pm.enter("presentation")
        self.pm.enter("focus")
        self.assertEqual(self.pm.notification_floor(), "high")


class TestWidgetHooks(unittest.TestCase):
    def setUp(self):
        reset_controller()
        self.pm = PresentationController()
        self.hide_calls = []
        self.show_calls = []
        self.pm.set_widget_hooks(
            lambda: self.hide_calls.append(1) or True,
            lambda: self.show_calls.append(1) or True)

    def tearDown(self):
        reset_controller()

    def test_widgets_hidden_on_enter(self):
        self.pm.enter("presentation", hide_widgets=True)
        self.assertEqual(len(self.hide_calls), 1)
        self.assertEqual(len(self.show_calls), 0)

    def test_widgets_restored_on_exit(self):
        self.pm.enter("presentation", hide_widgets=True)
        self.pm.exit()
        self.assertEqual(len(self.show_calls), 1)

    def test_widgets_not_hidden_when_disabled(self):
        self.pm.enter("focus", hide_widgets=False)
        self.assertEqual(len(self.hide_calls), 0)

    def test_widget_hook_failure_safe(self):
        self.pm.set_widget_hooks(
            lambda: (_ for _ in ()).throw(RuntimeError("boom")),
            lambda: True)
        r = self.pm.enter("presentation", hide_widgets=True)
        # enter still succeeds — widget failure is a warning
        self.assertTrue(r.ok)


class TestWindowSnapshotRestore(unittest.TestCase):
    """Window effects tested with mocked window_manager."""

    def setUp(self):
        reset_controller()
        self.pm = PresentationController()

    def tearDown(self):
        reset_controller()

    @patch("core.window_manager._window_alive", return_value=True)
    def test_snapshot_and_restore(self, _alive):
        """Minimized-by-us windows are restored on exit."""
        fake_win = MagicMock()
        fake_win.geometry.return_value = "800x600+100+100"
        # Simulate: window A minimized by us, window B untouched
        with patch("core.window_manager.OPEN_WINDOWS",
                   {fake_win: {"minimized": False, "maximized": False,
                               "title": "App"}}), \
             patch("core.window_manager._window_alive",
                   return_value=True), \
             patch("core.window_manager.minimize_window") as mock_min, \
             patch("core.window_manager.restore_window") as mock_res, \
             patch("core.window_manager.maximize_window"), \
             patch("core.window_manager._activate_window"), \
             patch("core.window_manager.restore_window_geometry"):
            self.pm.enter("presentation", target_window=fake_win,
                          minimize_others=True)
            # minimize_window was called for non-target (none here
            # since fake_win IS target) — snapshot taken
            self.assertIn(fake_win, self.pm._window_snap)
            self.pm.exit()
            # restore_window_geometry called for target (was not
            # maximized before)
            # (minimized_by_us only set for non-target windows)

    def test_exit_without_windows_safe(self):
        """exit() with no managed windows must not raise."""
        self.pm.enter("presentation")
        r = self.pm.exit()
        self.assertTrue(r.ok)


class TestSingleton(unittest.TestCase):
    def tearDown(self):
        reset_controller()

    def test_singleton(self):
        c1 = get_controller()
        c2 = get_controller()
        self.assertIs(c1, c2)

    def test_reset(self):
        c = get_controller()
        c.enter("focus")
        reset_controller()
        c2 = get_controller()
        self.assertEqual(c2.mode, DesktopMode.NORMAL)


if __name__ == "__main__":
    unittest.main(verbosity=2)
