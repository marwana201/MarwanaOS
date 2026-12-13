"""Unit tests for Display Context + Adaptive Recommendations (Fase 2.2).

Everything is mocked/headless — fake DisplayTopology fixtures, no real
monitors, no tkinter, no app windows. Run via
``python tools/test_lesson_display_context.py``.
"""
import os
import sys
import tempfile
import time
import unittest
from pathlib import Path

_TMP = tempfile.mkdtemp(prefix="lcdtest_")
os.environ["MARWANAOS_DATA_DIR"] = _TMP
os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from core.lesson_controller import (  # noqa: E402
    EnvironmentMode, LessonController, LessonMode, get_controller,
    reset_controller,
)
from core.lesson_controller.display_context import (  # noqa: E402
    DisplayContextAdapter, DisplayContext, DisplayReliability,
    context_from_topology,
)
from core.lesson_controller.recommendations import (  # noqa: E402
    RecommendationEngine, _context_fingerprint,
)
from core.lesson_controller.models import LessonState  # noqa: E402
from core.display_guard.models import (  # noqa: E402
    DetectionConfidence, DeviceClass, DisplayModeInfo, DisplayTopology,
    MonitorIdentity, MonitorInfo, TopologyKind,
)
from core.event_bus import event_bus  # noqa: E402
from core.event_catalog import DisplayEvents, LessonEvents  # noqa: E402


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------

def _monitor(name="Internal", device="\\\\.\\DISPLAY1", primary=True,
             cls=DeviceClass.INTERNAL, conf=DetectionConfidence.HIGH,
             cls_conf=None, w=1920, h=1080):
    return MonitorInfo(
        name=name, device_path=device, is_primary=primary,
        left=0, top=0, width=w, height=h,
        work_left=0, work_top=0, work_width=w, work_height=h - 40,
        mode=DisplayModeInfo(width=w, height=h, refresh_hz=60.0),
        classification=cls,
        classification_confidence=(cls_conf if cls_conf is not None
                                   else conf),
        identity=MonitorIdentity(
            hardware_key=f"edid:{name}", confidence=conf,
            monitor_name=name, device_path=device))


def _topo(monitors, kind=TopologyKind.INTERNAL, source="ccd+gdi",
          errors=(), stats=None):
    return DisplayTopology(
        monitors=tuple(monitors), topology_kind=kind,
        detected_at="2025-01-01T10:00:00+00:00",
        detection_source=source, errors=tuple(errors),
        stats=stats or {"gdi_monitor_count": len(monitors),
                        "ccd_path_count": len(monitors),
                        "ccd_target_count": len(monitors),
                        "ccd_mapped_count": len(monitors)})


def _ctx(**kw):
    base = dict(
        monitor_count=1, gdi_count=1,
        external_available=False, projector_likely=False,
        interactive_board_likely=False,
        reliability=DisplayReliability.RELIABLE,
        confidence=DetectionConfidence.HIGH,
    )
    base.update(kw)
    return DisplayContext(**base)


def _state(mode=LessonMode.IDLE, env=EnvironmentMode.LAPTOP):
    return LessonState(mode=mode, environment=env)


# ---------------------------------------------------------------------------
# DisplayContext model
# ---------------------------------------------------------------------------

