"""Unit tests for the Lesson Controller core (Fase 2.1).

Everything is headless and mocked — no tkinter, no real displays, no
app windows. Run via ``python tools/test_lesson_controller.py`` or
``python tools/run_tests.py``.
"""
import os
import sys
import tempfile
import threading
import unittest
from pathlib import Path

_TMP = tempfile.mkdtemp(prefix="lctest_")
os.environ["MARWANAOS_DATA_DIR"] = _TMP
os.environ.setdefault("SDL_VIDEODRIVER", "dummy")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from core.lesson_controller import (  # noqa: E402
    EnvironmentMode, LessonController, LessonMode, get_controller,
    reset_controller,
)
from core.lesson_controller import profiles, preferences  # noqa: E402
from core.lesson_controller.models import LessonProfile  # noqa: E402
from core.event_bus import event_bus  # noqa: E402
from core.event_catalog import LessonEvents  # noqa: E402


def _fresh() -> LessonController:
    return LessonController()


def _to_active(c: LessonController,
               env=EnvironmentMode.LAPTOP) -> None:
    assert c.start_lesson(env).success
    assert c.begin_active().success


class TestStateMachine(unittest.TestCase):
    def test_initial_state_idle(self):
        c = _fresh()
        s = c.snapshot()
        self.assertEqual(s.mode, LessonMode.IDLE)
        self.assertEqual(s.environment, EnvironmentMode.LAPTOP)
        self.assertEqual(s.revision, 0)

    def test_happy_path_full_lifecycle(self):
        c = _fresh()
        r = c.start_lesson(EnvironmentMode.PRESENTATION)
        self.assertTrue(r.success)
        self.assertEqual(r.previous_state, LessonMode.IDLE)
        self.assertEqual(r.current_state, LessonMode.PREPARING)
        self.assertEqual(c.snapshot().environment,
                         EnvironmentMode.PRESENTATION)

        self.assertTrue(c.begin_active().success)
        self.assertEqual(c.snapshot().mode, LessonMode.ACTIVE)
        self.assertIsNotNone(c.snapshot().started_at)

        self.assertTrue(c.pause_lesson().success)
        self.assertEqual(c.snapshot().mode, LessonMode.PAUSED)

        self.assertTrue(c.resume_lesson().success)
        self.assertEqual(c.snapshot().mode, LessonMode.ACTIVE)

        self.assertTrue(c.end_lesson().success)
        self.assertEqual(c.snapshot().mode, LessonMode.ENDING)

        self.assertTrue(c.finish_lesson().success)
        s = c.snapshot()
        self.assertEqual(s.mode, LessonMode.IDLE)
        self.assertIsNone(s.started_at)
        self.assertEqual(s.environment, EnvironmentMode.LAPTOP)

    def test_abort_preparation(self):
        c = _fresh()
        c.start_lesson()
        r = c.abort_preparation()
        self.assertTrue(r.success)
        self.assertEqual(c.snapshot().mode, LessonMode.IDLE)

    def test_invalid_transitions_rejected(self):
        c = _fresh()
        # pause/resume/end/finish/begin_active from IDLE all fail
        for fn in (c.pause_lesson, c.resume_lesson, c.end_lesson,
                   c.finish_lesson, c.begin_active, c.abort_preparation):
            r = fn()
            self.assertFalse(r.success, fn.__name__)
            self.assertIn("reason", r.__dict__)
        self.assertEqual(c.snapshot().mode, LessonMode.IDLE)
        self.assertEqual(c.snapshot().revision, 0)

    def test_double_start_rejected(self):
        c = _fresh()
        c.start_lesson()
        r = c.start_lesson()
        self.assertFalse(r.success)
        self.assertIn("already active", r.reason)

    def test_end_from_preparing_rejected(self):
        c = _fresh()
        c.start_lesson()
        r = c.end_lesson()
        self.assertFalse(r.success)
        # must abort first
        c.abort_preparation()

    def test_finish_only_from_ending(self):
        c = _fresh()
        _to_active(c)
        r = c.finish_lesson()
        self.assertFalse(r.success)

    def test_environment_change_only_when_active(self):
        c = _fresh()
        # IDLE
        r = c.request_environment_change(EnvironmentMode.PRESENTATION)
        self.assertFalse(r.success)
        c.start_lesson()
        # PREPARING
        r = c.request_environment_change(EnvironmentMode.PRESENTATION)
        self.assertFalse(r.success)
        c.begin_active()
        # ACTIVE → works
        r = c.request_environment_change(EnvironmentMode.PRESENTATION)
        self.assertTrue(r.success)
        self.assertEqual(c.snapshot().environment,
                         EnvironmentMode.PRESENTATION)
        self.assertEqual(c.snapshot().previous_environment,
                         EnvironmentMode.LAPTOP)

    def test_identical_environment_rejected(self):
        c = _fresh()
        _to_active(c, EnvironmentMode.LAPTOP)
        r = c.request_environment_change(EnvironmentMode.LAPTOP)
        self.assertFalse(r.success)
        self.assertIn("unchanged", r.reason)

    def test_invalid_environment_rejected(self):
        c = _fresh()
        _to_active(c)
        r = c.request_environment_change("beam_me_up")
        self.assertFalse(r.success)
        self.assertIn("unknown environment", r.reason)
        r = c.start_lesson("not_a_mode")
        self.assertFalse(r.success)

    def test_environment_chain(self):
        c = _fresh()
        _to_active(c)
        for env in (EnvironmentMode.PRESENTATION,
                    EnvironmentMode.INTERACTIVE_BOARD,
                    EnvironmentMode.LAPTOP):
            r = c.request_environment_change(env)
            self.assertTrue(r.success, env)
            self.assertEqual(c.snapshot().environment, env)

    def test_concurrent_transitions_safe(self):
        c = _fresh()
        _to_active(c)
        results = []
        barrier = threading.Barrier(8)

        def worker(i):
            barrier.wait()
            if i % 2 == 0:
                results.append(c.pause_lesson())
            else:
                results.append(c.request_environment_change(
                    EnvironmentMode.PRESENTATION
                    if i % 4 else EnvironmentMode.INTERACTIVE_BOARD))

        threads = [threading.Thread(target=worker, args=(i,))
                   for i in range(8)]
        for t in threads:
            t.start()
        for t in threads:
            t.join()
        # state must be consistent regardless of interleaving
        s = c.snapshot()
        self.assertIn(s.mode, (LessonMode.ACTIVE, LessonMode.PAUSED))
        self.assertIn(s.environment, tuple(EnvironmentMode))
        # revision equals number of successful commits
        ok = sum(1 for r in results if r.success)
        # 2 successful baseline transitions (start+begin) + ok
        self.assertEqual(s.revision, 2 + ok)

    def test_revision_increments(self):
        c = _fresh()
        c.start_lesson()
        self.assertEqual(c.snapshot().revision, 1)
        c.begin_active()
        self.assertEqual(c.snapshot().revision, 2)


