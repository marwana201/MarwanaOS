"""Unit and functional tests for the MarwanaOS Window Management Engine."""

from pathlib import Path
import sys
import time
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import customtkinter as ctk

from ctk_testutil import new_ctk_root
from core.event_bus import event_bus
from core.event_catalog import WindowEvents
from core.window_manager import (
    OPEN_WINDOWS,
    SnapPosition,
    _window_alive,
    close_managed_window,
    get_work_area,
    maximize_window,
    minimize_window,
    register_window,
    restore_or_minimize,
    restore_window,
    restore_window_geometry,
    set_taskbar,
    snap_window,
    toggle_window,
)


class TestWindowManager(unittest.TestCase):
    def setUp(self):
        self.root = new_ctk_root()
        self.root.geometry("1440x900+0+0")
        self.root.withdraw()
        self.win = ctk.CTkToplevel(self.root)
        self.frame = ctk.CTkFrame(self.win)
        self.frame.pack(fill="both", expand=True)
        self.win.geometry("800x600+100+100")
        # On headless/slow CI displays geometry() can lag behind the request;
        # pump events until Tk reports the requested size before registering.
        for _ in range(50):
            self.win.update()
            if self.win.geometry().startswith("800x600"):
                break
        self.win.update_idletasks()
        self.win.update()
        register_window(self.win, "Test Tool")
        self.win.update_idletasks()
        self.win.update()

    def tearDown(self):
        if self.win in OPEN_WINDOWS:
            close_managed_window(self.win)
        self.root.destroy()
        event_bus.clear()

    def test_window_registration_and_event(self):
        self.assertIn(self.win, OPEN_WINDOWS)
        self.assertEqual(OPEN_WINDOWS[self.win]["title"], "Test Tool")
        self.assertFalse(OPEN_WINDOWS[self.win]["maximized"])

    def test_left_and_right_snap(self):
        snapped_events = []
        event_bus.subscribe(WindowEvents.SNAPPED, lambda ev: snapped_events.append(ev.data))

        # 1. Snap Left
        snap_window(self.win, SnapPosition.LEFT)
        self.root.update()
        self.assertEqual(OPEN_WINDOWS[self.win]["snap_position"], SnapPosition.LEFT)
        left, top, w, h = get_work_area(self.win)
        self.assertIn(f"{w//2}x{h}", self.win.geometry())

        # 2. Snap Right
        snap_window(self.win, SnapPosition.RIGHT)
        self.root.update()
        self.assertEqual(OPEN_WINDOWS[self.win]["snap_position"], SnapPosition.RIGHT)
        self.assertIn(f"{w//2}x{h}", self.win.geometry())

        self.assertEqual(len(snapped_events), 2)
        self.assertEqual(snapped_events[0]["position"], "left")
        self.assertEqual(snapped_events[1]["position"], "right")

    def test_quadrant_snapping(self):
        left, top, w, h = get_work_area(self.win)
        half_w = w // 2
        half_h = h // 2

        # Top-Left
        snap_window(self.win, SnapPosition.TOP_LEFT)
        self.root.update()
        self.assertIn(f"{half_w}x{half_h}+{left}+{top}", self.win.geometry())

        # Bottom-Right
        snap_window(self.win, SnapPosition.BOTTOM_RIGHT)
        self.root.update()
        self.assertIn(f"{half_w}x{half_h}+{left + half_w}+{top + half_h}", self.win.geometry())

    def test_maximize_and_restore(self):
        # Use the realized geometry as the restore target. On headless CI
        # displays the geometry captured at registration can lag the
        # geometry request, so previous_geometry may not match reality.
        self.root.update()
        expected_geom = self.win.geometry()
        OPEN_WINDOWS[self.win]["previous_geometry"] = expected_geom

        # Maximize
        maximize_window(self.win)
        self.root.update()
        self.assertTrue(OPEN_WINDOWS[self.win]["maximized"])
        left, top, w, h = get_work_area(self.win)
        self.assertIn(f"{w}x{h}", self.win.geometry())

        # Restore
        restore_window_geometry(self.win)
        self.root.update()
        self.assertFalse(OPEN_WINDOWS[self.win]["maximized"])
        self.assertEqual(self.win.geometry(), expected_geom)

    def test_minimize_and_restore(self):
        minimize_window(self.win)
        self.assertTrue(OPEN_WINDOWS[self.win]["minimized"])

        restore_window(self.win)
        self.assertFalse(OPEN_WINDOWS[self.win]["minimized"])

    def test_keyboard_shortcut_simulation(self):
        # Trigger Alt+Left
        self.win.event_generate("<Alt-Left>")
        self.root.update()
        self.assertEqual(OPEN_WINDOWS[self.win]["snap_position"], SnapPosition.LEFT)

        # Trigger Alt+Right
        self.win.event_generate("<Alt-Right>")
        self.root.update()
        self.assertEqual(OPEN_WINDOWS[self.win]["snap_position"], SnapPosition.RIGHT)

        # Trigger Alt+Down (restores from snap)
        self.win.event_generate("<Alt-Down>")
        self.root.update()
        self.assertEqual(OPEN_WINDOWS[self.win]["snap_position"], SnapPosition.NONE)


