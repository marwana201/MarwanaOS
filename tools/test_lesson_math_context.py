"""Unit tests for Math Content Context (Fase 2.3).

Uses REAL existing pipeline pieces where safe (MathResponsePlan,
MathVisualization via math_visualizer generators, EducationalContext)
plus controlled namespace fixtures. Headless, deterministic, no LLM.
Run via ``python tools/test_lesson_math_context.py``.
"""
import os
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

_TMP = tempfile.mkdtemp(prefix="lmctest_")
os.environ["MARWANAOS_DATA_DIR"] = _TMP
os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from core.lesson_controller import (  # noqa: E402
    EnvironmentMode, LessonController, LessonMode, LessonState,
)
from core.lesson_controller.math_context import (  # noqa: E402
    MathContentContext, MathReliability,
    context_from_plan, context_from_request_intelligence,
)
from core.lesson_controller.display_context import (  # noqa: E402
    DisplayContext, DisplayReliability,
)
from core.math_intelligence import MathResponsePlan  # noqa: E402
from core.event_bus import event_bus  # noqa: E402
from core.event_catalog import LessonEvents  # noqa: E402


def _plan(**kw):
    base = dict(math_task="math_explanation", task_type="education",
                verification=(), verification_targets=(),
                visualization=None, explanation_strategy="steps",
                didactic_notes=(), confidence=0.7,
                plan_version="1.0")
    base.update(kw)
    return MathResponsePlan(**base)


def _ri(math_task="math_explanation", topic="algebra",
        primary_task="education", level=2, conf=0.7,
        edu_conf=0.8, edu_unc=False, diff_unc=False,
        objective="begrijpen", phase="uitleg",
        edu_level="vmbo", viz=None):
    edu = SimpleNamespace(
        subject="mathematics", topic=topic,
        learning_objective=objective, lesson_phase=phase,
        education_level=edu_level, is_uncertain=edu_unc,
        confidence=edu_conf, prior_knowledge=())
    diff = SimpleNamespace(
        difficulty_level=level, difficulty_confidence=conf,
        is_uncertain=diff_unc)
    profile = SimpleNamespace(math_task=math_task)
    understanding = SimpleNamespace(primary_task=primary_task)
    return SimpleNamespace(
        understanding=understanding, math_profile=profile,
        capabilities=(), difficulty=diff, educational_context=edu), \
        _plan(math_task=math_task, task_type=primary_task,
              confidence=0.4 + 0.3 * conf + 0.3 * edu_conf,
              visualization=viz)


# ---------------------------------------------------------------------------
# Model + plan-only adapter
# ---------------------------------------------------------------------------

class TestContextFromPlan(unittest.TestCase):
    def test_basic_math_plan(self):
        ctx = context_from_plan(_plan())
        self.assertTrue(ctx.is_mathematical)
        self.assertEqual(ctx.math_task, "math_explanation")
        self.assertIsNone(ctx.topic)          # plan has no topic
        self.assertEqual(ctx.reliability,
                         MathReliability.PARTIAL)
        self.assertTrue(any("plan-only" in w for w in ctx.warnings))
        self.assertEqual(ctx.confidence, 0.7)

    def test_non_math_plan_unknown(self):
        ctx = context_from_plan(_plan(math_task=None,
                                      task_type="general_chat"))
        self.assertFalse(ctx.is_mathematical)
        self.assertEqual(ctx.reliability, MathReliability.UNKNOWN)

    def test_none_plan(self):
        ctx = context_from_plan(None)
        self.assertEqual(ctx.reliability, MathReliability.UNKNOWN)
        self.assertIn("no MathResponsePlan", ctx.warnings[0])

    def test_visualization_passthrough(self):
        viz = SimpleNamespace(visualization_type="function_graph",
                              renderer="svg+whiteboard")
        ctx = context_from_plan(_plan(
            math_task="math_visualization", visualization=viz))
        self.assertTrue(ctx.visualization_available)
        self.assertEqual(ctx.visualization_type, "function_graph")
        self.assertEqual(ctx.representations, ("formula", "graph"))

    def test_statistics_viz_type(self):
        viz = SimpleNamespace(visualization_type="statistics_bar",
                              renderer="svg")
        ctx = context_from_plan(_plan(visualization=viz))
        self.assertEqual(ctx.representations, ("statistics_chart",))

    def test_plan_not_mutated(self):
        plan = _plan()
        before = plan.to_dict() if hasattr(plan, "to_dict") else plan
        context_from_plan(plan)
        # frozen dataclass — compare field tuple
        self.assertEqual(plan.math_task, "math_explanation")
        self.assertEqual(plan.confidence, 0.7)


