"""Unit tests for the Fase 2.6 Recommendation UI Adapter + panel
source boundaries.

The adapter is headless: a FakeController stands in for the
LessonController so data handling, interaction forwarding, events
and lifecycle can be verified without Tkinter. The panel file is
checked statically for architecture boundaries (no detector/math
calls, no focus steal, no second engine/bus).

Run via ``python tools/test_lesson_recommendation_ui.py``.
"""
import os
import sys
import tempfile
import unittest
from dataclasses import replace
from pathlib import Path
from types import SimpleNamespace

_TMP = tempfile.mkdtemp(prefix="lrui_")
os.environ["MARWANAOS_DATA_DIR"] = _TMP
os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from core.lesson_controller.models import Recommendation  # noqa: E402
from core.lesson_controller.recommendation_adapter import (  # noqa: E402
    RecommendationUiAdapter, action_label, category_label,
    is_informational, priority_level)
from core.event_bus import event_bus  # noqa: E402
from core.event_catalog import LessonEvents  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
ADAPTER_SRC = (ROOT / "core" / "lesson_controller" /
               "recommendation_adapter.py").read_text(
                   encoding="utf-8")
PANEL_SRC = (ROOT / "ui" / "recommendation_panel.py").read_text(
    encoding="utf-8")


def _rec(rid, rtype="environment.presentation", title="T",
         desc="D", consent=True, priority=100, category="environment",
         confidence="high"):
    return Recommendation(
        recommendation_id=rid, type=rtype, title=title,
        description=desc, confidence=confidence,
        requires_consent=consent, priority=priority,
        category=category)


class FakeController:
    """Minimal stand-in for LessonController — records calls."""

    def __init__(self, items=None):
        self._items = list(items or [])
        self.calls = []
        self.fail = False
        self.combined = SimpleNamespace(
            lesson_mode="active", environment_mode="presentation",
            display_reliability="reliable",
            math_reliability="reliable", topic="functies")

    def recommendations(self, refresh=True):
        self.calls.append(("recommendations", refresh))
        if self.fail:
            raise RuntimeError("boom")
        return list(self._items)

    def respond_to_recommendation(self, rid, accepted):
        self.calls.append(("respond", rid, accepted))
        if self.fail:
            raise RuntimeError("boom")
        for i, rec in enumerate(self._items):
            if rec.recommendation_id == rid:
                # open-list semantics: any response closes the item
                self._items.pop(i)
                return replace(rec,
                               status="accepted" if accepted
                               else "dismissed")
        return None

    def mark_recommendation_shown(self, rid):
        self.calls.append(("shown", rid))
        if self.fail:
            raise RuntimeError("boom")
        return True

    def combined_context(self):
        return self.combined


# ---------------------------------------------------------------------------
# Data handling
# ---------------------------------------------------------------------------

