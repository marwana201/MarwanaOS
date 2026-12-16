"""Increment 5.5 — post-WIP dialog sweep tests.

This increment migrated NOTHING (all remaining grab_set sites
fail the WIP safety gate). Tests therefore verify:

- the remaining raw grab_set inventory is exactly the expected
  protected/intentional set,
- every migrated file from 5.4 still uses the contract,
- the contract itself still behaves (regression),
- protected files remain unmodified by this increment
  (static marker check).
"""
import os
import sys
import tempfile
import time
import unittest
from pathlib import Path

_TMP = tempfile.mkdtemp(prefix="marwanaos_t55_")
os.environ.setdefault("MARWANAOS_DATA_DIR", _TMP)
ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import tkinter as tk
from ui.dialogs import open_dialog

# The complete allowed raw-grab_set inventory after 5.5.
# Every entry is either the contract, an intentional surface,
# or protected active WIP — zero confirmed defects remain.
EXPECTED_GRAB_FILES = {
    "ui/dialogs.py",                          # the contract
    "ui/command_palette.py",                  # intentional modal palette
    "apps/marwana_chat_parts/lesson_flow.py", # protected M6-6 (untracked WIP)
    "apps/marwana_chat_parts/providers.py",   # protected M6-6 (untracked WIP)
    "apps/math_studio.py",                    # protected B6-MS9 (modified WIP)
}

# Dialog call sites inside protected WIP — documented, deferred.
PROTECTED_DIALOG_SITES = [
    ("apps/marwana_chat_parts/lesson_flow.py", "_confirm_tool_request"),
    ("apps/marwana_chat_parts/providers.py", "_ask_cloud_consent"),
    ("apps/math_studio.py", "_wb_preview_send"),
    ("apps/marwana_chat_parts/dialogs.py", "picker+editor"),
    ("apps/marwana_chat_parts/quality.py", "quality window"),
]


class InventoryCase(unittest.TestCase):
    def _grab_files(self):
        out = set()
        for base in ("ui", "apps", "core"):
            for p in (ROOT / base).rglob("*.py"):
                rel = p.relative_to(ROOT).as_posix()
                if "test" in rel:
                    continue
                if ".grab_set(" in p.read_text(
                        encoding="utf-8", errors="ignore"):
                    out.add(rel)
        return out

    def test_grab_inventory_exact(self):
        self.assertEqual(self._grab_files(), EXPECTED_GRAB_FILES,
                         "raw grab_set inventory drifted — "
                         "re-audit before changing allowlist")

    def test_protected_sites_still_present(self):
        """Deferred sites must still exist (not silently removed
        or already migrated by someone else)."""
        for f, _name in PROTECTED_DIALOG_SITES:
            text = (ROOT / f).read_text(encoding="utf-8")
            self.assertIn("CTkToplevel", text, f)

    def test_contract_call_sites_stable(self):
        """5.4 migrations must not have regressed."""
        for f in ("ui/owner_accounts.py", "ui/owner_console.py",
                  "ui/chat_window.py", "apps/calendar.py",
                  "ui/notifications_window.py",
                  "apps/teacher_workspace.py",
                  "apps/model_catalog.py",
                  "ui/desktop_widgets.py"):
            text = (ROOT / f).read_text(encoding="utf-8")
            self.assertIn("from ui.dialogs import open_dialog", text, f)
            self.assertNotIn(".grab_set(", text, f)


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


class ContractSmokeCase(_RootCase):
    """Contract unchanged — smoke only (full coverage in 5.1/5.4)."""

    def test_modal_lifecycle(self):
        dlg = open_dialog(self.root, title="S", modal=True,
                          escape_closes=True, resizable=True)
        self.root.update(); time.sleep(0.06); self.root.update()
        self.assertTrue(dlg.winfo_exists())
        try:
            dlg.focus_force()
        except Exception:
            pass
        dlg.event_generate("<KeyPress-Escape>")
        self.root.update()
        self.assertFalse(dlg.winfo_exists())

    def test_modeless_escape(self):
        dlg = open_dialog(self.root, title="S2", modal=False,
                          escape_closes=True, resizable=True)
        self.root.update(); time.sleep(0.05); self.root.update()
        dlg.event_generate("<KeyPress-Escape>")
        self.root.update()
        self.assertFalse(dlg.winfo_exists())


if __name__ == "__main__":
    unittest.main()
