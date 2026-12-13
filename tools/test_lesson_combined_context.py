"""Unit tests for Combined Lesson Context (Fase 2.4).

Headless, deterministic. Uses real DisplayContext / MathContentContext /
LessonState models plus controlled fixtures. Run via
``python tools/test_lesson_combined_context.py``.
"""
import os
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

_TMP = tempfile.mkdtemp(prefix="lcctest_")
os.environ["MARWANAOS_DATA_DIR"] = _TMP
os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from core.lesson_controller import (  # noqa: E402
    CombinedLessonContext, EnvironmentMode, LessonController,
    LessonMode, LessonState, OverallReliability,
    combine_lesson_context, derive_signals,
)
from core.lesson_controller.combined_context import (  # noqa: E402
    publish_combined_context_changed,
)
from core.lesson_controller.display_context import (  # noqa: E402
    DisplayContext, DisplayContextAdapter, DisplayReliability,
)
from core.lesson_controller.math_context import (  # noqa: E402
    MathContentContext, MathReliability,
)
from core.display_guard.models import (  # noqa: E402
    DetectionConfidence, DeviceClass, DisplayTopology, MonitorInfo,
    TopologyKind,
)
from core.event_bus import event_bus  # noqa: E402
from core.event_catalog import LessonEvents  # noqa: E402
from core.math_intelligence import MathResponsePlan  # noqa: E402


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------

def _disp(reliability=DisplayReliability.RELIABLE, *,
          count=1, external=False, projector=False, board=False,
          conf=DetectionConfidence.HIGH):
    return DisplayContext(
        monitor_count=count, gdi_count=count,
        external_available=external, projector_likely=projector,
        interactive_board_likely=board,
        reliability=reliability, confidence=conf,
        detected_at="2025-01-01T00:00:00+00:00")


def _math(reliability=MathReliability.RELIABLE, *,
          topic="algebra", viz=False, viz_type="function_graph",
          is_math=True, representations=("formula", "graph")):
    return MathContentContext(
        is_mathematical=is_math, subject_area="mathematics",
        topic=topic, math_task="math_explanation",
        task_type="education",
        representations=representations if viz else (),
        visualization_available=viz, visualization_type=viz_type,
        difficulty_level=2, education_level="vmbo",
        confidence=0.8, is_uncertain=False,
        source="test", detected_at="2025-01-01T00:00:00+00:00",
        reliability=reliability)


def _state(mode=LessonMode.IDLE, env=EnvironmentMode.LAPTOP,
           revision=0):
    return LessonState(mode=mode, environment=env, revision=revision)


def _topo(count=1, external=False):
    mons = []
    for i in range(count):
        mons.append(MonitorInfo(
            name=f"M{i}", device_path=f"\\\\.\\DISPLAY{i+1}",
            is_primary=(i == 0), left=i * 1920, top=0,
            width=1920, height=1080,
            classification=(DeviceClass.EXTERNAL if external
                            else DeviceClass.INTERNAL),
            classification_confidence=DetectionConfidence.HIGH))
    return DisplayTopology(
        monitors=tuple(mons),
        topology_kind=(TopologyKind.EXTEND if count > 1
                       else TopologyKind.INTERNAL),
        detection_source="ccd+gdi",
        stats={"gdi_monitor_count": count, "ccd_mapped_count": count},
        detected_at="2025-01-01T00:00:00+00:00")


def _plan(**kw):
    base = dict(math_task="math_explanation", task_type="education",
                verification=(), verification_targets=(),
                visualization=None, explanation_strategy="steps",
                didactic_notes=(), confidence=0.7,
                plan_version="1.0")
    base.update(kw)
    return MathResponsePlan(**base)


# ---------------------------------------------------------------------------
# 1. Basiscombinaties — reliability ladder
# ---------------------------------------------------------------------------

