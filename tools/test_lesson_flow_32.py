"""Increment 3.2 — Unified Lesson Flow tests.

Covers: facade snapshot/subscription, orchestrator verbs,
idempotency, failure attribution, end-to-end flow with mocked
delivery (no real whiteboard/webview).
"""
import os
import sys
import tempfile
import unittest
from pathlib import Path

_TMP = tempfile.mkdtemp(prefix="lf32_")
os.environ["MARWANAOS_DATA_DIR"] = _TMP
os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from core.lesson_controller.state import (  # noqa: E402
    LessonController, reset_controller)
from core.lesson_controller.models import EnvironmentMode  # noqa: E402
from core import lesson_context as lc  # noqa: E402
from core.lesson_orchestrator import (  # noqa: E402
    LessonOrchestrator, OrchestrationResult)
from core import lesson_workflow as lw  # noqa: E402


class TestFacade(unittest.TestCase):
    def setUp(self):
        reset_controller()

    def tearDown(self):
        reset_controller()

    def test_snapshot_idle(self):
        s = lc.snapshot()
        self.assertEqual(s.mode, "idle")
        self.assertEqual(s.environment, "laptop")
        self.assertFalse(s.controller_closed)
        self.assertIsNone(s.combined_fingerprint)

    def test_snapshot_reflects_state(self):
        from core.lesson_controller.state import get_controller
        get_controller().start_lesson()
        get_controller().begin_active()
        s = lc.snapshot()
        self.assertEqual(s.mode, "active")
        self.assertTrue(s.is_active)
        self.assertTrue(s.is_lesson_running)

    def test_snapshot_after_shutdown(self):
        from core.lesson_controller.state import get_controller
        get_controller().shutdown()
        s = lc.snapshot()
        self.assertTrue(s.controller_closed)

    def test_convenience_methods(self):
        self.assertEqual(lc.current_mode(), "idle")
        self.assertEqual(lc.current_environment(), "laptop")
        self.assertFalse(lc.is_lesson_active())

    def test_subscribe_unsubscribe(self):
        from core.event_catalog import LessonEvents
        events = []
        sub = lc.subscribe(LessonEvents.MODE_CHANGED,
                           lambda ev: events.append(ev))
        self.assertIsNotNone(sub)
        from core.lesson_controller.state import get_controller
        get_controller().start_lesson()
        self.assertGreater(len(events), 0)
        lc.unsubscribe(sub)
        lc.unsubscribe(sub)  # safe twice
        n = len(events)
        get_controller().begin_active()
        self.assertEqual(len(events), n)  # no more events

    def test_subscribe_lifecycle(self):
        events = []
        subs = lc.subscribe_lifecycle(lambda ev: events.append(ev))
        self.assertGreater(len(subs), 0)
        from core.lesson_controller.state import get_controller
        c = get_controller()
        c.start_lesson()
        c.begin_active()
        c.pause_lesson()
        c.resume_lesson()
        c.end_lesson()
        c.finish_lesson()
        for s in subs:
            lc.unsubscribe(s)
        self.assertGreater(len(events), 0)

    def test_observer_exception_safe(self):
        from core.event_catalog import LessonEvents
        def bad(_ev):
            raise RuntimeError("observer boom")
        sub = lc.subscribe(LessonEvents.MODE_CHANGED, bad)
        from core.lesson_controller.state import get_controller
        r = get_controller().start_lesson()  # must not raise
        self.assertTrue(r.success)
        lc.unsubscribe(sub)

    def test_unknown_flags(self):
        """Contexts not yet created → available flags False."""
        s = lc.snapshot()
        self.assertFalse(s.display_available)
        self.assertFalse(s.math_available)


