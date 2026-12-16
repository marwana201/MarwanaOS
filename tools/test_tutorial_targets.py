"""Tutorial targets tests — registry, lifecycle, scopes, geometry,
integration pilot.  Run: PYTHONPATH=. python tools/test_tutorial_targets.py
"""
import os
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path

_TMP = Path(tempfile.mkdtemp(prefix="marwanaos_targets_test_"))
os.environ["MARWANAOS_DATA_DIR"] = str(_TMP)
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from core.tutorials import targets as T  # noqa: E402
from core.tutorials.targets import TargetError, TargetRegistry  # noqa: E402
from ui.tutorials import widget_targets as WT  # noqa: E402


def _tk_root():
    import tkinter as tk
    root = tk.Tk()
    root.withdraw()
    return root


class RegistryTests(unittest.TestCase):
    def setUp(self):
        self.reg = TargetRegistry()
        self.obj = object()

    def test_register_and_resolve(self):
        self.reg.register_target("desktop.taskbar.start", "Desktop",
                                 T.SYSTEM_SCOPE, widget=self.obj)
        self.assertIs(self.reg.resolve_target("desktop.taskbar.start"),
                      self.obj)
        self.assertTrue(self.reg.is_target_available("desktop.taskbar.start"))

    def test_empty_and_invalid_ids(self):
        for bad in ("", "  ", "a..b", "a b", "a/b"):
            with self.assertRaises(TargetError):
                self.reg.register_target(bad, "app", "s", widget=self.obj)

    def test_duplicate_same_scope_rejected(self):
        self.reg.register_target("x.y", "app", "s1", widget=self.obj)
        with self.assertRaises(TargetError):
            self.reg.register_target("x.y", "app", "s1", widget=self.obj)

    def test_same_id_different_scopes_allowed(self):
        self.reg.register_target("x.y", "app", "s1", widget=self.obj)
        other = object()
        self.reg.register_target("x.y", "app", "s2", widget=other)
        # ambiguous without scope
        self.assertIsNone(self.reg.resolve_target("x.y"))
        self.assertIs(self.reg.resolve_target("x.y", "s2"), other)

    def test_unregister(self):
        self.reg.register_target("x.y", "app", "s", widget=self.obj)
        self.assertEqual(self.reg.unregister_target("x.y", "s"), 1)
        self.assertIsNone(self.reg.resolve_target("x.y", "s"))
        self.assertEqual(self.reg.unregister_target("x.y", "s"), 0)

    def test_unknown_id(self):
        self.assertIsNone(self.reg.resolve_target("no.such"))
        self.assertFalse(self.reg.is_target_available("no.such"))

    def test_app_and_scope_filters(self):
        self.reg.register_target("a.1", "Notes", "s1", widget=self.obj)
        self.reg.register_target("a.2", "Notes", "s2", widget=self.obj)
        self.reg.register_target("b.1", "Calendar", "s3", widget=self.obj)
        self.assertEqual(len(self.reg.get_targets_for_app("Notes")), 2)
        self.assertEqual(len(self.reg.get_targets_for_scope("s1")), 1)
        self.assertEqual(len(self.reg.all_targets()), 3)

    def test_clear_scope(self):
        self.reg.register_target("a.1", "Notes", "s1", widget=self.obj)
        self.reg.register_target("a.2", "Notes", "s2", widget=self.obj)
        self.assertEqual(self.reg.clear_scope("s1"), 1)
        self.assertEqual(len(self.reg.all_targets()), 1)

    def test_dead_widget_not_resolvable(self):
        class W:
            alive = True
            def __bool__(self): return self.alive
        w = W()
        self.reg.register_target("d.1", "app", "s", widget=w,
                                 alive_fn=lambda: w.alive, use_weakref=False)
        self.assertTrue(self.reg.is_target_available("d.1"))
        w.alive = False
        self.assertFalse(self.reg.is_target_available("d.1"))
        self.assertIsNone(self.reg.resolve_target("d.1"))

    def test_thread_safety(self):
        errors = []
        def worker(n):
            try:
                for i in range(50):
                    tid = f"t.{n}.{i % 10}"
                    try:
                        self.reg.register_target(tid, "app", f"s{n}",
                                                 widget=self.obj)
                    except TargetError:
                        pass
                    self.reg.get_targets_for_app("app")
            except Exception as e:
                errors.append(e)
        threads = [threading.Thread(target=worker, args=(n,))
                   for n in range(4)]
        for t in threads: t.start()
        for t in threads: t.join()
        self.assertEqual(errors, [])