class TestReliabilityFusion(unittest.TestCase):
    def test_reliable_both(self):
        c = combine_lesson_context(_disp(), _math(), _state())
        self.assertEqual(c.display_reliability, "reliable")
        self.assertEqual(c.math_reliability, "reliable")
        self.assertEqual(c.overall_reliability, "reliable")
        self.assertEqual(c.context_warnings, ())

    def test_unknown_math(self):
        c = combine_lesson_context(
            _disp(), _math(MathReliability.UNKNOWN, is_math=False,
                           topic=None), _state())
        self.assertEqual(c.overall_reliability, "unknown")
        self.assertIn("math:unknown", c.context_warnings)
        self.assertEqual(c.monitor_count, 1)   # display data kept

    def test_unknown_display(self):
        c = combine_lesson_context(
            _disp(DisplayReliability.UNKNOWN, count=0),
            _math(), _state())
        self.assertEqual(c.overall_reliability, "unknown")
        self.assertIn("display:unknown", c.context_warnings)
        self.assertEqual(c.topic, "algebra")   # math data kept

    def test_both_partial(self):
        c = combine_lesson_context(
            _disp(DisplayReliability.PARTIAL),
            _math(MathReliability.PARTIAL), _state())
        self.assertEqual(c.overall_reliability, "partial")
        self.assertIn("both_contexts_partial", c.signals)
        self.assertIn("display:partial", c.context_warnings)
        self.assertIn("math:partial", c.context_warnings)

    def test_degraded_display_reliable_math(self):
        c = combine_lesson_context(
            _disp(DisplayReliability.DEGRADED),
            _math(), _state())
        self.assertEqual(c.overall_reliability, "degraded")
        self.assertEqual(c.math_reliability, "reliable")
        self.assertIn("context_source_degraded", c.signals)

    def test_reliable_display_degraded_math(self):
        c = combine_lesson_context(
            _disp(), _math(MathReliability.DEGRADED), _state())
        self.assertEqual(c.overall_reliability, "degraded")

    def test_both_degraded(self):
        c = combine_lesson_context(
            _disp(DisplayReliability.DEGRADED),
            _math(MathReliability.DEGRADED), _state())
        self.assertEqual(c.overall_reliability, "degraded")

    def test_both_unknown(self):
        c = combine_lesson_context(
            _disp(DisplayReliability.UNKNOWN, count=0),
            _math(MathReliability.UNKNOWN, is_math=False, topic=None),
            _state())
        self.assertEqual(c.overall_reliability, "unknown")

    def test_partial_never_upgraded_by_other_source(self):
        # reliable math must NOT lift a partial display
        c = combine_lesson_context(
            _disp(DisplayReliability.PARTIAL),
            _math(), _state())
        self.assertEqual(c.overall_reliability, "partial")

    def test_overall_never_exceeds_weakest(self):
        for d_rel in DisplayReliability:
            for m_rel in MathReliability:
                c = combine_lesson_context(
                    _disp(d_rel), _math(m_rel), _state())
                rank = {"unknown": 0, "degraded": 1,
                        "partial": 2, "reliable": 3}
                self.assertLessEqual(
                    rank[c.overall_reliability],
                    min(rank[d_rel.value], rank[m_rel.value]))

    def test_none_inputs_safe(self):
        c = combine_lesson_context(None, None, None)
        self.assertEqual(c.overall_reliability, "unknown")
        self.assertIsInstance(c, CombinedLessonContext)

    def test_deterministic(self):
        a = combine_lesson_context(_disp(), _math(), _state())
        b = combine_lesson_context(_disp(), _math(), _state())
        self.assertEqual(a.fingerprint(), b.fingerprint())

    def test_inputs_not_mutated(self):
        d, m, s = _disp(), _math(), _state()
        df, mf = d.to_dict(), m.fingerprint()
        combine_lesson_context(d, m, s)
        self.assertEqual(d.to_dict(), df)
        self.assertEqual(m.fingerprint(), mf)


# ---------------------------------------------------------------------------
# 2. Wiskundige contexten — signals & field preservation
# ---------------------------------------------------------------------------

