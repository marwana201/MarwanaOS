"""Tests for glass.position_floating_panel — physical-pixel placement.

Verifies the shared floating-panel positioning helper against REAL window
rects (GetWindowRect via glass.window_phys_rect), not just the math:
anchors, taskbar avoid-rect, monitor bounds clamping and DPI scaling.
"""

from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import customtkinter as ctk

from ctk_testutil import new_ctk_root
from ui import glass
from core.display_geometry import primary_monitor_geometry


class TestFloatingPanelPositioning(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.root = new_ctk_root()
        cls.root.withdraw()

    @classmethod
    def tearDownClass(cls):
        try:
            cls.root.destroy()
        except Exception:
            pass

    def _popup(self, w=360, h=200):
        win, panel = glass.popup_window(self.root, level="elevated",
                                        width=w, height=h, radius=12)
        self.addCleanup(lambda: self._safe_destroy(win))
        return win, panel

    @staticmethod
    def _safe_destroy(win):
        try:
            if win.winfo_exists():
                win.destroy()
        except Exception:
            pass

    def _bounds(self):
        mon = primary_monitor_geometry(self.root)
        return (mon.left, mon.top, mon.width, mon.height)

    def _taskbar_like_avoid(self):
        """Simulated taskbar rect: bottom strip of the primary monitor."""
        bx, by, bw, bh = self._bounds()
        tb_h = 90
        return (bx, by + bh - tb_h, bw, tb_h)

    # ------------------------------------------------------------- anchors

    def test_bottom_right_aligns_inside_avoid(self):
        bx, by, bw, bh = self._bounds()
        avoid = self._taskbar_like_avoid()
        win, panel = self._popup()
        glass.position_floating_panel(
            win, panel, anchor="bottom_right", gap=10, margin=16,
            bounds=(bx, by, bw, bh), avoid=avoid, radius=12)
        self.root.update()
        x, y, w, h = glass.window_phys_rect(win)
        # Right edge inside avoid's right edge minus margin.
        self.assertLessEqual(x + w, avoid[0] + avoid[2] - 16 + 2)
        # Bottom edge above the taskbar top minus the gap.
        self.assertLessEqual(y + h, avoid[1] - 10 + 2)
        # Fully inside monitor bounds.
        self.assertGreaterEqual(x, bx - 1)
        self.assertGreaterEqual(y, by - 1)
        self.assertLessEqual(x + w, bx + bw + 1)
        self.assertLessEqual(y + h, by + bh + 1)

    def test_bottom_center_over_widget_above_taskbar(self):
        bx, by, bw, bh = self._bounds()
        avoid = self._taskbar_like_avoid()
        # center_on needs REAL screen coords — a withdrawn root reports
        # stale winfo_root*, so map it briefly for this test.
        self.root.geometry("800x600+100+100")
        self.root.deiconify()
        self.root.update()
        self.addCleanup(self.root.withdraw)
        btn = ctk.CTkFrame(self.root, width=120, height=40)
        btn.place(x=300, y=400)
        self.root.update()
        self.addCleanup(lambda: self._safe_destroy(btn))
        win, panel = self._popup(w=400, h=300)
        glass.position_floating_panel(
            win, panel, anchor="bottom_center", gap=10, margin=16,
            bounds=(bx, by, bw, bh), avoid=avoid,
            center_on=btn, radius=12)
        self.root.update()
        x, y, w, h = glass.window_phys_rect(win)
        btn_cx = btn.winfo_rootx() + btn.winfo_width() // 2
        # Horizontally centered over the widget (±2px).
        self.assertAlmostEqual(x + w / 2, btn_cx, delta=3)
        self.assertLessEqual(y + h, avoid[1] - 10 + 2)

    def test_center_shifts_up_off_taskbar(self):
        bx, by, bw, bh = self._bounds()
        avoid = self._taskbar_like_avoid()
        # Tall panel that would overlap the taskbar when centered.
        win, panel = self._popup(w=300, h=int(bh * 0.9))
        glass.position_floating_panel(
            win, panel, anchor="center", gap=10, margin=16,
            bounds=(bx, by, bw, bh), avoid=avoid, radius=12)
        self.root.update()
        x, y, w, h = glass.window_phys_rect(win)
        self.assertLessEqual(y + h, avoid[1] - 10 + 2)
        self.assertGreaterEqual(y, by - 1)

    def test_top_right_inside_bounds(self):
        bx, by, bw, bh = self._bounds()
        win, panel = self._popup()
        glass.position_floating_panel(
            win, panel, anchor="top_right", gap=10, margin=14,
            bounds=(bx, by, bw, bh), radius=12)
        self.root.update()
        x, y, w, h = glass.window_phys_rect(win)
        self.assertLessEqual(x + w, bx + bw + 1)
        self.assertGreaterEqual(x, bx - 1)
        self.assertGreaterEqual(y, by - 1)

    def test_small_bounds_clamps_everything_inside(self):
        # Simulate a tiny screen: panel must shrink/shift, never escape.
        bx, by = 0, 0
        small = (bx, by, 800, 500)
        avoid = (bx, by + 500 - 80, 800, 80)
        win, panel = self._popup(w=700, h=600)
        glass.position_floating_panel(
            win, panel, anchor="bottom_right", gap=10, margin=16,
            bounds=small, avoid=avoid, radius=12)
        self.root.update()
        x, y, w, h = glass.window_phys_rect(win)
        self.assertGreaterEqual(x, bx - 1)
        self.assertGreaterEqual(y, by - 1)
        self.assertLessEqual(x + w, bx + small[2] + 1)
        self.assertLessEqual(y + h, avoid[1] - 10 + 2)

    def test_no_negative_coordinates(self):
        bx, by, bw, bh = self._bounds()
        avoid = self._taskbar_like_avoid()
        for anchor in ("bottom_left", "bottom_center", "bottom_right",
                       "top_right", "center"):
            win, panel = self._popup()
            glass.position_floating_panel(
                win, panel, anchor=anchor, gap=10, margin=16,
                bounds=(bx, by, bw, bh), avoid=avoid, radius=12)
            self.root.update()
            x, y, w, h = glass.window_phys_rect(win)
            self.assertGreaterEqual(x, bx, f"{anchor}: x={x}")
            self.assertGreaterEqual(y, by, f"{anchor}: y={y}")
            self.assertLessEqual(x + w, bx + bw, f"{anchor}: right")
            self.assertLessEqual(y + h, by + bh, f"{anchor}: bottom")

    def test_monitor_geometry_reports_dpi(self):
        mon = primary_monitor_geometry(self.root)
        # Sanity: dpi should be a plausible Windows value.
        self.assertIn(mon.dpi, (96, 120, 144, 192, 240))
        self.assertGreater(mon.width, 0)
        self.assertGreater(mon.height, 0)


if __name__ == "__main__":
    unittest.main(verbosity=2)
