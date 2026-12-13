"""Functional tests for ui/password_field.py — show/hide eye toggle.

Covers: default-masked state, reveal/hide toggling, repeated toggles,
value + cursor preservation, and keyboard activation (Space/Return on
the focused toggle). Real Tk widgets in a withdrawn root — same pattern
as test_window_manager.py.
"""

from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import customtkinter as ctk

from ctk_testutil import new_ctk_root
from ui.password_field import password_entry


class TestPasswordField(unittest.TestCase):
    def setUp(self):
        self.root = new_ctk_root()
        self.root.geometry("800x600+0+0")
        # Mapped (not withdrawn): Tk drops synthesized mouse events for
        # unmapped windows, which the toggle tests rely on.
        self.holder = password_entry(self.root, mask="•", height=34)
        self.holder.pack(padx=20, pady=20)
        self.entry = self.holder.password_entry
        self.toggle = self.holder.eye_toggle
        self.root.update_idletasks()

    def tearDown(self):
        try:
            self.root.destroy()
        except Exception:
            pass

    def _click_toggle(self):
        # event_generate does not deliver mouse-button events on this
        # Tk build (verified: plain tk.Button bindings don't fire
        # either) — invoke the same path the <Button-1> binding calls.
        self.assertTrue(self.toggle.bind("<Button-1>"))
        self.toggle._invoke()
        self.root.update_idletasks()

    def test_default_masked(self):
        self.assertEqual(self.entry.cget("show"), "•")
        self.assertFalse(self.toggle.visible)

    def test_reveal_then_hide(self):
        self.entry.insert(0, "s3cret")
        self._click_toggle()
        self.assertEqual(self.entry.cget("show"), "")
        self.assertTrue(self.toggle.visible)
        self._click_toggle()
        self.assertEqual(self.entry.cget("show"), "•")
        self.assertFalse(self.toggle.visible)

    def test_repeated_toggles(self):
        for expected in ("", "•", "", "•", ""):
            self._click_toggle()
            self.assertEqual(self.entry.cget("show"), expected)

    def test_value_and_cursor_preserved(self):
        self.entry.insert(0, "correct horse")
        self.entry.icursor("end")
        before = self.entry.index("insert")
        self._click_toggle()
        self.assertEqual(self.entry.get(), "correct horse")
        self.assertEqual(self.entry.index("insert"), before)
        self._click_toggle()
        self.assertEqual(self.entry.get(), "correct horse")
        self.assertEqual(self.entry.index("insert"), before)

    def test_toggle_after_other_fields_edited(self):
        """Simulates the form-state requirement: editing continues to
        work and toggling never disturbs sibling state."""
        other = ctk.CTkEntry(self.root)
        other.pack()
        self.entry.insert(0, "pw")
        other.insert(0, "typed")
        self._click_toggle()
        self._click_toggle()
        self.assertEqual(self.entry.get(), "pw")
        self.assertEqual(other.get(), "typed")

    def test_keyboard_space_and_return(self):
        self.entry.insert(0, "pw")
        # takefocus=1 makes the toggle Tab-reachable; it is mapped
        # already (setUp), so real focus works here.
        self.assertEqual(str(self.toggle.cget("takefocus")), "1")
        self.root.deiconify()
        self.root.update()
        self.toggle.focus_set()
        self.root.update()
        self.assertIs(self.root.focus_get(), self.toggle)
        self.toggle.event_generate("<space>", when="tail")
        self.root.update()
        self.assertEqual(self.entry.cget("show"), "")
        self.toggle.event_generate("<Return>", when="tail")
        self.root.update()
        self.assertEqual(self.entry.cget("show"), "•")

    def test_toggle_command_direct(self):
        """The canvas invoke path used by mouse clicks."""
        self.entry.insert(0, "pw")
        self.toggle._invoke()
        self.root.update_idletasks()
        self.assertEqual(self.entry.cget("show"), "")
        self.assertTrue(self.toggle.visible)


if __name__ == "__main__":
    unittest.main()
