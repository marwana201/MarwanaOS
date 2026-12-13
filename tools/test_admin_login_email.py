"""Regression test: Administrator Sign-In email field must not mask input.

Bug: ``_render_admin_login`` passed ``show=False`` for the email entry.
Tkinter forwards Python ``False`` to Tcl as the string ``"0"``, so the
Entry's ``show`` option became ``"0"`` and every typed character was
displayed as ``0``. The password field (``show="•"``) was unaffected.

The fix passes ``None`` (unmasked). This test renders the real admin
login view with a minimal fake controller and asserts the ``show``
contract on both fields — no broad exception suppression, no mocks of
the widget under test.
"""

from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import customtkinter as ctk

from ctk_testutil import new_ctk_root
from core.connected import admin_auth
from ui import owner_accounts


def _walk(widget):
    yield widget
    for child in widget.winfo_children():
        yield from _walk(child)


def _inner(entry):
    return getattr(entry, "_entry", entry)


class _FakeController:
    """Minimal stand-in: render() only needs content_area, window and
    the tab re-render hook used after a successful login."""

    def __init__(self, root):
        self.window = root
        self.content_area = ctk.CTkFrame(root, fg_color="transparent")
        self.content_area.pack(fill="both", expand=True)
        self.rerendered = 0

    def _render_current_tab(self):
        self.rerendered += 1


class TestAdminLoginEmailField(unittest.TestCase):
    def setUp(self):
        self.root = new_ctk_root()
        self.root.deiconify()
        try:
            admin_auth.logout()
        except Exception:
            pass

    def tearDown(self):
        try:
            self.root.destroy()
        except Exception:
            pass

    def _pump(self, seconds=0.4):
        import time
        end = time.time() + seconds
        while time.time() < end:
            try:
                self.root.update()
            except Exception:
                pass
            time.sleep(0.02)

    def test_email_entry_is_not_masked(self):
        ctl = _FakeController(self.root)
        owner_accounts.render(ctl)
        self._pump(0.5)

        entries = [w for w in _walk(ctl.content_area)
                   if isinstance(w, ctk.CTkEntry)]
        self.assertEqual(len(entries), 2,
                         "expected email + password entries")

        email, password = entries[0], entries[1]
        # The bug: show=False reached Tcl as "0". Unmasked must be "".
        self.assertEqual(_inner(email).cget("show"), "",
                         "email field must not use the show mask")
        self.assertEqual(_inner(password).cget("show"), "•",
                         "password field must stay masked")

        # Typed content is stored verbatim (display mask never alters
        # the value, but assert the contract end-to-end anyway).
        email.insert(0, "admin@example.com")
        password.insert(0, "s3cret-password")
        self.assertEqual(email.get(), "admin@example.com")
        self.assertEqual(password.get(), "s3cret-password")

    def test_show_option_never_receives_bool(self):
        """Guard the exact regression: no bool may reach the Entry
        ``show`` option anywhere in the admin login view."""
        ctl = _FakeController(self.root)
        owner_accounts.render(ctl)
        self._pump(0.5)
        for w in _walk(ctl.content_area):
            if isinstance(w, ctk.CTkEntry):
                show = _inner(w).cget("show")
                self.assertNotIsInstance(show, bool)
                self.assertIn(show, ("", "•"))


if __name__ == "__main__":
    unittest.main()
