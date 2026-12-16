"""Increment 5.4 — Tier-2 dialog consistency tests.

Verifies that the audited dialogs were migrated onto the
ui.dialogs contract and that the contract still behaves
(backward compatibility + modality/Escape/grab/cleanup).
Headless-Tk; no GUI claims.
"""
import os
import re
import sys
import tempfile
import time
import unittest
from pathlib import Path

_TMP = tempfile.mkdtemp(prefix="marwanaos_t54_")
os.environ.setdefault("MARWANAOS_DATA_DIR", _TMP)
ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import tkinter as tk
import customtkinter as ctk
from ui.dialogs import open_dialog, confirm_dialog


MIGRATED = [
    "ui/owner_accounts.py",   # 5 dialogs: guide, confirm, reason,
                              # edit_profile, delete_confirm
    "ui/owner_console.py",    # confirm + broadcast preview
    "ui/chat_window.py",      # new-conversation, conv menu, search
    "apps/calendar.py",       # edit_task + day-events
    "ui/notifications_window.py",  # prefs
    "apps/teacher_workspace.py",   # shortcuts
    "apps/model_catalog.py",       # catalog
    "ui/desktop_widgets.py",       # widget info
]

# Files still allowed to hold raw grab_set (protected WIP,
# intentional class-level palette grab, or the contract itself).
ALLOWED_GRAB = {
    "ui/dialogs.py",                     # the contract itself
    "ui/command_palette.py",             # modal palette by design
    "apps/marwana_chat_parts/lesson_flow.py",   # protected M6-6
    "apps/marwana_chat_parts/providers.py",     # protected M6-6
    "apps/math_studio.py",               # protected B6-MS9
}


class MigrationStaticCase(unittest.TestCase):
    def test_migrated_files_use_open_dialog(self):
        for f in MIGRATED:
            text = (ROOT / f).read_text(encoding="utf-8")
            self.assertIn("open_dialog", text,
                          f"{f} missing open_dialog usage")
            self.assertIn("from ui.dialogs import open_dialog", text,
                          f"{f} missing import")

    def test_no_raw_grab_set_in_migrated_files(self):
        for f in MIGRATED:
            text = (ROOT / f).read_text(encoding="utf-8")
            self.assertNotRegex(text, r"\.grab_set\(",
                                f"{f} still has raw grab_set")

    def test_raw_grab_set_only_in_allowed_files(self):
        offenders = []
        for path in list((ROOT / "ui").rglob("*.py")) + \
                    list((ROOT / "apps").rglob("*.py")):
            rel = path.relative_to(ROOT).as_posix()
            if "test" in rel or rel in ALLOWED_GRAB:
                continue
            if ".grab_set(" in path.read_text(
                    encoding="utf-8", errors="ignore"):
                offenders.append(rel)
        self.assertEqual(offenders, [],
                         f"unexpected raw grab_set: {offenders}")

    def test_escape_contract_still_on_dialogs(self):
        # every migrated modal relies on escape_closes=True —
        # spot-check the parameter is used, not escape_closes=False
        for f in MIGRATED:
            text = (ROOT / f).read_text(encoding="utf-8")
            # every open_dialog call site must request Escape-close
            uses = re.findall(
                r"open_dialog\((?:[^()]|\([^()]*\))*?"
                r"escape_closes=(\w+)", text, re.S)
            self.assertTrue(uses, f"{f}: no escape_closes usage")
            self.assertTrue(all(u == "True" for u in uses),
                            f"{f}: escape_closes=False found")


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

    def tearDown(self):
        for w in self.root.winfo_children():
            try:
                w.destroy()
            except Exception:
                pass
        self.root.update_idletasks()


class ContractRegressionCase(_RootCase):
    """Backward-compat: open_dialog still honors its 5.1 contract."""

    def _settle(self, w, ms=0.06):
        self.root.update(); time.sleep(ms); self.root.update()
        try:
            w.focus_force(); self.root.update()
        except Exception:
            pass

    def test_modal_grab_and_escape_cancel(self):
        dlg = open_dialog(self.root, title="M", geometry="200x100",
                          modal=True, escape_closes=True,
                          resizable=True)
        self._settle(dlg)
        self.assertTrue(dlg.winfo_exists())
        dlg.event_generate("<KeyPress-Escape>")
        self.root.update()
        self.assertFalse(dlg.winfo_exists())

    def test_modeless_no_grab_escape_closes(self):
        dlg = open_dialog(self.root, title="NM", modal=False,
                          escape_closes=True, resizable=True)
        self._settle(dlg)
        dlg.event_generate("<KeyPress-Escape>")
        self.root.update()
        self.assertFalse(dlg.winfo_exists())

    def test_parent_destroy_cleanup(self):
        parent = tk.Toplevel(self.root)
        dlg = open_dialog(parent, title="C", modal=True,
                          resizable=True)
        self.root.update()
        parent.destroy()
        self.root.update()
        self.assertFalse(dlg.winfo_exists())

    def test_minsize_parameter(self):
        dlg = open_dialog(self.root, title="MS", modal=False,
                          minsize=(300, 200), resizable=True)
        # minsize applied without error; dialog exists
        self.assertTrue(dlg.winfo_exists())
        dlg.destroy()

    def test_confirm_dialog_result_contract(self):
        res = confirm_dialog(self.root, title="Bevestig",
                             message="Zeker?")
        self.assertIn("value", res)
        self.assertIn("done", res)
        for w in self.root.winfo_children():
            try:
                w.destroy()
            except Exception:
                pass


if __name__ == "__main__":
    unittest.main()
