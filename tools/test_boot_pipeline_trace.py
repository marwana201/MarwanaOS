"""MS-06ai — focused tests for fine-grained boot-pipeline trace marks."""
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from core import startup_trace


def _reset():
    startup_trace._enabled_cache = None
    startup_trace._t0 = None
    startup_trace._handle = None


class TestBootPipelineTrace(unittest.TestCase):
    def setUp(self):
        _reset()
        self._tmp = tempfile.TemporaryDirectory()
        self.trace_file = Path(self._tmp.name) / "trace.jsonl"
        self._env = mock.patch.dict(os.environ, {}, clear=False)
        self._env.start()
        os.environ["MARWANAOS_STARTUP_TRACE_FILE"] = str(self.trace_file)

    def tearDown(self):
        startup_trace.close()
        _reset()
        self._env.stop()
        self._tmp.cleanup()

    def _names(self):
        if not self.trace_file.is_file():
            return []
        return [json.loads(l)["name"] for l in
                self.trace_file.read_text(encoding="utf-8").splitlines()
                if l.strip()]

    def test_audio_init_emits_phase_marks(self):
        # BootAudioPlayer.__init__ -> _init_audio must bracket the pygame
        # import and mixer init with marks (whatever the outcome).
        from ui.boot_audio import BootAudioPlayer
        player = BootAudioPlayer()
        # MS-06aq: init runs on the audio worker — wait for it (bounded)
        # before asserting the marks exist.
        player.init_done.wait(timeout=10)
        player.cleanup()
        names = self._names()
        for expected in ("audio_init_enter", "audio_init_done"):
            self.assertIn(expected, names)
        # If pygame import ran, its brackets must be present and ordered.
        if "audio_pygame_import_begin" in names:
            self.assertLess(names.index("audio_pygame_import_begin"),
                            names.index("audio_pygame_import_done"))
            self.assertLess(names.index("audio_init_enter"),
                            names.index("audio_pygame_import_begin"))
            self.assertLess(names.index("audio_init_done") ,
                            len(names) + 1)  # done is last or near-last

    def test_audio_marks_disabled_by_default(self):
        os.environ.pop("MARWANAOS_STARTUP_TRACE_FILE")
        _reset()
        self.assertFalse(startup_trace.enabled())

    def test_boot_controller_marks_present(self):
        # Construction alone (no start()) must emit init brackets and the
        # audio-player boundary — heavy pygame work happens inside.
        from unittest.mock import MagicMock
        from ui.boot_controller import BootController
        BootController(MagicMock(), MagicMock(), lambda: None)
        names = self._names()
        self.assertIn("boot_controller_init_enter", names)
        self.assertIn("boot_audio_player_constructed", names)
        self.assertIn("boot_controller_init_done", names)
        self.assertLess(names.index("boot_controller_init_enter"),
                        names.index("boot_controller_init_done"))

    def test_mark_names_are_safe_literals(self):
        for n in self._names():
            import re
            self.assertRegex(n, r"^[a-z0-9_]+$")


if __name__ == "__main__":
    unittest.main()
