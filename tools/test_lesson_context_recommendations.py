"""Unit tests for context-aware recommendations (Fase 2.5).

Covers rules A–F on CombinedLessonContext, lifecycle gating,
priority/dedup/fingerprint, accept-without-execution, EventBus
contracts and architecture boundaries. Headless, deterministic.
Run via ``python tools/test_lesson_context_recommendations.py``.
"""
import os
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

_TMP = tempfile.mkdtemp(prefix="lcrt_")
os.environ["MARWANAOS_DATA_DIR"] = _TMP
os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from core.lesson_controller import (  # noqa: E402
    CombinedLessonContext, EnvironmentMode, LessonController,
    LessonMode, LessonState,
)
from core.lesson_controller.display_context import (  # noqa: E402
    DisplayContext, DisplayContextAdapter, DisplayReliability,
)
from core.lesson_controller.math_context import (  # noqa: E402
    MathContentContext, MathReliability,
)
from core.lesson_controller.recommendations import (  # noqa: E402
    PRIORITY_ENVIRONMENT, PRIORITY_LESSON_TIP,
    PRIORITY_STATUS_INFO, RecommendationEngine,
)
from core.lesson_controller.models import Recommendation  # noqa: E402
from core.display_guard.models import (  # noqa: E402
    DetectionConfidence, DeviceClass, DisplayTopology, MonitorIdentity,
    MonitorInfo, TopologyKind,
)
from core.event_bus import event_bus  # noqa: E402
from core.event_catalog import LessonEvents  # noqa: E402


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------

def _comb(**kw):
    base = dict(
        lesson_mode="active", environment_mode="laptop",
        lesson_revision=1,
        display_reliability="reliable", monitor_count=2,
        external_available=True, projector_likely=False,
        interactive_board_likely=False,
        display_confidence="high",
        math_reliability="reliable", is_mathematical=True,
        subject_area="mathematics", topic="functies",
        task_type="education",
        representations=("formula", "graph"),
        visualization_available=True,
        visualization_type="function_graph",
        difficulty_level=2, education_level="vmbo",
        overall_reliability="reliable",
        context_warnings=(), signals=(),
        detected_at="2025-01-01T00:00:00+00:00")
    base.update(kw)
    return CombinedLessonContext(**base)


def _disp_ctx(**kw):
    base = dict(
        monitor_count=2, gdi_count=2, external_available=True,
        projector_likely=False, interactive_board_likely=False,
        reliability=DisplayReliability.RELIABLE,
        confidence=DetectionConfidence.HIGH,
        detected_at="2025-01-01T00:00:00+00:00")
    base.update(kw)
    return DisplayContext(**base)


def _state(mode=LessonMode.ACTIVE, env=EnvironmentMode.LAPTOP):
    return LessonState(mode=mode, environment=env, revision=1)


def _collect(eng, combined, prefs=None, legacy=None):
    eng.set_context_fingerprint(combined.fingerprint())
    props = eng.generate_combined(combined, prefs)
    if legacy is not None:
        props = props + eng.generate(*legacy, prefs)
    return eng.collect(props, combined.fingerprint())


def _types(items):
    return [r.type for r in items]


# ---------------------------------------------------------------------------
# Context rules A–F
# ---------------------------------------------------------------------------