class TestEvents(unittest.TestCase):
    def setUp(self):
        self.received = []
        self._subs = []

    def tearDown(self):
        for sub in self._subs:
            event_bus.unsubscribe(sub)

    def _listen(self, name):
        sub = event_bus.subscribe(name, lambda e: self.received.append(e))
        self._subs.append(sub)

    def test_lifecycle_events_published(self):
        c = _fresh()
        names = [LessonEvents.MODE_CHANGED, LessonEvents.STARTED,
                 LessonEvents.PAUSED, LessonEvents.RESUMED,
                 LessonEvents.ENDING, LessonEvents.ENDED]
        for n in names:
            self._listen(n)
        c.start_lesson()
        c.begin_active()
        c.pause_lesson()
        c.resume_lesson()
        c.end_lesson()
        c.finish_lesson()
        got = [e.name for e in self.received]
        self.assertIn(LessonEvents.STARTED, got)
        self.assertIn(LessonEvents.PAUSED, got)
        self.assertIn(LessonEvents.RESUMED, got)
        self.assertIn(LessonEvents.ENDING, got)
        self.assertIn(LessonEvents.ENDED, got)

    def test_environment_event_published(self):
        c = _fresh()
        self._listen(LessonEvents.ENVIRONMENT_CHANGED)
        _to_active(c)
        c.request_environment_change(EnvironmentMode.INTERACTIVE_BOARD)
        env_events = [e for e in self.received
                      if e.name == LessonEvents.ENVIRONMENT_CHANGED]
        self.assertEqual(len(env_events), 1)
        d = env_events[0].data
        self.assertEqual(d["from"], "laptop")
        self.assertEqual(d["to"], "interactive_board")
        self.assertEqual(d["mode"], "active")

    def test_no_events_on_rejected_transitions(self):
        c = _fresh()
        self._listen("*")
        # spam invalid transitions
        c.pause_lesson()
        c.request_environment_change(EnvironmentMode.PRESENTATION)
        c.request_environment_change("bogus")
        c.start_lesson("bogus")
        lesson_events = [e for e in self.received
                         if e.name.startswith("lesson.")]
        self.assertEqual(lesson_events, [])

    def test_no_duplicate_events_for_identical_request(self):
        c = _fresh()
        self._listen(LessonEvents.ENVIRONMENT_CHANGED)
        _to_active(c)
        c.request_environment_change(EnvironmentMode.PRESENTATION)
        # same request again → rejected → no second event
        c.request_environment_change(EnvironmentMode.PRESENTATION)
        env_events = [e for e in self.received
                      if e.name == LessonEvents.ENVIRONMENT_CHANGED]
        self.assertEqual(len(env_events), 1)

    def test_event_payload_compact(self):
        c = _fresh()
        self._listen(LessonEvents.STARTED)
        _to_active(c)
        ev = [e for e in self.received
              if e.name == LessonEvents.STARTED][0]
        self.assertEqual(ev.publisher, "lesson_controller")
        self.assertIn("mode", ev.data)
        self.assertIn("environment", ev.data)
        self.assertIn("revision", ev.data)
        # no huge payloads
        self.assertLess(len(str(ev.data)), 500)

    def test_events_after_commit_not_before(self):
        c = _fresh()
        seen = []

        def handler(e):
            # during publish the state must already be committed
            seen.append(c.snapshot().mode)

        sub = event_bus.subscribe(LessonEvents.STARTED, handler)
        self._subs.append(sub)
        c.start_lesson()
        c.begin_active()
        self.assertTrue(seen)
        self.assertTrue(all(m == LessonMode.ACTIVE for m in seen))


