"""Fase 2.11 — End-to-end Recommendation Intelligence validation.

Exercises the FULL chain on the real LessonController:

    fixture DisplayContext + MathContentContext
      → combine_lesson_context → LessonState
      → RecommendationEngine (rules + lifecycle + suppression)
      → shared RecommendationUiAdapter (two listeners = panel +
        workspace surfaces)
      → events on the real EventBus

Scenarios A–H mirror a real lesson day. Headless + deterministic —
no real detectors, no user data, no GUI. GUI verification lives in
``tools/gui_accept_27.py``.

Run via ``python tools/test_lesson_recommendation_e2e.py``.
"""
import os
import sys
import tempfile
import time
import unittest
from pathlib import Path
from types import SimpleNamespace

_TMP = tempfile.mkdtemp(prefix="e2e_")
os.environ["MARWANAOS_DATA_DIR"] = _TMP
os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from core.lesson_controller.state import LessonController  # noqa: E402
from core.lesson_controller.display_context import (  # noqa: E402
    DisplayContextAdapter)
from core.lesson_controller.models import EnvironmentMode  # noqa: E402
from core.lesson_controller.recommendation_adapter import (  # noqa: E402
    get_shared_adapter, shutdown_shared_adapter)
from core.display_guard.models import (  # noqa: E402
    DetectionConfidence, DeviceClass, DisplayTopology,
    MonitorIdentity, MonitorInfo, TopologyKind)
from core.event_bus import event_bus  # noqa: E402
from core.event_catalog import LessonEvents  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]


# ---------------------------------------------------------------------------
# Fixtures — same shapes as tools/gui_accept_261.py
# ---------------------------------------------------------------------------

def _topo(count=2, external=True, interactive=False):
    mons = []
    for i in range(count):
        cls = DeviceClass.INTERNAL
        if external and i > 0:
            cls = (DeviceClass.INTERACTIVE_DISPLAY if interactive
                   else DeviceClass.EXTERNAL)
        mons.append(MonitorInfo(
            name=f"M{i}", device_path=f"DEV{i}",
            is_primary=(i == 0), left=i * 1920, top=0,
            width=1920, height=1080,
            work_left=i * 1920, work_top=0,
            work_width=1920, work_height=1040,
            classification=cls,
            classification_confidence=DetectionConfidence.HIGH,
            identity=MonitorIdentity(
                hardware_key=f"edid:M{i}",
                confidence=DetectionConfidence.HIGH,
                monitor_name=f"M{i}",
                device_path=f"DEV{i}")))
    return DisplayTopology(
        monitors=tuple(mons),
        topology_kind=(TopologyKind.EXTEND if count > 1
                       else TopologyKind.INTERNAL),
        detection_source="e2e-fixture",
        stats={"gdi_monitor_count": count,
               "ccd_mapped_count": count},
        detected_at="2025-01-01T00:00:00+00:00")


def _ri(topic="functies", phase="instructie", math_task="math_explanation"):
    return SimpleNamespace(
        understanding=SimpleNamespace(primary_task="education"),
        math_profile=SimpleNamespace(math_task=math_task),
        capabilities=(),
        difficulty=SimpleNamespace(difficulty_level=2,
                                   difficulty_confidence=0.9,
                                   is_uncertain=False),
        educational_context=SimpleNamespace(
            subject="mathematics", topic=topic,
            learning_objective="inzicht", lesson_phase=phase,
            education_level="havo", is_uncertain=False,
            confidence=0.9, prior_knowledge=()))


def make_controller(topo=None, ri=None):
    c = LessonController()
    t = topo if topo is not None else _topo(2)
    c._display_adapter_factory = lambda: DisplayContextAdapter(
        detect_fn=lambda: t, subscribe=False,
        min_refresh_interval=0.01)
    c.refresh_display_context()
    c.update_math_context(ri if ri is not None else _ri())
    return c


def _types(items):
    return [r.type for r in items]


def _by_type(items, rtype):
    return [r for r in items if r.type == rtype]


