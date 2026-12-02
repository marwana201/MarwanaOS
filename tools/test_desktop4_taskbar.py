"""Desktop 4.0 — taskbar pin ordering & validation tests (headless)."""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from ui.desktop import (  # noqa: E402
    pin_capacity, pin_drop_target, pin_overflow_split,
    reorder_pin_drop, reorder_pins,
)
import core.desktop_layout as dl  # noqa: E402
import core.taskbar_style as tbs  # noqa: E402


class TestPinOverflow(unittest.TestCase):
    def test_fits_no_overflow(self):
        self.assertEqual(pin_overflow_split(["A", "B"], 5), (["A", "B"], []))

    def test_overflow_reserves_slot(self):
        vis, ovf = pin_overflow_split(["A", "B", "C", "D", "E"], 3)
        self.assertEqual(vis, ["A", "B"])
        self.assertEqual(ovf, ["C", "D", "E"])

    def test_capacity_floor(self):
        self.assertGreaterEqual(pin_capacity(0), 2)
        self.assertGreaterEqual(pin_capacity(400), 2)
        # wide screen → more pins fit
        self.assertGreater(pin_capacity(1920), pin_capacity(800))

    def test_split_never_loses_pins(self):
        pins = [f"P{i}" for i in range(12)]
        vis, ovf = pin_overflow_split(pins, 4)
        self.assertEqual(vis + ovf, pins)


class TestLayoutPresets(unittest.TestCase):
    def test_all_presets_valid(self):
        for name in dl.PRESET_NAMES:
            lay = dl.preset_layout(name)
            self.assertIsNotNone(lay, name)
            out = dl.validate_layout(dl.serialize_layout(lay))
            self.assertIsNotNone(out)
            self.assertEqual(len(out), len(lay), name)

    def test_clean_is_empty(self):
        self.assertEqual(dl.preset_layout("clean"), [])

    def test_starter_matches_curated(self):
        self.assertEqual(
            [i["wid"] for i in dl.preset_layout("starter")],
            [i["wid"] for i in dl.starter_layout()])

    def test_presets_use_real_widgets(self):
        for name in ("minimal", "productivity", "teacher"):
            lay = dl.preset_layout(name)
            for inst in lay:
                self.assertIsNotNone(dl.widget_def(inst["wid"]))
                self.assertTrue(inst["visible"])

    def test_unknown_preset_rejected(self):
        self.assertIsNone(dl.preset_layout("does-not-exist"))

    def test_no_duplicate_single_instance_widgets(self):
        for name in dl.PRESET_NAMES:
            lay = dl.preset_layout(name)
            wids = [i["wid"] for i in lay]
            self.assertEqual(len(wids), len(set(wids)), name)


class TestPinDropTarget(unittest.TestCase):
    """Geometry → insertion index for drag-and-drop reordering."""

    RECTS = [("A", 10, 110), ("B", 113, 213), ("C", 216, 316)]

    def test_first_to_last(self):
        # pointer past the right edge of every other pin → append at end
        self.assertEqual(pin_drop_target(self.RECTS, 400), 3)

    def test_last_to_first(self):
        # pointer left of every other pin's center → insert at 0
        self.assertEqual(pin_drop_target(self.RECTS, 0), 0)

    def test_between_second_and_third(self):
        # x=215 is right of B's center (163) but left of C's (266)
        self.assertEqual(pin_drop_target(self.RECTS, 215), 2)

    def test_empty_others(self):
        self.assertEqual(pin_drop_target([], 100), 0)


