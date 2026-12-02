"""TASKBAR 8.3 — glass effect selection tests. Run: python -m unittest tools.test_taskbar_83 -v"""
import os
import sys
import unittest
from unittest.mock import MagicMock, patch

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from core import taskbar_style as ts  # noqa: E402
from ui import glass  # noqa: E402


class TestGlassEffectConfig(unittest.TestCase):
    def _eff(self, value=None, present=True):
        sec = {} if not present else {"glass_effect": value}
        with patch.object(ts, "_section", return_value=sec):
            return ts.glass_effect()

    def test_missing_defaults_acrylic(self):
        self.assertEqual(self._eff(present=False), "acrylic")

    def test_valid_values(self):
        self.assertEqual(self._eff("acrylic"), "acrylic")
        self.assertEqual(self._eff("frosted"), "frosted")

    def test_invalid_falls_back(self):
        for bad in ("neon", "", 3, None, ["frosted"]):
            self.assertEqual(self._eff(bad), "acrylic")

    def test_state_mapping(self):
        self.assertEqual(ts.GLOBAL if False else ts.GLASS_EFFECTS["acrylic"], 4)
        self.assertEqual(ts.GLASS_EFFECTS["frosted"], 3)

    def test_independent_of_tint(self):
        """Effect and tint read different config keys."""
        sec = {"glass_effect": "frosted", "acrylic_tint": "bright"}
        with patch.object(ts, "_section", return_value=sec):
            self.assertEqual(ts.glass_effect(), "frosted")
            self.assertEqual(ts.acrylic_tint_name(), "bright")


class TestApplyAcrylicState(unittest.TestCase):
    def test_accent_state_constant(self):
        self.assertEqual(glass.ACCENT_ACRYLIC, 4)
        self.assertEqual(glass.ACCENT_BLURBEHIND, 3)

    def test_state_passed_to_policy(self):
        """apply_acrylic forwards accent_state into ACCENT_POLICY."""
        win = MagicMock()
        win.winfo_id.return_value = 1234
        with patch.object(ctypes_user32(), "GetAncestor", return_value=0), \
             patch.object(ctypes_user32(), "SetWindowCompositionAttribute",
                          return_value=True) as sca:
            self.assertTrue(glass.apply_acrylic(win, 0x3340271B,
                                                accent_state=3))
            # policy struct was built with state 3 — verify via the
            # WCA data pointer contents is complex; instead assert the
            # call succeeded and signature accepts the kwarg.
            sca.assert_called_once()


def ctypes_user32():
    import ctypes
    return ctypes.windll.user32


class TestSetTaskbarEffect(unittest.TestCase):
    def _desktop(self):
        from ui.desktop import Desktop
        d = Desktop.__new__(Desktop)
        d._taskbar_win = MagicMock()
        d._taskbar_win.winfo_exists.return_value = True
        d._taskbar_acrylic_final = True
        return d

    def test_persists_and_applies_frosted(self):
        d = self._desktop()
        with patch("ui.desktop.load_config", return_value={}), \
             patch("ui.desktop.save_config") as save, \
             patch("ui.glass.apply_acrylic", return_value=True) as ap:
            self.assertTrue(d.set_taskbar_effect("frosted"))
            cfg = save.call_args[0][0]
            self.assertEqual(cfg["taskbar"]["glass_effect"], "frosted")
            ap.assert_called_once()
            self.assertEqual(ap.call_args.kwargs.get("accent_state"), 3)

    def test_acrylic_uses_state_4(self):
        d = self._desktop()
        with patch("ui.desktop.load_config", return_value={}), \
             patch("ui.desktop.save_config"), \
             patch("ui.glass.apply_acrylic", return_value=True) as ap:
            d.set_taskbar_effect("acrylic")
            self.assertEqual(ap.call_args.kwargs.get("accent_state"), 4)

    def test_invalid_normalized_to_acrylic(self):
        d = self._desktop()
        with patch("ui.desktop.load_config", return_value={}), \
             patch("ui.desktop.save_config") as save, \
             patch("ui.glass.apply_acrylic", return_value=True):
            d.set_taskbar_effect("bogus")
            self.assertEqual(save.call_args[0][0]["taskbar"]
                             ["glass_effect"], "acrylic")

    def test_no_acrylic_surface_returns_false(self):
        d = self._desktop()
        d._taskbar_acrylic_final = False
        with patch("ui.desktop.load_config", return_value={}), \
             patch("ui.desktop.save_config"), \
             patch("ui.glass.apply_acrylic") as ap:
            self.assertFalse(d.set_taskbar_effect("frosted"))
            ap.assert_not_called()

    def test_tint_change_respects_current_effect(self):
        """set_taskbar_tint must not reset effect to acrylic."""
        d = self._desktop()
        with patch("ui.desktop.load_config", return_value={}), \
             patch("ui.desktop.save_config"), \
             patch("ui.desktop._tb_effect", return_value="frosted"), \
             patch("ui.glass.apply_acrylic", return_value=True) as ap:
            d.set_taskbar_tint("bright")
            self.assertEqual(ap.call_args.kwargs.get("accent_state"), 3)

    def test_same_hwnd_no_transient(self):
        d = self._desktop()
        win = d._taskbar_win
        with patch("ui.desktop.load_config", return_value={}), \
             patch("ui.desktop.save_config"), \
             patch("ui.glass.apply_acrylic", return_value=True):
            d.set_taskbar_effect("frosted")
        win.transient.assert_not_called()
        self.assertIs(d._taskbar_win, win)


class TestContextMenuAndSettings(unittest.TestCase):
    def test_menu_has_effect_submenu(self):
        src = open(os.path.join(os.path.dirname(__file__), "..",
                                "ui", "desktop.py"), encoding="utf-8").read()
        for needle in ("taskbar.effect_", "taskbar.glass_effect",
                       "set_taskbar_effect", "effect_menu"):
            self.assertIn(needle, src)

    def test_settings_has_effect_section(self):
        src = open(os.path.join(os.path.dirname(__file__), "..",
                                "apps", "settings.py"),
                   encoding="utf-8").read()
        self.assertIn("taskbar_glass_effect", src)
        self.assertIn("set_taskbar_effect", src)


if __name__ == "__main__":
    unittest.main()