class TestAdapterData(unittest.TestCase):

    def test_empty_initially(self):
        a = RecommendationUiAdapter(FakeController([]))
        self.assertEqual(a.items(), [])

    def test_single_item_visible(self):
        rec = _rec("r1")
        a = RecommendationUiAdapter(FakeController([rec]))
        a.refresh()
        self.assertEqual([r.recommendation_id for r in a.items()],
                         ["r1"])

    def test_multiple_items_priority_order_preserved(self):
        low = _rec("low", priority=10, category="status",
                   consent=False, rtype="display.degraded")
        high = _rec("high", priority=100)
        mid = _rec("mid", rtype="lesson.geometry_workspace",
                   priority=40, category="lesson", consent=False)
        a = RecommendationUiAdapter(
            FakeController([low, high, mid]))
        a.refresh()
        # order comes from the controller (engine sorts); adapter
        # must preserve it verbatim
        self.assertEqual([r.recommendation_id for r in a.items()],
                         ["low", "high", "mid"])

    def test_informational_flag(self):
        self.assertFalse(is_informational(_rec("a", consent=True)))
        self.assertTrue(is_informational(_rec("b", consent=False)))

    def test_priority_levels(self):
        self.assertEqual(priority_level(100), "high")
        self.assertEqual(priority_level(90), "high")
        self.assertEqual(priority_level(40), "normal")
        self.assertEqual(priority_level(10), "low")
        self.assertEqual(priority_level(0), "low")

    def test_category_labels(self):
        self.assertEqual(category_label(_rec(
            "x", rtype="environment.presentation")), "Presentatie")
        self.assertEqual(category_label(_rec(
            "y", rtype="environment.interactive_board")),
            "Interactief bord")
        self.assertEqual(category_label(_rec(
            "z", rtype="lesson.geometry_workspace",
            category="lesson")), "Les-tip")
        self.assertEqual(category_label(_rec(
            "w", rtype="display.degraded", category="status")),
            "Status")

    def test_action_labels(self):
        self.assertEqual(action_label(_rec(
            "p", rtype="environment.presentation")),
            "Naar Presentatie")
        self.assertEqual(action_label(_rec(
            "b", rtype="environment.interactive_board")),
            "Naar Bord")
        self.assertEqual(action_label(_rec("g", rtype="other")),
                         "Accepteren")

    def test_details_safe_subset(self):
        rec = _rec("r1")
        ctl = FakeController([rec])
        a = RecommendationUiAdapter(ctl)
        a.refresh()
        d = a.details("r1")
        self.assertIsNotNone(d)
        self.assertEqual(d["kind"], "actionable")
        self.assertEqual(d["priority_level"], "high")
        self.assertEqual(d["display_reliability"], "reliable")
        self.assertEqual(d["topic"], "functies")
        # no raw internals leak into the detail payload
        self.assertNotIn("recommendation_id", d)
        self.assertNotIn("context_fingerprint", d)
        self.assertNotIn("fingerprint", str(d))
        self.assertIsNone(a.details("nope"))

    def test_details_informational(self):
        rec = _rec("r2", consent=False, category="lesson",
                   rtype="lesson.geometry_workspace")
        a = RecommendationUiAdapter(FakeController([rec]))
        a.refresh()
        self.assertEqual(a.details("r2")["kind"], "informational")

    def test_expired_item_disappears_on_refresh(self):
        rec = _rec("r1")
        ctl = FakeController([rec])
        a = RecommendationUiAdapter(ctl)
        a.refresh()
        ctl._items.clear()  # engine expired it
        a.refresh()
        self.assertEqual(a.items(), [])

    def test_empty_list_stays_empty(self):
        a = RecommendationUiAdapter(FakeController([]))
        a.refresh()
        self.assertEqual(a.items(), [])


# ---------------------------------------------------------------------------
# Interaction forwarding
# ---------------------------------------------------------------------------

class TestAdapterInteraction(unittest.TestCase):

    def test_accept_forwards_to_controller(self):
        rec = _rec("r1")
        ctl = FakeController([rec])
        a = RecommendationUiAdapter(ctl)
        a.refresh()
        out = a.accept("r1")
        self.assertIsNotNone(out)
        self.assertIn(("respond", "r1", True), ctl.calls)
        self.assertEqual(out.status, "accepted")
        # accepted items leave the open list -> adapter resyncs
        self.assertEqual(a.items(), [])

    def test_dismiss_forwards_and_removes(self):
        rec = _rec("r1")
        ctl = FakeController([rec])
        a = RecommendationUiAdapter(ctl)
        a.refresh()
        a.dismiss("r1")
        self.assertIn(("respond", "r1", False), ctl.calls)
        self.assertEqual(a.items(), [])

    def test_accept_is_status_only_no_transitions(self):
        """Adapter must never call lifecycle/environment APIs."""
        rec = _rec("r1")
        ctl = FakeController([rec])
        a = RecommendationUiAdapter(ctl)
        a.refresh()
        a.accept("r1")
        # only recommendations/respond/shown calls recorded
        for call in ctl.calls:
            self.assertIn(call[0],
                          ("recommendations", "respond", "shown"))

    def test_mark_shown_forwards(self):
        ctl = FakeController([_rec("r1")])
        a = RecommendationUiAdapter(ctl)
        self.assertTrue(a.mark_shown("r1"))
        self.assertIn(("shown", "r1"), ctl.calls)

    def test_double_action_safe(self):
        rec = _rec("r1")
        ctl = FakeController([rec])
        a = RecommendationUiAdapter(ctl)
        a.refresh()
        a.accept("r1")
        # second accept on an id the engine no longer knows → None
        out = a.accept("r1")
        self.assertIsNone(out)

    def test_no_controller_no_crash(self):
        a = RecommendationUiAdapter(FakeController([_rec("r1")]))
        a._controller = FakeController()
        a._controller.fail = True
        self.assertEqual(a.refresh(), a.items())
        self.assertIsNone(a.accept("r1"))
        self.assertIsNone(a.dismiss("r1"))
        self.assertFalse(a.mark_shown("r1"))