class TestContentScenarios(unittest.TestCase):
    def test_functions_external_monitor(self):
        c = combine_lesson_context(
            _disp(count=2, external=True),
            _math(topic="functies", viz=True),
            _state(mode=LessonMode.ACTIVE,
                   env=EnvironmentMode.LAPTOP, revision=4))
        self.assertTrue(c.external_available)
        self.assertEqual(c.topic, "functies")
        self.assertEqual(c.environment_mode, "laptop")  # no auto-switch
        self.assertIn("external_display_with_math_visualization",
                      c.signals)
        self.assertIn("math_context_available", c.signals)

    def test_geometry_interactive_board(self):
        c = combine_lesson_context(
            _disp(count=2, board=True),
            _math(topic="meetkunde"), _state())
        self.assertTrue(c.interactive_board_likely)
        self.assertIn("interactive_board_with_geometry_context",
                      c.signals)

    def test_geometry_non_board_no_signal(self):
        c = combine_lesson_context(
            _disp(count=2, external=True),   # external, not a board
            _math(topic="meetkunde"), _state())
        self.assertNotIn("interactive_board_with_geometry_context",
                         c.signals)

    def test_statistics_projector(self):
        c = combine_lesson_context(
            _disp(count=2, external=True, projector=True),
            _math(topic="statistiek", viz=True,
                  viz_type="statistics_bar",
                  representations=("statistics_chart",)),
            _state())
        self.assertTrue(c.projector_likely)
        self.assertEqual(c.topic, "statistiek")
        self.assertIn("external_display_with_math_visualization",
                      c.signals)

    def test_fractions_laptop_single_screen(self):
        c = combine_lesson_context(
            _disp(count=1), _math(topic="breuken", viz=False),
            _state())
        self.assertIn("math_lesson_single_screen", c.signals)
        self.assertNotIn("external_display_with_math_visualization",
                         c.signals)

    def test_math_without_visualization_no_viz_signal(self):
        c = combine_lesson_context(
            _disp(count=2, external=True),
            _math(viz=False), _state())
        self.assertFalse(c.visualization_available)
        self.assertNotIn("external_display_with_math_visualization",
                         c.signals)

    def test_unreliable_display_blocks_positive_signals(self):
        c = combine_lesson_context(
            _disp(DisplayReliability.DEGRADED, count=2,
                  external=True, conf=DetectionConfidence.HIGH),
            _math(viz=True), _state())
        self.assertNotIn("external_display_with_math_visualization",
                         c.signals)
        self.assertIn("display_context_unreliable", c.signals)

    def test_unknown_math_blocks_math_signals(self):
        c = combine_lesson_context(
            _disp(count=2, external=True),
            _math(MathReliability.UNKNOWN, is_math=False, topic=None,
                  viz=False), _state())
        self.assertNotIn("math_context_available", c.signals)
        self.assertNotIn("external_display_with_math_visualization",
                         c.signals)

    def test_derive_signals_sorted_and_pure(self):
        s1 = derive_signals(_disp(), _math(), _state())
        s2 = derive_signals(_disp(), _math(), _state())
        self.assertEqual(s1, s2)
        self.assertEqual(s1, tuple(sorted(s1)))


# ---------------------------------------------------------------------------
# 3. Controller integration + independence
# ---------------------------------------------------------------------------