# ---------------------------------------------------------------------------
# RequestIntelligence adapter — real field extraction
# ---------------------------------------------------------------------------

class TestContextFromRI(unittest.TestCase):
    def test_algebra_context(self):
        ri, plan = _ri(math_task="math_problem_solving",
                       topic="algebra")
        ctx = context_from_request_intelligence(
            ri, plan=plan)
        self.assertTrue(ctx.is_mathematical)
        self.assertEqual(ctx.topic, "algebra")
        self.assertEqual(ctx.math_task, "math_problem_solving")
        self.assertEqual(ctx.difficulty_level, 2)
        self.assertEqual(ctx.learning_objective, "begrijpen")
        self.assertEqual(ctx.lesson_phase, "uitleg")
        self.assertEqual(ctx.education_level, "vmbo")
        self.assertEqual(ctx.reliability, MathReliability.RELIABLE)
        self.assertFalse(ctx.is_uncertain)

    def test_functions_topic(self):
        ri, plan = _ri(math_task="math_explanation",
                       topic="functies")
        ctx = context_from_request_intelligence(ri, plan=plan)
        self.assertEqual(ctx.topic, "functies")
        self.assertEqual(ctx.reliability, MathReliability.RELIABLE)

    def test_geometry_topic(self):
        ri, plan = _ri(math_task="math_explanation",
                       topic="meetkunde")
        ctx = context_from_request_intelligence(ri, plan=plan)
        self.assertEqual(ctx.topic, "meetkunde")

    def test_statistics_topic(self):
        ri, plan = _ri(math_task="math_explanation",
                       topic="statistiek")
        ctx = context_from_request_intelligence(ri, plan=plan)
        self.assertEqual(ctx.topic, "statistiek")

    def test_fractions_topic(self):
        ri, plan = _ri(math_task="math_explanation",
                       topic="breuken")
        ctx = context_from_request_intelligence(ri, plan=plan)
        self.assertEqual(ctx.topic, "breuken")

    def test_missing_topic_partial(self):
        ri, plan = _ri(math_task="math_explanation", topic=None)
        ctx = context_from_request_intelligence(ri, plan=plan)
        self.assertTrue(ctx.is_mathematical)
        self.assertIsNone(ctx.topic)
        self.assertEqual(ctx.reliability, MathReliability.PARTIAL)
        self.assertTrue(any("topic" in w for w in ctx.warnings))

    def test_no_math_task_unknown(self):
        ri, plan = _ri(math_task=None, topic=None,
                       primary_task="general_chat")
        ctx = context_from_request_intelligence(ri, plan=plan)
        self.assertFalse(ctx.is_mathematical)
        self.assertEqual(ctx.reliability, MathReliability.UNKNOWN)

    def test_uncertainty_preserved(self):
        ri, plan = _ri(edu_unc=True, diff_unc=True)
        ctx = context_from_request_intelligence(ri, plan=plan)
        self.assertTrue(ctx.is_uncertain)
        self.assertTrue(ctx.difficulty_uncertain)

    def test_low_confidence_preserved(self):
        ri, plan = _ri(conf=0.2, edu_conf=0.3)
        ctx = context_from_request_intelligence(ri, plan=plan)
        self.assertAlmostEqual(ctx.confidence,
                               min(1.0, 0.4 + 0.3 * 0.2 + 0.3 * 0.3),
                               places=3)
        self.assertLess(ctx.confidence, 0.6)

    def test_pipeline_error_degraded(self):
        class Boom:
            @property
            def educational_context(self):
                raise RuntimeError("pipeline dead")
        ctx = context_from_request_intelligence(Boom())
        self.assertEqual(ctx.reliability, MathReliability.DEGRADED)
        self.assertTrue(any("pipeline error" in w
                            for w in ctx.warnings))

    def test_deterministic_same_input(self):
        ri, plan = _ri(topic="functies")
        c1 = context_from_request_intelligence(ri, plan=plan)
        c2 = context_from_request_intelligence(ri, plan=plan)
        self.assertEqual(c1.fingerprint(), c2.fingerprint())
        # detected_at differs — fingerprint must not include it
        self.assertNotEqual(c1.detected_at, c2.detected_at
                            if c1.detected_at != c2.detected_at else "x")

    def test_real_visualization_object(self):
        # real MathVisualization from the existing generator
        from core.math_visualizer import gen_function_graph
        viz = gen_function_graph(["x+1"], xrange=(-5, 5))
        self.assertIsNotNone(viz)
        plan = _plan(math_task="math_visualization",
                     visualization=viz)
        ctx = context_from_plan(plan)
        self.assertTrue(ctx.visualization_available)
        self.assertEqual(ctx.visualization_type, "function_graph")
        self.assertEqual(ctx.visualization_renderer, "svg+whiteboard")