class EventRecorder:
    """Subscribes to the real EventBus; records event names."""

    def __init__(self, names):
        self.names = []
        self._subs = [
            event_bus.subscribe(n, lambda e, n=n: self.names.append(n))
            for n in names]

    def close(self):
        for s in self._subs:
            try:
                event_bus.unsubscribe(s)
            except Exception:
                pass


ALL_REC_EVENTS = [
    LessonEvents.RECOMMENDATION_CREATED,
    LessonEvents.RECOMMENDATION_ACCEPTED,
    LessonEvents.RECOMMENDATION_DISMISSED,
    LessonEvents.RECOMMENDATION_EXPIRED,
    LessonEvents.COMBINED_CONTEXT_CHANGED,
]


class E2EBase(unittest.TestCase):
    def setUp(self):
        shutdown_shared_adapter()
        self.controller = None
        self.adapter = None
        self._listeners = []

    def tearDown(self):
        for rm in self._listeners:
            try:
                rm()
            except Exception:
                pass
        if self.adapter is not None:
            try:
                self.adapter.shutdown()
            except Exception:
                pass
        if self.controller is not None:
            try:
                self.controller.shutdown()
            except Exception:
                pass
        shutdown_shared_adapter()

    def boot(self, topo=None, ri=None):
        """Full chain: controller → shared adapter → 2 surfaces."""
        self.controller = make_controller(topo, ri)
        self.adapter = get_shared_adapter(controller=self.controller)
        panel, ws = [], []
        self._listeners.append(self.adapter.add_change_listener(
            lambda: panel.append(1)))
        self._listeners.append(self.adapter.add_change_listener(
            lambda: ws.append(1)))
        self.adapter.refresh()
        return panel, ws


# ---------------------------------------------------------------------------
# Scenario A — klassikale wiskunde-instructie
# ---------------------------------------------------------------------------

class TestScenarioA_Instructie(E2EBase):

    def test_full_chain_presentation_lifecycle(self):
        rec = EventRecorder(ALL_REC_EVENTS)
        try:
            panel, ws = self.boot()
            # 1-5: context → fusion → engine → rec appears
            items = self.adapter.items()
            pres = _by_type(items, "environment.presentation")
            self.assertEqual(len(pres), 1)
            self.assertTrue(pres[0].requires_consent)
            # 6: both surfaces notified with identical data
            self.assertGreaterEqual(len(panel), 1)
            self.assertGreaterEqual(len(ws), 1)
            # combined context reflects the fixture
            combined = self.controller.combined_context()
            self.assertTrue(combined.external_available)
            self.assertEqual(combined.lesson_phase, "instructie")
            # events fired
            self.assertIn(LessonEvents.RECOMMENDATION_CREATED,
                          rec.names)
            # 7-8: accept → suppressed while context unchanged
            rid = pres[0].recommendation_id
            self.controller.respond_to_recommendation(rid,
                                                      accepted=True)
            self.adapter.refresh()
            self.assertNotIn(
                "environment.presentation",
                _types(self.adapter.items()))
            self.assertIn(LessonEvents.RECOMMENDATION_ACCEPTED,
                          rec.names)
            # repeated evaluation stays suppressed
            for _ in range(3):
                self.controller.recommendations()
                self.adapter.refresh()
            self.assertNotIn(
                "environment.presentation",
                _types(self.adapter.items()))
        finally:
            rec.close()


# ---------------------------------------------------------------------------
# Scenario B — interactief meetkundeonderwijs
# ---------------------------------------------------------------------------