class TestControllerCombined(unittest.TestCase):
    def setUp(self):
        self._ctrls = []

    def tearDown(self):
        for c in self._ctrls:
            try:
                c.shutdown()
            except Exception:
                pass

    def _mk(self, **kw):
        from core.lesson_controller.state import LessonController
        c = LessonController()
        self._ctrls.append(c)
        return c

    def _display_factory(self, topo_getter):
        def factory():
            return DisplayContextAdapter(
                detect_fn=lambda: topo_getter(), subscribe=False,
                min_refresh_interval=0.01)
        return factory

    def test_initial_combined_unknown(self):
        c = self._mk()
        ctx = c.combined_context()
        self.assertIsInstance(ctx, CombinedLessonContext)
        self.assertEqual(ctx.overall_reliability, "unknown")

    def test_display_update_preserves_math(self):
        c = self._mk()
        c.update_math_context(_plan())
        math_fp = c.math_context().fingerprint()
        holder = {"topo": _topo(1)}
        c._display_adapter_factory = self._display_factory(
            lambda: holder["topo"])
        c.refresh_display_context()
        self.assertEqual(c.math_context().fingerprint(), math_fp)
        self.assertEqual(c.combined_context().monitor_count, 1)

    def test_math_update_preserves_display(self):
        c = self._mk()
        holder = {"topo": _topo(2, external=True)}
        c._display_adapter_factory = self._display_factory(
            lambda: holder["topo"])
        c.refresh_display_context()
        disp_fp = c.display_context().to_dict()
        c.update_math_context(_plan())
        self.assertEqual(c.display_context().to_dict(), disp_fp)
        self.assertEqual(c.combined_context().monitor_count, 2)
        self.assertTrue(c.combined_context().external_available)

    def test_lifecycle_update_preserves_both_contexts(self):
        c = self._mk()
        holder = {"topo": _topo(1)}
        c._display_adapter_factory = self._display_factory(
            lambda: holder["topo"])
        c.refresh_display_context()
        c.update_math_context(_plan())
        d_fp = c.display_context().to_dict()
        m_fp = c.math_context().fingerprint()
        c.start_lesson()
        c.begin_active()
        self.assertEqual(c.display_context().to_dict(), d_fp)
        self.assertEqual(c.math_context().fingerprint(), m_fp)
        # combined reflects new lifecycle
        self.assertEqual(c.combined_context().lesson_mode, "active")

    def test_combined_reflects_current_sources(self):
        c = self._mk()
        holder = {"topo": _topo(2, external=True)}
        c._display_adapter_factory = self._display_factory(
            lambda: holder["topo"])
        c.refresh_display_context()
        ri = SimpleNamespace(
            understanding=SimpleNamespace(primary_task="education"),
            math_profile=SimpleNamespace(math_task="math_explanation"),
            capabilities=(),
            difficulty=SimpleNamespace(difficulty_level=3,
                                       difficulty_confidence=0.9,
                                       is_uncertain=False),
            educational_context=SimpleNamespace(
                subject="mathematics", topic="meetkunde",
                learning_objective="toevoegen", lesson_phase="oefenen",
                education_level="havo", is_uncertain=False,
                confidence=0.9, prior_knowledge=()))
        c.update_math_context(ri)
        ctx = c.combined_context()
        self.assertEqual(ctx.topic, "meetkunde")
        self.assertEqual(ctx.monitor_count, 2)
        self.assertTrue(ctx.external_available)
        self.assertEqual(ctx.lesson_mode, "idle")

    def test_failed_source_update_keeps_other(self):
        c = self._mk()
        c.update_math_context(_plan())
        m_fp = c.math_context().fingerprint()
        # math update that fails inside the adapter → None, old kept
        class Evil:
            @property
            def math_task(self):
                raise RuntimeError("boom")
        self.assertIsNone(c.update_math_context(Evil()))
        self.assertEqual(c.math_context().fingerprint(), m_fp)
        # combined still valid
        self.assertIsNotNone(c.combined_context())


# ---------------------------------------------------------------------------
# 4. Events
# ---------------------------------------------------------------------------

class TestCombinedEvents(unittest.TestCase):
    def setUp(self):
        self._ctrls = []
        self.received = []
        self._sub = event_bus.subscribe(
            LessonEvents.COMBINED_CONTEXT_CHANGED,
            lambda e: self.received.append(e))

    def tearDown(self):
        event_bus.unsubscribe(self._sub)
        for c in self._ctrls:
            try:
                c.shutdown()
            except Exception:
                pass

    def _mk(self):
        c = LessonController()
        self._ctrls.append(c)
        return c

    def _drain(self):
        self.received.clear()

    def test_event_on_math_update(self):
        c = self._mk()
        c.combined_context()          # lazy initial build
        self._drain()
        c.update_math_context(_plan())
        self.assertTrue(self.received)
        d = self.received[-1].data
        self.assertIn("overall_reliability", d)
        self.assertIn("signals", d)

    def test_no_duplicate_event_identical_update(self):
        c = self._mk()
        c.combined_context()
        plan = _plan()
        c.update_math_context(plan)
        self._drain()
        c.update_math_context(plan)   # identical → no event
        c.refresh_combined_context()  # same fp → no event
        self.assertEqual(self.received, [])

    def test_display_refresh_triggers_recompute(self):
        c = self._mk()
        holder = {"topo": _topo(1)}
        c._display_adapter_factory = lambda: DisplayContextAdapter(
            detect_fn=lambda: holder["topo"], subscribe=False,
            min_refresh_interval=0.01)
        c.combined_context()
        self._drain()
        holder["topo"] = _topo(2, external=True)
        c.refresh_display_context()
        self.assertTrue(self.received)
        ctx = c.combined_context()
        self.assertEqual(ctx.monitor_count, 2)
        self.assertTrue(ctx.external_available)

    def test_display_event_bus_path_updates_combined(self):
        """Async path: display.* event → adapter refresh →
        lesson.display_context.changed → controller refusion."""
        c = self._mk()
        holder = {"topo": _topo(1)}
        c._display_adapter_factory = lambda: DisplayContextAdapter(
            detect_fn=lambda: holder["topo"], subscribe=True,
            min_refresh_interval=0.01)
        c.display_context()           # creates adapter + subscription
        c.combined_context()
        self._drain()
        holder["topo"] = _topo(2, external=True)
        event_bus.publish(
            "display.topology.changed",
            data={"reason": "test"}, publisher="test")
        # Fase 2: the adapter's initial detect may make this event
        # take the coalesced/deferred path — poll briefly for the
        # async refresh + refusion instead of asserting instantly.
        import time as _time
        deadline = _time.monotonic() + 2.0
        ctx = c.combined_context()
        while ctx.monitor_count != 2 and _time.monotonic() < deadline:
            _time.sleep(0.02)
            ctx = c.combined_context()
        self.assertEqual(ctx.monitor_count, 2)
        self.assertTrue(any(
            e.name == LessonEvents.COMBINED_CONTEXT_CHANGED
            for e in self.received))

    def test_lifecycle_transition_triggers_recompute(self):
        c = self._mk()
        c.combined_context()
        self._drain()
        c.start_lesson()
        kinds = [e.data.get("lesson_mode") for e in self.received
                 if e.name == LessonEvents.COMBINED_CONTEXT_CHANGED]
        self.assertIn("preparing", kinds)

    def test_compact_payload_no_internal_objects(self):
        c = self._mk()
        c.combined_context()
        self._drain()
        c.update_math_context(_plan())
        self.assertTrue(self.received)
        e = self.received[-1]
        blob = str(e.data)
        self.assertLess(len(blob), 1200)
        for forbidden in ("device_path", "DISPLAY", "primary_monitor",
                          "MathResponsePlan", "verification_targets",
                          "didactic_notes"):
            self.assertNotIn(forbidden, blob)


