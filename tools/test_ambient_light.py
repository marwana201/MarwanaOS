"""Ambient Light 2.0 tests. Run: python -m unittest tools.test_ambient_light -v"""
import os
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from ui import ambient_light as al  # noqa: E402


def _pers(**kw):
    base = {"accent_color": "#568DD1"}
    base.update(kw)
    return base


class TestSettingsMigration(unittest.TestCase):
    def _settings(self, pers):
        with patch("core.config.load_config",
                   return_value={"personalization": pers}):
            return al.settings()

    def test_missing_defaults_off_horizon(self):
        s = self._settings({})
        self.assertFalse(s["enabled"])
        self.assertEqual(s["style"], "horizon")
        self.assertAlmostEqual(s["intensity"], 0.35)

    def test_new_key_read(self):
        s = self._settings({"ambient_light": {
            "enabled": True, "style": "diffused", "intensity": 0.8}})
        self.assertTrue(s["enabled"])
        self.assertEqual(s["style"], "diffused")
        self.assertAlmostEqual(s["intensity"], 0.8)

    def test_legacy_migration_enabled(self):
        s = self._settings({"ambient_enabled": True,
                            "ambient_intensity": 1.6})
        self.assertTrue(s["enabled"])
        self.assertEqual(s["style"], "horizon")
        self.assertAlmostEqual(s["intensity"], 0.8)

    def test_legacy_61_guard_untouched_defaults_off(self):
        # 6.1 rule: enabled + intensity 1.0 + no custom colour = noise
        s = self._settings({"ambient_enabled": True,
                            "ambient_intensity": 1.0,
                            "ambient_color": ""})
        self.assertFalse(s["enabled"])

    def test_legacy_custom_color_keeps_enabled(self):
        s = self._settings({"ambient_enabled": True,
                            "ambient_intensity": 1.0,
                            "ambient_color": "#FF0000"})
        self.assertTrue(s["enabled"])

    def test_invalid_style_falls_back(self):
        s = self._settings({"ambient_light": {
            "enabled": True, "style": "neon", "intensity": 0.5}})
        self.assertEqual(s["style"], "horizon")

    def test_intensity_clamped(self):
        s = self._settings({"ambient_light": {
            "enabled": True, "style": "horizon", "intensity": 9.0}})
        self.assertLessEqual(s["intensity"], 1.0)


class TestRender(unittest.TestCase):
    def test_three_styles_differ(self):
        outs = {}
        for st in al.STYLES:
            outs[st] = al.render(400, 300, style=st, intensity=0.5,
                                 accent=(86, 141, 209))
        self.assertEqual(len({id(v) for v in outs.values()}), 3)
        # fields must actually differ pixel-wise
        a, b = outs["horizon"], outs["diffused"]
        self.assertNotEqual(a.tobytes(), b.tobytes())

    def test_rgba_size_and_mode(self):
        img = al.render(320, 200, style="horizon", intensity=0.4,
                        accent=(1, 2, 3))
        self.assertEqual(img.mode, "RGBA")
        self.assertEqual(img.size, (320, 200))

    def test_disabled_intensity_near_transparent(self):
        img = al.render(200, 200, style="horizon", intensity=0.0,
                        accent=(0, 0, 0))
        self.assertEqual(img.getchannel("A").getextrema(), (0, 0))

    def test_cache_returns_same_object(self):
        al.cache_clear()
        a = al.render(100, 100, style="horizon", intensity=0.5,
                      accent=(9, 9, 9))
        b = al.render(100, 100, style="horizon", intensity=0.5,
                      accent=(9, 9, 9))
        self.assertIs(a, b)

    def test_tiny_size_safe(self):
        img = al.render(2, 2, style="horizon", intensity=0.5)
        self.assertIsNotNone(img)

    def test_perceptual_curve_lifts_low_end(self):
        """2.4: gamma<1 must make mid intensities stronger than linear
        while preserving the 1.0 ceiling exactly."""
        al.cache_clear()
        a035 = al.render(200, 200, style="horizon", intensity=0.35,
                         accent=(0, 0, 0))
        a100 = al.render(200, 200, style="horizon", intensity=1.0,
                         accent=(0, 0, 0))
        peak035 = a035.getchannel("A").getextrema()[1]
        peak100 = a100.getchannel("A").getextrema()[1]
        # ceiling untouched: 1.0 still reaches the style's peak alpha
        self.assertGreaterEqual(peak100, int(al._PEAK_ALPHA["horizon"] * 0.9))
        # low end lifted: 35% now yields meaningfully more than the
        # old linear ~15/255 (peak was ~5 before normalization+gamma)
        self.assertGreater(peak035, 8)

    def test_perceptual_curve_monotonic(self):
        al.cache_clear()
        peaks = []
        for i in (0.15, 0.35, 0.6, 1.0):
            img = al.render(200, 200, style="horizon", intensity=i,
                            accent=(0, 0, 0))
            peaks.append(img.getchannel("A").getextrema()[1])
        self.assertEqual(peaks, sorted(peaks))
        self.assertTrue(all(b > a for a, b in zip(peaks, peaks[1:])))

    def test_styles_tuple(self):
        self.assertEqual(set(al.STYLES),
                         {"horizon", "architectural", "diffused"})


class TestDesktopLayer(unittest.TestCase):
    """Source-level checks: ambient composited into wallpaper pixels."""

    def test_no_aurora_ambient_left(self):
        src = open(os.path.join(os.path.dirname(__file__), "..",
                                "ui", "desktop.py"), encoding="utf-8").read()
        self.assertNotIn("_aurora_ambient", src)
        self.assertNotIn("_ambient_rgb", src)
        # Ambient must be baked into the wallpaper image — a separate
        # full-size label can never be transparent over the wallpaper
        # sibling and ends up painting an opaque slab.
        self.assertNotIn("ambient_label", src)
        self.assertIn("_ambient_layer", src)
        self.assertIn("_compose_wallpaper", src)
        self.assertIn("alpha_composite", src)
        self.assertIn("apply_ambient", src)

    def test_greeting_no_longer_calls_ambient(self):
        src = open(os.path.join(os.path.dirname(__file__), "..",
                                "ui", "desktop.py"), encoding="utf-8").read()
        self.assertNotIn("image = self._aurora_ambient(image)", src)


if __name__ == "__main__":
    unittest.main()