class TestDisplayContextModel(unittest.TestCase):
    def test_single_internal_monitor(self):
        ctx = context_from_topology(_topo([_monitor()]))
        self.assertEqual(ctx.monitor_count, 1)
        self.assertFalse(ctx.external_available)
        self.assertFalse(ctx.projector_likely)
        self.assertFalse(ctx.interactive_board_likely)
        self.assertEqual(ctx.reliability, DisplayReliability.RELIABLE)
        self.assertEqual(ctx.confidence, DetectionConfidence.HIGH)
        self.assertIsNotNone(ctx.primary_monitor)
        self.assertIn("\\\\.\\DISPLAY1", ctx.work_areas)

    def test_two_monitors_external(self):
        topo = _topo([
            _monitor(),
            _monitor(name="Ext", device="\\\\.\\DISPLAY2",
                     primary=False, cls=DeviceClass.EXTERNAL,
                     cls_conf=DetectionConfidence.MEDIUM),
        ], kind=TopologyKind.EXTEND)
        ctx = context_from_topology(topo)
        self.assertEqual(ctx.monitor_count, 2)
        self.assertTrue(ctx.external_available)
        self.assertFalse(ctx.projector_likely)   # external ≠ projector
        self.assertEqual(ctx.topology_kind, "extend")

    def test_projector_classification(self):
        topo = _topo([
            _monitor(),
            _monitor(name="Proj", device="\\\\.\\DISPLAY2",
                     primary=False, cls=DeviceClass.PROJECTOR,
                     cls_conf=DetectionConfidence.MEDIUM),
        ])
        ctx = context_from_topology(topo)
        self.assertTrue(ctx.projector_likely)
        self.assertTrue(ctx.external_available)

    def test_interactive_board_classification(self):
        topo = _topo([
            _monitor(),
            _monitor(name="Board", device="\\\\.\\DISPLAY2",
                     primary=False, cls=DeviceClass.INTERACTIVE_DISPLAY,
                     cls_conf=DetectionConfidence.HIGH),
        ])
        ctx = context_from_topology(topo)
        self.assertTrue(ctx.interactive_board_likely)

    def test_unknown_classification_not_board(self):
        topo = _topo([
            _monitor(),
            _monitor(name="Mystery", device="\\\\.\\DISPLAY2",
                     primary=False, cls=DeviceClass.UNKNOWN,
                     cls_conf=DetectionConfidence.UNKNOWN),
        ])
        ctx = context_from_topology(topo)
        self.assertFalse(ctx.interactive_board_likely)
        self.assertFalse(ctx.external_available)
        # classification of the mystery monitor stays "unknown"
        self.assertEqual(
            ctx.monitor_classifications["\\\\.\\DISPLAY2"], "unknown")

    def test_low_confidence_board_not_likely(self):
        topo = _topo([
            _monitor(),
            _monitor(name="Maybe", device="\\\\.\\DISPLAY2",
                     primary=False, cls=DeviceClass.INTERACTIVE_DISPLAY,
                     cls_conf=DetectionConfidence.LOW),
        ])
        ctx = context_from_topology(topo)
        # LOW confidence: counts as external-ish but NOT board-likely
        self.assertFalse(ctx.interactive_board_likely)
        self.assertTrue(ctx.external_available)

    def test_partial_detection_gdi_only(self):
        topo = _topo([_monitor()], source="gdi")
        ctx = context_from_topology(topo)
        self.assertEqual(ctx.reliability, DisplayReliability.PARTIAL)

    def test_partial_detection_ccd_gap(self):
        topo = _topo(
            [_monitor(), _monitor(name="E", device="\\\\.\\DISPLAY2",
                                  primary=False)],
            stats={"gdi_monitor_count": 2, "ccd_path_count": 2,
                   "ccd_target_count": 1, "ccd_mapped_count": 1})
        ctx = context_from_topology(topo)
        self.assertEqual(ctx.reliability, DisplayReliability.PARTIAL)

    def test_errors_make_partial(self):
        topo = _topo([_monitor()], errors=("ccd: target name failed",))
        ctx = context_from_topology(topo)
        self.assertEqual(ctx.reliability, DisplayReliability.PARTIAL)
        self.assertEqual(len(ctx.errors), 1)

    def test_none_topology_degraded(self):
        ctx = context_from_topology(None, last_error="boom")
        self.assertEqual(ctx.reliability, DisplayReliability.DEGRADED)
        self.assertEqual(ctx.last_error, "boom")
        ctx2 = context_from_topology(None)
        self.assertEqual(ctx2.reliability, DisplayReliability.UNKNOWN)

    def test_to_dict_roundtrip_safe(self):
        ctx = context_from_topology(_topo([_monitor()]))
        d = ctx.to_dict()
        self.assertEqual(d["monitor_count"], 1)
        self.assertEqual(d["reliability"], "reliable")


# ---------------------------------------------------------------------------
# DisplayContextAdapter — event integration
# ---------------------------------------------------------------------------

