"""Unit + static tests for Fase 2.7 — Lessenassistent in Teacher
Workspace.

Verifies the shared-adapter architecture: ONE view-sync adapter with
multiple UI listeners (desktop pill + workspace section), the
controller remaining the single source of truth, bidirectional
synchronization through events, and clean listener detachment.

Run via ``python tools/test_lesson_workspace_assistant.py``.
"""
import os
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

_TMP = tempfile.mkdtemp(prefix="lws_")
os.environ["MARWANAOS_DATA_DIR"] = _TMP
os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import core.lesson_controller.recommendation_adapter as ra  # noqa: E402
from core.lesson_controller.models import Recommendation  # noqa: E402
from core.lesson_controller.recommendation_adapter import (  # noqa: E402
    RecommendationUiAdapter, get_shared_adapter,
    shutdown_shared_adapter)
from core.event_bus import event_bus  # noqa: E402
from core.event_catalog import LessonEvents  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
ADAPTER_SRC = (ROOT / "core" / "lesson_controller" /
               "recommendation_adapter.py").read_text(
                   encoding="utf-8")
SECTION_SRC = (ROOT / "apps" / "lesson_assistant.py").read_text(
    encoding="utf-8")
WORKSPACE_SRC = (ROOT / "apps" / "teacher_workspace.py").read_text(
    encoding="utf-8")
PANEL_SRC = (ROOT / "ui" / "recommendation_panel.py").read_text(
    encoding="utf-8")