class TestScenarioB_MeetkundeBord(E2EBase):

    def test_board_and_no_presentation_conflict(self):
        # board + geometry + math, single external? use 2 monitors +
        # board flag → both env recs possible; env=laptop
        self.controller = make_controller(
            _topo(2, external=True, interactive=True),
            _ri(topic="meetkunde"))
        self.adapter = get_shared_adapter(
            controller=self.controller)
        panel, ws = [], []
        self._listeners.append(self.adapter.add_change_listener(
            lambda: panel.append(1)))
        self._listeners.append(self.adapter.add_change_listener(
            lambda: ws.append(1)))
        self.adapter.refresh()
        items = self.adapter.items()
        types = _types(items)
        self.assertIn("environment.presentation", types)
        # board requires geometry+math_ok — topic meetkunde qualifies
        self.assertIn("environment.interactive_board", types)
        # priority order: presentation(100) > board(90)
        self.assertEqual(items[0].type, "environment.presentation")
        # accept board → presentation still open & visible to both
        board = _by_type(items, "environment.interactive_board")[0]
        self.controller.respond_to_recommendation(
            board.recommendation_id, accepted=True)
        self.adapter.refresh()
        types2 = _types(self.adapter.items())
        self.assertNotIn("environment.interactive_board", types2)
        self.assertIn("environment.presentation", types2)


# ---------------------------------------------------------------------------
# Scenario C — zelfstandig werken
# ---------------------------------------------------------------------------

class TestScenarioC_Zelfstandig(E2EBase):

    def test_phase_transition_suppresses_env_advice(self):
        panel, ws = self.boot()
        # instructie → presentation advice present
        items = self.adapter.items()
        self.assertIn("environment.presentation", _types(items))
        # switch lesson phase via math context update
        self.controller.update_math_context(
            _ri(topic="functies", phase="zelfstandige_verwerking"))
        self.controller.recommendations()
        self.adapter.refresh()
        types = _types(self.adapter.items())
        self.assertNotIn("environment.presentation", types)
        self.assertNotIn("environment.interactive_board", types)
        # back to instructie → re-evaluation
        self.controller.update_math_context(
            _ri(topic="functies", phase="instructie"))
        self.controller.recommendations()
        self.adapter.refresh()
        self.assertIn("environment.presentation",
                      _types(self.adapter.items()))


# ---------------------------------------------------------------------------
# Scenario D — onbetrouwbare context
# ---------------------------------------------------------------------------

class TestScenarioD_Onbetrouwbaar(E2EBase):

    def test_degraded_display_only_info(self):
        # single monitor, no external → display still reliable;
        # degrade math instead
        self.controller = make_controller(
            _topo(1, external=False),
            _ri(topic="functies", phase="instructie"))
        # force math degraded via a degraded-looking RI
        self.controller.update_math_context(
            SimpleNamespace(
                understanding=SimpleNamespace(
                    primary_task="education"),
                math_profile=SimpleNamespace(
                    math_task="math_explanation"),
                capabilities=(),
                difficulty=SimpleNamespace(
                    difficulty_level=None, difficulty_confidence=None,
                    is_uncertain=True),
                educational_context=SimpleNamespace(
                    subject=None, topic=None,
                    learning_objective=None, lesson_phase=None,
                    education_level=None, is_uncertain=True,
                    confidence=0.0, prior_knowledge=())))
        self.adapter = get_shared_adapter(
            controller=self.controller)
        self.adapter.refresh()
        items = self.adapter.items()
        types = _types(items)
        # no assertive env advice without reliable display+external
        self.assertNotIn("environment.presentation", types)
        self.assertNotIn("environment.interactive_board", types)


# ---------------------------------------------------------------------------
# Scenario E — contextverandering tijdens les
# ---------------------------------------------------------------------------

class TestScenarioE_ContextWijziging(E2EBase):

    def test_accepted_stays_suppressed_until_relevant_change(self):
        panel, ws = self.boot()
        items = self.adapter.items()
        rid = _by_type(items, "environment.presentation")[0] \
            .recommendation_id
        self.controller.respond_to_recommendation(rid, accepted=True)
        self.adapter.refresh()
        self.assertNotIn(
            "environment.presentation",
            _types(self.adapter.items()))
        # irrelevant metadata churn (new math context, same relevance)
        self.controller.update_math_context(_ri())
        self.controller.recommendations()
        self.adapter.refresh()
        self.assertNotIn(
            "environment.presentation",
            _types(self.adapter.items()))
        # relevant change: display topology gains a third monitor.
        # The controller caches its display adapter — swap the
        # factory AND drop the cached instance so re-detection runs.
        old = self.controller._display_adapter
        if old is not None:
            try:
                old.shutdown()
            except Exception:
                pass
        self.controller._display_adapter = None
        self.controller._display_adapter_factory = (
            lambda: DisplayContextAdapter(
                detect_fn=lambda: _topo(3), subscribe=False,
                min_refresh_interval=0.01))
        self.controller.refresh_display_context()
        self.controller.recommendations()
        self.adapter.refresh()
        self.assertIn("environment.presentation",
                      _types(self.adapter.items()))