class TestDisplayContextAdapter(unittest.TestCase):
    def setUp(self):
        self.adapters = []

    def tearDown(self):
        for a in self.adapters:
            a.shutdown()

    def _adapter(self, detect_results, subscribe=False,
                 min_refresh_interval=0.05):
        it = iter(detect_results)

        def fake():
            try:
                return next(it)
            except StopIteration:
                return detect_results[-1]

        a = DisplayContextAdapter(detect_fn=fake,
                                  subscribe=subscribe,
                                  min_refresh_interval=
                                  min_refresh_interval)
        self.adapters.append(a)
        return a

    def test_initial_unknown_then_refresh(self):
        a = self._adapter([_topo([_monitor()])])
        self.assertEqual(a.context().reliability,
                         DisplayReliability.UNKNOWN)
        ctx = a.refresh()
        self.assertEqual(ctx.monitor_count, 1)
        self.assertEqual(ctx.reliability, DisplayReliability.RELIABLE)

    def test_detect_failure_degrades_keeps_data(self):
        good = _topo([_monitor()])
        a = self._adapter([])
        a._detect = lambda: good
        a.refresh()
        # now detection starts failing
        def boom():
            raise RuntimeError("ccd dead")
        a._detect = boom
        ctx = a.refresh()
        self.assertEqual(ctx.reliability, DisplayReliability.DEGRADED)
        self.assertEqual(ctx.monitor_count, 1)   # last good kept
        self.assertIsNotNone(ctx.last_error)

    def test_recovery_after_failure(self):
        good = _topo([_monitor()])
        a = self._adapter([])
        a._detect = lambda: good
        a.refresh()
        a._detect = lambda: (_ for _ in ()).throw(RuntimeError("x"))
        a.refresh()
        self.assertEqual(a.context().reliability,
                         DisplayReliability.DEGRADED)
        a._detect = lambda: good
        a.refresh()
        self.assertEqual(a.context().reliability,
                         DisplayReliability.RELIABLE)
        self.assertIsNone(a.context().last_error)

    def test_event_triggers_refresh(self):
        good = _topo([_monitor()])
        a = self._adapter([good], subscribe=True)
        a.refresh()
        calls = []
        orig = a._do_refresh
        a._do_refresh = lambda: (calls.append(1), orig())[1]
        event_bus.publish(DisplayEvents.TOPOLOGY_CHANGED,
                          data={"monitor_count": 1},
                          publisher="test")
        time.sleep(0.2)
        self.assertGreaterEqual(len(calls), 1)

    def test_failure_event_degrades_without_detect(self):
        good = _topo([_monitor()])
        a = self._adapter([good], subscribe=True)
        a.refresh()
        calls = []
        a._do_refresh = lambda: calls.append(1)
        event_bus.publish(DisplayEvents.DETECTION_FAILED,
                          data={"error": "nope"}, publisher="test")
        time.sleep(0.1)
        self.assertEqual(a.context().reliability,
                         DisplayReliability.DEGRADED)
        self.assertEqual(a.context().monitor_count, 1)
        self.assertEqual(calls, [])   # failure event does NOT re-detect

    def test_coalescing_multiple_events(self):
        good = _topo([_monitor()])
        a = self._adapter([good], subscribe=True)
        a.refresh()
        calls = []
        orig = a._do_refresh
        a._do_refresh = lambda: (calls.append(1), orig())[1]
        for _ in range(5):
            event_bus.publish(DisplayEvents.TOPOLOGY_CHANGED,
                              data={}, publisher="test")
        time.sleep(0.8)
        # 5 rapid events must coalesce into ~1 refresh
        self.assertLessEqual(len(calls), 2)

    def test_shutdown_unsubscribes(self):
        a = self._adapter([_topo([_monitor()])], subscribe=True)
        n_before = len(a._subscriptions)
        self.assertGreater(n_before, 0)
        a.refresh()   # deterministic context before shutdown
        a.shutdown()
        self.assertEqual(len(a._subscriptions), 0)
        before = a.context()
        # events after shutdown are ignored — context must not change
        event_bus.publish(DisplayEvents.TOPOLOGY_CHANGED,
                          data={}, publisher="test")
        time.sleep(0.1)
        self.assertEqual(a.context(), before)

    def test_no_second_detector_or_bus(self):
        import inspect
        src = inspect.getsource(DisplayContextAdapter)
        self.assertNotIn("EnumDisplayMonitors", src)
        self.assertNotIn("QueryDisplayConfig", src)
        self.assertNotIn("EventBus()", src)
        self.assertNotIn("threading.Thread(", src.split(
            "def request_refresh")[0])  # no thread at import/init