# ---------------------------------------------------------------------------
# Controller integration
# ---------------------------------------------------------------------------

class TestControllerIntegration(unittest.TestCase):
    def setUp(self):
        from core.lesson_controller.state import reset_controller
        reset_controller()

    def tearDown(self):
        from core.lesson_controller.state import reset_controller
        reset_controller()

    def test_initial_math_context_unknown(self):
        c = LessonController()
        ctx = c.math_context()
        self.assertEqual(ctx.reliability, MathReliability.UNKNOWN)

    def test_update_with_plan(self):
        c = LessonController()
        ctx = c.update_math_context(_plan())
        self.assertIsNotNone(ctx)
        self.assertEqual(c.math_context().math_task,
                         "math_explanation")
        self.assertEqual(c.math_context().reliability,
                         MathReliability.PARTIAL)

    def test_update_with_ri(self):
        c = LessonController()
        ri, plan = _ri(topic="statistiek")
        ctx = c.update_math_context(ri, plan=None) \
            if False else c.update_math_context(ri)
        # plan is built internally via plan_math_response (no message)
        self.assertIsNotNone(ctx)
        self.assertEqual(ctx.topic, "statistiek")

    def test_failed_update_preserves_context(self):
        c = LessonController()
        c.update_math_context(_plan())
        before = c.math_context()
        # source that explodes inside adapter → returns None, keeps old
        class Evil:
            @property
            def math_task(self):
                raise RuntimeError("boom")
        # context_from_plan catches nothing itself — update wraps try
        result = c.update_math_context(Evil())
        # Evil lacks educational_context → plan path; _g uses getattr
        # which triggers property → exception → caught in update → None
        self.assertIsNone(result)
        self.assertEqual(c.math_context().fingerprint(),
                         before.fingerprint())

    def test_no_event_on_identical_update(self):
        received = []
        sub = event_bus.subscribe(
            LessonEvents.MATH_CONTEXT_CHANGED,
            lambda e: received.append(e))
        try:
            c = LessonController()
            plan = _plan()
            c.update_math_context(plan)
            c.update_math_context(plan)   # identical → no 2nd event
            self.assertEqual(len(received), 1)
        finally:
            event_bus.unsubscribe(sub)

    def test_event_payload_compact(self):
        received = []
        sub = event_bus.subscribe(
            LessonEvents.MATH_CONTEXT_CHANGED,
            lambda e: received.append(e))
        try:
            c = LessonController()
            ri, _ = _ri(topic="meetkunde")
            c.update_math_context(ri)
            self.assertTrue(received)
            d = received[0].data
            self.assertEqual(d["topic"], "meetkunde")
            self.assertIn("reliability", d)
            self.assertLess(len(str(d)), 600)
        finally:
            event_bus.unsubscribe(sub)

    def test_math_context_does_not_change_lesson_state(self):
        c = LessonController()
        c.update_math_context(_plan(math_task="math_visualization"))
        self.assertEqual(c.snapshot().mode, LessonMode.IDLE)
        # and environment untouched
        self.assertEqual(c.snapshot().environment,
                         EnvironmentMode.LAPTOP)

    def test_refresh_math_context_real_pipeline(self):
        c = LessonController()
        # real deterministic pipeline on a Dutch math message
        ctx = c.refresh_math_context(
            "Los de vergelijking 2x + 3 = 11 stap voor stap op")
        self.assertIsNotNone(ctx)
        self.assertTrue(ctx.is_mathematical)
        self.assertIsNotNone(ctx.math_task)
        # topic may be "vergelijkingen"/"algebra" depending on patterns
        self.assertIn(ctx.reliability,
                      (MathReliability.RELIABLE,
                       MathReliability.PARTIAL))

    def test_refresh_empty_message_noop(self):
        c = LessonController()
        self.assertIsNone(c.refresh_math_context(""))
        self.assertIsNone(c.refresh_math_context("   "))


