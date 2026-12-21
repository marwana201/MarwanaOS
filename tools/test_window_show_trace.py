"""MS-06az — tests for the window-show trace instrumentation in main.py.

Drives the REAL ``MarwanaOS._show_fullscreen`` / ``_on_root_map_once``
methods bound onto a real CTk root (``types.MethodType``), with the
startup-trace file pointed at a temp JSONL. Asserts the new marks are
emitted at the intended phases, in order, and that ``window_shown``
keeps its original position/meaning for the validator.
"""
from __future__ import annotations

import json
import os
import sys
import tempfile
import types
import unittest
from pathlib import Path
from unittest import mock

os.environ.setdefault(
    "MARWANAOS_DATA_DIR",
    tempfile.mkdtemp(prefix="window_show_trace_profile_"))

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from ctk_testutil import new_ctk_root  # noqa: E402
from core import startup_trace  # noqa: E402
from main import MarwanaOS  # noqa: E402


def _reset():
    startup_trace._enabled_cache = None
    startup_trace._t0 = None
    startup_trace._handle = None


class TestWindowShowTrace(unittest.TestCase):
    def setUp(self):
        _reset()
        self._tmp = tempfile.TemporaryDirectory()
        self.trace_file = Path(self._tmp.name) / "trace.jsonl"
        self._env = mock.patch.dict(os.environ, {}, clear=False)
        self._env.start()
        os.environ["MARWANAOS_STARTUP_TRACE_FILE"] = str(self.trace_file)
        self.root = None

    def tearDown(self):
        if self.root is not None:
            try:
                self.root.destroy()
            except Exception:
                pass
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

    def _make_root(self):
        root = new_ctk_root()
        root.withdraw()
        root.fullscreen_active = True
        root.desktop = None
        root._apply_fullscreen_geometry = lambda: None
        root._show_fullscreen = types.MethodType(
            MarwanaOS._show_fullscreen, root)
        root._on_root_map_once = types.MethodType(
            MarwanaOS._on_root_map_once, root)
        root._notify_minimized_start = types.MethodType(
            MarwanaOS._notify_minimized_start, root)
        self.root = root
        return root

    def test_show_fullscreen_emits_phase_marks_in_order(self):
        root = self._make_root()
        root._show_fullscreen()
        # The <Map> event is queued by deiconify and dispatched on the
        # next event-loop pass — run the loop briefly so it lands.
        root.after(300, root.quit)
        root.mainloop()
        names = self._names()
        expected = [
            "window_show_enter",
            "window_geometry_applied",
            "window_config_read",
            "window_deiconify_done",
            "window_lift_done",
            "window_shown",
            "window_map_event",
        ]
        idx = []
        for name in expected:
            self.assertIn(name, names)
            idx.append(names.index(name))
        self.assertEqual(idx, sorted(idx))
        # window_shown keeps its authoritative position: directly after
        # window_lift_done, before the OS-level <Map> delivery.
        self.assertEqual(names.index("window_shown"),
                         names.index("window_lift_done") + 1)
        self.assertLess(names.index("window_shown"),
                        names.index("window_map_event"))

    def test_map_event_is_one_shot(self):
        root = self._make_root()
        root._show_fullscreen()
        root.after(300, root.quit)
        root.mainloop()
        before = self._names().count("window_map_event")
        self.assertEqual(before, 1)
        # A repeated invocation (e.g. a later restore <Map>) must not
        # register a second mark.
        root._on_root_map_once()
        root._on_root_map_once()
        self.assertEqual(self._names().count("window_map_event"), 1)

    def test_minimized_start_skips_show_marks(self):
        root = self._make_root()
        with mock.patch("main.load_config", return_value={
                "startup": {"minimized": True}}):
            root._show_fullscreen()
        names = self._names()
        self.assertIn("window_show_enter", names)
        self.assertIn("window_geometry_applied", names)
        self.assertIn("window_config_read", names)
        for absent in ("window_deiconify_done", "window_lift_done",
                       "window_shown", "window_map_event"):
            self.assertNotIn(absent, names)
        # Window must remain unmapped — no <Map> binding was installed.
        self.assertFalse(root.winfo_ismapped())


if __name__ == "__main__":
    unittest.main()
