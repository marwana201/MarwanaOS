"""Manual-acceptance defect regression — GuidePanel close wiring and
app-availability probes.

Covers the two defects reported during Phase-10 manual acceptance:

  1. ``GuidePanel.__init__`` crashed with
     ``AttributeError: 'GuidePanel' object has no attribute '_exit'`` —
     the WM_DELETE_WINDOW protocol was bound to ``self._exit`` before
     that attribute existed (it is the Exit *button*; the handler is
     ``_exit_click``).
  2. ``notes.basics`` (and every app-bound tutorial) reported
     ``unavailable`` because ``capabilities._default_app_available``
     imported a nonexistent ``core.app_lifecycle`` module and called a
     nonexistent ``registry.get()``.

Run: PYTHONPATH=. python tools/test_tutorial_guide_panel_fix.py
"""
import os
import sys
import tempfile
import unittest
from pathlib import Path

_TMP = Path(tempfile.mkdtemp(prefix="marwanaos_panel_fix_"))
os.environ["MARWANAOS_DATA_DIR"] = str(_TMP)
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import customtkinter as ctk  # noqa: E402

from core.app_registry import AppRegistry  # noqa: E402
from core import app_lifecycle  # noqa: E402
from core.tutorials import (catalog, capabilities, coordinator, engine as E,  # noqa: E402
                            models, progress)
from core.tutorials.targets import TargetRegistry, reset_registry_for_tests  # noqa: E402
from ui.tutorials.guide_panel import GuidePanel  # noqa: E402


def _reset():
    import shutil
    if _TMP.exists():
        shutil.rmtree(_TMP, ignore_errors=True)
    _TMP.mkdir(parents=True, exist_ok=True)
    (_TMP / "data").mkdir(exist_ok=True)
    (_TMP / "logs").mkdir(exist_ok=True)
    catalog.reset_catalog_for_tests()
    reset_registry_for_tests()
    app_lifecycle.register_app_instance(None)


def _step(sid):
    return models.TutorialStep(sid, f"{sid}.t", f"{sid}.b", action="read")


def _tut(tid="demo.tut", steps=None):
    return models.TutorialDefinition(
        tutorial_id=tid, app_id="Demo", category="basics",
        title_key="t.t", body_key="t.b",
        steps=steps or (_step("s1"), _step("s2"), _step("s3")))


class _FakeShell:
    """Duck-typed stand-in for the MarwanaOS shell — only needs to
    expose ``.registry`` for the availability probe."""

    def __init__(self):
        self.registry = AppRegistry(self)


class GuidePanelTests(unittest.TestCase):
    """Real CTk widgets on a withdrawn root — nothing is mapped."""

    @classmethod
    def setUpClass(cls):
        cls.root = ctk.CTk()
        cls.root.withdraw()

    @classmethod
    def tearDownClass(cls):
        try:
            cls.root.destroy()
        except Exception:
            pass

    def setUp(self):
        _reset()
        self.cat = catalog.TutorialCatalog()
        self.cat.register_tutorial(_tut())
        self.eng = E.TutorialEngine(
            catalog=self.cat, registry=TargetRegistry(),
            capabilities=capabilities.Capabilities(
                app_available=lambda a: True))
        self.panels = []

    def tearDown(self):
        for p in self.panels:
            try:
                p.close()
            except Exception:
                pass
        self.panels.clear()

    def _panel(self):
        p = GuidePanel(self.eng, parent=self.root)
        self.panels.append(p)
        return p

    def _pump(self, ms=60):
        self.root.update()
        self.root.after(ms)
        self.root.update()

    # -- construction (the reported crash) -------------------------------
    def test_panel_constructs_and_binds_real_handler(self):
        self.eng.start_tutorial("demo.tut")
        panel = self._panel()  # raised AttributeError before the fix
        self._pump()
        # The protocol must be wired to a callable that performs the
        # exit lifecycle — not the Exit button widget.
        self.assertTrue(panel._win.winfo_exists())
        self.assertTrue(callable(panel._exit_click))
        self.assertTrue(panel._exit.cget("text"))  # Exit button exists

    # -- window close == exit button == engine cancel --------------------
    def test_window_close_cancels_engine_and_closes(self):
        self.eng.start_tutorial("demo.tut")
        panel = self._panel()
        self._pump()
        self.assertEqual(self.eng.state, E.ST_RUNNING)
        # Invoke the registered WM_DELETE_WINDOW handler.
        handler = panel._win.protocol("WM_DELETE_WINDOW")
        self.assertTrue(handler)
        panel._win.tk.call(handler)
        self._pump()
        self.assertEqual(self.eng.state, E.ST_CANCELLED)
        self.assertIsNone(self.eng.get_session())
        self.assertFalse(panel._win.winfo_exists())

    def test_exit_button_cancels_engine_and_closes(self):
        self.eng.start_tutorial("demo.tut")
        panel = self._panel()
        self._pump()
        panel._exit.invoke()
        self._pump()
        self.assertEqual(self.eng.state, E.ST_CANCELLED)
        self.assertIsNone(self.eng.get_session())
        self.assertFalse(panel._win.winfo_exists())

    def test_cancel_preserves_progress_semantics(self):
        self.eng.start_tutorial("demo.tut")
        self.eng.next_step()
        panel = self._panel()
        panel._exit_click()
        self._pump()
        # Cancellation marks the tutorial skipped (completed steps kept);
        # a later start begins fresh rather than resuming mid-flow.
        rec = progress.get_tutorial_progress("demo.tut")
        self.assertEqual(rec.get("status"), progress.ST_SKIPPED)
        s = self.eng.start_tutorial("demo.tut")
        self.assertIsNotNone(s)
        self.assertEqual(s.step_index, 0)

    # -- repeated close / cleanup safety ---------------------------------
    def test_repeated_close_is_safe(self):
        self.eng.start_tutorial("demo.tut")
        panel = self._panel()
        panel._exit_click()
        panel._exit_click()   # engine already cancelled; must not raise
        panel.close()
        panel.close()         # window already destroyed; must not raise
        self._pump()
        self.assertEqual(self.eng.state, E.ST_CANCELLED)

    def test_close_without_session_is_safe(self):
        panel = self._panel()  # engine IDLE — no tutorial running
        panel._exit_click()
        panel.close()
        self._pump()
        self.assertEqual(self.eng.state, E.ST_IDLE)

    # -- pause/resume interruption ----------------------------------------
    def test_pause_resume_then_cancel(self):
        self.eng.start_tutorial("demo.tut")
        self.eng.next_step()
        self.assertTrue(self.eng.pause_tutorial())
        self.assertEqual(self.eng.state, E.ST_PAUSED)
        self.assertTrue(self.eng.resume_tutorial())
        self.assertEqual(self.eng.state, E.ST_RUNNING)
        self.assertEqual(self.eng.get_session().step_index, 1)
        self.eng.cancel_tutorial()
        self.assertEqual(self.eng.state, E.ST_CANCELLED)

    # -- tour interruption -------------------------------------------------
    def test_tour_interrupt_and_restart(self):
        cat = catalog.get_catalog()
        cat.load_builtin()
        caps = capabilities.Capabilities(app_available=lambda a: True,
                                         current_version="1.0.0")
        eng = E.TutorialEngine(catalog=cat, registry=TargetRegistry(),
                               capabilities=caps)
        result = coordinator.start_tour("short", engine=eng)
        self.assertTrue(result.get("started"), result)
        self.assertIsNotNone(eng.get_session())
        first_tid = eng.get_session().tutorial_id
        # Interrupt via the same lifecycle the panel's Exit uses.
        eng.cancel_tutorial()
        self.assertEqual(eng.state, E.ST_CANCELLED)
        # Restarting the tour re-queues and starts the first tutorial.
        result2 = coordinator.start_tour("short", engine=eng)
        self.assertTrue(result2.get("started"), result2)
        self.assertIsNotNone(eng.get_session())
        self.assertEqual(eng.get_session().tutorial_id, first_tid)


