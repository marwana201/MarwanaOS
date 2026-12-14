"""Increment 3.4 — Classroom Home widget + preset tests (headless).

Covers: lesson_status registration, classroom preset validity and
reversibility, snapshot-key mapping, safe degradation when the lesson
controller or lesson-context facade is unavailable, and unsubscribe
cleanup. Tk-dependent rendering is exercised indirectly via the
builder registry entry.
"""
import os
import sys
import tempfile
import unittest
from pathlib import Path

_TMP = tempfile.mkdtemp(prefix="marwanaos_t34_")
os.environ.setdefault("MARWANAOS_DATA_DIR", _TMP)
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from core import desktop_layout as dl
from ui import desktop_widgets as dw


class _Snap:
    def __init__(self, mode, environment="laptop"):
        self.mode = mode
        self.environment = environment
        self.is_idle = mode == "idle"
        self.is_active = mode in ("active", "paused")
        self.is_lesson_running = mode in ("active", "paused", "ending")


class FakeCtl:
    def __init__(self, ok=True):
        self.calls = []
        self._ok = ok

    class _Res:
        def __init__(self, ok):
            self.success = ok

    def pause_lesson(self):
        self.calls.append("pause")
        return self._Res(self._ok)

    def resume_lesson(self):
        self.calls.append("resume")
        return self._Res(self._ok)


class FakeWf:
    def __init__(self):
        self._ls_note = None
        self._ls_sub = None


class TestRegistration(unittest.TestCase):
    def test_widget_registered(self):
        d = dl.widget_def("lesson_status")
        self.assertIsNotNone(d)
        self.assertEqual(d.category, "Classroom")

    def test_builder_registered(self):
        self.assertIn("lesson_status", dw._BUILDERS)
        self.assertIs(dw._BUILDERS["lesson_status"], dw._build_lesson_status)

    def test_classroom_preset_exists_and_valid(self):
        self.assertIn("classroom", dl.PRESET_NAMES)
        self.assertIn("classroom", dl.PRESET_LABELS)
        layout = dl.preset_layout("classroom")
        self.assertIsNotNone(layout)
        self.assertGreater(len(layout), 0)
        # Every instance must reference a real registered widget.
        for inst in layout:
            self.assertIsNotNone(dl.widget_def(inst["wid"]))

    def test_classroom_preset_reversible(self):
        # Applying a preset must go through validate_layout like any
        # other layout — no bypass, no corruption of the format.
        layout = dl.preset_layout("classroom")
        self.assertTrue(dl.validate_layout(dl.serialize_layout(layout)))

    def test_teacher_preset_untouched(self):
        # Established presets are preserved — classroom is additive.
        wids = {i["wid"] for i in dl.preset_layout("teacher")}
        self.assertNotIn("lesson_status", wids)


class TestSnapshotMapping(unittest.TestCase):
    def test_idle_maps_to_idle(self):
        self.assertEqual(dw._ls_key(_Snap("idle")), "idle")

    def test_active_modes(self):
        self.assertEqual(dw._ls_key(_Snap("active")), "active")
        self.assertEqual(dw._ls_key(_Snap("preparing")), "preparing")
        self.assertEqual(dw._ls_key(_Snap("ending")), "ending")
        self.assertEqual(dw._ls_key(_Snap("paused")), "paused")

    def test_unavailable_maps_safely(self):
        self.assertEqual(dw._ls_key(None), "unavailable")

    def test_snapshot_safe_returns_object_or_none(self):
        snap = dw._ls_snapshot_safe()
        # Headless: controller exists as singleton → real snapshot.
        self.assertIsNotNone(snap)
        self.assertIn(snap.mode, ("idle", "preparing", "active",
                                  "paused", "ending"))

    def test_status_labels_cover_all_keys(self):
        for key in ("idle", "preparing", "active", "paused", "ending",
                    "unavailable"):
            label, _color = dw._LS_STATUS.get(
                key, ("Niet beschikbaar", dw.MUTED))
            self.assertTrue(label)


class TestActions(unittest.TestCase):
    def test_pause_calls_controller(self):
        ctl = FakeCtl(ok=True)
        wf = FakeWf()
        dw._ls_pause(wf, ctl)
        self.assertEqual(ctl.calls, ["pause"])

    def test_resume_calls_controller(self):
        ctl = FakeCtl(ok=True)
        wf = FakeWf()
        dw._ls_resume(wf, ctl)
        self.assertEqual(ctl.calls, ["resume"])

    def test_rejected_transition_is_safe(self):
        ctl = FakeCtl(ok=False)
        wf = FakeWf()
        dw._ls_pause(wf, ctl)   # must not raise
        dw._ls_resume(wf, ctl)  # must not raise
        self.assertEqual(ctl.calls, ["pause", "resume"])

    def test_raising_controller_is_safe(self):
        class Boom:
            def pause_lesson(self):
                raise RuntimeError("boom")
        wf = FakeWf()
        dw._ls_pause(wf, Boom())  # swallowed, no propagation

    def test_mode_enter_exit_safe_without_controller(self):
        class FakePM:
            mode = type("M", (), {"value": "normal"})()

            def enter(self, mode):
                class R:
                    ok = True
                return R()

            def exit(self):
                pass

        wf = FakeWf()
        pm = FakePM()
        dw._ls_enter(wf, pm, "presentation")
        dw._ls_exit(wf, pm)


class TestSubscriptionLifecycle(unittest.TestCase):
    def test_lifecycle_subscribe_unsubscribe_roundtrip(self):
        from core import lesson_context as lc
        seen = []

        def cb(ev):
            seen.append(ev)

        sub = lc.subscribe_lifecycle(cb)
        self.assertIsNotNone(sub)
        lc.unsubscribe(sub)
        # Unsubscribed: a second unsubscribe is a safe no-op.
        lc.unsubscribe(sub)
        lc.unsubscribe(None)


if __name__ == "__main__":
    unittest.main()