class TestProfiles(unittest.TestCase):
    def test_three_builtin_profiles(self):
        for env in EnvironmentMode:
            p = profiles.get_profile(env)
            self.assertIsNotNone(p, env)
            self.assertEqual(p.environment, env)
            self.assertEqual(p.validate(), [])
            self.assertTrue(p.desired_apps)
            self.assertTrue(p.layout_preferences)
            self.assertTrue(p.notification_policy)

    def test_get_profile_via_controller(self):
        c = _fresh()
        p = c.get_profile(EnvironmentMode.INTERACTIVE_BOARD)
        self.assertIsNotNone(p)
        self.assertEqual(p.profile_id, "interactive_board")
        self.assertIsNone(c.get_profile("bogus"))

    def test_profile_is_declarative_no_actions(self):
        # profiles must not import or call app/window/display APIs
        import inspect
        src = inspect.getsource(profiles)
        for forbidden in ("open_", "snap_window", "SetDisplayConfig",
                          "DisplaySwitch", "ctk.", "tkinter"):
            self.assertNotIn(forbidden, src)

    def test_profile_validation_detects_bad_values(self):
        bad = LessonProfile(
            profile_id="", environment="not_an_env",
            notification_policy="loud")
        problems = bad.validate()
        self.assertGreaterEqual(len(problems), 3)

    def test_validate_all_builtin_clean(self):
        self.assertEqual(profiles.validate_all(), [])


class TestLifecycle(unittest.TestCase):
    def test_singleton(self):
        reset_controller()
        a = get_controller()
        b = get_controller()
        self.assertIs(a, b)
        reset_controller()

    def test_reset_gives_fresh_state(self):
        reset_controller()
        c1 = get_controller()
        _to_active(c1)
        reset_controller()
        c2 = get_controller()
        self.assertEqual(c2.snapshot().mode, LessonMode.IDLE)
        self.assertIsNot(c1, c2)

    def test_shutdown_rejects_transitions(self):
        c = _fresh()
        c.shutdown()
        self.assertTrue(c.closed)
        r = c.start_lesson()
        self.assertFalse(r.success)
        self.assertIn("shut down", r.reason)

    def test_reinitialization_after_shutdown(self):
        c = _fresh()
        _to_active(c)
        c.end_lesson()
        c.finish_lesson()
        c.shutdown()
        c2 = _fresh()
        self.assertTrue(c2.start_lesson().success)


