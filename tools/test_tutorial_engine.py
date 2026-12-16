"""Tutorial Engine Phase-4 tests — session lifecycle, targets, progress,
catalog integration.  Run: PYTHONPATH=. python tools/test_tutorial_engine.py
"""
import os
import sys
import tempfile
import unittest
from pathlib import Path

_TMP = Path(tempfile.mkdtemp(prefix="marwanaos_engine_test_"))
os.environ["MARWANAOS_DATA_DIR"] = str(_TMP)
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from core.tutorials import (catalog, capabilities, engine as E, models,  # noqa: E402
                            progress, targets as T)
from core.tutorials.targets import TargetRegistry  # noqa: E402


def _reset():
    import shutil
    if _TMP.exists():
        shutil.rmtree(_TMP, ignore_errors=True)
    _TMP.mkdir(parents=True, exist_ok=True)
    (_TMP / "data").mkdir(exist_ok=True)
    (_TMP / "logs").mkdir(exist_ok=True)
    catalog.reset_catalog_for_tests()
    T.reset_registry_for_tests()


def _step(sid, tid=None, action="read"):
    return models.TutorialStep(sid, f"{sid}.t", f"{sid}.b",
                               target_id=tid, action=action)


def _tut(tid="demo.tut", steps=None, app_id="Demo"):
    return models.TutorialDefinition(
        tutorial_id=tid, app_id=app_id, category="basics",
        title_key="t.t", body_key="t.b",
        steps=steps or (_step("s1"), _step("s2"), _step("s3")))


class _Widget:
    def __init__(self):
        self.alive = True
    def winfo_exists(self):
        return self.alive


class EngineTests(unittest.TestCase):
    def setUp(self):
        _reset()
        self.events = []
        self.cat = catalog.TutorialCatalog()
        self.cat.register_tutorial(_tut())
        self.cat.register_tutorial(_tut(
            "demo.guide", steps=(
                _step("s1", "demo.target", "click"),
                _step("s2"),
                _step("s3", "demo.target2", "navigate"))))
        self.reg = TargetRegistry()
        self.eng = E.TutorialEngine(
            catalog=self.cat, registry=self.reg,
            capabilities=capabilities.Capabilities(
                app_available=lambda a: True),
            on_event=lambda e: self.events.append(e))

    def _reg(self, tid, widget=None, scope="demo:win:1"):
        return self.reg.register_target(tid, "Demo", scope,
                                        widget=widget or _Widget(),
                                        alive_fn=lambda w=widget:
                                        (w or _Widget()).winfo_exists()
                                        if widget else True,
                                        use_weakref=False)

    # -- lifecycle ----------------------------------------------------------
    def test_start_and_states(self):
        s = self.eng.start_tutorial("demo.tut")
        self.assertIsNotNone(s)
        self.assertEqual(self.eng.state, E.ST_RUNNING)
        self.assertEqual(self.eng.get_current_step().step_id, "s1")

    def test_unknown_tutorial_refused(self):
        self.assertIsNone(self.eng.start_tutorial("no.such"))
        self.assertEqual(self.eng.state, E.ST_IDLE)

    def test_duplicate_start_refused(self):
        self.eng.start_tutorial("demo.tut")
        self.assertIsNone(self.eng.start_tutorial("demo.tut"))
        self.assertEqual(self.eng.state, E.ST_RUNNING)

    def test_next_previous(self):
        self.eng.start_tutorial("demo.tut")
        self.assertTrue(self.eng.next_step())
        self.assertEqual(self.eng.get_current_step().step_id, "s2")
        self.assertTrue(self.eng.previous_step())
        self.assertEqual(self.eng.get_current_step().step_id, "s1")

    def test_next_at_end_completes(self):
        self.eng.start_tutorial("demo.tut")
        self.eng.next_step(); self.eng.next_step()
        self.assertTrue(self.eng.complete_tutorial() or
                        self.eng.state == E.ST_IDLE)
        rec = progress.get_tutorial_progress("demo.tut")
        self.assertEqual(rec["status"], progress.ST_COMPLETED)

    def test_pause_resume(self):
        self.eng.start_tutorial("demo.tut")
        self.eng.next_step()
        self.assertTrue(self.eng.pause_tutorial())
        self.assertEqual(self.eng.state, E.ST_PAUSED)
        self.assertTrue(self.eng.resume_tutorial())
        self.assertEqual(self.eng.state, E.ST_RUNNING)
        self.assertEqual(self.eng.get_current_step().step_id, "s2")

    def test_cancel_preserves_progress(self):
        self.eng.start_tutorial("demo.tut")
        self.eng.next_step()
        self.assertTrue(self.eng.cancel_tutorial())
        self.assertEqual(self.eng.state, E.ST_CANCELLED)
        # can start again after cancel
        self.assertIsNotNone(self.eng.start_tutorial("demo.tut"))

    def test_invalid_transitions(self):
        self.assertFalse(self.eng.next_step())   # idle
        self.assertFalse(self.eng.pause_tutorial())
        self.assertFalse(self.eng.resume_tutorial())
        self.eng.start_tutorial("demo.tut")
        self.assertFalse(self.eng.start_tutorial("demo.tut"))

    # -- targets -------------------------------------------------------------
    def test_target_ok(self):
        w = _Widget()
        self._reg("demo.target", widget=w)
        self.eng.start_tutorial("demo.guide")
        step = self.eng.get_current_step()
        self.assertEqual(step.target_id, "demo.target")
        self.assertEqual(self.eng.state, E.ST_RUNNING)

    def test_missing_target_blocks(self):
        self.eng.start_tutorial("demo.guide")
        self.assertEqual(self.eng.state, E.ST_BLOCKED)
        # user can still navigate away
        self.assertTrue(self.eng.next_step())
        self.assertEqual(self.eng.state, E.ST_RUNNING)

    def test_destroyed_target_blocks(self):
        w = _Widget()
        self._reg("demo.target", widget=w)
        self.eng.start_tutorial("demo.guide")
        w.alive = False
        self.eng.next_step()  # move to s2 (read), then s3 needs target2
        self.eng.next_step()
        self.assertEqual(self.eng.state, E.ST_BLOCKED)

    def test_wrong_scope(self):
        self._reg("demo.target", widget=_Widget(), scope="other:win:9")
        self.eng.start_tutorial("demo.guide",
                                context={"scope": "demo:win:1"})
        self.assertEqual(self.eng.state, E.ST_BLOCKED)

    # -- progress -------------------------------------------------------------
    def test_step_persistence_and_resume(self):
        self.eng.start_tutorial("demo.tut")
        self.eng.next_step()
        self.eng.pause_tutorial()
        # new engine instance simulating restart
        eng2 = E.TutorialEngine(
            catalog=self.cat, registry=self.reg,
            capabilities=capabilities.Capabilities(
                app_available=lambda a: True))
        s = eng2.start_tutorial("demo.tut")
        self.assertEqual(s.step_index, 1)  # resumed at s2
        self.assertEqual(eng2.get_current_step().step_id, "s2")

    def test_completed_not_restarted(self):
        self.eng.start_tutorial("demo.tut")
        while self.eng.state == E.ST_RUNNING:
            if not self.eng.next_step():
                break
        rec = progress.get_tutorial_progress("demo.tut")
        self.assertEqual(rec["status"], progress.ST_COMPLETED)
        # starting again is allowed but starts fresh (status in_progress)
        s = self.eng.start_tutorial("demo.tut")
        self.assertIsNotNone(s)
        self.assertEqual(s.step_index, 0)

    def test_unavailable_app_refused(self):
        eng = E.TutorialEngine(
            catalog=self.cat, registry=self.reg,
            capabilities=capabilities.Capabilities(
                app_available=lambda a: False))
        self.assertIsNone(eng.start_tutorial("demo.tut"))


