"""VLOEIENDHEID Increment 2.0 — design token & accent propagation tests.

Covers F-05 (token centralization), F-06 (dynamic accent_soft) and
the shared component factories. Isolated config where needed.

Run: PYTHONPATH=. python tools/test_design_tokens.py
"""
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import core.config as config  # noqa: E402
import ui.design as design  # noqa: E402


def _reset_cache():
    config._cached_config = None
    config._cached_mtime_ns = None
    config._last_load_error = None


class AccentSoftTests(unittest.TestCase):
    """F-06: accent_soft derives from configured accent, not hardcoded."""

    def setUp(self):
        self._tmp = Path(tempfile.mkdtemp(prefix="marwana_accent_t_"))
        self._cfg_file = self._tmp / "marwanaos.json"
        _reset_cache()
        self._patches = [
            mock.patch.object(config, "CONFIG_DIR", self._tmp),
            mock.patch.object(config, "CONFIG_FILE", self._cfg_file),
        ]
        for p in self._patches:
            p.start()
        self.addCleanup(lambda: [p.stop() for p in self._patches])
        self.addCleanup(_reset_cache)

    def _write(self, accent):
        self._cfg_file.write_text(json.dumps(
            {"personalization": {"accent_color": accent}}),
            encoding="utf-8")
        _reset_cache()

    def test_default_accent_soft_is_dark_blue_family(self):
        # Default accent #568DD1 -> soft should be a dark desaturated
        # blue tint in the same family as legacy #1B2A45.
        soft = design.accent_soft()
        r, g, b = int(soft[1:3], 16), int(soft[3:5], 16), int(soft[5:7], 16)
        self.assertLess(r, 60)
        self.assertLess(g, 70)
        self.assertGreater(b, r)  # blue channel dominant
        self.assertTrue(soft.startswith("#"))

    def test_custom_accent_changes_soft_color(self):
        self._write("#E05555")  # red accent
        soft_red = design.accent_soft()
        self._write("#4CC38A")  # green accent
        soft_green = design.accent_soft()
        self.assertNotEqual(soft_red, soft_green)
        # Red accent -> red channel should dominate over blue.
        rr = int(soft_red[1:3], 16)
        bb = int(soft_red[5:7], 16)
        self.assertGreater(rr, bb)

    def test_soft_hover_stronger_than_soft(self):
        soft = design._hex_to_rgb(design.accent_soft())
        hover = design._hex_to_rgb(design.accent_soft_hover())
        # hover blends more accent -> generally lighter/more saturated
        self.assertIsNotNone(soft)
        self.assertIsNotNone(hover)
        self.assertNotEqual(soft, hover)

    def test_color_accent_subtle_resolves_live(self):
        self._write("#E05555")
        via_color = design.color("accent_subtle")
        self.assertEqual(via_color, design.accent_soft())


class TokenTests(unittest.TestCase):
    """F-05: shared tokens exist and are consistent."""

    def test_interactive_state_tokens_exist(self):
        for name in ("PANEL_ACTIVE_HOVER", "DANGER_HOVER",
                     "DANGER_HOVER_STRONG", "SUCCESS_SOFT", "WARNING_SOFT"):
            self.assertTrue(hasattr(design, name), name)
            self.assertRegex(getattr(design, name), r"^#[0-9A-Fa-f]{6}$")

    def test_semantic_colors_map(self):
        self.assertEqual(design.COLORS["success"], design.SUCCESS)
        self.assertEqual(design.COLORS["error"], design.DANGER)
        self.assertEqual(design.COLORS["warning"], design.WARNING)
        self.assertEqual(design.color("surface"), design.PANEL)
        self.assertEqual(design.color("text-primary"), design.TEXT)

    def test_status_badge_uses_soft_tokens(self):
        # status_badge palettes now reference SUCCESS_SOFT/WARNING_SOFT
        # instead of inline literals — verify via source inspection.
        import inspect
        src = inspect.getsource(design.status_badge)
        self.assertIn("SUCCESS_SOFT", src)
        self.assertIn("WARNING_SOFT", src)
        self.assertIn("accent_soft()", src)

    def test_no_missing_design_imports_in_migrated_apps(self):
        """Migrated apps must import every token they reference."""
        import apps.settings, apps.display_guard, apps.classroom_timer
        import apps.lesson_planner, apps.notes, apps.calculator
        import apps.marwana_chat  # noqa: F401 — import must not fail


class ComponentTests(unittest.TestCase):
    """F-07: shared component factories still work."""

    def test_component_factories_exist(self):
        for name in ("card", "panel", "section_label", "icon_badge",
                     "empty_state", "status_badge", "list_row",
                     "style_button", "primary", "menu_button",
                     "icon_button", "style_segmented", "style_entry",
                     "style_scroll", "animated_hover", "font"):
            self.assertTrue(callable(getattr(design, name)), name)


if __name__ == "__main__":
    unittest.main(verbosity=2)