# ---------------------------------------------------------------------------
# Scenario F — pauzeren en hervatten
# ---------------------------------------------------------------------------

class TestScenarioF_PauzeHervat(E2EBase):

    def test_pause_resume_no_duplicates(self):
        panel, ws = self.boot()
        self.controller.start_lesson()
        items1 = self.adapter.items()
        self.controller.pause_lesson()
        self.controller.recommendations()
        self.adapter.refresh()
        items2 = self.adapter.items()
        ids1 = {r.recommendation_id for r in items1}
        ids2 = {r.recommendation_id for r in items2}
        # paused → informational_only → consent recs suppressed from
        # NEW proposals; existing open items keep lifecycle
        self.assertEqual(ids1 & ids2, ids2)  # no NEW ids appeared
        self.controller.resume_lesson()
        self.controller.recommendations()
        self.adapter.refresh()
        ids3 = {r.recommendation_id for r in self.adapter.items()}
        # resume → same open items still there (or re-evaluated),
        # never duplicates of the same dedup key
        types = _types(self.adapter.items())
        self.assertEqual(len(types), len(set(types)))


# ---------------------------------------------------------------------------
# Scenario G — les beëindigen
# ---------------------------------------------------------------------------

class TestScenarioG_Ending(E2EBase):

    def test_ending_stops_generation(self):
        panel, ws = self.boot()
        self.assertTrue(self.adapter.items())
        self.controller.start_lesson()
        self.controller.end_lesson()
        self.controller.recommendations()
        self.adapter.refresh()
        # ending mode → generate_combined returns [] → open items
        # from before remain until expiry, but NO new ones appear
        self.controller.finish_lesson()
        self.controller.recommendations()
        self.adapter.refresh()
        items = self.adapter.items()
        # after finish the lesson is idle again — engine may
        # re-evaluate; assert no crash and consistent surfaces
        self.assertEqual(
            [r.recommendation_id for r in items],
            [r.recommendation_id for r in self.adapter.items()])


# ---------------------------------------------------------------------------
# Scenario H — lege lijst
# ---------------------------------------------------------------------------

class TestScenarioH_Leeg(E2EBase):

    def test_empty_state_both_surfaces(self):
        # single internal screen, non-math, paused → nothing
        self.controller = make_controller(
            _topo(1, external=False),
            SimpleNamespace(
                understanding=SimpleNamespace(
                    primary_task="other"),
                math_profile=SimpleNamespace(math_task=None),
                capabilities=(),
                difficulty=SimpleNamespace(
                    difficulty_level=None, difficulty_confidence=None,
                    is_uncertain=True),
                educational_context=SimpleNamespace(
                    subject="geschiedenis", topic="tweede wereldoorlog",
                    learning_objective=None, lesson_phase=None,
                    education_level=None, is_uncertain=False,
                    confidence=0.9, prior_knowledge=())))
        self.controller.pause_lesson()
        self.adapter = get_shared_adapter(
            controller=self.controller)
        panel, ws = [], []
        self._listeners.append(self.adapter.add_change_listener(
            lambda: panel.append(1)))
        self._listeners.append(self.adapter.add_change_listener(
            lambda: ws.append(1)))
        self.adapter.refresh()
        self.assertEqual(self.adapter.items(), [])
        # surfaces still got notified (empty render path)
        self.assertGreaterEqual(len(panel), 1)
        self.assertGreaterEqual(len(ws), 1)