class TestReorderPinDrop(unittest.TestCase):
    def test_first_to_last(self):
        pins = ["A", "B", "C"]
        # A dropped after C → target counts only others → 2
        self.assertEqual(reorder_pin_drop(pins, "A", 2), ["B", "C", "A"])

    def test_last_to_first(self):
        pins = ["A", "B", "C"]
        self.assertEqual(reorder_pin_drop(pins, "C", 0), ["C", "A", "B"])

    def test_adjacent_swap(self):
        pins = ["A", "B", "C"]
        # B dropped between A and C → stays; dropped at 0 → front
        self.assertEqual(reorder_pin_drop(pins, "B", 0), ["B", "A", "C"])
        self.assertEqual(reorder_pin_drop(pins, "B", 2), ["A", "C", "B"])

    def test_target_clamped(self):
        pins = ["A", "B"]
        self.assertEqual(reorder_pin_drop(pins, "A", 99), ["B", "A"])
        self.assertEqual(reorder_pin_drop(pins, "A", -5), ["A", "B"])

    def test_unknown_name_unchanged(self):
        pins = ["A", "B"]
        self.assertEqual(reorder_pin_drop(pins, "ZZZ", 1), pins)

    def test_original_not_mutated(self):
        pins = ["A", "B", "C"]
        reorder_pin_drop(pins, "C", 0)
        self.assertEqual(pins, ["A", "B", "C"])

    def test_roundtrip_with_target(self):
        pins = ["A", "B", "C", "D"]
        rects = [("B", 0, 10), ("C", 10, 20), ("D", 20, 30)]  # A excluded
        target = pin_drop_target(rects, 25)
        self.assertEqual(reorder_pin_drop(pins, "A", target),
                         ["B", "C", "A", "D"])


class TestTaskbarStyle(unittest.TestCase):
    """core.taskbar_style — config-driven metrics with safe fallbacks."""

    def setUp(self):
        self._orig = tbs.load_config

    def tearDown(self):
        tbs.load_config = self._orig

    def _cfg(self, taskbar):
        tbs.load_config = lambda: {"taskbar": taskbar}

    def test_defaults_balanced(self):
        self._cfg({})
        self.assertEqual(tbs.density(), "balanced")
        self.assertEqual(tbs.metrics()["taskbar_h"], 58)
        self.assertTrue(tbs.clock_24h())
        self.assertTrue(tbs.show_date())
        self.assertTrue(tbs.show_battery())

    def test_compact_and_spacious(self):
        self._cfg({"density": "compact"})
        self.assertEqual(tbs.metrics()["taskbar_h"], 48)
        self._cfg({"density": "spacious"})
        self.assertEqual(tbs.metrics()["taskbar_h"], 68)

    def test_invalid_density_falls_back(self):
        self._cfg({"density": "huge"})
        self.assertEqual(tbs.density(), "balanced")

    def test_visibility_flags(self):
        self._cfg({"show_date": False, "show_battery": False,
                   "clock_24h": False})
        self.assertFalse(tbs.show_date())
        self.assertFalse(tbs.show_battery())
        self.assertFalse(tbs.clock_24h())

    def test_corrupt_section_falls_back(self):
        tbs.load_config = lambda: {"taskbar": "not-a-dict"}
        self.assertEqual(tbs.density(), "balanced")
        self.assertTrue(tbs.show_date())

    def test_load_config_exception_falls_back(self):
        def boom():
            raise RuntimeError("no config")
        tbs.load_config = boom
        self.assertEqual(tbs.density(), "balanced")


class TestReorderPins(unittest.TestCase):
    def test_move_left(self):
        pins = ["A", "B", "C"]
        self.assertEqual(reorder_pins(pins, "C", -1), ["A", "C", "B"])

    def test_move_right(self):
        pins = ["A", "B", "C"]
        self.assertEqual(reorder_pins(pins, "A", +1), ["B", "A", "C"])

    def test_multi_slot_jump(self):
        pins = ["A", "B", "C", "D"]
        self.assertEqual(reorder_pins(pins, "A", +2), ["B", "C", "A", "D"])

    def test_at_edges_unchanged(self):
        pins = ["A", "B"]
        self.assertEqual(reorder_pins(pins, "A", -1), pins)
        self.assertEqual(reorder_pins(pins, "B", +1), pins)

    def test_unknown_name_unchanged(self):
        pins = ["A", "B"]
        self.assertEqual(reorder_pins(pins, "ZZZ", -1), pins)

    def test_original_not_mutated(self):
        pins = ["A", "B", "C"]
        reorder_pins(pins, "C", -1)
        self.assertEqual(pins, ["A", "B", "C"])

    def test_empty_and_single(self):
        self.assertEqual(reorder_pins([], "A", -1), [])
        self.assertEqual(reorder_pins(["A"], "A", +1), ["A"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