class TestContextRules(unittest.TestCase):
    def setUp(self):
        self.eng = RecommendationEngine(ttl_minutes=30)

    def test_rule_a_external_screen_presentation(self):
        items = _collect(self.eng, _comb())
        self.assertIn("environment.presentation", _types(items))
        rec = [r for r in items
               if r.type == "environment.presentation"][0]
        self.assertTrue(rec.requires_consent)
        self.assertEqual(rec.priority, PRIORITY_ENVIRONMENT)
        self.assertEqual(rec.category, "environment")
        self.assertTrue(rec.context_fingerprint)

    def test_rule_b_board_geometry(self):
        c = _comb(interactive_board_likely=True,
                  topic="meetkunde", signals=(
                      "interactive_board_with_geometry_context",))
        items = _collect(self.eng, c)
        self.assertIn("environment.interactive_board", _types(items))
        rec = [r for r in items
               if r.type == "environment.interactive_board"][0]
        self.assertIn("inschatting", rec.description)
        self.assertEqual(rec.priority, PRIORITY_ENVIRONMENT - 10)

    def test_rule_b_requires_geometry(self):
        c = _comb(interactive_board_likely=True, topic="statistiek")
        items = _collect(self.eng, c)
        self.assertNotIn("environment.interactive_board",
                         _types(items))

    def test_rule_c_viz_external_merges_with_a(self):
        # viz + external → exactly ONE presentation recommendation
        # with the visualization-aware description.
        c = _comb(visualization_available=True)
        items = _collect(self.eng, c)
        pres = [r for r in items
                if r.type == "environment.presentation"]
        self.assertEqual(len(pres), 1)
        self.assertIn("visualisatie", pres[0].description)

    def test_rule_c_merged_batch_no_duplicate(self):
        # combined + legacy proposals in one collect → still one rec
        c = _comb()
        eng = RecommendationEngine()
        eng.set_context_fingerprint(c.fingerprint())
        props = eng.generate_combined(c, {})
        props += eng.generate(_disp_ctx(), _state(), {})
        items = eng.collect(props, c.fingerprint())
        pres = [r for r in items
                if r.type == "environment.presentation"]
        self.assertEqual(len(pres), 1)

    def test_rule_d_geometry_single_screen(self):
        c = _comb(monitor_count=1, external_available=False,
                  topic="meetkunde", visualization_available=False,
                  representations=())
        items = _collect(self.eng, c)
        self.assertIn("lesson.geometry_workspace", _types(items))
        rec = [r for r in items
               if r.type == "lesson.geometry_workspace"][0]
        self.assertFalse(rec.requires_consent)
        self.assertEqual(rec.priority, PRIORITY_LESSON_TIP)
        self.assertEqual(rec.category, "lesson")

    def test_no_external_no_presentation(self):
        c = _comb(monitor_count=1, external_available=False,
                  topic="algebra", visualization_available=False,
                  representations=())
        items = _collect(self.eng, c)
        self.assertNotIn("environment.presentation", _types(items))

    def test_unknown_display_only_informational(self):
        c = _comb(display_reliability="unknown", monitor_count=0,
                  external_available=False, overall_reliability=
                  "unknown")
        items = _collect(self.eng, c)
        self.assertEqual(_types(items), ["display.degraded"])
        self.assertFalse(items[0].requires_consent)
        self.assertEqual(items[0].priority, PRIORITY_STATUS_INFO)

    def test_degraded_display_only_informational(self):
        c = _comb(display_reliability="degraded",
                  overall_reliability="degraded")
        items = _collect(self.eng, c)
        self.assertEqual(_types(items), ["display.degraded"])

    def test_degraded_math_gets_own_note(self):
        c = _comb(math_reliability="degraded",
                  overall_reliability="degraded")
        items = _collect(self.eng, c)
        self.assertIn("math.degraded", _types(items))
        # display still reliable → presentation may still appear
        self.assertIn("environment.presentation", _types(items))

    def test_uncertain_math_blocks_math_rules(self):
        c = _comb(math_reliability="partial", is_mathematical=True,
                  topic="meetkunde",
                  interactive_board_likely=True,
                  monitor_count=1, external_available=False,
                  visualization_available=False, representations=())
        items = _collect(self.eng, c)
        # partial math still counts as math_ok → geometry rules apply
        self.assertIn("lesson.geometry_workspace", _types(items))
        # but with UNKNOWN math nothing math-related fires
        c2 = _comb(math_reliability="unknown", is_mathematical=False,
                   topic=None, monitor_count=1,
                   external_available=False, visualization_available=False,
                   representations=())
        items2 = _collect(RecommendationEngine(), c2)
        self.assertNotIn("lesson.geometry_workspace", _types(items2))
        self.assertNotIn("environment.interactive_board",
                         _types(items2))

    def test_non_math_lesson_still_gets_display_rules(self):
        c = _comb(is_mathematical=False, math_reliability="unknown",
                  topic=None, visualization_available=False,
                  representations=(), overall_reliability="unknown")
        items = _collect(self.eng, c)
        # display is reliable+external → presentation still advised
        self.assertIn("environment.presentation", _types(items))


# ---------------------------------------------------------------------------
# Lifecycle gating (Rule F)
# ---------------------------------------------------------------------------