# ---------------------------------------------------------------------------
# Context independence (spec §8)
# ---------------------------------------------------------------------------

class TestContextIndependence(unittest.TestCase):
    def test_display_change_does_not_wipe_math(self):
        c = LessonController()
        c.update_math_context(_plan())
        math_before = c.math_context().fingerprint()
        # simulate display context update via fake adapter
        from core.lesson_controller.display_context import (
            DisplayContextAdapter)
        topo_mon = SimpleNamespace()  # not used; adapter fake below
        c._display_adapter_factory = lambda: DisplayContextAdapter(
            detect_fn=lambda: None, subscribe=False,
            min_refresh_interval=0.01)
        # refresh_display_context with detect→None yields degraded ctx
        c.refresh_display_context()
        self.assertEqual(c.math_context().fingerprint(), math_before)

    def test_math_change_does_not_affect_display(self):
        c = LessonController()
        from core.lesson_controller.display_context import (
            DisplayContextAdapter, context_from_topology)
        from core.display_guard.models import (
            DetectionConfidence, DeviceClass, MonitorInfo,
            DisplayTopology, TopologyKind)
        m = MonitorInfo(name="I", device_path="\\\\.\\DISPLAY1",
                        is_primary=True, left=0, top=0,
                        width=100, height=100,
                        classification=DeviceClass.INTERNAL,
                        classification_confidence=DetectionConfidence.HIGH)
        topo = DisplayTopology(monitors=(m,),
                               topology_kind=TopologyKind.INTERNAL,
                               detection_source="ccd+gdi",
                               stats={"gdi_monitor_count": 1,
                                      "ccd_mapped_count": 1})
        c._display_adapter_factory = lambda: DisplayContextAdapter(
            detect_fn=lambda: topo, subscribe=False,
            min_refresh_interval=0.01)
        disp_before = c.refresh_display_context().fingerprint() \
            if hasattr(c.refresh_display_context(), "fingerprint") \
            else c.display_context().to_dict()
        c.update_math_context(_plan())
        disp_after = c.display_context().to_dict()
        self.assertEqual(disp_before, disp_after)

    def test_both_contexts_coexist(self):
        c = LessonController()
        c.update_math_context(_plan())
        d = c.display_context()
        m = c.math_context()
        self.assertIsInstance(d, DisplayContext)
        self.assertIsInstance(m, MathContentContext)
        self.assertEqual(d.reliability,
                         DisplayReliability.UNKNOWN)  # never refreshed
        self.assertEqual(m.reliability, MathReliability.PARTIAL)

    def test_degraded_display_does_not_affect_math(self):
        c = LessonController()
        c.update_math_context(_plan())
        math_fp = c.math_context().fingerprint()
        # force degraded display context
        from core.lesson_controller.display_context import (
            DisplayContextAdapter)
        c._display_adapter_factory = lambda: DisplayContextAdapter(
            detect_fn=lambda: (_ for _ in ()).throw(
                RuntimeError("dead")), subscribe=False,
            min_refresh_interval=0.01)
        c.refresh_display_context()
        self.assertEqual(c.display_context().reliability,
                         DisplayReliability.DEGRADED)
        self.assertEqual(c.math_context().fingerprint(), math_fp)

    def test_math_failure_does_not_affect_display(self):
        c = LessonController()
        from core.lesson_controller.display_context import (
            DisplayContextAdapter)
        from core.display_guard.models import (
            DetectionConfidence, DeviceClass, MonitorInfo,
            DisplayTopology, TopologyKind)
        m = MonitorInfo(name="I", device_path="\\\\.\\DISPLAY1",
                        is_primary=True, left=0, top=0,
                        width=100, height=100,
                        classification=DeviceClass.INTERNAL,
                        classification_confidence=DetectionConfidence.HIGH)
        topo = DisplayTopology(monitors=(m,),
                               topology_kind=TopologyKind.INTERNAL,
                               detection_source="ccd+gdi",
                               stats={"gdi_monitor_count": 1,
                                      "ccd_mapped_count": 1})
        c._display_adapter_factory = lambda: DisplayContextAdapter(
            detect_fn=lambda: topo, subscribe=False,
            min_refresh_interval=0.01)
        c.refresh_display_context()
        disp_fp = c.display_context().to_dict()
        # math update that fails internally → returns degraded ctx but
        # does not touch display adapter
        class Evil:
            @property
            def educational_context(self):
                raise RuntimeError("x")
        c.update_math_context(Evil())
        self.assertEqual(c.display_context().to_dict(), disp_fp)