class TestOrchestrator(unittest.TestCase):
    LESSON = "Geef een les lineaire vergelijkingen voor havo 4"

    def setUp(self):
        reset_controller()
        self.o = LessonOrchestrator()

    def tearDown(self):
        reset_controller()

    def test_prepare_success(self):
        # Mock workflow.start to avoid heavy generation
        orig = lw.start
        fake_wf = type("W", (), {})()
        fake_wf.request_id = "rid-1"
        fake_wf.status = "preview"
        fake_wf.request_text = self.LESSON
        try:
            lw.start = lambda msg: fake_wf
            r = self.o.prepare(self.LESSON)
        finally:
            lw.start = orig
        self.assertTrue(r.ok)
        self.assertEqual(r.subsystem, "session")
        self.assertEqual(r.session_id, "rid-1")
        self.assertEqual(self.o.snapshot().mode.value, "preparing")

    def test_prepare_idempotent(self):
        orig = lw.start
        fake_wf = type("W", (), {})()
        fake_wf.request_id = "rid-2"
        fake_wf.status = "preview"
        try:
            lw.start = lambda msg: fake_wf
            r1 = self.o.prepare(self.LESSON)
            r2 = self.o.prepare(self.LESSON)
        finally:
            lw.start = orig
        self.assertTrue(r1.ok)
        self.assertTrue(r2.ok)
        self.assertEqual(r1.session_id, r2.session_id)

    def test_prepare_empty_rejected(self):
        r = self.o.prepare("")
        self.assertFalse(r.ok)
        self.assertEqual(r.subsystem, "session")

    def test_prepare_non_lesson_rejected(self):
        orig = lw.start
        try:
            lw.start = lambda msg: None  # not a lesson request
            r = self.o.prepare("hello world")
        finally:
            lw.start = orig
        # controller.start_lesson already ran → PREPARING state
        # workflow returned None → workflow failure
        self.assertFalse(r.ok)
        self.assertEqual(r.subsystem, "workflow")
        # session exists in PREPARING — can abort
        self.assertEqual(self.o.snapshot().mode.value, "preparing")

    def test_prepare_while_controller_busy(self):
        from core.lesson_controller.state import get_controller
        get_controller().start_lesson()
        get_controller().begin_active()
        r = self.o.prepare(self.LESSON)
        self.assertFalse(r.ok)
        self.assertEqual(r.subsystem, "controller")

    def test_lifecycle_verbs(self):
        self._prepare_mock()
        self.assertTrue(self.o.begin().ok)
        self.assertEqual(self.o.snapshot().mode.value, "active")
        self.assertTrue(self.o.pause().ok)
        self.assertEqual(self.o.snapshot().mode.value, "paused")
        self.assertTrue(self.o.resume().ok)
        self.assertEqual(self.o.snapshot().mode.value, "active")
        self.assertTrue(self.o.end().ok)
        self.assertEqual(self.o.snapshot().mode.value, "ending")
        self.assertTrue(self.o.finish().ok)
        self.assertEqual(self.o.snapshot().mode.value, "idle")

    def test_end_idempotent(self):
        self._prepare_mock()
        self.o.begin()
        r1 = self.o.end()
        r2 = self.o.end()
        self.assertTrue(r1.ok)
        self.assertTrue(r2.ok)  # "already ended"
        self.assertIn("already ended", r2.reason)

    def test_begin_without_prepare_rejected(self):
        r = self.o.begin()
        self.assertFalse(r.ok)  # controller not PREPARING

    def test_abort_cancels_workflow(self):
        wf = self._prepare_mock()
        r = self.o.abort()
        self.assertTrue(r.ok)
        self.assertEqual(wf.status, "cancelled")
        self.assertEqual(self.o.snapshot().mode.value, "idle")

    def test_delivery_request_and_mark(self):
        wf = self._prepare_mock()
        # Mock to_tool_request
        orig_ttr = lw.to_tool_request
        try:
            lw.to_tool_request = lambda w: {"tool_id": "whiteboard.add_lesson",
                                            "arguments": {"request_id": w.request_id}}
            req = self.o.delivery_request()
            self.assertIsNotNone(req)
            self.assertEqual(req["tool_id"], "whiteboard.add_lesson")
        finally:
            lw.to_tool_request = orig_ttr
        # Failed delivery
        r_fail = self.o.mark_delivered({"ok": False, "error": "timeout"})
        self.assertFalse(r_fail.ok)
        self.assertEqual(r_fail.subsystem, "delivery")
        # Successful delivery
        r_ok = self.o.mark_delivered(
            {"ok": True, "document_id": "doc-1", "page_count": 3})
        self.assertTrue(r_ok.ok)
        self.assertEqual(wf.status, "done")
        self.assertEqual(wf.placed["document_id"], "doc-1")

    def test_delivery_without_workflow(self):
        r = self.o.mark_delivered({"ok": True})
        self.assertFalse(r.ok)
        self.assertIsNone(self.o.delivery_request())

    def _prepare_mock(self):
        orig = lw.start
        wf = type("W", (), {})()
        wf.request_id = "rid-x"
        wf.status = "preview"
        wf.request_text = self.LESSON
        try:
            lw.start = lambda msg: wf
            r = self.o.prepare(self.LESSON)
        finally:
            lw.start = orig
        assert r.ok, r.reason
        return wf