class TestLifecycleGating(unittest.TestCase):
    def setUp(self):
        self.eng = RecommendationEngine(ttl_minutes=30)

    def _items(self, mode):
        c = _comb(lesson_mode=mode)
        return _collect(self.eng, c)

    def test_idle_allows_environment_suggestions(self):
        self.assertIn("environment.presentation",
                      _types(self._items("idle")))

    def test_preparing_allows_environment_suggestions(self):
        self.assertIn("environment.presentation",
                      _types(self._items("preparing")))

    def test_active_allows_environment_suggestions(self):
        self.assertIn("environment.presentation",
                      _types(self._items("active")))

    def test_paused_suppresses_consent_recommendations(self):
        items = self._items("paused")
        consent = [r for r in items if r.requires_consent]
        self.assertEqual(consent, [])
        self.assertNotIn("environment.presentation", _types(items))

    def test_paused_still_allows_informational(self):
        c = _comb(lesson_mode="paused", display_reliability="degraded",
                  overall_reliability="degraded")
        items = _collect(self.eng, c)
        self.assertIn("display.degraded", _types(items))

    def test_ending_suppresses_everything(self):
        c = _comb(lesson_mode="ending", display_reliability="degraded",
                  overall_reliability="degraded")
        self.assertEqual(_collect(self.eng, c), [])

    def test_already_presentation_no_duplicate(self):
        c = _comb(environment_mode="presentation")
        items = _collect(self.eng, c)
        self.assertNotIn("environment.presentation", _types(items))

    def test_already_board_no_board_rec(self):
        c = _comb(environment_mode="interactive_board",
                  interactive_board_likely=True, topic="meetkunde")
        items = _collect(self.eng, c)
        self.assertNotIn("environment.interactive_board",
                         _types(items))


# ---------------------------------------------------------------------------
# Priority, dedup, fingerprint, lifecycle
# ---------------------------------------------------------------------------

class TestPriorityDedupLifecycle(unittest.TestCase):
    def setUp(self):
        self.eng = RecommendationEngine(ttl_minutes=30)

    def test_priority_order_stable(self):
        # external + board + geometry + viz → three recs, ordered
        c = _comb(interactive_board_likely=True, topic="meetkunde",
                  monitor_count=1, external_available=False,
                  signals=("interactive_board_with_geometry_context",))
        # single screen → no external; craft multi-monitor variant:
        c = _comb(interactive_board_likely=True, topic="meetkunde",
                  signals=("interactive_board_with_geometry_context",))
        eng = RecommendationEngine()
        eng.set_context_fingerprint(c.fingerprint())
        props = eng.generate_combined(c, {})
        items = eng.collect(props, c.fingerprint())
        types = _types(items)
        self.assertEqual(types[0], "environment.presentation")
        self.assertEqual(types[1], "environment.interactive_board")
        # geometry_workspace needs single screen — not in this fixture
        prios = [r.priority for r in items]
        self.assertEqual(prios, sorted(prios, reverse=True))

    def test_identical_context_no_duplicates(self):
        c = _comb()
        first = _collect(self.eng, c)
        second = _collect(self.eng, c)
        self.assertEqual(len(first), len(second))
        self.assertEqual(first[0].recommendation_id,
                         second[0].recommendation_id)

    def test_material_change_reenables_after_dismiss(self):
        c = _comb()
        items = _collect(self.eng, c)
        rid = [r for r in items
               if r.type == "environment.presentation"][0] \
            .recommendation_id
        self.eng.respond(rid, accepted=False)
        # same fingerprint → suppressed
        again = _collect(self.eng, c)
        self.assertNotIn("environment.presentation", _types(again))
        # materially different context → may reappear
        c2 = _comb(monitor_count=3, projector_likely=True,
                   topic="algebra", visualization_available=False,
                   representations=())
        out = _collect(self.eng, c2)
        self.assertIn("environment.presentation", _types(out))

    def test_dismissal_suppression_with_combined_fingerprint(self):
        c = _comb()
        items = _collect(self.eng, c)
        rid = items[0].recommendation_id
        self.eng.respond(rid, accepted=False)
        same = _collect(self.eng, c)
        self.assertEqual(
            [r for r in same
             if r.recommendation_id == rid], [])

    def test_ttl_expiry_still_works(self):
        eng = RecommendationEngine(ttl_minutes=0)
        c = _comb()
        eng.set_context_fingerprint(c.fingerprint())
        eng.collect(eng.generate_combined(c, {}), c.fingerprint())
        import time
        time.sleep(0.05)
        self.assertEqual(eng.open_items(), [])

    def test_minimum_priority_filters(self):
        c = _comb(interactive_board_likely=True, topic="meetkunde",
                  monitor_count=1, external_available=False)
        # geometry tip (40) filtered when floor is 50
        eng = RecommendationEngine()
        eng.set_context_fingerprint(c.fingerprint())
        props = eng.generate_combined(c, {
            "minimum_recommendation_priority": 50})
        # generate_combined itself drops below-floor proposals
        self.assertFalse(any(p.type == "lesson.geometry_workspace"
                             for p in props))

    def test_prefs_disable_context_aware(self):
        c = _comb()
        self.assertEqual(
            self.eng.generate_combined(c, {
                "context_aware_recommendations": False}), [])

    def test_prefs_disable_auto_suggest(self):
        c = _comb()
        self.assertEqual(
            self.eng.generate_combined(c, {
                "auto_suggest_environments": False}), [])

    def test_show_informational_false_hides_status(self):
        c = _comb(display_reliability="degraded",
                  overall_reliability="degraded")
        props = self.eng.generate_combined(c, {
            "show_informational_recommendations": False})
        self.assertEqual(props, [])

    def test_rec_to_dict_has_new_fields(self):
        c = _comb()
        eng = RecommendationEngine()
        eng.set_context_fingerprint(c.fingerprint())
        items = eng.collect(eng.generate_combined(c, {}),
                            c.fingerprint())
        d = items[0].to_dict()
        for k in ("priority", "category", "context_fingerprint"):
            self.assertIn(k, d)