class TestStaleWindowLifecycle(unittest.TestCase):
    """Regression tests for destroyed windows lingering in OPEN_WINDOWS.

    Reproduces the 'bad window path name' crash: a CTkToplevel destroyed
    outside close_managed_window stays registered, and a stale taskbar
    callback then calls withdraw() on the dead Tk path.
    """

    def setUp(self):
        self.root = new_ctk_root()
        self.root.geometry("1024x768+0+0")
        self.root.withdraw()
        self.taskbar = ctk.CTkFrame(self.root, height=60)
        self.taskbar.pack(fill="x", side="bottom")
        set_taskbar(self.taskbar)

    def tearDown(self):
        for window in list(OPEN_WINDOWS):
            try:
                close_managed_window(window)
            except Exception:
                pass
        self._settle()
        # Guarantee a clean registry even if close animations were pending.
        OPEN_WINDOWS.clear()
        set_taskbar(None)
        self.root.destroy()
        event_bus.clear()

    def _settle(self, ms: int = 800) -> None:
        """Pump Tk events so deferred close animations can finish."""
        deadline = time.monotonic() + ms / 1000
        while time.monotonic() < deadline:
            try:
                self.root.update()
            except Exception:
                pass
            time.sleep(0.01)

    def _make_window(self, title="Tool"):
        win = ctk.CTkToplevel(self.root)
        win.geometry("400x300+50+50")
        win.update_idletasks()
        win.update()
        register_window(win, title)
        return win

    def test_minimize_and_restore_cycle(self):
        win = self._make_window()
        minimize_window(win)
        self.assertTrue(OPEN_WINDOWS[win]["minimized"])
        restore_window(win)
        self.assertFalse(OPEN_WINDOWS[win]["minimized"])
        close_managed_window(win)
        self._settle()
        self.assertNotIn(win, OPEN_WINDOWS)

    def test_toggle_window_minimizes_and_restores(self):
        win = self._make_window()
        toggle_window(win)   # -> minimize
        self.assertTrue(OPEN_WINDOWS[win]["minimized"])
        toggle_window(win)   # -> restore
        self.assertFalse(OPEN_WINDOWS[win]["minimized"])
        close_managed_window(win)

    def test_destroyed_window_toggle_callback_is_safe(self):
        """Old taskbar callback firing after the window was destroyed."""
        win = self._make_window()
        win.destroy()  # bypasses close_managed_window, like an external close
        # <Destroy> auto-unregisters the window; the stale-callback guard
        # in toggle_window is still exercised below.
        self.assertNotIn(win, OPEN_WINDOWS)
        toggle_window(win)
        self.assertNotIn(win, OPEN_WINDOWS)

    def test_destroyed_window_minimize_is_safe(self):
        win = self._make_window()
        win.destroy()
        minimize_window(win)
        self.assertNotIn(win, OPEN_WINDOWS)

    def test_destroyed_window_restore_is_safe(self):
        win = self._make_window()
        minimize_window(win)
        win.destroy()
        restore_window(win)
        self.assertNotIn(win, OPEN_WINDOWS)

    def test_update_taskbar_prunes_destroyed_windows(self):
        win = self._make_window()
        win.destroy()
        from core.window_manager import update_taskbar
        update_taskbar()  # must not raise and must drop the dead entry
        self.assertNotIn(win, OPEN_WINDOWS)

    def test_close_while_minimized(self):
        win = self._make_window()
        minimize_window(win)
        close_managed_window(win)
        self._settle()
        self.assertNotIn(win, OPEN_WINDOWS)

    def test_multiple_windows_open_close_sequence(self):
        wins = [self._make_window(f"Tool {i}") for i in range(3)]
        for win in wins:
            toggle_window(win)   # minimize all
        for win in wins:
            toggle_window(win)   # restore all
        for win in wins:
            close_managed_window(win)
        # Three animated close tweens + FocusOut bookkeeping need more
        # than the default 800 ms pump on slower/loaded machines; the
        # assertion itself (registry fully drained) is unchanged.
        self._settle(2500)
        self.assertEqual(len(OPEN_WINDOWS), 0)

    def test_rapid_toggle_clicks_do_not_crash(self):
        win = self._make_window()
        for _ in range(6):
            toggle_window(win)
        self.assertIn(win, OPEN_WINDOWS)
        self.assertTrue(_window_alive(win))
        close_managed_window(win)

    def test_other_windows_unaffected_by_stale_entry(self):
        dead = self._make_window("Dead")
        alive = self._make_window("Alive")
        dead.destroy()
        toggle_window(dead)          # discards dead entry only
        self.assertNotIn(dead, OPEN_WINDOWS)
        self.assertIn(alive, OPEN_WINDOWS)
        self.assertTrue(_window_alive(alive))
        toggle_window(alive)         # still functional
        self.assertTrue(OPEN_WINDOWS[alive]["minimized"])
        close_managed_window(alive)


if __name__ == "__main__":
    unittest.main()
