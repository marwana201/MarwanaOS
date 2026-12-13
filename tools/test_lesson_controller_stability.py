"""Stability-gate tests for LessonController (Increment 3.1, Fase F).

Covers edge cases NOT in the existing 342-test suite:
- shutdown() then transitions rejected
- double shutdown idempotent
- concurrent transitions (thread-safety)
- re-entrant snapshot() during event publish
- reset_controller() lifecycle
- display watcher acquire/release on lifecycle edges
- abort → restart cycle
- end from PAUSED
- environment change while PAUSED rejected
- invalid env coercion
- state snapshot immutability
"""
import os
import sys
import tempfile
import threading
import unittest
from pathlib import Path

_TMP = tempfile.mkdtemp(prefix="lcstab_")
os.environ["MARWANAOS_DATA_DIR"] = _TMP
os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from core.lesson_controller.state import (  # noqa: E402
    LessonController, get_controller, reset_controller)
from core.lesson_controller.models import (  # noqa: E402
    EnvironmentMode, LessonMode)


class TestShutdown(unittest.TestCase):
    def setUp(self):
        reset_controller()
        self.c = LessonController()

    def tearDown(self):
        self.c.shutdown()
        reset_controller()

    def test_shutdown_blocks_all_transitions(self):
        self.c.shutdown()
        for name, call in [
            ("start", lambda: self.c.start_lesson()),
            ("begin", lambda: self.c.begin_active()),
            ("pause", lambda: self.c.pause_lesson()),
            ("resume", lambda: self.c.resume_lesson()),
            ("end", lambda: self.c.end_lesson()),
            ("finish", lambda: self.c.finish_lesson()),
            ("abort", lambda: self.c.abort_preparation()),
            ("env", lambda: self.c.request_environment_change(
                EnvironmentMode.PRESENTATION)),
        ]:
            r = call()
            self.assertFalse(r.success, f"{name} should fail after shutdown")
            self.assertIn("shut down", r.reason)

    def test_double_shutdown_idempotent(self):
        self.c.shutdown()
        self.c.shutdown()  # must not raise
        self.assertTrue(self.c.closed)

    def test_shutdown_preserves_final_state(self):
        self.c.start_lesson()
        self.c.begin_active()
        self.c.shutdown()
        self.assertEqual(self.c.snapshot().mode, LessonMode.ACTIVE)


class TestConcurrency(unittest.TestCase):
    def setUp(self):
        reset_controller()
        self.c = LessonController()

    def tearDown(self):
        self.c.shutdown()
        reset_controller()

    def test_concurrent_start_requests(self):
        """N threads race start_lesson — exactly one should win."""
        results = []
        def try_start():
            results.append(self.c.start_lesson().success)
        threads = [threading.Thread(target=try_start) for _ in range(20)]
        for t in threads:
            t.start()
        for t in threads:
            t.join()
        wins = sum(1 for r in results if r)
        self.assertEqual(wins, 1,
                         f"expected exactly 1 winner, got {wins}")
        self.assertEqual(self.c.snapshot().mode, LessonMode.PREPARING)

    def test_concurrent_pause_resume(self):
        self.c.start_lesson()
        self.c.begin_active()
        results = []
        def try_pause():
            results.append(self.c.pause_lesson().success)
        threads = [threading.Thread(target=try_pause) for _ in range(10)]
        for t in threads:
            t.start()
        for t in threads:
            t.join()
        wins = sum(1 for r in results if r)
        self.assertEqual(wins, 1,
                         f"expected exactly 1 pause winner, got {wins}")
        self.assertEqual(self.c.snapshot().mode, LessonMode.PAUSED)

    def test_snapshot_thread_safe(self):
        self.c.start_lesson()
        errors = []
        def read_snap():
            try:
                for _ in range(100):
                    self.c.snapshot()
            except Exception as e:
                errors.append(e)
        threads = [threading.Thread(target=read_snap) for _ in range(5)]
        for t in threads:
            t.start()
        for t in threads:
            t.join()
        self.assertEqual(errors, [])


class TestReentrancy(unittest.TestCase):
    def setUp(self):
        reset_controller()
        self.c = LessonController()

    def tearDown(self):
        self.c.shutdown()
        reset_controller()

    def test_snapshot_during_event_publish(self):
        """Event subscribers calling snapshot() must not deadlock."""
        from core.event_bus import event_bus
        from core.event_catalog import LessonEvents
        snapshots = []
        sub = event_bus.subscribe(
            LessonEvents.MODE_CHANGED,
            lambda ev: snapshots.append(self.c.snapshot().mode))
        try:
            self.c.start_lesson()
            self.c.begin_active()
        finally:
            if sub is not None:
                event_bus.unsubscribe(sub)
        self.assertGreater(len(snapshots), 0)
        # No deadlock = test completing is proof

    def test_transition_result_immutable(self):
        r = self.c.start_lesson()
        self.assertTrue(r.success)
        # TransitionResult is frozen dataclass — verify
        with self.assertRaises(Exception):
            r.success = False  # type: ignore


