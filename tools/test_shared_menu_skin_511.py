"""VLOEIENDHEID 5.11 — F-20 shared menu skin.

Contract-tests voor ui/menu_skin.py + migratie-bewijs dat
ui/chat_window.py::_conv_menu de shared skin gebruikt i.p.v.
per-app ACCENT-pills. GUI-widget tests gebruiken een withdrawn
Tk-root (zelfde patroon als test_icon_accessibility_53).
"""
import os
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

_TMP = Path(os.environ.get("MARWANAOS_DATA_DIR") or
            os.environ.setdefault("MARWANAOS_DATA_DIR",
                                  __import__("tempfile").mkdtemp(
                                      prefix="m511_")))
os.environ["MARWANAOS_DATA_DIR"] = str(_TMP)

import tkinter as tk
import customtkinter as ctk

from ui import menu_skin
from ui.design import (BORDER, MUTED, PANEL_ACTIVE, PANEL_HOVER,
                       TEXT, font)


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


class TokenContract(unittest.TestCase):
    """Skin moet exact de shared design-tokens gebruiken — geen
    eigen hex-literalen of divergentie."""

    def test_item_style_uses_design_tokens(self):
        s = menu_skin.MENU_ITEM_STYLE
        self.assertEqual(s["fg_color"], "transparent")
        self.assertEqual(s["hover_color"], PANEL_HOVER)
        self.assertEqual(s["text_color"], TEXT)
        self.assertEqual(s["height"], menu_skin.MENU_ITEM_HEIGHT)
        self.assertEqual(s["corner_radius"],
                         menu_skin.MENU_ITEM_RADIUS)

    def test_muted_and_danger_variants(self):
        self.assertEqual(menu_skin.MENU_ITEM_STYLE_MUTED["text_color"],
                         MUTED)
        self.assertNotEqual(
            menu_skin.MENU_ITEM_STYLE_DANGER["hover_color"],
            PANEL_HOVER)

    def test_surface_kwargs_on_tokens(self):
        kw = menu_skin.menu_surface_kwargs()
        self.assertEqual(kw["fg_color"], PANEL_ACTIVE)
        self.assertEqual(kw["border_color"], BORDER)

    def test_no_hardcoded_hex_in_skin(self):
        src = (ROOT / "ui" / "menu_skin.py").read_text(
            encoding="utf-8")
        import re
        # hex literals alleen in de danger-variant (bewuste
        # semantische exception: error-hover + error-tekst)
        hexes = re.findall(r'"#[0-9A-Fa-f]{6}"', src)
        self.assertLessEqual(len(hexes), 2,
                             f"onverwachte hex literals: {hexes}")
        danger_zone = src.split("MENU_ITEM_STYLE_DANGER", 1)[1]
        for hx in hexes:
            self.assertIn(hx, danger_zone,
                          f"hex buiten danger-variant: {hx}")


class WidgetBehavior(_RootCase):
    def test_menu_item_creates_styled_button(self):
        fired = []
        frame = ctk.CTkFrame(self.root)
        btn = menu_skin.menu_item(frame, "Test", lambda: fired.append(1))
        self.assertIsInstance(btn, ctk.CTkButton)
        self.assertEqual(int(btn.cget("height")),
                         menu_skin.MENU_ITEM_HEIGHT)
        self.assertEqual(int(btn.cget("corner_radius")),
                         menu_skin.MENU_ITEM_RADIUS)
        btn.invoke()
        self.assertEqual(fired, [1])
        frame.destroy()

    def test_disabled_state(self):
        frame = ctk.CTkFrame(self.root)
        btn = menu_skin.menu_item(frame, "Off", lambda: None,
                                  disabled=True)
        self.assertEqual(str(btn.cget("state")), "disabled")
        frame.destroy()

    def test_separator_and_label(self):
        frame = ctk.CTkFrame(self.root)
        sep = menu_skin.menu_separator(frame)
        lbl = menu_skin.menu_group_label(frame, "Groep")
        self.assertIsInstance(sep, ctk.CTkFrame)
        self.assertIsInstance(lbl, ctk.CTkLabel)
        frame.destroy()


class MigrationEvidence(unittest.TestCase):
    """chat_window::_conv_menu moet de shared skin gebruiken."""

    def test_conv_menu_uses_menu_item(self):
        src = (ROOT / "ui" / "chat_window.py").read_text(
            encoding="utf-8")
        self.assertIn("from ui.menu_skin import menu_item", src)
        self.assertIn("menu_item(menu, label", src)
        # de oude filled-ACCENT pill-stijl is weg uit _conv_menu
        conv = src.split("def _conv_menu", 1)[1].split(
            "def refresh_conversations", 1)[0]
        self.assertNotIn("fg_color=ACCENT", conv)

    def test_protected_wip_untouched(self):
        """M6-6/MS15-17/G0-wit  files mogen menu_skin niet
        importeren — migratie is bewust beperkt."""
        for rel in ("apps/marwana_chat.py",
                    "apps/math_studio.py",
                    "apps/whiteboard.py"):
            text = (ROOT / rel).read_text(encoding="utf-8",
                                          errors="replace")
            self.assertNotIn("menu_skin", text, rel)

    def test_native_menus_documented(self):
        """tk.Menu sites blijven native — contract documenteert dat."""
        skin = (ROOT / "ui" / "menu_skin.py").read_text(
            encoding="utf-8")
        self.assertIn("tk.Menu", skin)  # docstring-vermelding


if __name__ == "__main__":
    unittest.main(verbosity=2)
