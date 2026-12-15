"""Increment 3.6 — Classroom-aware notification policy tests.

Dekt ``_lesson_floor`` (mapping + veilige fallbacks + opt-out) en de
end-to-end toast-gating in ``NotificationService.notify``: les-status
actief/preparing/paused/idle/onbekend, combinatie met de
Presentation/Focus-floor (meest restrictieve wint), silentering is
altijd toast-only (history + events blijven).
"""
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

_TMP = tempfile.mkdtemp(prefix="marwanaos_t36_")
import os
os.environ.setdefault("MARWANAOS_DATA_DIR", _TMP)
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import core.notification_service as ns
from core.notification_service import notification_service


class _Snap:
    def __init__(self, mode):
        self.mode = mode


def _cfg(**kw):
    base = {"enabled": True, "keep_history": True,
            "min_priority": "low", "max_history": 100,
            "classroom_quiet": True}
    base.update(kw)
    return {"notifications": base}


class LessonFloorCase(unittest.TestCase):
    def setUp(self):
        self._orig_cfg = ns.load_config
        self._orig_snap = None
        import core.lesson_context as lc
        self._lc = lc
        self._orig_snap = lc.snapshot

    def tearDown(self):
        ns.load_config = self._orig_cfg
        self._lc.snapshot = self._orig_snap

    def _with_mode(self, mode):
        if mode == "RAISE":
            def _boom():
                raise RuntimeError("context down")
            self._lc.snapshot = _boom
        elif mode is None:
            self._lc.snapshot = lambda: None
        else:
            self._lc.snapshot = lambda: _Snap(mode)

    def test_active_lesson_floor_high(self):
        ns.load_config = lambda: _cfg()
        self._with_mode("active")
        self.assertEqual(ns._lesson_floor({"classroom_quiet": True}),
                         "high")

    def test_preparing_floor_normal(self):
        ns.load_config = lambda: _cfg()
        self._with_mode("preparing")
        self.assertEqual(ns._lesson_floor({"classroom_quiet": True}),
                         "normal")

    def test_paused_ending_idle_floor_low(self):
        ns.load_config = lambda: _cfg()
        for m in ("paused", "ending", "idle"):
            self._with_mode(m)
            self.assertEqual(ns._lesson_floor({"classroom_quiet": True}),
                             "low", m)

    def test_unknown_and_unavailable_safe(self):
        ns.load_config = lambda: _cfg()
        for m in ("bogus", "", None, "RAISE"):
            self._with_mode(m)
            self.assertEqual(ns._lesson_floor({"classroom_quiet": True}),
                             "low", m)

    def test_opt_out_returns_low(self):
        ns.load_config = lambda: _cfg(classroom_quiet=False)
        self._with_mode("active")
        self.assertEqual(ns._lesson_floor({"classroom_quiet": False}),
                         "low")