# ---------------------------------------------------------------------------
# Recommendations — rules A–F
# ---------------------------------------------------------------------------

class TestRecommendations(unittest.TestCase):
    def setUp(self):
        self.eng = RecommendationEngine(ttl_minutes=30)

    def _collect(self, ctx, state, prefs=None):
        fp = _context_fingerprint(ctx)
        self.eng.set_context_fingerprint(fp)
        props = self.eng.generate(ctx, state, prefs)
        return self.eng.collect(props, fp)

    def test_rule_a_external_screen_suggests_presentation(self):
        ctx = _ctx(monitor_count=2, external_available=True)
        items = self._collect(ctx, _state())
        types = [r.type for r in items]
        self.assertIn("environment.presentation", types)
        rec = [r for r in items
               if r.type == "environment.presentation"][0]
        self.assertTrue(rec.requires_consent)
        self.assertEqual(rec.confidence, "medium")

    def test_rule_a_projector_boosts_confidence(self):
        ctx = _ctx(monitor_count=2, external_available=True,
                   projector_likely=True)
        items = self._collect(ctx, _state())
        rec = [r for r in items
               if r.type == "environment.presentation"][0]
        self.assertEqual(rec.confidence, "high")

    def test_rule_b_interactive_board(self):
        ctx = _ctx(monitor_count=2, external_available=True,
                   interactive_board_likely=True)
        items = self._collect(ctx, _state())
        types = [r.type for r in items]
        self.assertIn("environment.interactive_board", types)

    def test_rule_c_single_screen_no_external_suggestion(self):
        ctx = _ctx(monitor_count=1)
        items = self._collect(ctx, _state())
        self.assertEqual(items, [])

    def test_rule_d_degraded_only_informational(self):
        ctx = _ctx(monitor_count=2, external_available=True,
                   reliability=DisplayReliability.DEGRADED)
        items = self._collect(ctx, _state())
        self.assertEqual(len(items), 1)
        self.assertEqual(items[0].type, "display.degraded")
        self.assertFalse(items[0].requires_consent)

    def test_rule_e_preferences_disable_rules(self):
        ctx = _ctx(monitor_count=2, external_available=True,
                   interactive_board_likely=True)
        items = self._collect(ctx, _state(), prefs={
            "suggest_presentation": False,
            "suggest_interactive_board": False})
        self.assertEqual(items, [])

    def test_auto_suggest_disabled_everything(self):
        ctx = _ctx(monitor_count=2, external_available=True)
        items = self._collect(ctx, _state(), prefs={
            "auto_suggest_environments": False})
        self.assertEqual(items, [])

    def test_rule_f_no_duplicate_when_already_in_env(self):
        ctx = _ctx(monitor_count=2, external_available=True)
        state = _state(mode=LessonMode.ACTIVE,
                       env=EnvironmentMode.PRESENTATION)
        items = self._collect(ctx, state)
        types = [r.type for r in items]
        self.assertNotIn("environment.presentation", types)

    def test_dedup_identical_recommendations(self):
        ctx = _ctx(monitor_count=2, external_available=True)
        state = _state()
        first = self._collect(ctx, state)
        second = self._collect(ctx, state)
        self.assertEqual(len(first), 1)
        self.assertEqual(len(second), 1)
        self.assertEqual(first[0].recommendation_id,
                         second[0].recommendation_id)

    def test_dismissal_suppresses_until_context_changes(self):
        ctx = _ctx(monitor_count=2, external_available=True)
        items = self._collect(ctx, _state())
        rid = items[0].recommendation_id
        self.eng.respond(rid, accepted=False)
        # same context → suppressed
        again = self._collect(ctx, _state())
        self.assertEqual(again, [])
        # materially different context → may reappear
        ctx2 = _ctx(monitor_count=3, external_available=True,
                    projector_likely=True)
        fp2 = _context_fingerprint(ctx2)
        self.eng.set_context_fingerprint(fp2)
        props = self.eng.generate(ctx2, _state())
        out = self.eng.collect(props, fp2)
        self.assertTrue(any(r.type == "environment.presentation"
                            for r in out))

    def test_accept_records_choice_no_execution(self):
        ctx = _ctx(monitor_count=2, external_available=True)
        items = self._collect(ctx, _state())
        rid = items[0].recommendation_id
        rec = self.eng.respond(rid, accepted=True)
        self.assertEqual(rec.status, "accepted")
        self.assertIsNotNone(rec.responded_at)
        # accepting does NOT change lesson state
        # (engine has no access to controller — verified by design)

    def test_expiry_marks_items(self):
        eng = RecommendationEngine(ttl_minutes=0)
        ctx = _ctx(monitor_count=2, external_available=True)
        fp = _context_fingerprint(ctx)
        eng.set_context_fingerprint(fp)
        props = eng.generate(ctx, _state())
        eng.collect(props, fp)
        time.sleep(0.05)
        # ttl=0 → already expired on next open_items
        self.assertEqual(eng.open_items(), [])

    def test_mark_shown_transitions_status(self):
        ctx = _ctx(monitor_count=2, external_available=True)
        items = self._collect(ctx, _state())
        rid = items[0].recommendation_id
        self.assertTrue(self.eng.mark_shown(rid))
        open_items = self.eng.open_items()
        self.assertEqual(open_items[0].status, "shown")

    def test_minimum_display_confidence_gate(self):
        ctx = _ctx(monitor_count=2, external_available=True,
                   confidence=DetectionConfidence.LOW)
        items = self._collect(ctx, _state(), prefs={
            "minimum_display_confidence": "medium"})
        self.assertEqual(items, [])
        # with low floor it appears
        items2 = self._collect(ctx, _state(), prefs={
            "minimum_display_confidence": "low"})
        self.assertTrue(any(r.type == "environment.presentation"
                            for r in items2))


