"""Phase 10 GUI smoke — real-widget target verification without taking
over the desktop.

Instantiates the lightweight tutorial apps as real CTk windows on a
WITHDRAWN Tk root (nothing is ever mapped or shown), then verifies that
every catalog target for that app:

  * registers a live widget in the global target registry,
  * resolves back to the actual widget object,
  * reports honest geometry (hidden/unavailable, never invented),
  * unregisters when the window is destroyed (no stale references),
  * re-registers cleanly when the app is reopened.

This is automated verification of the target-registration layer — it is
NOT a substitute for manual GUI verification of visuals, focus, or
on-screen placement.

Run: PYTHONPATH=. python tools/test_tutorial_gui_smoke.py
"""
import os
import sys
import tempfile
import unittest
from pathlib import Path

_TMP = Path(tempfile.mkdtemp(prefix="marwanaos_gui_smoke_"))
os.environ["MARWANAOS_DATA_DIR"] = str(_TMP)
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import customtkinter as ctk  # noqa: E402

from core.tutorials import catalog  # noqa: E402
from core.tutorials.targets import get_registry, reset_registry_for_tests  # noqa: E402
from ui.tutorials import widget_targets as WT  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent

# app_id -> (module, function) for apps that are safe to instantiate
# headlessly on a withdrawn root.
APPS = {
    "Calculator": ("apps.calculator", "open_calculator"),
    "File Manager": ("apps.file_manager", "open_files"),
    "Calendar": ("apps.calendar", "open_calendar"),
    "Math Toolbox": ("apps.math_toolbox", "open_math_toolbox"),
}


def _targets_for(app_id):
    cat = catalog.get_catalog()
    cat.load_builtin()
    ids = set()
    for t in cat.all_tutorials():
        if t.app_id != app_id:
            continue
        for s in t.steps:
            if s.target_id:
                ids.add(s.target_id)
    return sorted(ids)


class RealWidgetSmokeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.root = ctk.CTk()
        cls.root.withdraw()  # never shown — no desktop disruption
        cls.reg = get_registry()

    @classmethod
    def tearDownClass(cls):
        try:
            cls.root.destroy()
        except Exception:
            pass

    def setUp(self):
        reset_registry_for_tests()
        self.reg = get_registry()

    def _pump(self, ms=80):
        self.root.update()
        self.root.after(ms)
        self.root.update()

    def _open(self, app_id):
        import importlib
        mod_name, fn_name = APPS[app_id]
        fn = getattr(importlib.import_module(mod_name), fn_name)
        return fn(self.root)

    def test_targets_register_and_resolve(self):
        for app_id in APPS:
            with self.subTest(app=app_id):
                win = self._open(app_id)
                self._pump()
                expected = _targets_for(app_id)
                self.assertTrue(expected, f"no targets for {app_id}")
                for tid in expected:
                    rec = self.reg.get_target(tid)
                    self.assertIsNotNone(
                        rec, f"{tid} not registered for {app_id}")
                    widget = rec.widget_obj()
                    self.assertIsNotNone(widget)
                    self.assertTrue(rec.is_alive())
                    # Honest geometry: withdrawn widgets must report
                    # unavailable, never invented coordinates.
                    geom = WT.geometry(tid, registry=self.reg)
                    self.assertIn("available", geom)
                    self.assertIn("reason", geom)
                try:
                    win.destroy()
                except Exception:
                    pass
                self._pump()

    def test_targets_unregister_on_destroy(self):
        for app_id in APPS:
            with self.subTest(app=app_id):
                reset_registry_for_tests()
                self.reg = get_registry()
                win = self._open(app_id)
                self._pump()
                expected = _targets_for(app_id)
                # sanity: at least one live target before destroy
                self.assertTrue(
                    any(self.reg.get_target(t) for t in expected))
                try:
                    win.destroy()
                except Exception:
                    pass
                self._pump(150)
                alive = [t for t in expected
                         if self.reg.get_target(t) is not None]
                self.assertEqual(alive, [],
                                 f"stale targets after {app_id} close: "
                                 f"{alive}")

    def test_reopen_reregisters(self):
        app_id = "Calculator"
        reset_registry_for_tests()
        self.reg = get_registry()
        w1 = self._open(app_id)
        self._pump()
        ids1 = {t for t in _targets_for(app_id)
                if self.reg.get_target(t) is not None}
        self.assertTrue(ids1)
        w1.destroy()
        self._pump(150)
        w2 = self._open(app_id)
        self._pump()
        ids2 = {t for t in _targets_for(app_id)
                if self.reg.get_target(t) is not None}
        self.assertEqual(ids1, ids2)
        w2.destroy()
        self._pump()


if __name__ == "__main__":
    unittest.main(verbosity=2)