class TestEndToEnd(unittest.TestCase):
    """Full flow with mocked workflow+delivery — no real whiteboard."""

    def setUp(self):
        reset_controller()

    def tearDown(self):
        reset_controller()

    def test_full_lesson_flow(self):
        events = []
        subs = lc.subscribe_lifecycle(lambda ev: events.append(ev))
        try:
            o = LessonOrchestrator()
            # 1. Prepare (mocked content pipeline)
            orig_start = lw.start
            wf = type("W", (), {})()
            wf.request_id = "e2e-1"
            wf.status = "preview"
            wf.request_text = "les"
            wf.spec = {}
            wf.preview = "preview text"
            lw.start = lambda m: wf
            try:
                r = o.prepare("les lineaire vergelijkingen")
            finally:
                lw.start = orig_start
            self.assertTrue(r.ok)
            # 2. Context exposes session
            s = lc.snapshot()
            self.assertEqual(s.mode, "preparing")
            # 3. Begin
            self.assertTrue(o.begin().ok)
            # 4. Delivery request exists
            orig_ttr = lw.to_tool_request
            lw.to_tool_request = lambda w: {"request_id": w.request_id}
            try:
                self.assertIsNotNone(o.delivery_request())
            finally:
                lw.to_tool_request = orig_ttr
            # 5. Mark delivered
            self.assertTrue(o.mark_delivered(
                {"ok": True, "document_id": "d1"}).ok)
            # 6. Pause/resume
            self.assertTrue(o.pause().ok)
            self.assertTrue(o.resume().ok)
            # 7. End
            self.assertTrue(o.end().ok)
            self.assertTrue(o.finish().ok)
            self.assertEqual(lc.snapshot().mode, "idle")
        finally:
            for s in subs:
                lc.unsubscribe(s)
        # Lifecycle events observed
        self.assertGreater(len(events), 0)

    def test_delivery_failure_preserves_session(self):
        o = LessonOrchestrator()
        orig_start = lw.start
        wf = type("W", (), {})()
        wf.request_id = "e2e-2"
        wf.status = "preview"
        try:
            lw.start = lambda m: wf
            o.prepare("les")
            o.begin()
            r = o.mark_delivered({"ok": False, "error": "wb_down"})
        finally:
            lw.start = orig_start
        self.assertFalse(r.ok)
        self.assertEqual(r.subsystem, "delivery")
        # Session still ACTIVE — delivery failure ≠ lifecycle failure
        self.assertEqual(lc.snapshot().mode, "active")
        self.assertEqual(wf.status, "preview")  # not marked done
        o.end()
        o.finish()


if __name__ == "__main__":
    unittest.main(verbosity=2)