# ---------------------------------------------------------------------------
# Accept without execution + events
# ---------------------------------------------------------------------------

class TestAcceptAndEvents(unittest.TestCase):
    def setUp(self):
        self.eng = RecommendationEngine(ttl_minutes=30)
        self.received = []
        self._subs = [
            event_bus.subscribe(name,
                                lambda e, n=name: self.received.append(
                                    (n, e)))
            for name in (LessonEvents.RECOMMENDATION_CREATED,
                         LessonEvents.RECOMMENDATION_EXPIRED,
                         LessonEvents.RECOMMENDATION_DISMISSED,
                         LessonEvents.RECOMMENDATION_ACCEPTED)]

    def tearDown(self):
        for s in self._subs:
            event_bus.unsubscribe(s)

    def _collect(self, combined, prefs=None):
        self.eng.set_context_fingerprint(combined.fingerprint())
        props = self.eng.generate_combined(combined, prefs)
        return self.eng.collect(props, combined.fingerprint())

    def _names(self):
        return [n for n, _ in self.received]

    def test_accept_publishes_accepted_event_only(self):
        items = self._collect(_comb())
        rid = items[0].recommendation_id
        before = len(self.received)
        rec = self.eng.respond(rid, accepted=True)
        self.assertEqual(rec.status, "accepted")
        new_events = self.received[before:]
        names = [n for n, _ in new_events]
        self.assertIn(LessonEvents.RECOMMENDATION_ACCEPTED, names)
        self.assertNotIn(LessonEvents.RECOMMENDATION_DISMISSED,
                         names)

    def test_dismiss_publishes_dismissed_event(self):
        items = self._collect(_comb())
        rid = items[0].recommendation_id
        before = len(self.received)
        self.eng.respond(rid, accepted=False)
        names = [n for n, _ in self.received[before:]]
        self.assertIn(LessonEvents.RECOMMENDATION_DISMISSED, names)
        self.assertNotIn(LessonEvents.RECOMMENDATION_ACCEPTED,
                         names)

    def test_no_events_on_identical_collect(self):
        c = _comb()
        self._collect(c)
        before = len(self.received)
        self._collect(c)   # same fingerprint → no new items/events
        self.assertEqual(len(self.received), before)

    def test_created_event_payload_compact(self):
        items = self._collect(_comb())
        created = [e for n, e in self.received
                   if n == LessonEvents.RECOMMENDATION_CREATED]
        self.assertTrue(created)
        blob = str(created[-1].data)
        self.assertLess(len(blob), 1500)
        self.assertIn("priority", created[-1].data)

    def test_expired_event_on_ttl(self):
        eng = RecommendationEngine(ttl_minutes=0)
        c = _comb()
        eng.set_context_fingerprint(c.fingerprint())
        eng.collect(eng.generate_combined(c, {}), c.fingerprint())
        import time
        time.sleep(0.05)
        eng.open_items()
        names = [n for n, _ in self.received]
        self.assertIn(LessonEvents.RECOMMENDATION_EXPIRED, names)


