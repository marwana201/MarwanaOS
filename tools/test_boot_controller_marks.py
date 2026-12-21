"""MS-06bd: targeted tests for the fine-grained BootController.start() marks."""
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

from core import startup_trace
from ui.boot_controller import BootController


def _reset_trace():
    startup_trace._enabled_cache = None
    startup_trace._t0 = None
    startup_trace._handle = None

EXPECTED_ORDER = [
    "boot_controller_start_begin",
    "boot_controller_start_enter",
    "boot_controller_resolution_begin",
    "boot_controller_resolution_done",
    "boot_controller_player_start_begin",
    "boot_controller_player_start_done",
    "boot_controller_config_begin",
    "boot_controller_config_done",
    "boot_controller_set_state_begin",
    "boot_controller_set_state_done",
    "boot_controller_first_tick",
    "boot_controller_start_done",
]


def _make_app():
    app = MagicMock()
    app.bind.return_value = "escape-binding"
    app.after.return_value = "job-1"
    return app


def _make_renderer(with_player=True):
    renderer = MagicMock()
    renderer.canvas.winfo_screenwidth.return_value = 1920
    renderer.canvas.winfo_screenheight.return_value = 1080
    if with_player:
        renderer.player = MagicMock()
    else:
        renderer.player = None
    return renderer


class BootControllerMarksTest(unittest.TestCase):
    def setUp(self):
        _reset_trace()
        self._tmp = tempfile.TemporaryDirectory()
        self.trace_file = Path(self._tmp.name) / "trace.jsonl"
        self._env = patch.dict(os.environ, {}, clear=False)
        self._env.start()
        os.environ["MARWANAOS_STARTUP_TRACE_FILE"] = str(self.trace_file)
        # Deterministic animated path without touching config/motion systems.
        self._cfg = patch("ui.boot_controller.load_config",
                          return_value={"boot": {"enabled": True}})
        self._motion = patch("ui.motion.motion_enabled", return_value=True)
        # No real pygame/SDL worker thread in unit tests.
        self._audio = patch("ui.boot_controller.BootAudioPlayer")
        self._cfg.start(); self._motion.start(); self._audio.start()

    def tearDown(self):
        self._cfg.stop(); self._motion.stop(); self._audio.stop()
        startup_trace.close()
        _reset_trace()
        self._env.stop()
        self._tmp.cleanup()

    def _controller(self, with_player=True):
        return BootController(_make_app(), _make_renderer(with_player),
                              lambda: None)

    def _rows(self):
        if not self.trace_file.is_file():
            return []
        return [json.loads(l) for l in
                self.trace_file.read_text(encoding="utf-8").splitlines()
                if l.strip()]

    def _names(self):
        return [r["name"] for r in self._rows()]

    def test_all_marks_present_in_order(self):
        self._controller().start()
        names = self._names()
        positions = []
        for mark in EXPECTED_ORDER:
            self.assertIn(mark, names, f"missing mark {mark}")
            positions.append(names.index(mark))
        self.assertEqual(positions, sorted(positions),
                         "marks emitted out of order")

    def test_no_duplicate_marks(self):
        self._controller().start()
        names = self._names()
        for mark in EXPECTED_ORDER:
            self.assertEqual(names.count(mark), 1,
                             f"mark {mark} emitted more than once")

    def test_monotonic_timestamps_and_pid(self):
        self._controller().start()
        rows = self._rows()
        times = [r["t_rel_ms"] for r in rows]
        self.assertEqual(times, sorted(times))
        pids = {r["pid"] for r in rows}
        self.assertEqual(len(pids), 1)
        self.assertIsInstance(next(iter(pids)), int)

    def test_exception_in_set_state_stops_marks(self):
        controller = self._controller()
        controller.renderer.set_state.side_effect = RuntimeError("boom")
        with self.assertRaises(RuntimeError):
            controller.start()
        names = self._names()
        self.assertIn("boot_controller_set_state_begin", names)
        self.assertNotIn("boot_controller_set_state_done", names)
        self.assertNotIn("boot_controller_first_tick", names)
        self.assertNotIn("boot_controller_start_done", names)

    def test_marks_absent_when_no_player(self):
        self._controller(with_player=False).start()
        names = self._names()
        self.assertNotIn("boot_controller_resolution_begin", names)
        self.assertNotIn("boot_controller_player_start_begin", names)
        self.assertIn("boot_controller_config_begin", names)
        self.assertIn("boot_controller_set_state_done", names)
        self.assertIn("boot_controller_first_tick", names)

    def test_non_animated_path_skips_animation_marks(self):
        controller = self._controller()
        controller.verify = MagicMock()
        with patch("ui.boot_controller.load_config",
                   return_value={"boot": {"enabled": False}}):
            controller.start()
        names = self._names()
        self.assertIn("boot_controller_config_done", names)
        self.assertIn("boot_controller_start_done", names)
        self.assertNotIn("boot_controller_set_state_begin", names)
        self.assertNotIn("boot_controller_first_tick", names)


if __name__ == "__main__":
    unittest.main()
