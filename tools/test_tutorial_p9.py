"""Phase 9 tests — hardening, transient-target lifecycle, catalog audit,
remaining-app additions (Calendar, Math Toolbox).

Run: PYTHONPATH=. python tools/test_tutorial_p9.py
"""
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path

_TMP = Path(tempfile.mkdtemp(prefix="marwanaos_p9_test_"))
os.environ["MARWANAOS_DATA_DIR"] = str(_TMP)
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from core.tutorials import catalog, capabilities  # noqa: E402
from core.tutorials.targets import get_registry, reset_registry_for_tests  # noqa: E402
from ui.tutorials import widget_targets as WT  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent


def _catalog():
    cat = catalog.get_catalog()
    cat.load_builtin()
    return cat


class CatalogAuditTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.cat = _catalog()
        cls.by_id = {t.tutorial_id: t for t in cls.cat.all_tutorials()}

    def test_twelve_tutorials(self):
        self.assertEqual(len(self.by_id), 12)
        for tid in ("desktop.basics", "taskbar.basics",
                    "start_menu.basics", "command_palette.basics",
                    "windows.basics", "settings.basics",
                    "file_manager.basics", "calendar.basics",
                    "notes.basics", "calculator.basics",
                    "math_toolbox.basics", "whiteboard.basics"):
            self.assertIn(tid, self.by_id)

    def test_all_validate_and_unique(self):
        ids = [t.tutorial_id for t in self.cat.all_tutorials()]
        self.assertEqual(len(ids), len(set(ids)))
        for t in self.cat.all_tutorials():
            with self.subTest(tutorial=t.tutorial_id):
                t.validate()
        self.assertEqual(self.cat.validate(), [])

    def test_new_app_ids(self):
        self.assertEqual(self.by_id["calendar.basics"].app_id, "Calendar")
        self.assertEqual(self.by_id["math_toolbox.basics"].app_id,
                         "Math Toolbox")

    def test_no_hidden_or_internal_apps(self):
        hidden = {"AHK Center", "MarwanaCraft", "Owner Console"}
        for t in self.cat.all_tutorials():
            self.assertNotIn(t.app_id, hidden)

    def test_whiteboard_still_targetless_and_gated(self):
        t = self.by_id["whiteboard.basics"]
        self.assertIn("whiteboard", t.availability)
        self.assertTrue(all(s.target_id is None for s in t.steps))

    def test_tour_contents(self):
        full = self.cat.tour("full")
        short = self.cat.tour("short")
        self.assertEqual(len(full.tutorial_ids), 12)
        self.assertEqual(len(short.tutorial_ids), 5)
        self.assertLess(len(short.tutorial_ids), len(full.tutorial_ids))
        self.assertTrue(set(short.tutorial_ids)
                        <= set(full.tutorial_ids))
        ids = set(self.by_id)
        self.assertTrue(set(full.tutorial_ids) <= ids)
        # ordering: desktop first, whiteboard last
        self.assertEqual(full.tutorial_ids[0], "desktop.basics")
        self.assertEqual(full.tutorial_ids[-1], "whiteboard.basics")


class TransientLifecycleTests(unittest.TestCase):
    """Real-Tk check: transient widgets register, die with their window,
    leave no stale record, and can be re-registered cleanly."""

    @classmethod
    def setUpClass(cls):
        import tkinter as tk
        cls.root = tk.Tk()
        cls.root.withdraw()

    @classmethod
    def tearDownClass(cls):
        cls.root.destroy()

    def setUp(self):
        reset_registry_for_tests()
        self.reg = get_registry()

    def test_register_destroy_reregister(self):
        import tkinter as tk
        frame = tk.Frame(self.root)
        frame.pack()
        self.root.update_idletasks()
        WT.tag(frame, "desktop.start_menu", app_id="Desktop",
               registry=self.reg)
        self.assertTrue(self.reg.is_target_available(
            "desktop.start_menu"))
        frame.destroy()
        self.root.update_idletasks()
        # Destroyed widget -> not resolvable, no stale live record.
        self.assertFalse(self.reg.is_target_available(
            "desktop.start_menu"))
        # Reopen: same id registers cleanly (dead record self-heals).
        frame2 = tk.Frame(self.root)
        frame2.pack()
        self.root.update_idletasks()
        WT.tag(frame2, "desktop.start_menu", app_id="Desktop",
               registry=self.reg)
        self.assertIs(self.reg.resolve_target("desktop.start_menu"),
                      frame2)
        frame2.destroy()

    def test_duplicate_live_target_rejected(self):
        import tkinter as tk
        f1 = tk.Frame(self.root)
        f2 = tk.Frame(self.root)
        WT.tag(f1, "desktop.dup", app_id="Desktop", registry=self.reg)
        from core.tutorials.targets import TargetError
        with self.assertRaises(TargetError):
            WT.tag(f2, "desktop.dup", app_id="Desktop", registry=self.reg)
        f1.destroy()
        f2.destroy()

    def test_geometry_unavailable_when_hidden(self):
        import tkinter as tk
        frame = tk.Frame(self.root)
        WT.tag(frame, "desktop.hidden", app_id="Desktop",
               registry=self.reg)
        geom = WT.geometry("desktop.hidden", registry=self.reg)
        self.assertFalse(geom["available"])
        self.assertIn("reason", geom)
        frame.destroy()


class CapabilitiesP9Tests(unittest.TestCase):
    def test_shell_and_registry_apps(self):
        caps = capabilities.Capabilities(app_available=lambda a: True)
        cat = _catalog()
        # Desktop always available even when app probe says False.
        caps2 = capabilities.Capabilities(app_available=lambda a: False)
        self.assertTrue(caps2.tutorial_available(
            cat.tutorial("desktop.basics")))
        # Real apps pass through the probe.
        self.assertTrue(caps.tutorial_available(
            cat.tutorial("calendar.basics")))
        self.assertTrue(caps.tutorial_available(
            cat.tutorial("math_toolbox.basics")))


class LocaleParityP9Tests(unittest.TestCase):
    def test_new_keys_both_locales(self):
        en = json.loads((ROOT / "locales/en.json").read_text("utf-8"))
        nl = json.loads((ROOT / "locales/nl.json").read_text("utf-8"))
        missing = []
        for t in _catalog().all_tutorials():
            for key in (t.title_key, t.body_key):
                if key not in en or key not in nl:
                    missing.append(key)
            for s in t.steps:
                for key in (s.title_key, s.body_key):
                    if key not in en or key not in nl:
                        missing.append(key)
        self.assertEqual(missing, [])


class TargetTagPresenceP9Tests(unittest.TestCase):
    SOURCES = {
        "Calendar": [ROOT / "apps/calendar.py"],
        "Math Toolbox": [ROOT / "apps/math_toolbox.py"],
    }

    def test_targets_tagged(self):
        for t in _catalog().all_tutorials():
            srcs = self.SOURCES.get(t.app_id)
            if not srcs:
                continue
            text = "".join(p.read_text("utf-8") for p in srcs)
            for s in t.steps:
                if s.target_id:
                    self.assertIn(f'"{s.target_id}"', text,
                                  f"{s.target_id} not tagged")


if __name__ == "__main__":
    unittest.main(verbosity=2)