# ---------------------------------------------------------------------------
# Controller integration
# ---------------------------------------------------------------------------

class TestControllerIntegration(unittest.TestCase):
    def setUp(self):
        self._ctrls = []

    def tearDown(self):
        for c in self._ctrls:
            try:
                c.shutdown()
            except Exception:
                pass

    def _mk(self):
        c = LessonController()
        self._ctrls.append(c)
        return c

    def _topo(self, count=2, external=True):
        mons = []
        for i in range(count):
            mons.append(MonitorInfo(
                name=f"M{i}", device_path=f"\\\\.\\DISPLAY{i+1}",
                is_primary=(i == 0), left=i * 1920, top=0,
                width=1920, height=1080,
                work_left=i * 1920, work_top=0,
                work_width=1920, work_height=1040,
                classification=(DeviceClass.EXTERNAL if external
                                else DeviceClass.INTERNAL),
                classification_confidence=DetectionConfidence.HIGH,
                identity=MonitorIdentity(
                    hardware_key=f"edid:M{i}",
                    confidence=DetectionConfidence.HIGH,
                    monitor_name=f"M{i}",
                    device_path=f"\\\\.\\DISPLAY{i+1}")))
        return DisplayTopology(
            monitors=tuple(mons),
            topology_kind=(TopologyKind.EXTEND if count > 1
                           else TopologyKind.INTERNAL),
            detection_source="ccd+gdi",
            stats={"gdi_monitor_count": count,
                   "ccd_mapped_count": count},
            detected_at="2025-01-01T00:00:00+00:00")

    def test_end_to_end_combined_recommendation(self):
        c = self._mk()
        c._display_adapter_factory = lambda: DisplayContextAdapter(
            detect_fn=lambda: self._topo(2, external=True),
            subscribe=False, min_refresh_interval=0.01)
        c.refresh_display_context()
        # math context via real RequestIntelligence-shaped fixture
        ri = SimpleNamespace(
            understanding=SimpleNamespace(primary_task="education"),
            math_profile=SimpleNamespace(math_task="math_explanation"),
            capabilities=(),
            difficulty=SimpleNamespace(difficulty_level=2,
                                       difficulty_confidence=0.9,
                                       is_uncertain=False),
            educational_context=SimpleNamespace(
                subject="mathematics", topic="functies",
                learning_objective="toevoegen", lesson_phase="uitleg",
                education_level="havo", is_uncertain=False,
                confidence=0.9, prior_knowledge=()))
        c.update_math_context(ri)
        recs = c.recommendations()
        types = _types(recs)
        self.assertIn("environment.presentation", types)
        rec = [r for r in recs
               if r.type == "environment.presentation"][0]
        self.assertEqual(rec.category, "environment")
        self.assertGreater(rec.priority, 0)
        self.assertTrue(rec.context_fingerprint)

    def test_accept_changes_nothing_but_status(self):
        c = self._mk()
        c._display_adapter_factory = lambda: DisplayContextAdapter(
            detect_fn=lambda: self._topo(2, external=True),
            subscribe=False, min_refresh_interval=0.01)
        c.refresh_display_context()
        recs = c.recommendations()
        rid = recs[0].recommendation_id
        env_before = c.snapshot().environment
        mode_before = c.snapshot().mode
        rec = c.respond_to_recommendation(rid, accepted=True)
        self.assertEqual(rec.status, "accepted")
        self.assertEqual(c.snapshot().environment, env_before)
        self.assertEqual(c.snapshot().mode, mode_before)
        # no hidden transition happened
        self.assertEqual(c.snapshot().mode, LessonMode.IDLE)

    def test_context_aware_pref_off_uses_legacy_only(self):
        from core.lesson_controller import preferences as lc_prefs
        lc_prefs.save_preferences(
            {"context_aware_recommendations": False})
        try:
            c = self._mk()
            c._display_adapter_factory = lambda: DisplayContextAdapter(
                detect_fn=lambda: self._topo(2, external=True),
                subscribe=False, min_refresh_interval=0.01)
            c.refresh_display_context()
            recs = c.recommendations()
            # legacy path still yields presentation
            self.assertIn("environment.presentation", _types(recs))
        finally:
            lc_prefs.save_preferences(
                {"context_aware_recommendations": True})

    def test_min_priority_pref_filters_merged(self):
        from core.lesson_controller import preferences as lc_prefs
        lc_prefs.save_preferences(
            {"minimum_recommendation_priority": 200})
        try:
            c = self._mk()
            c._display_adapter_factory = lambda: DisplayContextAdapter(
                detect_fn=lambda: self._topo(2, external=True),
                subscribe=False, min_refresh_interval=0.01)
            c.refresh_display_context()
            # floor 200 > all priorities → nothing proposed
            self.assertEqual(c.recommendations(), [])
        finally:
            lc_prefs.save_preferences(
                {"minimum_recommendation_priority": 0})

    def test_no_recommendation_triggers_transition(self):
        c = self._mk()
        c._display_adapter_factory = lambda: DisplayContextAdapter(
            detect_fn=lambda: self._topo(2, external=True),
            subscribe=False, min_refresh_interval=0.01)
        c.refresh_display_context()
        c.recommendations()   # generate + collect
        self.assertEqual(c.snapshot().mode, LessonMode.IDLE)
        self.assertEqual(c.snapshot().environment,
                         EnvironmentMode.LAPTOP)