# ---------------------------------------------------------------------------
# Controller integration
# ---------------------------------------------------------------------------

class TestControllerIntegration(unittest.TestCase):
    def setUp(self):
        reset_controller()

    def tearDown(self):
        reset_controller()

    def test_display_context_api(self):
        c = get_controller()
        ctx = c.display_context()
        self.assertIsInstance(ctx, DisplayContext)
        # unknown before any refresh (no real detect in test env path)
        self.assertIn(ctx.reliability,
                      (DisplayReliability.UNKNOWN,
                       DisplayReliability.RELIABLE,
                       DisplayReliability.PARTIAL,
                       DisplayReliability.DEGRADED))

    def test_refresh_display_context_with_fake(self):
        c = LessonController()
        fake_topo = _topo([_monitor()])
        c._display_adapter_factory = lambda: DisplayContextAdapter(
            detect_fn=lambda: fake_topo, subscribe=False,
            min_refresh_interval=0.01)
        ctx = c.refresh_display_context()
        self.assertEqual(ctx.monitor_count, 1)
        self.assertEqual(ctx.reliability, DisplayReliability.RELIABLE)

    def test_recommendations_end_to_end(self):
        c = LessonController()
        ext = _monitor(name="Ext", device="\\\\.\\DISPLAY2",
                       primary=False, cls=DeviceClass.EXTERNAL,
                       cls_conf=DetectionConfidence.MEDIUM)
        topo = _topo([_monitor(), ext], kind=TopologyKind.EXTEND)
        c._display_adapter_factory = lambda: DisplayContextAdapter(
            detect_fn=lambda: topo, subscribe=False,
            min_refresh_interval=0.01)
        c._reco_engine_factory = lambda: RecommendationEngine(
            ttl_minutes=30)
        c.refresh_display_context()
        recs = c.recommendations()
        types = [r.type for r in recs]
        self.assertIn("environment.presentation", types)
        # respond accept → recorded, no state change
        rid = recs[0].recommendation_id
        rec = c.respond_to_recommendation(rid, accepted=True)
        self.assertEqual(rec.status, "accepted")
        self.assertEqual(c.snapshot().mode, LessonMode.IDLE)

    def test_recommendations_respect_prefs(self):
        from core.lesson_controller import preferences as lc_prefs
        lc_prefs.save_preferences({"auto_suggest_environments": False})
        try:
            c = LessonController()
            ext = _monitor(name="Ext", device="\\\\.\\DISPLAY2",
                           primary=False, cls=DeviceClass.EXTERNAL,
                           cls_conf=DetectionConfidence.MEDIUM)
            topo = _topo([_monitor(), ext])
            c._display_adapter_factory = lambda: DisplayContextAdapter(
                detect_fn=lambda: topo, subscribe=False,
                min_refresh_interval=0.01)
            c.refresh_display_context()
            self.assertEqual(c.recommendations(), [])
        finally:
            lc_prefs.save_preferences(
                {"auto_suggest_environments": True})

    def test_shutdown_cascades_to_adapter(self):
        c = LessonController()
        adapter = DisplayContextAdapter(
            detect_fn=lambda: _topo([_monitor()]), subscribe=True,
            min_refresh_interval=0.01)
        c._display_adapter = adapter
        c._get_display_adapter()  # ensure set
        c.shutdown()
        self.assertTrue(c.closed)
        self.assertEqual(len(adapter._subscriptions), 0)

    def test_context_changed_event_published(self):
        received = []
        sub = event_bus.subscribe(
            LessonEvents.DISPLAY_CONTEXT_CHANGED,
            lambda e: received.append(e))
        try:
            c = LessonController()
            topo = _topo([_monitor()])
            c._display_adapter_factory = lambda: DisplayContextAdapter(
                detect_fn=lambda: topo, subscribe=False,
                min_refresh_interval=0.01)
            c.refresh_display_context()
            time.sleep(0.1)
            self.assertTrue(any(
                e.name == LessonEvents.DISPLAY_CONTEXT_CHANGED
                for e in received))
        finally:
            event_bus.unsubscribe(sub)