# ---------------------------------------------------------------------------
# Events
# ---------------------------------------------------------------------------

class TestAdapterEvents(unittest.TestCase):

    def setUp(self):
        self.ctl = FakeController([])
        self.adapter = RecommendationUiAdapter(self.ctl)

    def tearDown(self):
        self.adapter.shutdown()

    def test_created_event_triggers_refresh(self):
        self.ctl._items.append(_rec("r1"))
        event_bus.publish(LessonEvents.RECOMMENDATION_CREATED,
                          {"recommendation_id": "r1"})
        self.assertEqual([r.recommendation_id
                          for r in self.adapter.items()], ["r1"])

    def test_accepted_event_triggers_refresh(self):
        self.ctl._items.append(_rec("r1"))
        self.adapter.refresh()
        self.ctl._items.clear()
        event_bus.publish(LessonEvents.RECOMMENDATION_ACCEPTED,
                          {"recommendation_id": "r1"})
        self.assertEqual(self.adapter.items(), [])

    def test_dismissed_event_triggers_refresh(self):
        self.ctl._items.append(_rec("r1"))
        self.adapter.refresh()
        self.ctl._items.clear()
        event_bus.publish(LessonEvents.RECOMMENDATION_DISMISSED,
                          {"recommendation_id": "r1"})
        self.assertEqual(self.adapter.items(), [])

    def test_expired_event_triggers_refresh(self):
        self.ctl._items.append(_rec("r1"))
        self.adapter.refresh()
        self.ctl._items.clear()
        event_bus.publish(LessonEvents.RECOMMENDATION_EXPIRED,
                          {"recommendation_id": "r1"})
        self.assertEqual(self.adapter.items(), [])

    def test_context_change_triggers_reevaluation(self):
        event_bus.publish(LessonEvents.MODE_CHANGED,
                          {"lesson_mode": "active"})
        self.assertTrue(any(c[0] == "recommendations"
                            for c in self.ctl.calls))

    def test_environment_change_triggers_reevaluation(self):
        event_bus.publish(LessonEvents.ENVIRONMENT_CHANGED,
                          {"environment_mode": "presentation"})
        self.assertTrue(any(c[0] == "recommendations"
                            for c in self.ctl.calls))

    def test_no_duplicate_subscriptions(self):
        names = [getattr(s, "event_name", None)
                 for s in self.adapter._subs]
        self.assertEqual(len(names), len(set(names)))
        self.assertEqual(len(self.adapter._subs),
                         len(self.adapter._WATCH_EVENTS))

    def test_shutdown_unsubscribes(self):
        self.adapter.shutdown()
        self.assertEqual(self.adapter._subs, [])
        calls_before = len(self.ctl.calls)
        event_bus.publish(LessonEvents.RECOMMENDATION_CREATED, {})
        self.assertEqual(len(self.ctl.calls), calls_before)

    def test_events_after_shutdown_ignored(self):
        self.adapter.shutdown()
        self.adapter._on_event(SimpleNamespace())
        # must not schedule/refresh after close
        self.assertFalse(self.adapter._refresh_pending)

    def test_change_listener_fires_on_refresh(self):
        fired = []
        self.adapter.set_change_listener(lambda: fired.append(1))
        self.ctl._items.append(_rec("r1"))
        self.adapter.refresh()
        self.assertEqual(fired, [1])

    def test_burst_coalesced_single_refresh(self):
        calls = []
        scheduled = []
        a = RecommendationUiAdapter(
            self.ctl, schedule=lambda fn: scheduled.append(fn))
        try:
            for _ in range(5):
                a._on_event(SimpleNamespace())
            self.assertEqual(len(scheduled), 1)
        finally:
            a.shutdown()


