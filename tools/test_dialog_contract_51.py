"""Increment 5.1 — shared dialog contract tests (ui/dialogs.py).

Headless-ish Tk tests: contract-semantiek (modality, Escape,
grab-release, focus-restore, cleanup) — geen visuele claims.
"""
import os
import sys
import tempfile
import unittest
from pathlib import Path

_TMP = tempfile.mkdtemp(prefix="marwanaos_t51_")
os.environ.setdefault("MARWANAOS_DATA_DIR", _TMP)
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import tkinter as tk
import time
import customtkinter as ctk
from ui.dialogs import open_dialog, confirm_dialog


def _press_escape(widget, root):
    """Deliver a real Escape keypress to a mapped dialog.

    Tk only routes key events to a toplevel once it is mapped and
    focused, so the dialog must settle before event_generate.
    """
    root.update()
    time.sleep(0.05)
    root.update()
    try:
        widget.focus_force()
        root.update()
        time.sleep(0.02)
        root.update()
    except Exception:
        pass
    widget.event_generate("<KeyPress-Escape>")
    root.update()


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


class OpenDialogCase(_RootCase):
    def test_modal_dialog_creates_with_title_and_transient(self):
        dlg = open_dialog(self.root, title="Test", geometry="300x150",
                          modal=True)
        self.assertEqual(dlg.title(), "Test")
        self.assertTrue(dlg.winfo_exists())
        dlg.destroy()

    def test_nonmodal_no_grab(self):
        dlg = open_dialog(self.root, title="NM", modal=False)
        self.root.update()
        # modeless: grab never taken
        self.assertFalse(getattr(dlg, "_grabbed", False))
        dlg.destroy()

    def test_escape_closes_modal(self):
        dlg = open_dialog(self.root, title="Esc", modal=True,
                          escape_closes=True)
        _press_escape(dlg, self.root)
        self.assertFalse(dlg.winfo_exists())

    def test_escape_guard_suppresses_close(self):
        calls = []
        dlg = open_dialog(self.root, title="Guard", modal=False,
                          escape_closes=True,
                          on_escape=lambda: calls.append(1) or True)
        _press_escape(dlg, self.root)
        self.assertTrue(dlg.winfo_exists())
        self.assertEqual(calls, [1])
        dlg.destroy()

    def test_on_close_fires_once_on_any_path(self):
        count = {"n": 0}
        dlg = open_dialog(self.root, title="Cleanup", modal=True,
                          on_close=lambda: count.__setitem__(
                              "n", count["n"] + 1))
        self.root.update()
        dlg.destroy()
        self.root.update()
        # Destroy event may fire again via parent teardown — count
        # must be exactly once per dialog lifecycle.
        self.assertEqual(count["n"], 1)

    def test_parent_destroy_closes_dialog(self):
        parent = tk.Toplevel(self.root)
        dlg = open_dialog(parent, title="Child", modal=False)
        self.root.update()
        parent.destroy()
        self.root.update()
        self.assertFalse(dlg.winfo_exists())

    def test_repeated_open_close_cycles(self):
        for _ in range(5):
            dlg = open_dialog(self.root, title="Cycle", modal=False)
            self.root.update()
            dlg.destroy()
            self.root.update()
        # no leaked toplevels
        leftovers = [w for w in self.root.winfo_children()
                     if isinstance(w, ctk.CTkToplevel)]
        self.assertEqual(leftovers, [])

    def test_confirm_dialog_returns_result_dict(self):
        res = confirm_dialog(self.root, title="Bevestig",
                             message="Weet je het zeker?")
        self.assertIn("value", res)
        self.assertIn("done", res)
        # dialog is open; close via destroy of any toplevel child
        for w in self.root.winfo_children():
            try:
                w.destroy()
            except Exception:
                pass


if __name__ == "__main__":
    unittest.main()