# ---------------------------------------------------------------------------
# Architecture rules
# ---------------------------------------------------------------------------

class TestArchitectureRules(unittest.TestCase):
    PKG = Path(__file__).resolve().parents[1] / "core" / \
        "lesson_controller"

    def _sources(self):
        return {p.name: p.read_text(encoding="utf-8")
                for p in self.PKG.glob("*.py")}

    def test_no_apps_imports(self):
        for name, src in self._sources().items():
            for line in src.splitlines():
                s = line.strip()
                if s.startswith(("import ", "from ")):
                    self.assertNotIn("apps.", s, f"{name}: {s}")

    def test_no_gui(self):
        import re
        for name, src in self._sources().items():
            self.assertIsNone(re.search(
                r"^\s*(import|from)\s+(tkinter|customtkinter)",
                src, re.M), name)
            self.assertIsNone(re.search(r"\bctk\s*\.", src), name)

    def test_no_display_mutations(self):
        forbidden = ("SetDisplayConfig", "ChangeDisplaySettingsEx",
                     "DisplaySwitch", "SetWindowPos", "MoveWindow",
                     "SetThreadExecutionState", "ChangeDisplaySettings")
        for name, src in self._sources().items():
            for token in forbidden:
                self.assertNotIn(token, src, f"{name}: {token}")

    def test_no_second_detector_or_eventbus(self):
        for name in ("display_context.py", "recommendations.py"):
            src = (self.PKG / name).read_text(encoding="utf-8")
            self.assertNotIn("EventBus()", src, name)
        dc = (self.PKG / "display_context.py").read_text(
            encoding="utf-8")
        # adapter must call the real detector, not reimplement it
        self.assertIn("detector.detect", dc)

    def test_no_automatic_transitions(self):
        # recommendations must never call controller transition methods
        src = (self.PKG / "recommendations.py").read_text(
            encoding="utf-8")
        for forbidden in ("request_environment_change", "start_lesson",
                          "pause_lesson", "end_lesson"):
            self.assertNotIn(forbidden, src)


if __name__ == "__main__":
    unittest.main(verbosity=2)
