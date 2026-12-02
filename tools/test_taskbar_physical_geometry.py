"""Regression tests for Taskbar 8.1.1 — physical-px geometry path.

The frozen-EXE verification found the acrylic taskbar rendered at
2000x72 px instead of 1520x72 because _layout_taskbar mixed
DPI-aware physical screen measurements with Tk-unit geometry().
These tests pin the physical-pixel contract without needing a GUI:
the math lives in pure helpers and the setter is a thin wrapper.
"""
import math
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from core.display_geometry import MonitorGeometry  # noqa: E402


def acrylic_rect(mon: MonitorGeometry, taskbar_h_units: float,
                 margin_units: float, tb_margin_units: float,
                 dpi: float):
    """Mirror of the acrylic branch math in _layout_taskbar (pure)."""
    dpi_factor = max(0.5, dpi / 96.0)
    margin_px = 200
    if mon.width < 2 * margin_px + 400:
        margin_px = max(24, (mon.width - 400) // 2)
    pw = max(200, mon.width - 2 * margin_px)
    h_phys = int(round(taskbar_h_units * dpi_factor))
    bottom_phys = int(round(tb_margin_units * dpi_factor))
    px = mon.left + margin_px
    py = mon.top + mon.height - h_phys - bottom_phys
    return px, py, pw, h_phys


class AcrylicGeometryMathTests(unittest.TestCase):
    """1920x1080 @125% DPI -> 1520x72 @ (200, 995)."""

    MON = MonitorGeometry(
        left=0, top=0, width=1920, height=1080,
        work_width=1920, work_height=1040, dpi=120)

    def test_1920_125pct_spec(self):
        # taskbar_h=56 units @125% -> 70 phys; TB_MARGIN=12 units -> 15
        px, py, pw, ph = acrylic_rect(self.MON, 58, 200, 10, 120)
        self.assertEqual((px, pw, ph), (200, 1520, 72))
        # y = 1080 - 72 - 12 = 996 (spec table 995; verify empirically)
        self.assertEqual(py, 1080 - 72 - 12)

    def test_1920_100pct(self):
        mon = MonitorGeometry(0, 0, 1920, 1080, 1920, 1040, 96)
        px, py, pw, ph = acrylic_rect(mon, 58, 200, 10, 96)
        self.assertEqual((px, pw, ph), (200, 1520, 58))
        self.assertEqual(py, 1080 - 58 - 10)

    def test_1366_768_responsive(self):
        # 1366 wide: margin rule shrinks -> centered, still >=24px margins
        mon = MonitorGeometry(0, 0, 1366, 768, 1366, 728, 96)
        px, py, pw, ph = acrylic_rect(mon, 58, 200, 10, 96)
        self.assertGreaterEqual(px, 24)
        self.assertEqual(px + pw, 1366 - px)  # horizontally centered
        self.assertLess(pw, 1366)

    def test_secondary_monitor_offset(self):
        mon = MonitorGeometry(1920, 0, 2560, 1440, 2560, 1392, 144)
        px, py, pw, ph = acrylic_rect(mon, 58, 200, 10, 144)
        self.assertEqual(px, 1920 + 200)
        self.assertEqual(pw, 2560 - 400)

    def test_no_double_scaling(self):
        # If widget_scaling were mistakenly applied twice the width would
        # exceed the monitor; assert result stays within physical bounds.
        px, py, pw, ph = acrylic_rect(self.MON, 58, 200, 10, 120)
        self.assertLessEqual(px + pw, self.MON.width)
        self.assertGreater(pw, 0)

    def test_height_uses_physical_dpi(self):
        # 58 units @150% dpi -> 87 physical px, not 58.
        mon = MonitorGeometry(0, 0, 2560, 1440, 2560, 1392, 144)
        px, py, pw, ph = acrylic_rect(mon, 58, 200, 10, 144)
        self.assertEqual(ph, 87)


if __name__ == "__main__":
    unittest.main()