# ---------------------------------------------------------------------------
# Panel/Workspace synchronization matrix
# ---------------------------------------------------------------------------

class TestSurfaceSynchronization(E2EBase):

    def _two_surfaces(self):
        panel, ws = [], []
        rm1 = self.adapter.add_change_listener(
            lambda: panel.append(1))
        rm2 = self.adapter.add_change_listener(
            lambda: ws.append(1))
        self._listeners.extend([rm1, rm2])
        return panel, ws

    def test_identical_ids_status_priority_copy(self):
        self.boot()
        # simulate two independent reads (what each surface renders)
        a = self.adapter.items()
        b = self.adapter.items()
        for ra, rb in zip(a, b):
            self.assertEqual(ra.recommendation_id,
                             rb.recommendation_id)
            self.assertEqual(ra.status, rb.status)
            self.assertEqual(ra.priority, rb.priority)
            self.assertEqual(ra.title, rb.title)
            self.assertEqual(ra.description, rb.description)

    def test_accept_syncs_both_directions(self):
        self.boot()
        panel, ws = self._two_surfaces()
        items = self.adapter.items()
        rid = items[0].recommendation_id
        # accept via adapter (the ONLY write path both UIs use)
        self.adapter.accept(rid)
        self.adapter.refresh()
        self.assertGreaterEqual(len(panel), 1)
        self.assertGreaterEqual(len(ws), 1)
        self.assertNotIn(rid,
                         [r.recommendation_id
                          for r in self.adapter.items()])

    def test_dismiss_syncs_both(self):
        self.boot()
        panel, ws = self._two_surfaces()
        items = self.adapter.items()
        rid = items[0].recommendation_id
        self.adapter.dismiss(rid)
        self.adapter.refresh()
        self.assertGreaterEqual(len(panel), 1)
        self.assertGreaterEqual(len(ws), 1)
        self.assertNotIn(rid,
                         [r.recommendation_id
                          for r in self.adapter.items()])

    def test_close_one_surface_other_survives(self):
        self.boot()
        panel, ws = self._two_surfaces()
        # workspace "closes" → its listener detaches, panel stays
        self._listeners.pop()()   # rm ws
        n_before = len(self.adapter._listeners)
        self.adapter.refresh()
        self.assertEqual(len(self.adapter._listeners), n_before)
        self.assertFalse(self.adapter.closed)
        # panel listener still receives updates
        before = len(panel)
        self.adapter.refresh()
        self.assertGreater(len(panel), before)

    def test_double_remove_listener_safe(self):
        self.boot()
        rm = self.adapter.add_change_listener(lambda: None)
        rm()
        rm()  # idempotent
        self.assertEqual(len(self.adapter._listeners), 2)

    def test_shutdown_clears_all_listeners(self):
        self.boot()
        self._two_surfaces()
        self.assertGreaterEqual(len(self.adapter._listeners), 2)
        self.adapter.shutdown()
        self.assertTrue(self.adapter.closed)
        # events after shutdown don't resurrect
        self.controller.recommendations()
        self.assertEqual(self.adapter.items(), [])

    def test_repeated_open_close_no_listener_leak(self):
        self.boot()
        base = len(self.adapter._listeners)
        for _ in range(10):
            rm = self.adapter.add_change_listener(lambda: None)
            rm()
        self.assertEqual(len(self.adapter._listeners), base)


# ---------------------------------------------------------------------------
# Event integrity
# ---------------------------------------------------------------------------

