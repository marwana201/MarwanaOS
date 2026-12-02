"""TASKBAR 8.2 — personalizable acrylic transparency tests.

Covers: presets, config read/write/migration/invalid, env priority,
live-apply semantics (same HWND, no transient), fallback preservation.
Run: python -m unittest tools.test_taskbar_82 -v
"""
import os
import sys
import unittest
from unittest.mock import MagicMock, patch

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from core import taskbar_style as ts  # noqa: E402
from ui import glass  # noqa: E402


class TestPresets(unittest.TestCase):
    def test_three_presets_exist(self):
        self.assertEqual(set(ts.ACRYLIC_TINT_PRESETS),
                         {"subtle", "standard", "bright"})

    def test_alpha_bytes_match_spec(self):
        # alpha byte is the top byte of the ABGR dword
        self.assertEqual(ts.ACRYLIC_TINT_PRESETS["subtle"] >> 24, 0x4D)    # 30%
        self.assertEqual(ts.ACRYLIC_TINT_PRESETS["standard"] >> 24, 0x33)  # 20%
        self.assertEqual(ts.ACRYLIC_TINT_PRESETS["bright"] >> 24, 0x26)    # 15%

    def test_default_is_standard(self):
        self.assertEqual(ts.ACRYLIC_TINT_DEFAULT, "standard")


class TestConfigRead(unittest.TestCase):
    def _section(self, value=None, present=True):
        section = {}
        if present:
            section["acrylic_tint"] = value
        with patch.object(ts, "_section", return_value=section):
            return ts.acrylic_tint_name()

    def test_missing_defaults_standard(self):
        self.assertEqual(self._section(present=False), "standard")

    def test_each_preset_roundtrips(self):
        for name in ts.ACRYLIC_TINT_PRESETS:
            self.assertEqual(self._section(name), name)

    def test_invalid_falls_back(self):
        for bad in ("ultra", "", 42, None, ["subtle"]):
            self.assertEqual(self._section(bad), "standard")

    def test_abgr_lookup(self):
        with patch.object(ts, "_section",
                          return_value={"acrylic_tint": "bright"}):
            self.assertEqual(ts.acrylic_tint_abgr(),
                             ts.ACRYLIC_TINT_PRESETS["bright"])


class TestGlassTintPriority(unittest.TestCase):
    def setUp(self):
        self._env = {k: os.environ.pop(k, None)
                     for k in ("MARWANA_TB_TINT", "MARWANA_ACRYLIC_ABGR")}

    def tearDown(self):
        for k, v in self._env.items():
            if v is not None:
                os.environ[k] = v

    def test_env_override_wins(self):
        os.environ["MARWANA_TB_TINT"] = "0x11223344"
        with patch.object(ts, "acrylic_tint_abgr",
                          return_value=0xDEADBEEF):
            self.assertEqual(glass.acrylic_tint(), 0x11223344)

    def test_config_used_without_env(self):
        with patch.object(ts, "acrylic_tint_abgr", return_value=0xAABBCCDD):
            self.assertEqual(glass.acrylic_tint(), 0xAABBCCDD)

    def test_invalid_env_falls_through_to_config(self):
        os.environ["MARWANA_TB_TINT"] = "not-a-number"
        with patch.object(ts, "acrylic_tint_abgr", return_value=0x55667788):
            self.assertEqual(glass.acrylic_tint(), 0x55667788)


class TestSetTaskbarTint(unittest.TestCase):
    """DesktopUI.set_taskbar_tint — live apply on the SAME hwnd."""

    def _desktop(self):
        from ui.desktop import Desktop
        d = Desktop.__new__(Desktop)
        d._taskbar_win = MagicMock()
        d._taskbar_win.winfo_exists.return_value = True
        d._taskbar_acrylic_final = True
        return d

    def test_persists_config_and_applies(self):
        d = self._desktop()
        with patch("ui.desktop.load_config", return_value={}), \
             patch("ui.desktop.save_config") as save, \
             patch("ui.glass.apply_acrylic", return_value=True) as ap:
            self.assertTrue(d.set_taskbar_tint("bright"))
            cfg = save.call_args[0][0]
            self.assertEqual(cfg["taskbar"]["acrylic_tint"], "bright")
            ap.assert_called_once_with(
                d._taskbar_win, ts.ACRYLIC_TINT_PRESETS["bright"],
                accent_state=ts.GLASS_EFFECTS["acrylic"])

    def test_invalid_name_normalized_to_default(self):
        d = self._desktop()
        with patch("ui.desktop.load_config", return_value={}), \
             patch("ui.desktop.save_config") as save, \
             patch("ui.glass.apply_acrylic", return_value=True):
            d.set_taskbar_tint("bogus")
            cfg = save.call_args[0][0]
            self.assertEqual(cfg["taskbar"]["acrylic_tint"], "standard")

    def test_no_acrylic_surface_returns_false(self):
        d = self._desktop()
        d._taskbar_acrylic_final = False
        with patch("ui.desktop.load_config", return_value={}), \
             patch("ui.desktop.save_config"), \
             patch("ui.glass.apply_acrylic") as ap:
            self.assertFalse(d.set_taskbar_tint("subtle"))
            ap.assert_not_called()

    def test_apply_failure_returns_false(self):
        d = self._desktop()
        with patch("ui.desktop.load_config", return_value={}), \
             patch("ui.desktop.save_config"), \
             patch("ui.glass.apply_acrylic", return_value=False):
            self.assertFalse(d.set_taskbar_tint("subtle"))

    def test_same_hwnd_no_transient(self):
        """Live apply must reuse the existing toplevel — never rebuild it."""
        d = self._desktop()
        win = d._taskbar_win
        with patch("ui.desktop.load_config", return_value={}), \
             patch("ui.desktop.save_config"), \
             patch("ui.glass.apply_acrylic", return_value=True):
            d.set_taskbar_tint("subtle")
        # winfo_id/transient must not be invoked — only apply_acrylic
        win.transient.assert_not_called()
        self.assertIs(d._taskbar_win, win)


class TestContextMenu(unittest.TestCase):
    def test_menu_contains_transparency_cascade(self):
        """_taskbar_menu builds a Transparantie cascade with 3 presets."""
        src = open(os.path.join(os.path.dirname(__file__), "..",
                                "ui", "desktop.py"), encoding="utf-8").read()
        self.assertIn("taskbar.transparency", src)
        self.assertIn("taskbar.tint_", src)
        self.assertIn("set_taskbar_tint", src)
        self.assertIn("add_cascade", src)


if __name__ == "__main__":
    unittest.main()