class TestDiagnostics(unittest.TestCase):
    def test_describe_fields(self):
        c = _fresh()
        _to_active(c)
        c.request_environment_change(EnvironmentMode.PRESENTATION)
        c.pause_lesson()
        d = c.describe()
        for key in ("mode", "environment", "previous_environment",
                    "started_at", "last_transition_at", "revision",
                    "transitions_ok", "transitions_failed",
                    "last_success", "last_rejected", "closed"):
            self.assertIn(key, d)
        self.assertEqual(d["mode"], "paused")
        self.assertEqual(d["environment"], "presentation")
        self.assertGreater(d["transitions_ok"], 0)
        self.assertGreater(d["active_seconds"], -1)

    def test_last_rejected_recorded(self):
        c = _fresh()
        c.pause_lesson()  # invalid from IDLE
        d = c.describe()
        self.assertEqual(d["transitions_failed"], 1)
        self.assertIsNotNone(d["last_rejected"])
        self.assertIn("pause", d["last_rejected"]["transition"])


class TestPreferences(unittest.TestCase):
    def setUp(self):
        # isolate config file
        for p in Path(_TMP).rglob("marwanaos.json"):
            p.unlink()

    def tearDown(self):
        # These tests write real preference keys into the shared
        # MARWANAOS_DATA_DIR config; without cleanup later suites in the
        # same pytest process read polluted prefs (e.g.
        # auto_suggest_environments=False empties recommendation lists).
        try:
            from core.lesson_controller import preferences as _prefs
            _prefs.save_preferences(dict(_prefs.DEFAULT_PREFERENCES))
        except Exception:
            pass
        for p in Path(_TMP).rglob("marwanaos.json"):
            p.unlink()

    def test_defaults(self):
        prefs = preferences.load_preferences()
        self.assertTrue(prefs["auto_suggest_environments"])
        self.assertTrue(prefs["confirm_environment_changes"])
        self.assertEqual(prefs["default_environment"], "laptop")

    def test_save_and_load_roundtrip(self):
        ok = preferences.save_preferences({
            "auto_suggest_environments": False,
            "default_environment": "presentation"})
        self.assertTrue(ok)
        prefs = preferences.load_preferences()
        self.assertFalse(prefs["auto_suggest_environments"])
        self.assertEqual(prefs["default_environment"], "presentation")

    def test_unknown_keys_dropped(self):
        preferences.save_preferences({"bogus": 1,
                                      "auto_suggest_environments": False})
        from core.config import load_config
        raw = load_config().get("lesson_controller", {})
        self.assertNotIn("bogus", raw)

    def test_invalid_values_fall_back(self):
        preferences.save_preferences({"confirm_environment_changes": "yes"})
        prefs = preferences.load_preferences()
        self.assertIsInstance(prefs["confirm_environment_changes"], bool)


class TestArchitectureRules(unittest.TestCase):
    """Static checks enforcing the Fase 2.1 boundaries."""

    PKG = Path(__file__).resolve().parents[1] / "core" / "lesson_controller"

    def _sources(self):
        return {p.name: p.read_text(encoding="utf-8")
                for p in self.PKG.glob("*.py")}

    def test_no_apps_imports(self):
        for name, src in self._sources().items():
            for line in src.splitlines():
                stripped = line.strip()
                if stripped.startswith(("import ", "from ")):
                    self.assertNotIn("apps.", stripped,
                                     f"{name}: {stripped}")
                    self.assertNotIn("import apps", stripped,
                                     f"{name}: {stripped}")

    def test_no_gui_dependencies(self):
        import re
        for name, src in self._sources().items():
            # actual import statements only — docstrings may mention
            # "no tkinter" as a design statement
            self.assertIsNone(
                re.search(r"^\s*(import|from)\s+(tkinter|customtkinter)",
                          src, re.M), name)
            self.assertIsNone(
                re.search(r"\bctk\s*\.", src), name)

    def test_no_display_mutations(self):
        forbidden = ("SetDisplayConfig", "ChangeDisplaySettingsEx",
                     "DisplaySwitch", "SetWindowPos", "MoveWindow",
                     "SetThreadExecutionState")
        for name, src in self._sources().items():
            for token in forbidden:
                self.assertNotIn(token, src, f"{name}: {token}")

    def test_no_second_eventbus(self):
        for name, src in self._sources().items():
            self.assertNotIn("EventBus()", src, name)
            # only the singleton may be referenced
            self.assertNotIn("event_bus =", src, name)

    def test_no_math_engine_duplication(self):
        for name, src in self._sources().items():
            self.assertNotIn("math_visualizer", src, name)
            self.assertNotIn("math_verifier", src, name)


if __name__ == "__main__":
    unittest.main(verbosity=2)
