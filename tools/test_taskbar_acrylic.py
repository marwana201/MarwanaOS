"""Taskbar 8.1 — acrylic glass surface tests (headless).

Covers the feature flag, acrylic helper contract and fallback safety.
The real DWM call is verified visually, not here.
Run: PYTHONPATH=. python tools/test_taskbar_acrylic.py
"""
import sys
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import core.taskbar_style as tbs  # noqa: E402
from ui import glass  # noqa: E402


class AcrylicFlagTests(unittest.TestCase):
    def test_default_enabled(self):
        with mock.patch.object(tbs, "_section", return_value={}):
            self.assertTrue(tbs.acrylic_glass())

    def test_config_can_disable(self):
        with mock.patch.object(tbs, "_section",
                               return_value={"acrylic_glass": False}):
            self.assertFalse(tbs.acrylic_glass())

    def test_config_can_enable(self):
        with mock.patch.object(tbs, "_section",
                               return_value={"acrylic_glass": True}):
            self.assertTrue(tbs.acrylic_glass())


class AcrylicHelperTests(unittest.TestCase):
    def test_key_is_distinct_color(self):
        self.assertTrue(glass.ACRYLIC_KEY.startswith("#"))
        self.assertNotIn(glass.ACRYLIC_KEY.upper(),
                         {glass.GLASS_BASE, glass.GLASS_ELEVATED,
                          glass.GLASS_INTERACTIVE, glass.GLASS_HIGHLIGHT,
                          glass.GLASS_RIM})

    def test_tint_is_abgr_with_alpha(self):
        # 0xAABBGGRR — alpha must be non-zero and < 0xFF (tint, not opaque)
        abgr = glass.ACRYLIC_TINT_ABGR
        self.assertGreater(abgr >> 24, 0)
        self.assertLess(abgr >> 24, 0xFF)

    def test_apply_acrylic_never_raises(self):
        # Garbage widget must return False, not raise — the caller relies
        # on this for the solid-surface fallback.
        self.assertFalse(glass.apply_acrylic(object()))

    def test_apply_acrylic_signature(self):
        import inspect
        sig = inspect.signature(glass.apply_acrylic)
        self.assertIn("win", sig.parameters)


if __name__ == "__main__":
    unittest.main(verbosity=2)