class ToastGateCase(unittest.TestCase):
    """End-to-end: notify() → toast listener wel/niet, history altijd."""

    def setUp(self):
        self.temp_dir = Path(tempfile.mkdtemp())
        self._mod = sys.modules["core.notification_service"]
        self._orig_file = self._mod.NOTIFICATIONS_FILE
        self._mod.NOTIFICATIONS_FILE = self.temp_dir / "n.json"
        self._orig_cfg = self._mod.load_config
        self._orig_snap = __import__(
            "core.lesson_context", fromlist=["x"]).snapshot
        self.toasts = []
        notification_service.set_toast_listener(
            lambda n: self.toasts.append(n))
        notification_service.clear_history()

    def tearDown(self):
        self._mod.NOTIFICATIONS_FILE = self._orig_file
        self._mod.load_config = self._orig_cfg
        __import__("core.lesson_context",
                   fromlist=["x"]).snapshot = self._orig_snap
        notification_service.set_toast_listener(None)
        notification_service.clear_history()
        shutil.rmtree(self.temp_dir, ignore_errors=True)

    def _mode(self, mode):
        import core.lesson_context as lc
        lc.snapshot = (lambda: _Snap(mode)) if mode else (
            lambda: (_ for _ in ()).throw(RuntimeError("down")))

    def _notify(self, priority="normal"):
        return notification_service.notify(
            title="T", message="M", source_app="Test",
            priority=priority)

    def test_normal_desktop_unchanged(self):
        self._mod.load_config = lambda: _cfg()
        self._mode("idle")
        self._notify("low")
        self._notify("normal")
        self.assertEqual(len(self.toasts), 2)

    def test_active_lesson_suppresses_ordinary_keeps_important(self):
        self._mod.load_config = lambda: _cfg()
        self._mode("active")
        self._notify("low")
        self._notify("normal")
        self.assertEqual(self.toasts, [])
        self._notify("high")
        self._notify("critical")
        self.assertEqual(len(self.toasts), 2)
        # history bevat ALLE vier — suppressie is toast-only
        self.assertEqual(len(notification_service.get_notifications()),
                         4)

    def test_preparing_suppresses_only_low(self):
        self._mod.load_config = lambda: _cfg()
        self._mode("preparing")
        self._notify("low")
        self._notify("normal")
        self.assertEqual(len(self.toasts), 1)
        self.assertEqual(self.toasts[0].priority, "normal")

    def test_paused_respects_existing_preferences(self):
        self._mod.load_config = lambda: _cfg()
        self._mode("paused")
        self._notify("low")
        self._notify("normal")
        self.assertEqual(len(self.toasts), 2)

    def test_opt_out_disables_lesson_floor(self):
        self._mod.load_config = lambda: _cfg(classroom_quiet=False)
        self._mode("active")
        self._notify("low")
        self._notify("normal")
        self.assertEqual(len(self.toasts), 2)

    def test_unavailable_context_never_suppresses(self):
        self._mod.load_config = lambda: _cfg()
        self._mode(None)  # snapshot raises
        self._notify("low")
        self.assertEqual(len(self.toasts), 1)

    def test_presentation_floor_never_weakened(self):
        """Presentation (critical) + active les (high) → critical wint."""
        self._mod.load_config = lambda: _cfg()
        self._mode("active")
        import core.presentation_mode as pm
        orig = pm.get_controller
        class FakePM:
            def notification_floor(self):
                return "critical"
        pm.get_controller = lambda: FakePM()
        try:
            self._notify("high")
            self.assertEqual(self.toasts, [])
            self._notify("critical")
            self.assertEqual(len(self.toasts), 1)
        finally:
            pm.get_controller = orig

    def test_focus_floor_combines_with_lesson(self):
        """Focus (high) + preparing (normal) → high wint."""
        self._mod.load_config = lambda: _cfg()
        self._mode("preparing")
        import core.presentation_mode as pm
        orig = pm.get_controller
        class FakePM:
            def notification_floor(self):
                return "high"
        pm.get_controller = lambda: FakePM()
        try:
            self._notify("normal")
            self.assertEqual(self.toasts, [])
            self._notify("high")
            self.assertEqual(len(self.toasts), 1)
        finally:
            pm.get_controller = orig

    def test_lesson_end_returns_to_normal(self):
        self._mod.load_config = lambda: _cfg()
        import core.lesson_context as lc
        state = {"mode": "active"}
        lc.snapshot = lambda: _Snap(state["mode"])
        self._notify("normal")
        self.assertEqual(self.toasts, [])
        state["mode"] = "idle"
        self._notify("normal")
        self.assertEqual(len(self.toasts), 1)

    def test_app_filter_suppresses_toast_keeps_history(self):
        # HW-01 (3.8): app_filters must actually gate the toast —
        # same suppression!=deletion contract as floors/quiet hours.
        self._mod.load_config = lambda: _cfg(
            app_filters={"Test": False})
        self._mode("idle")
        notification_service.notify(
            title="T", message="M", source_app="Test",
            priority="normal")
        self.assertEqual(self.toasts, [])
        self.assertEqual(len(notification_service.get_notifications()), 1)
        # Other apps unaffected.
        notification_service.notify(
            title="T", message="M", source_app="Other",
            priority="normal")
        self.assertEqual(len(self.toasts), 1)


if __name__ == "__main__":
    unittest.main()
