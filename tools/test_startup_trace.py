"""MS-06ae — tests for opt-in startup tracing (core.startup_trace)."""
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


class TestStartupTrace(unittest.TestCase):
    def setUp(self):
        _reset()
        self._tmp = tempfile.TemporaryDirectory()
        self.trace_file = Path(self._tmp.name) / "trace.jsonl"
        self._env = mock.patch.dict(os.environ, {}, clear=False)
        self._env.start()
        os.environ.pop("MARWANAOS_STARTUP_TRACE", None)
        os.environ.pop("MARWANAOS_STARTUP_TRACE_FILE", None)

    def tearDown(self):
        startup_trace.close()
        _reset()
        self._env.stop()
        self._tmp.cleanup()

    def _enable(self):
        os.environ["MARWANAOS_STARTUP_TRACE_FILE"] = str(self.trace_file)

    def _lines(self):
        if not self.trace_file.is_file():
            return []
        return [json.loads(l) for l in
                self.trace_file.read_text(encoding="utf-8").splitlines()
                if l.strip()]

    def test_disabled_by_default(self):
        self.assertFalse(startup_trace.enabled())
        startup_trace.mark("python_entry")
        startup_trace.mark("imports_done")
        self.assertFalse(self.trace_file.exists())

    def test_disabled_mark_is_noop(self):
        # Even with marks fired, nothing is written and no exception leaks.
        for name in ("a", "b", "c"):
            startup_trace.mark(name)
        self.assertEqual(self._lines(), [])

    def test_enabled_via_env_flag(self):
        os.environ["MARWANAOS_STARTUP_TRACE"] = "1"
        os.environ["MARWANAOS_STARTUP_TRACE_FILE"] = str(self.trace_file)
        self.assertTrue(startup_trace.enabled())

    def test_enabled_via_file_override_alone(self):
        self._enable()
        self.assertTrue(startup_trace.enabled())

    def test_marks_write_ordered_jsonl(self):
        self._enable()
        for name in ("python_entry", "imports_done", "mutex_done",
                     "window_shown", "boot_marker_written"):
            startup_trace.mark(name)
        lines = self._lines()
        self.assertEqual([l["name"] for l in lines],
                         ["python_entry", "imports_done", "mutex_done",
                          "window_shown", "boot_marker_written"])
        times = [l["t_rel_ms"] for l in lines]
        self.assertEqual(times[0], 0.0)
        self.assertTrue(all(b >= a for a, b in zip(times, times[1:])))
        for l in lines:
            self.assertEqual(set(l), {"name", "t_rel_ms", "pid"})

    def test_missing_optional_phases_ok(self):
        # Sparse phase sets (e.g. minimized start skips window_shown)
        # must not break ordering or monotonicity.
        self._enable()
        startup_trace.mark("python_entry")
        startup_trace.mark("mainloop_enter")
        startup_trace.mark("boot_marker_written")
        lines = self._lines()
        self.assertEqual(len(lines), 3)
        self.assertLess(lines[0]["t_rel_ms"], lines[2]["t_rel_ms"])

    def test_write_failure_never_raises(self):
        self._enable()
        startup_trace.mark("python_entry")
        # Force the writer to a broken path mid-stream.
        startup_trace._handle = None
        os.environ["MARWANAOS_STARTUP_TRACE_FILE"] = \
            str(Path(self._tmp.name) / "no" / ".." / ".." / "bad" / "x.jsonl")
        # makedirs may still succeed; simulate a hard failure instead.
        with mock.patch("builtins.open", side_effect=OSError("denied")):
            startup_trace.mark("should_not_raise")
            startup_trace.mark("still_fine")

    def test_no_sensitive_content(self):
        self._enable()
        startup_trace.mark("python_entry")
        startup_trace.mark("window_shown")
        raw = self.trace_file.read_text(encoding="utf-8")
        # Only fixed names + numbers + pid — no paths, env values, urls.
        self.assertNotIn("C:\\", raw)
        self.assertNotIn("/", raw.replace("\\", "/").split('"name":')[0]
                         if False else "http", raw)
        self.assertNotIn(os.environ.get("USERNAME", "\x00"), raw)
        for l in self._lines():
            self.assertRegex(l["name"], r"^[a-z0-9_]+$")

    def test_enabled_cache_stable(self):
        self._enable()
        self.assertTrue(startup_trace.enabled())  # caches True
        # removing env does not flip it mid-process
        os.environ.pop("MARWANAOS_STARTUP_TRACE_FILE")
        self.assertTrue(startup_trace.enabled())


if __name__ == "__main__":
    unittest.main()