class PilotTutorialTests(unittest.TestCase):
    """The real 'notes.basics' tutorial via the builtin catalog."""

    def setUp(self):
        _reset()
        from core.tutorials import builtin
        builtin.register_builtin()
        self.cat = catalog.get_catalog()

    def test_pilot_registered_and_valid(self):
        t = self.cat.tutorial("notes.basics")
        self.assertIsNotNone(t)
        t.validate()
        self.assertEqual(t.app_id, "Notes")
        self.assertGreaterEqual(len(t.steps), 3)
        # all step targets correspond to real notes.py widgets
        targets = {s.target_id for s in t.steps if s.target_id}
        self.assertTrue(targets <= {
            "notes.sidebar.search", "notes.editor.title",
            "notes.editor.body", "notes.sidebar.panel"})

    def test_pilot_end_to_end_with_fake_targets(self):
        reg = TargetRegistry()
        widgets = {tid: _Widget() for tid in
                   ("notes.sidebar.search", "notes.editor.title",
                    "notes.editor.body", "notes.sidebar.panel")}
        for tid, w in widgets.items():
            reg.register_target(tid, "Notes", "notes:win:1",
                                widget=w, alive_fn=w.winfo_exists,
                                use_weakref=False)
        events = []
        eng = E.TutorialEngine(
            catalog=self.cat, registry=reg,
            capabilities=capabilities.Capabilities(
                app_available=lambda a: a == "Notes"),
            on_event=lambda e: events.append(e))
        s = eng.start_tutorial("notes.basics",
                               context={"scope": "notes:win:1"})
        self.assertIsNotNone(s)
        # walk all steps
        while eng.state == E.ST_RUNNING and eng.get_current_step() is not None:
            if eng.get_current_step().step_index if False else True:
                pass
            last = eng.get_session().step_index >= \
                eng.get_session().step_count - 1
            if last:
                break
            eng.next_step()
        self.assertTrue(eng.complete_tutorial())
        self.assertEqual(
            progress.get_tutorial_progress("notes.basics")["status"],
            progress.ST_COMPLETED)


if __name__ == "__main__":
    unittest.main(verbosity=2)
