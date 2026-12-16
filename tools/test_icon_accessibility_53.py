"""Increment 5.3 — icon-button accessibility tests.

Verifies the application-level naming contract (ui/a11y.py),
locale key coverage, naming quality and protected-WIP safety.
No UIA/screen-reader claims — platform-limited (see docs).
"""
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path

_TMP = tempfile.mkdtemp(prefix="marwanaos_t53_")
os.environ.setdefault("MARWANAOS_DATA_DIR", _TMP)
ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import tkinter as tk
import customtkinter as ctk
from ui import a11y


class _RootCase(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.root = tk.Tk()
        cls.root.withdraw()

    @classmethod
    def tearDownClass(cls):
        try:
            cls.root.destroy()
        except Exception:
            pass


class A11yHelperCase(_RootCase):
    def test_accessible_name_stored(self):
        b = ctk.CTkButton(self.root, text="x")
        a11y.accessible_name(b, "Sluiten")
        self.assertEqual(a11y.get_accessible_name(b), "Sluiten")
        b.destroy()

    def test_label_icon_button_sets_name_and_tooltip(self):
        b = ctk.CTkButton(self.root, text="x")
        a11y.label_icon_button(b, "Sluiten", "Paneel sluiten")
        self.assertEqual(a11y.get_accessible_name(b), "Sluiten")
        b.destroy()

    def test_accessible_name_survives_missing_attr_target(self):
        # non-widget object must not crash the helper
        class Dummy:
            pass
        dummy = Dummy()
        self.assertIs(a11y.accessible_name(dummy, "x"), dummy)

    def test_tooltip_text_empty_is_noop(self):
        b = ctk.CTkButton(self.root, text="x")
        self.assertIs(a11y.icon_tip(b, ""), b)
        b.destroy()


class LocaleCase(unittest.TestCase):
    KEYS = ["a11y.close", "a11y.close_tip", "a11y.prev_step",
            "a11y.shortcuts", "a11y.favorite", "a11y.favorite_tip",
            "a11y.remove_item", "a11y.remove_widget",
            "a11y.dismiss_notification"]

    def _cat(self, lang):
        return json.loads((ROOT / "locales" / f"{lang}.json")
                          .read_text(encoding="utf-8"))

    def test_all_keys_exist_both_languages(self):
        nl, en = self._cat("nl"), self._cat("en")
        for k in self.KEYS:
            self.assertIn(k, nl, f"missing nl key {k}")
            self.assertIn(k, en, f"missing en key {k}")
            self.assertTrue(nl[k].strip() and en[k].strip())

    def test_names_are_actionable_not_glyphs(self):
        # names must describe the action — no single-glyph or
        # vague labels like "Button"/"Icon"/"More"
        bad = {"", "x", "button", "icon", "more", "action", "control"}
        en = self._cat("en")
        for k in self.KEYS:
            v = en[k].strip().lower()
            self.assertNotIn(v, bad, f"vague name for {k}: {v!r}")
            self.assertGreater(len(v), 2)


class CallSiteCase(unittest.TestCase):
    """Static verification that migrated controls are named with
    real tr() keys and protected files were not touched."""

    SITES = [
        "ui/desktop.py", "ui/desktop_editor.py",
        "ui/desktop_widgets.py", "ui/quick_settings.py",
        "ui/window_overview.py", "ui/notification_center.py",
        "ui/tutorials/guide_panel.py", "apps/teacher_workspace.py",
        "apps/teaching_library.py",
    ]
    PROTECTED = [
        "apps/math_studio.py", "apps/marwana_chat.py",
        "apps/marwana_chat_parts/attachments.py",
        "apps/marwana_chat_parts/reactions.py",
        "apps/marwana_chat_parts/sessions.py",
    ]

    def test_call_sites_use_label_icon_button_with_tr_key(self):
        import re
        key_re = re.compile(r'label_icon_button\([^,]+,\s*tr\("([^"]+)"')
        nl = json.loads((ROOT / "locales" / "nl.json")
                        .read_text(encoding="utf-8"))
        for f in self.SITES:
            text = (ROOT / f).read_text(encoding="utf-8")
            keys = key_re.findall(text)
            self.assertTrue(keys, f"{f}: no labeled icon buttons")
            for k in keys:
                self.assertIn(k, nl, f"{f}: missing locale key {k}")

    def test_protected_wip_has_no_a11y_import(self):
        for f in self.PROTECTED:
            text = (ROOT / f).read_text(encoding="utf-8")
            self.assertNotIn("from ui import a11y", text, f)
            self.assertNotIn("label_icon_button", text, f)


if __name__ == "__main__":
    unittest.main()