# ---------------------------------------------------------------------------
# Architecture rules
# ---------------------------------------------------------------------------

class TestArchitectureRules(unittest.TestCase):
    PKG = Path(__file__).resolve().parents[1] / "core" / \
        "lesson_controller"

    def _sources(self):
        return {p.name: p.read_text(encoding="utf-8")
                for p in self.PKG.glob("*.py")}

    def test_no_second_detector_or_detection(self):
        for name, src in self._sources().items():
            for token in ("EnumDisplayMonitors", "QueryDisplayConfig",
                          "def detect(", "display_guard.detector"):
                self.assertNotIn(token, src, f"{name}: {token}")

    def test_no_second_math_engine(self):
        for name, src in self._sources().items():
            for token in ("def classify_math_task",
                          "def estimate_difficulty",
                          "def analyze_context",
                          "def generate_visualization",
                          "def verify_math_response",
                          "plan_math_response(", "plan_for_message("):
                if name == "math_context.py" and token in (
                        "plan_math_response(", "plan_for_message("):
                    continue   # 2.3 adapter legitimately calls these
                self.assertNotIn(token, src, f"{name}: {token}")

    def test_no_llm_cloud_gui_apps_win32(self):
        import re
        for name, src in self._sources().items():
            for token in ("ollama", "openai", "anthropic", "httpx",
                          "urllib.request"):
                self.assertNotIn(token, src.lower(),
                                 f"{name}: {token}")
            self.assertIsNone(re.search(
                r"^\s*(import|from)\s+(tkinter|customtkinter|apps)\b",
                src, re.M), name)
            for token in ("SetDisplayConfig", "DisplaySwitch",
                          "SetWindowPos", "MoveWindow",
                          "ChangeDisplaySettingsEx"):
                self.assertNotIn(token, src, f"{name}: {token}")

    def test_recommendations_module_reads_only_models(self):
        src = (self.PKG / "recommendations.py").read_text(
            encoding="utf-8")
        # rules must not call pipeline/detector entry points
        for token in ("detector.detect", "analyze_request",
                      "plan_math_response", "plan_for_message",
                      "EnumDisplayMonitors", "requests."):
            self.assertNotIn(token, src)

    def test_generate_combined_is_pure_rules(self):
        src = (self.PKG / "recommendations.py").read_text(
            encoding="utf-8")
        body = src.split("def generate_combined")[1].split(
            "def collect")[0]
        self.assertNotIn("event_bus", body)
        self.assertNotIn("publish(", body)
        self.assertNotIn("self._items", body)

    def test_no_new_eventbus(self):
        for name, src in self._sources().items():
            self.assertNotIn("EventBus()", src, name)
            self.assertNotIn("event_bus =", src, name)


if __name__ == "__main__":
    unittest.main(verbosity=2)