# ---------------------------------------------------------------------------
# 5. Architecture rules
# ---------------------------------------------------------------------------

class TestArchitectureRules(unittest.TestCase):
    PKG = Path(__file__).resolve().parents[1] / "core" / \
        "lesson_controller"

    def _sources(self):
        return {p.name: p.read_text(encoding="utf-8")
                for p in self.PKG.glob("*.py")}

    def test_no_second_detector_or_detector_import(self):
        for name, src in self._sources().items():
            if name == "combined_context.py":
                self.assertNotIn("detector", src)
                self.assertNotIn("display_guard.detector", src)
            self.assertNotIn("def detect(", src)

    def test_no_second_math_engine(self):
        for name, src in self._sources().items():
            for token in ("def classify_math_task",
                          "def estimate_difficulty",
                          "def analyze_context",
                          "def generate_visualization",
                          "def verify_math_response"):
                self.assertNotIn(token, src, f"{name}: {token}")

    def test_no_llm_cloud_or_gui(self):
        import re
        for name, src in self._sources().items():
            for token in ("ollama", "openai", "anthropic", "httpx",
                          "urllib.request", "requests."):
                self.assertNotIn(token, src.lower(),
                                 f"{name}: {token}")
            self.assertIsNone(re.search(
                r"^\s*(import|from)\s+(tkinter|customtkinter)",
                src, re.M), name)

    def test_no_display_or_window_mutations(self):
        for name, src in self._sources().items():
            for token in ("SetDisplayConfig", "DisplaySwitch",
                          "SetWindowPos", "MoveWindow",
                          "ChangeDisplaySettingsEx"):
                self.assertNotIn(token, src, f"{name}: {token}")

    def test_no_app_or_whiteboard_calls(self):
        import re
        for name, src in self._sources().items():
            for token in ("insertExternal", "__wb_insert",
                          "open_whiteboard", "open_math_studio",
                          "snap_window"):
                self.assertNotIn(token, src, f"{name}: {token}")
            self.assertIsNone(re.search(
                r"^\s*(import|from)\s+apps\b", src, re.M), name)

    def test_no_new_polling_thread_in_combined(self):
        src = (self.PKG / "combined_context.py").read_text(
            encoding="utf-8")
        self.assertNotIn("threading.Thread", src)
        self.assertNotIn("while True", src)
        self.assertNotIn("time.sleep", src)

    def test_combined_module_pure_function(self):
        src = (self.PKG / "combined_context.py").read_text(
            encoding="utf-8")
        # combine must not publish events or touch the bus itself
        combine_src = src.split("def publish_combined_context_changed")[0]
        self.assertNotIn("event_bus", combine_src)
        self.assertNotIn("publish(", combine_src)


if __name__ == "__main__":
    unittest.main(verbosity=2)