class TestLifecycleEdges(unittest.TestCase):
    def setUp(self):
        reset_controller()
        self.c = LessonController()

    def tearDown(self):
        self.c.shutdown()
        reset_controller()

    def test_abort_then_restart(self):
        self.c.start_lesson()
        self.c.abort_preparation()
        self.assertEqual(self.c.snapshot().mode, LessonMode.IDLE)
        r = self.c.start_lesson()
        self.assertTrue(r.success)
        self.assertEqual(self.c.snapshot().mode, LessonMode.PREPARING)

    def test_end_from_paused(self):
        self.c.start_lesson()
        self.c.begin_active()
        self.c.pause_lesson()
        r = self.c.end_lesson()
        self.assertTrue(r.success)
        self.assertEqual(self.c.snapshot().mode, LessonMode.ENDING)

    def test_environment_change_while_paused_rejected(self):
        self.c.start_lesson()
        self.c.begin_active()
        self.c.pause_lesson()
        r = self.c.request_environment_change(EnvironmentMode.PRESENTATION)
        self.assertFalse(r.success)
        self.assertIn("ACTIVE", r.reason)

    def test_environment_change_while_preparing_rejected(self):
        self.c.start_lesson()
        r = self.c.request_environment_change(EnvironmentMode.PRESENTATION)
        self.assertFalse(r.success)
        self.assertIn("ACTIVE", r.reason)

    def test_invalid_env_string_rejected(self):
        self.c.start_lesson()
        self.c.begin_active()
        r = self.c.request_environment_change("invalid_env")
        self.assertFalse(r.success)
        self.assertIn("unknown environment", r.reason)

    def test_start_with_invalid_env_rejected(self):
        r = self.c.start_lesson(environment="bogus")
        self.assertFalse(r.success)

    def test_full_cycle_revision_monotonic(self):
        revs = []
        self.c.start_lesson()
        revs.append(self.c.snapshot().revision)
        self.c.begin_active()
        revs.append(self.c.snapshot().revision)
        self.c.pause_lesson()
        revs.append(self.c.snapshot().revision)
        self.c.resume_lesson()
        revs.append(self.c.snapshot().revision)
        self.c.end_lesson()
        revs.append(self.c.snapshot().revision)
        self.c.finish_lesson()
        revs.append(self.c.snapshot().revision)
        self.assertEqual(revs, sorted(revs))
        self.assertEqual(self.c.snapshot().mode, LessonMode.IDLE)

    def test_finish_resets_environment_to_laptop(self):
        self.c.start_lesson(EnvironmentMode.PRESENTATION)
        self.c.begin_active()
        self.c.end_lesson()
        self.c.finish_lesson()
        snap = self.c.snapshot()
        self.assertEqual(snap.environment, EnvironmentMode.LAPTOP)
        self.assertEqual(snap.previous_environment, EnvironmentMode.PRESENTATION)


class TestDisplayWatcherLifecycle(unittest.TestCase):
    def setUp(self):
        reset_controller()
        self.c = LessonController()

    def tearDown(self):
        self.c.shutdown()
        reset_controller()

    def test_watcher_not_acquired_without_adapter(self):
        """Pure lifecycle (no display_context call) must not spin up
        the display watcher — verified via _dg_watcher_held flag."""
        self.c.start_lesson()
        self.c.begin_active()
        self.assertFalse(self.c._dg_watcher_held)
        self.c.end_lesson()
        self.c.finish_lesson()
        self.assertFalse(self.c._dg_watcher_held)

    def test_watcher_acquired_on_adapter_use_during_lesson(self):
        """If display adapter is touched during ACTIVE, watcher holds."""
        # Inject a fake adapter to avoid real display detection
        class FakeAdapter:
            def __init__(self):
                self._ctx = None
            def context(self):
                from core.lesson_controller.display_context import (
                    DisplayContext)
                return DisplayContext()
            def refresh(self):
                return self.context()
            def schedule_refresh(self):
                pass
            def shutdown(self):
                pass
        self.c._display_adapter_factory = FakeAdapter
        self.c.start_lesson()
        self.c.begin_active()
        self.c.display_context()  # triggers adapter creation → watcher
        self.assertTrue(self.c._dg_watcher_held)
        self.c.end_lesson()
        self.c.finish_lesson()
        self.assertFalse(self.c._dg_watcher_held)


class TestSingleton(unittest.TestCase):
    def tearDown(self):
        reset_controller()

    def test_get_controller_singleton(self):
        c1 = get_controller()
        c2 = get_controller()
        self.assertIs(c1, c2)
        c1.shutdown()
        reset_controller()
        c3 = get_controller()
        self.assertIsNot(c1, c3)

    def test_reset_controller_cleans_up(self):
        c = get_controller()
        c.start_lesson()
        reset_controller()
        c2 = get_controller()
        self.assertEqual(c2.snapshot().mode, LessonMode.IDLE)
        self.assertTrue(c.closed)


if __name__ == "__main__":
    unittest.main(verbosity=2)