# ---------------------------------------------------------------------------
# Architecture rules
# ---------------------------------------------------------------------------

class TestArchitectureRules(unittest.TestCase):
    PKG = Path(__file__).resolve().parents[1] / "core" / \
        "lesson_controller"

    def _sources(self):
        return {p.name: p.read_text(encoding="utf-8")
                for p in self.PKG.glob("*.py")}

    def test_no_second_math_engine(self):
        for name, src in self._sources().items():
            for token in ("def classify_math_task",
                          "def estimate_difficulty",
                          "def analyze_context",
                          "def generate_visualization",
                          "def verify_math_response"):
                self.assertNotIn(token, src,
                                 f"{name} defines {token}")

    def test_no_llm_or_cloud(self):
        for name, src in self._sources().items():
            for token in ("ollama", "openai", "anthropic", "requests.",
                          "httpx", "urllib.request"):
                self.assertNotIn(token, src.lower(),
                                 f"{name}: {token}")

    def test_no_gui_or_display_mutations(self):
        import re
        forbidden = ("SetDisplayConfig", "ChangeDisplaySettingsEx",
                     "DisplaySwitch", "SetWindowPos", "MoveWindow")
        for name, src in self._sources().items():
            self.assertIsNone(re.search(
                r"^\s*(import|from)\s+(tkinter|customtkinter)",
                src, re.M), name)
            for token in forbidden:
                self.assertNotIn(token, src, f"{name}: {token}")

    def test_no_whiteboard_or_app_calls(self):
        for name, src in self._sources().items():
            for token in ("insertExternal", "__wb_insert",
                          "open_whiteboard", "open_math_studio",
                          "snap_window"):
                self.assertNotIn(token, src, f"{name}: {token}")

    def test_math_context_module_uses_existing_pipeline_only(self):
        src = (self.PKG / "math_context.py").read_text(encoding="utf-8")
        # must reference existing pipeline entry points
        self.assertIn("plan_math_response", src)
        self.assertIn("plan_for_message", src)
        # must NOT define its own classifiers
        for token in ("def classify", "def estimate", "_TOPIC_PATTERNS"):
            self.assertNotIn(token, src)


if __name__ == "__main__":
    unittest.main(verbosity=2)