# ---------------------------------------------------------------------------
# Architecture boundaries (static source checks)
# ---------------------------------------------------------------------------

class TestArchitecture(unittest.TestCase):

    FORBIDDEN_ADAPTER = (
        "tkinter", "customtkinter",
        "EnumDisplayMonitors", "QueryDisplayConfig",
        "SetDisplayConfig", "DisplaySwitch", "ChangeDisplaySettings",
        "SetWindowPos", "MoveWindow",
        "plan_math_response", "plan_for_message", "analyze_request",
        "math_intelligence", "detector", "watcher",
        "request_environment_change", "start_lesson",
        "begin_active", "end_lesson", "set_environment",
        "publish_async",
    )

    def test_adapter_headless_no_gui(self):
        for token in self.FORBIDDEN_ADAPTER:
            self.assertNotIn(token, ADAPTER_SRC,
                             f"adapter must not reference {token!r}")

    def test_adapter_no_detector_or_math(self):
        self.assertNotIn("display_guard", ADAPTER_SRC)
        self.assertNotIn("monitor_detector", ADAPTER_SRC)

    def test_adapter_uses_controller_api_only(self):
        # allowed controller surface
        for token in ("recommendations(", "respond_to_recommendation",
                      "mark_recommendation_shown", "combined_context"):
            self.assertIn(token, ADAPTER_SRC)
        # forbidden lifecycle/environment execution
        for token in ("request_environment_change",
                      "transition_to", "begin_active", "end_lesson",
                      "set_environment_mode"):
            self.assertNotIn(token, ADAPTER_SRC)

    def test_panel_no_focus_steal(self):
        self.assertNotIn("focus_force", PANEL_SRC)
        self.assertNotIn("grab_set", PANEL_SRC)
        self.assertNotIn("lift()", PANEL_SRC.replace("self._win.lift()",
                                                     ""))

    def test_panel_no_detector_math_or_mutations(self):
        for token in ("EnumDisplayMonitors", "QueryDisplayConfig",
                      "SetDisplayConfig", "DisplaySwitch",
                      "ChangeDisplaySettings", "SetWindowPos",
                      "MoveWindow", "focus_force",
                      "math_intelligence", "plan_math_response",
                      "analyze_request", "request_environment_change",
                      "start_lesson", "end_lesson",
                      "set_environment_mode", "publish_async"):
            self.assertNotIn(token, PANEL_SRC,
                             f"panel must not reference {token!r}")

    def test_panel_uses_existing_ui_layers(self):
        self.assertIn("ui.glass", PANEL_SRC)
        self.assertIn("ui.design", PANEL_SRC)
        self.assertIn("RecommendationUiAdapter", PANEL_SRC)
        # no second engine/bus/notification system
        self.assertNotIn("RecommendationEngine(", PANEL_SRC)
        self.assertNotIn("EventBus(", PANEL_SRC)
        self.assertNotIn("notification_service", PANEL_SRC)
        self.assertNotIn("ToastManager(", PANEL_SRC)

    def test_panel_no_raw_fingerprint_display(self):
        self.assertNotIn("context_fingerprint", PANEL_SRC)
        self.assertNotIn("fingerprint()", PANEL_SRC)

    def test_panel_reentrancy_guard_and_measured_height(self):
        """Fase 2.6.1 regressions: popup_window() pumps Tk events
        during creation — without a guard a queued _render spawned a
        duplicate orphan toplevel; fixed-height guesses clipped card
        content at non-100% DPI, so _place must measure reqheight."""
        self.assertIn("_creating", PANEL_SRC)
        self.assertIn("winfo_reqheight", PANEL_SRC)


if __name__ == "__main__":
    unittest.main(verbosity=2)