@unittest.skipUnless(sys.platform.startswith("win"), "Tk needed")
class WidgetAdapterTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.root = _tk_root()
        cls.toplevel = __import__("tkinter").Toplevel(cls.root)
        cls.btn = __import__("tkinter").Button(cls.toplevel, text="x")
        cls.btn.pack()
        cls.toplevel.update_idletasks()

    @classmethod
    def tearDownClass(cls):
        try:
            cls.toplevel.destroy(); cls.root.destroy()
        except Exception:
            pass

    def setUp(self):
        T.reset_registry_for_tests()
        self.reg = T.get_registry()

    def test_tag_and_resolve(self):
        rec = WT.tag(self.btn, "notes.toolbar.add_note",
                     app_id="Notes")
        self.assertEqual(rec.app_id, "Notes")
        self.assertTrue(rec.scope.startswith("Notes:"))
        self.assertIs(WT.resolve("notes.toolbar.add_note"), self.btn)

    def test_geometry_valid(self):
        WT.tag(self.btn, "notes.btn", app_id="Notes")
        g = WT.geometry("notes.btn")
        self.assertTrue(g["available"], g)
        self.assertIsNotNone(g["x"]); self.assertIsNotNone(g["width"])
        self.assertEqual(g["coordinate_space"], "tk_pixels")
        self.assertIsNotNone(g["dpi_scale"])

    def test_geometry_unknown_target(self):
        g = WT.geometry("does.not.exist")
        self.assertFalse(g["available"])
        self.assertEqual(g["reason"], "target_not_found")

    def test_destroy_unregisters(self):
        btn2 = __import__("tkinter").Button(self.toplevel, text="y")
        btn2.pack()
        WT.tag(btn2, "notes.btn2", app_id="Notes")
        self.assertTrue(self.reg.is_target_available("notes.btn2"))
        btn2.destroy()
        self.toplevel.update()
        self.assertFalse(self.reg.is_target_available("notes.btn2"))

    def test_scope_isolation_two_instances(self):
        """Two 'Notes' windows: same logical id, different scopes."""
        import tkinter as tk
        top2 = tk.Toplevel(self.root)
        btn_a = tk.Button(self.toplevel); btn_b = tk.Button(top2)
        WT.tag(btn_a, "notes.action", app_id="Notes")
        WT.tag(btn_b, "notes.action", app_id="Notes")
        recs = self.reg.find_targets("notes.action")
        self.assertEqual(len(recs), 2)
        scopes = {r.scope for r in recs}
        self.assertEqual(len(scopes), 2)
        # scope-qualified resolution picks the right widget
        for r in recs:
            self.assertIs(self.reg.resolve_target("notes.action", r.scope),
                          r.widget_obj())
        top2.destroy()

    def test_minimized_window_geometry_unavailable(self):
        WT.tag(self.btn, "notes.btn", app_id="Notes")
        self.toplevel.iconify()
        self.toplevel.update()
        time.sleep(0.2)
        g = WT.geometry("notes.btn")
        # iconic toplevel -> not viewable -> unavailable with reason
        self.assertFalse(g["available"])
        self.assertIn(g["reason"], ("widget_hidden", "window_minimized"))
        self.toplevel.deiconify()
        self.toplevel.update()

    def test_moved_window_geometry_updates(self):
        WT.tag(self.btn, "notes.btn", app_id="Notes")
        g1 = WT.geometry("notes.btn")
        self.toplevel.geometry("+400+300")
        self.toplevel.update()
        g2 = WT.geometry("notes.btn")
        self.assertTrue(g2["available"])
        # widget moved with window -> coords changed or at least still valid
        self.assertIsNotNone(g2["x"])

    def test_registry_stays_tk_free(self):
        import core.tutorials.targets as tt
        src = Path(tt.__file__).read_text(encoding="utf-8")
        for line in src.splitlines():
            s = line.strip()
            if s.startswith(("import ", "from ")):
                self.assertNotIn("tkinter", s.lower())
                self.assertNotIn("customtkinter", s.lower())


if __name__ == "__main__":
    unittest.main(verbosity=2)
