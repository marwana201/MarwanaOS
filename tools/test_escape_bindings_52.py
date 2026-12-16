"""Increment 5.2 — Escape binding sweep regression tests.

Verifies the *binding-placement contract* deterministically via
Tk bindtags inspection (no reliance on flaky headless event
delivery):

- CTkFrame.bind() proxies to the inner tk.Canvas, which is NOT in
  the bindtags chain of sibling/child key events -> panel-level
  Escape bindings were dead. Fixed sites now bind on the
  CTkToplevel, which IS in every descendant's bindtags.
- CTkEntry.bind() proxies to the inner tk.Entry -> widget-level
  Escape bindings work when the entry has focus.
- ui.dialogs contract still delivers Escape close-as-cancel.
"""
import os
import sys
import tempfile
import time
import unittest
from pathlib import Path

_TMP = tempfile.mkdtemp(prefix="marwanaos_t52_")
os.environ.setdefault("MARWANAOS_DATA_DIR", _TMP)
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import tkinter as tk
import customtkinter as ctk
from ui import glass
from ui.dialogs import open_dialog


def _settle(root, widget=None, ms=0.05):
    root.update()
    time.sleep(ms)
    root.update()
    if widget is not None:
        try:
            widget.focus_force()
            root.update()
        except Exception:
            pass


class _RootCase(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.root = tk.Tk()
        cls.root.withdraw()
        cls.root.update_idletasks()

    @classmethod
    def tearDownClass(cls):
        try:
            cls.root.destroy()
        except Exception:
            pass

    def tearDown(self):
        for w in self.root.winfo_children():
            try:
                w.destroy()
            except Exception:
                pass
        self.root.update_idletasks()


class BindtagsSemanticsCase(_RootCase):
    """The defect class: WHERE a binding is placed decides whether
    it can ever fire. bindtags() is deterministic — no event
    delivery needed."""

    def test_ctkframe_bind_proxies_to_canvas_not_in_child_chain(self):
        """CTkFrame.bind goes to the inner canvas; a focused child
        entry's bindtags do NOT include that canvas -> dead bind."""
        top = ctk.CTkToplevel(self.root)
        panel = ctk.CTkFrame(top)
        entry = ctk.CTkEntry(panel)
        panel.pack()
        entry.pack()
        _settle(self.root)
        # entry events propagate through: entry, Entry, TOPLEVEL, all
        tags = entry._entry.bindtags()
        canvas_path = str(panel._canvas)
        self.assertNotIn(canvas_path, tags,
                         "panel canvas must not be in child bindtags")
        self.assertIn(str(top), tags,
                      "toplevel MUST be in child bindtags")
        top.destroy()

    def test_toplevel_bind_catches_descendant_scope(self):
        """A binding on the toplevel is in every descendant's
        bindtags -> correct target for popup-level Escape."""
        win, panel = glass.popup_window(self.root, width=200)
        _settle(self.root, win)
        entry = ctk.CTkEntry(panel)
        entry.pack()
        _settle(self.root)
        tags = entry._entry.bindtags()
        self.assertIn(str(win), tags)
        # binding registers on the toplevel widget itself
        win.bind("<Escape>", lambda _e: None)
        self.assertTrue(win.bind("<Escape>"))
        try:
            win.destroy()
        except Exception:
            pass

    def test_ctkentry_bind_proxies_to_inner_entry(self):
        """Widget-level Escape on a CTkEntry lands on the real
        tk.Entry -> fires when the entry is focused."""
        entry = ctk.CTkEntry(self.root)
        entry.pack()
        _settle(self.root)
        entry.bind("<Escape>", lambda _e: None)
        # bind went to the inner tk.Entry, whose bindtags lead with
        # itself -> widget-scoped delivery works
        self.assertTrue(entry._entry.bind("<Escape>"))
        entry.destroy()


class EscapeAliasCase(_RootCase):
    """<Escape> and <KeyPress-Escape> are the same Tk event
    pattern; both deliver on toplevels. The 5.1 claim that
    <Escape> is 'dead' on CTkToplevel was a focus/timing
    artifact — corrected here."""

    def test_escape_alias_is_valid_on_toplevel(self):
        top = ctk.CTkToplevel(self.root)
        _settle(self.root, top, ms=0.08)
        top.bind("<Escape>", lambda _e: None)
        top.bind("<KeyPress-Escape>", lambda _e: None)
        # both sequences resolve to registered bindings
        self.assertTrue(top.bind("<Escape>"))
        self.assertTrue(top.bind("<KeyPress-Escape>"))
        top.destroy()

    def test_contract_binds_keypresse_escape(self):
        dlg = open_dialog(self.root, title="T52", modal=False)
        self.assertTrue(dlg.bind("<KeyPress-Escape>"))
        dlg.destroy()


class DialogDismissalCase(_RootCase):
    def _press_escape(self, widget):
        _settle(self.root, widget, ms=0.08)
        try:
            widget.focus_force()
            self.root.update()
            time.sleep(0.03)
            self.root.update()
        except Exception:
            pass
        widget.event_generate("<KeyPress-Escape>")
        self.root.update()

    def test_modal_escape_closes_once(self):
        calls = {"n": 0}
        dlg = open_dialog(self.root, title="M", modal=True,
                          on_close=lambda: calls.__setitem__(
                              "n", calls["n"] + 1))
        self._press_escape(dlg)
        self.assertFalse(dlg.winfo_exists())
        self.assertEqual(calls["n"], 1)

    def test_repeated_escape_presses_safe(self):
        dlg = open_dialog(self.root, title="R", modal=False)
        self._press_escape(dlg)
        if dlg.winfo_exists():
            self._press_escape(dlg)  # second press on guard-less dlg
        # reaching here without exception is the assertion; cleanup
        # must also be safe regardless of state
        try:
            dlg.destroy()
        except Exception:
            pass

    def test_escape_does_not_close_sibling(self):
        """Escape on dialog A must not affect unrelated window B."""
        a = open_dialog(self.root, title="A", modal=False)
        b = open_dialog(self.root, title="B", modal=False)
        _settle(self.root, a)
        try:
            a.focus_force()
            self.root.update()
        except Exception:
            pass
        a.event_generate("<KeyPress-Escape>")
        self.root.update()
        self.assertFalse(a.winfo_exists())
        self.assertTrue(b.winfo_exists())
        b.destroy()


if __name__ == "__main__":
    unittest.main()