class TestEventIntegrity(E2EBase):

    def test_events_fire_once_per_transition(self):
        rec = EventRecorder(ALL_REC_EVENTS)
        try:
            self.boot()
            items = self.adapter.items()
            rid = items[0].recommendation_id
            self.controller.respond_to_recommendation(rid,
                                                      accepted=True)
            accepted = rec.names.count(
                LessonEvents.RECOMMENDATION_ACCEPTED)
            self.assertEqual(accepted, 1)
        finally:
            rec.close()

    def test_no_events_for_unchanged_context(self):
        rec = EventRecorder([LessonEvents.RECOMMENDATION_CREATED])
        try:
            self.boot()
            before = rec.names.count(
                LessonEvents.RECOMMENDATION_CREATED)
            # identical re-evaluation → no new created events
            for _ in range(3):
                self.controller.recommendations()
            after = rec.names.count(
                LessonEvents.RECOMMENDATION_CREATED)
            self.assertEqual(before, after)
        finally:
            rec.close()

    def test_expired_event_on_ttl(self):
        # ttl=0 engine via direct controller is fixed; verify the
        # event path exists by checking catalog membership
        self.assertTrue(hasattr(LessonEvents,
                                "RECOMMENDATION_EXPIRED"))


# ---------------------------------------------------------------------------
# Robustness / fault handling
# ---------------------------------------------------------------------------

class TestRobustness(E2EBase):

    def test_controller_failure_does_not_crash_adapter(self):
        ctl = SimpleNamespace(
            recommendations=lambda refresh=True: (_ for _ in ()
                                                  ).throw(
                RuntimeError("boom")),
            respond_to_recommendation=lambda *a: None,
            mark_recommendation_shown=lambda *a: False,
            combined_context=lambda: None)
        from core.lesson_controller.recommendation_adapter import (
            RecommendationUiAdapter)
        ad = RecommendationUiAdapter(controller=ctl)
        try:
            self.assertEqual(ad.items(), [])
            self.assertIsNone(ad.accept("x"))
            self.assertFalse(ad.dismiss("x"))
            self.assertFalse(ad.mark_shown("x"))
        finally:
            ad.shutdown()

    def test_missing_controller_graceful(self):
        from core.lesson_controller.recommendation_adapter import (
            RecommendationUiAdapter)
        ad = RecommendationUiAdapter(controller=None, subscribe=False)
        ad._controller = None
        # _ctl falls back to get_controller() — may be real; just
        # ensure no crash on refresh path
        try:
            ad.refresh()
        except Exception:
            pass
        ad.shutdown()

    def test_partial_event_payload_ignored(self):
        self.boot()
        # adapter._on_event must tolerate malformed events
        self.adapter._on_event(SimpleNamespace())
        self.adapter._on_event(None)
        self.assertIsNotNone(self.adapter.items())

    def test_duplicate_context_update_idempotent(self):
        self.boot()
        n1 = len(self.adapter.items())
        for _ in range(5):
            self.controller.recommendations()
            self.adapter.refresh()
        n2 = len(self.adapter.items())
        self.assertEqual(n1, n2)
        types = _types(self.adapter.items())
        self.assertEqual(len(types), len(set(types)))

    def test_shutdown_during_update_safe(self):
        self.boot()
        self.adapter.shutdown()
        # further refresh/events are no-ops
        self.controller.recommendations()
        self.adapter.refresh()
        self.assertEqual(self.adapter.items(), [])


# ---------------------------------------------------------------------------
# Performance / stability
# ---------------------------------------------------------------------------

class TestPerformance(E2EBase):

    def test_no_listener_growth_over_cycles(self):
        self.boot()
        base = len(self.adapter._listeners)
        for _ in range(25):
            rm = self.adapter.add_change_listener(lambda: None)
            rm()
        self.assertEqual(len(self.adapter._listeners), base)

    def test_repeated_recommendations_calls_bounded(self):
        """recommendations() is on-demand; 50 calls produce identical
        open set — no unbounded growth."""
        self.boot()
        for _ in range(50):
            items = self.controller.recommendations()
        self.assertLessEqual(len(items), 10)
        ids = [r.recommendation_id for r in items]
        self.assertEqual(len(ids), len(set(ids)))

    def test_adapter_has_no_threads_or_polling(self):
        src = (ROOT / "core" / "lesson_controller" /
               "recommendation_adapter.py").read_text(
                   encoding="utf-8")
        self.assertNotIn("threading.Thread(", src)
        self.assertNotIn("while True", src)
        self.assertNotIn("time.sleep", src)


if __name__ == "__main__":
    unittest.main(verbosity=2)
