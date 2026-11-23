"""Unit and functional tests for the MarwanaOS Window Management Engine."""

from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import customtkinter as ctk

from core.event_bus import event_bus
from core.event_catalog import WindowEvents
from core.window_manager import (
    OPEN_WINDOWS,
    SnapPosition,
    close_managed_window,
    get_work_area,
    maximize_window,
    minimize_window,
    register_window,
    restore_or_minimize,
    restore_window,
    restore_window_geometry,
    snap_window,
)


class TestWindowManager(unittest.TestCase):
    def setUp(self):
        self.root = ctk.CTk()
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


if __name__ == "__main__":
    unittest.main()