class AppAvailabilityTests(unittest.TestCase):
    """The ``notes.basics unavailable`` defect: the default app probe
    must resolve the live shell registry — not import phantom modules."""

    def setUp(self):
        _reset()

    def test_default_probe_resolves_live_registry(self):
        shell = _FakeShell()
        app_lifecycle.register_app_instance(shell)
        try:
            caps = capabilities.Capabilities(current_version="1.0.0")
            self.assertTrue(caps.app_available("Notes"))
            self.assertTrue(caps.app_available("Desktop"))  # shell id
            # Hidden apps are not 'available' for tutorials.
            self.assertFalse(caps.app_available("AHK Center"))
            self.assertFalse(caps.app_available("MarwanaCraft"))
            # Unknown ids and auth-gated apps stay unavailable.
            self.assertFalse(caps.app_available("No Such App"))
            self.assertFalse(caps.app_available("Chat"))
        finally:
            app_lifecycle.register_app_instance(None)

    def test_no_shell_means_unavailable(self):
        caps = capabilities.Capabilities(current_version="1.0.0")
        self.assertFalse(caps.app_available("Notes"))

    def test_notes_available_in_catalog_and_engine(self):
        shell = _FakeShell()
        app_lifecycle.register_app_instance(shell)
        try:
            cat = catalog.get_catalog()
            cat.load_builtin()
            caps = capabilities.Capabilities(current_version="1.0.0")
            available = {t.tutorial_id for t in cat.available_tutorials(
                is_available=lambda t: caps.tutorial_available(t),
                current_version="1.0.0")}
            self.assertIn("notes.basics", available)
            eng = E.TutorialEngine(catalog=cat, registry=TargetRegistry(),
                                   capabilities=caps)
            session = eng.start_tutorial("notes.basics")
            self.assertIsNotNone(session)
            self.assertEqual(eng.get_session().tutorial_id, "notes.basics")
        finally:
            app_lifecycle.register_app_instance(None)
            eng.cancel_tutorial()

    def test_settings_style_startup_path(self):
        """Mirrors apps/settings._start_tutorial: engine start -> panel."""
        shell = _FakeShell()
        app_lifecycle.register_app_instance(shell)
        try:
            E.reset_engine_for_tests(current_version="1.0.0")
            eng = E.get_engine()
            self.assertIsNotNone(eng.start_tutorial("notes.basics"))
        finally:
            app_lifecycle.register_app_instance(None)
            try:
                eng.cancel_tutorial()
            except Exception:
                pass
            E.reset_engine_for_tests()


if __name__ == "__main__":
    unittest.main(verbosity=2)