DESKTOP_SRC = (ROOT / "ui" / "desktop.py").read_text(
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
    def __init__(self, items=None):
        self._items = list(items or [])
        self.calls = []
        self.combined = SimpleNamespace(
            lesson_mode="active", environment_mode="presentation",
            display_reliability="reliable",
            math_reliability="reliable", topic="functies")

    def recommendations(self, refresh=True):
        self.calls.append(("recommendations", refresh))
        return list(self._items)

    def respond_to_recommendation(self, rid, accepted):
        self.calls.append(("respond", rid, accepted))
        for i, rec in enumerate(self._items):
            if rec.recommendation_id == rid:
                self._items.pop(i)
                return rec
        return None

    def mark_recommendation_shown(self, rid):
        return True

    def combined_context(self):
        return self.combined


# ---------------------------------------------------------------------------
# Shared adapter
# ---------------------------------------------------------------------------

class TestSharedAdapter(unittest.TestCase):

    def tearDown(self):
        shutdown_shared_adapter()

    def test_singleton_same_instance(self):
        a = get_shared_adapter()
        b = get_shared_adapter()
        self.assertIs(a, b)

    def test_shutdown_resets_singleton(self):
        a = get_shared_adapter()
        shutdown_shared_adapter()
        b = get_shared_adapter()
        self.assertIsNot(a, b)

    def test_injected_controller_used(self):
        ctl = FakeController([_rec("r1")])
        adapter = get_shared_adapter(controller=ctl)
        adapter.refresh()
        self.assertEqual(len(adapter.items()), 1)
        self.assertTrue(
            any(c[0] == "recommendations" for c in ctl.calls))

    def test_set_change_listener_replaces_all(self):
        adapter = RecommendationUiAdapter(
            FakeController(), subscribe=False)
        calls = []
        adapter.set_change_listener(lambda: calls.append(1))
        adapter.set_change_listener(lambda: calls.append(2))
        adapter.refresh()
        self.assertEqual(calls, [2])

    def test_add_change_listener_multiple_surfaces(self):
        """Panel + workspace = two listeners, one adapter."""
        adapter = RecommendationUiAdapter(
            FakeController([_rec("r1")]), subscribe=False)
        panel_calls, ws_calls = [], []
        rm1 = adapter.add_change_listener(
            lambda: panel_calls.append(1))
        rm2 = adapter.add_change_listener(
            lambda: ws_calls.append(1))
        adapter.refresh()
        self.assertEqual(panel_calls, [1])
        self.assertEqual(ws_calls, [1])
        # workspace closes -> only its listener detaches
        rm2()
        adapter.refresh()
        self.assertEqual(panel_calls, [1, 1])
        self.assertEqual(ws_calls, [1])
        rm1()

    def test_remove_listener_idempotent(self):
        adapter = RecommendationUiAdapter(
            FakeController(), subscribe=False)
        rm = adapter.add_change_listener(lambda: None)
        rm()
        rm()  # second call must not raise

    def test_duplicate_listener_rejected(self):
        adapter = RecommendationUiAdapter(
            FakeController(), subscribe=False)
        fn = lambda: None  # noqa: E731
        adapter.add_change_listener(fn)
        adapter.add_change_listener(fn)
        self.assertEqual(adapter._listeners.count(fn), 1)

    def test_listener_exception_does_not_block_others(self):
        adapter = RecommendationUiAdapter(
            FakeController([_rec("r1")]), subscribe=False)
        good = []

        def bad():
            raise RuntimeError("surface dead")

        adapter.add_change_listener(bad)
        adapter.add_change_listener(lambda: good.append(1))
        adapter.refresh()
        self.assertEqual(good, [1])


# ---------------------------------------------------------------------------
# Synchronization — one truth, two surfaces
# ---------------------------------------------------------------------------

class TestSynchronization(unittest.TestCase):

    def setUp(self):
        self.ctl = FakeController([
            _rec("act", title="Actie"),
            _rec("info", rtype="lesson.geometry_workspace",
                 title="Info", consent=False, priority=10)])
        self.adapter = RecommendationUiAdapter(self.ctl)
        self.seen = {"panel": 0, "workspace": 0}
        self.adapter.add_change_listener(
            lambda: self._bump("panel"))
        self.adapter.add_change_listener(
            lambda: self._bump("workspace"))
        self.adapter.refresh()  # populate the view-sync cache

    def tearDown(self):
        self.adapter.shutdown()

    def _bump(self, who):
        self.seen[who] += 1

    def test_both_surfaces_get_same_items(self):
        items = self.adapter.items()
        self.assertEqual(len(items), 2)
        # both surfaces read the SAME underlying Recommendation objects
        again = self.adapter.items()
        self.assertEqual([r.recommendation_id for r in items],
                         [r.recommendation_id for r in again])
        self.assertIs(items[0], again[0])

    def test_accept_via_adapter_updates_both(self):
        rid = self.adapter.items()[0].recommendation_id
        self.adapter.accept(rid)
        self.adapter.refresh()
        items = self.adapter.items()
        ids = {r.recommendation_id for r in items}
        self.assertNotIn(rid, ids)
        self.assertTrue(
            any(c[0] == "respond" and c[2] is True
                for c in self.ctl.calls))
        # both listeners were notified through the event path
        self.assertGreaterEqual(self.seen["panel"], 1)
        self.assertGreaterEqual(self.seen["workspace"], 1)

    def test_dismiss_via_adapter_updates_both(self):
        rid = self.adapter.items()[-1].recommendation_id
        self.adapter.dismiss(rid)
        self.adapter.refresh()
        ids = {r.recommendation_id for r in self.adapter.items()}
        self.assertNotIn(rid, ids)
        self.assertTrue(
            any(c[0] == "respond" and c[2] is False
                for c in self.ctl.calls))

    def test_new_recommendation_event_reaches_both(self):
        self.ctl._items.append(_rec("new", title="Nieuw"))
        event_bus.publish(
            LessonEvents.RECOMMENDATION_CREATED,
            {"recommendation_id": "new"})
        ids = {r.recommendation_id
               for r in self.adapter.items()}
        self.assertIn("new", ids)
        self.assertGreaterEqual(self.seen["panel"], 1)
        self.assertGreaterEqual(self.seen["workspace"], 1)

    def test_expiration_event_removes_for_both(self):
        self.ctl._items.clear()
        event_bus.publish(LessonEvents.RECOMMENDATION_EXPIRED,
                          {"recommendation_id": "act"})
        self.assertEqual(self.adapter.items(), [])

    def test_no_duplicate_recommendations(self):
        for _ in range(3):
            self.adapter.refresh()
        ids = [r.recommendation_id for r in self.adapter.items()]
        self.assertEqual(len(ids), len(set(ids)))

    def test_priority_order_preserved(self):
        items = self.adapter.items()
        prios = [int(getattr(r, "priority", 0) or 0) for r in items]
        self.assertEqual(prios, sorted(prios, reverse=True))

    def test_context_summary_readonly(self):
        s = self.adapter.context_summary()
        self.assertEqual(s["lesson_mode"], "active")
        self.assertEqual(s["environment_mode"], "presentation")
        self.assertNotIn("fingerprint", str(s).lower())

    def test_context_summary_none_without_controller(self):
        adapter = RecommendationUiAdapter(
            controller=object(), subscribe=False)
        adapter._controller = SimpleNamespace()  # no combined_context
        self.assertIsNone(adapter.context_summary())


# ---------------------------------------------------------------------------
# Static architecture checks
# ---------------------------------------------------------------------------

class TestArchitecture(unittest.TestCase):

    def test_section_uses_shared_adapter(self):
        self.assertIn("get_shared_adapter", SECTION_SRC)
        self.assertIn("add_change_listener", SECTION_SRC)

    def test_section_no_engine_or_detector(self):
        for banned in ("RecommendationEngine", "display_detector",
                       "math_detector", "combined_context()"):
            self.assertNotIn(banned, SECTION_SRC)

    def test_section_no_second_eventbus(self):
        self.assertNotIn("EventBus(", SECTION_SRC)
        self.assertNotIn("event_bus.subscribe", SECTION_SRC)

    def test_section_no_polling(self):
        # no after()/poll loops — events drive all updates.
        # Strip docstrings first (they mention widget.after as docs).
        code = SECTION_SRC.split('"""', 2)[-1]
        self.assertNotIn(".after(", code)
        self.assertNotIn("while True", code)

    def test_section_cleanup_on_destroy(self):
        self.assertIn("<Destroy>", SECTION_SRC)
        self.assertIn("_unlisten", SECTION_SRC)

    def test_section_no_fingerprint_display(self):
        self.assertNotIn("fingerprint", SECTION_SRC.lower())

    def test_section_forwards_via_adapter_only(self):
        self.assertIn("self._adapter.accept", SECTION_SRC)
        self.assertIn("self._adapter.dismiss", SECTION_SRC)
        self.assertIn("self._adapter.details", SECTION_SRC)
        # no direct controller/engine calls
        self.assertNotIn("respond_to_recommendation(", SECTION_SRC)
        self.assertNotIn("recommendations(", SECTION_SRC)

    def test_workspace_integrates_section(self):
        self.assertIn("build_lesson_assistant", WORKSPACE_SRC)
        self.assertIn("apps.lesson_assistant", WORKSPACE_SRC)

    def test_workspace_section_before_groups(self):
        ws = WORKSPACE_SRC
        self.assertLess(
            ws.index("build_lesson_assistant"),
            ws.index("for group_name, keys in DASHBOARD_GROUPS"))

    def test_panel_uses_shared_adapter_and_listener(self):
        self.assertIn("get_shared_adapter", PANEL_SRC)
        self.assertIn("add_change_listener", PANEL_SRC)
        self.assertIn("_unlisten", PANEL_SRC)

    def test_panel_close_only_shuts_owned_adapter(self):
        self.assertIn("_owns_adapter", PANEL_SRC)
        # owned adapters only shut down when flag set
        self.assertIn("if self._owns_adapter", PANEL_SRC)

    def test_desktop_shutdown_releases_shared_adapter(self):
        self.assertIn("shutdown_shared_adapter", DESKTOP_SRC)

    def test_adapter_multi_listener_api(self):
        self.assertIn("def add_change_listener", ADAPTER_SRC)
        self.assertIn("def get_shared_adapter", ADAPTER_SRC)
        self.assertIn("def shutdown_shared_adapter", ADAPTER_SRC)
        self.assertIn("def context_summary", ADAPTER_SRC)

    def test_adapter_no_gui_imports(self):
        for banned in ("tkinter", "customtkinter", "CTk"):
            self.assertNotIn(banned, ADAPTER_SRC)

    def test_no_second_controller_or_engine(self):
        for src, name in ((SECTION_SRC, "section"),
                          (WORKSPACE_SRC, "workspace")):
            self.assertNotIn("LessonController(", src, name)
            self.assertNotIn("RecommendationEngine(", src, name)


if __name__ == "__main__":
    unittest.main(verbosity=2)
