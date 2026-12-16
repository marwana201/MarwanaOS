"""Phase 6 tests — tour queue advancement, completion, isolation.
Run: PYTHONPATH=. python tools/test_tutorial_tour.py
"""
import os
import sys
import tempfile
import unittest
from pathlib import Path

_TMP = Path(tempfile.mkdtemp(prefix="marwanaos_tour_test_"))
os.environ["MARWANAOS_DATA_DIR"] = str(_TMP)
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from core.tutorials import (catalog, capabilities, coordinator, engine as E,  # noqa: E402
                            models, progress)
from core.tutorials.targets import TargetRegistry  # noqa: E402


def _reset():
    import shutil
    if _TMP.exists():
        shutil.rmtree(_TMP, ignore_errors=True)
    _TMP.mkdir(parents=True, exist_ok=True)
    (_TMP / "data").mkdir(exist_ok=True)
    (_TMP / "logs").mkdir(exist_ok=True)
    catalog.reset_catalog_for_tests()


def _step(sid):
    return models.TutorialStep(sid, f"{sid}.t", f"{sid}.b", action="read")


def _tut(tid):
    return models.TutorialDefinition(
        tutorial_id=tid, app_id="Demo", category="basics",
        title_key="t", body_key="b", steps=(_step("only"),))


class _W:
    def winfo_exists(self): return True


class TourQueueTests(unittest.TestCase):
    def setUp(self):
        _reset()
        self.cat = catalog.get_catalog()
        for tid in ("t.one", "t.two", "t.three"):
            self.cat.register_tutorial(_tut(tid))
        self.cat.register_tour(models.TourDefinition(
            "test.tour", "short", "st", "sd",
            ("t.one", "t.two", "t.three")))
        self.reg = TargetRegistry()
        self.events = []
        self.eng = E.TutorialEngine(
            catalog=self.cat, registry=self.reg,
            capabilities=capabilities.Capabilities(
                app_available=lambda a: True),
            on_event=lambda e: self.events.append(e))

    def _start_tour(self):
        return coordinator.start_tour("test.tour", engine=self.eng)

    def test_tour_starts_first_tutorial(self):
        r = self._start_tour()
        self.assertTrue(r["started"])
        self.assertEqual(r["queue"], ["t.one", "t.two", "t.three"])
        self.assertEqual(self.eng.get_session().tutorial_id, "t.one")
        tour = progress.get_tour_progress("test.tour")
        self.assertEqual(tour["status"], progress.TOUR_ACTIVE)
        self.assertEqual(tour["current_tutorial"], "t.one")

    def test_completion_advances_queue(self):
        self._start_tour()
        self.assertTrue(self.eng.complete_tutorial())
        # engine auto-started next tutorial
        self.assertIsNotNone(self.eng.get_session())
        self.assertEqual(self.eng.get_session().tutorial_id, "t.two")
        tour = progress.get_tour_progress("test.tour")
        self.assertEqual(tour["current_tutorial"], "t.two")
        self.assertEqual(tour["queue"], ["t.two", "t.three"])

    def test_full_tour_completion(self):
        self._start_tour()
        self.eng.complete_tutorial()   # -> t.two
        self.eng.complete_tutorial()   # -> t.three
        self.eng.complete_tutorial()   # -> tour done
        tour = progress.get_tour_progress("test.tour")
        self.assertEqual(tour["status"], progress.TOUR_COMPLETED)
        self.assertIsNone(self.eng.get_session())
        self.assertTrue(any(e["type"] == "tour_completed"
                            for e in self.events))
        for tid in ("t.one", "t.two", "t.three"):
            self.assertEqual(
                progress.get_tutorial_progress(tid)["status"],
                progress.ST_COMPLETED)

    def test_completed_not_repeated(self):
        self._start_tour()
        self.eng.complete_tutorial()
        # queue must not contain t.one anymore
        tour = progress.get_tour_progress("test.tour")
        self.assertNotIn("t.one", tour["queue"])

    def test_unavailable_tutorial_skipped(self):
        # make t.two unavailable by removing it from catalog view:
        # easiest: capabilities deny only t.two via app probe? app_id same.
        # Instead unregister isn't possible post-hoc; simulate by making
        # catalog return None: wrap catalog.
        class Cat:
            def tutorial(self, tid):
                return None if tid == "t.two" else self.cat.tutorial(tid)
            def __getattr__(self, k):
                return getattr(self.cat, k)
        cat2 = Cat(); cat2.cat = self.cat
        eng = E.TutorialEngine(
            catalog=cat2, registry=self.reg,
            capabilities=capabilities.Capabilities(
                app_available=lambda a: True))
        progress.start_tour("test.tour", ["t.one", "t.two", "t.three"])
        eng.start_tutorial("t.one")
        eng.complete_tutorial()   # t.two unavailable -> skipped -> t.three
        self.assertEqual(eng.get_session().tutorial_id, "t.three")
        tour = progress.get_tour_progress("test.tour")
        self.assertEqual(tour["current_tutorial"], "t.three")

    def test_individual_tutorial_does_not_touch_tour(self):
        self._start_tour()
        # user starts an individual tutorial instead
        self.eng.cancel_tutorial()
        self.eng.start_tutorial("t.three")
        self.eng.complete_tutorial()
        # t.three was in queue but not current (current=t.one) -> tour
        # must NOT have advanced past it via this completion
        tour = progress.get_tour_progress("test.tour")
        # tour still active with original current
        self.assertEqual(tour["status"], progress.TOUR_ACTIVE)
        self.assertEqual(tour["current_tutorial"], "t.one")

    def test_exit_preserves_tour(self):
        self._start_tour()
        self.eng.pause_tutorial()
        tour = progress.get_tour_progress("test.tour")
        self.assertEqual(tour["status"], progress.TOUR_ACTIVE)
        self.assertEqual(tour["current_tutorial"], "t.one")

    def test_empty_queue_completes(self):
        progress.start_tour("test.tour", ["t.one"])
        self.eng.start_tutorial("t.one")
        self.eng.complete_tutorial()
        self.assertEqual(progress.get_tour_progress("test.tour")["status"],
                         progress.TOUR_COMPLETED)


class ResetIsolationTests(unittest.TestCase):
    def setUp(self):
        _reset()

    def test_reset_only_progress(self):
        from core import install_history as ih
        ih.record_boot(version="1.0.0", proc_start=1000.0)
        progress.start_tutorial("x")
        hist = _TMP / "data" / "install_history.json"
        cfg = _TMP / "marwanaos.json"
        cfg.write_text('{"language":"nl"}', encoding="utf-8")
        hb, cb = hist.read_bytes(), cfg.read_bytes()
        progress.reset_tutorial_progress()
        self.assertEqual(hist.read_bytes(), hb)
        self.assertEqual(cfg.read_bytes(), cb)
        # onboarding decision state also lives in progress -> resettable,
        # but install history profile_class must remain
        self.assertIsNotNone(ih.profile_class())


if __name__ == "__main__":
    unittest.main(verbosity=2)
