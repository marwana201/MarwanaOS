"""Increment 5.6 — startup benchmark harness tests.

Pure-logic tests only — no GUI launch, no exe execution.
"""
import json
import sys
import tempfile
import time
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
import startup_benchmark as sb  # noqa: E402


class SummarizeCase(unittest.TestCase):
    def test_empty(self):
        self.assertEqual(sb.summarize([]), {"n": 0})

    def test_stats(self):
        runs = [{"ok": True, "launch_to_marker_wall_s": v}
                for v in (10.0, 12.0, 11.0)]
        s = sb.summarize(runs)
        self.assertEqual(s["n"], 3)
        self.assertEqual(s["median_s"], 11.0)
        self.assertEqual(s["min_s"], 10.0)
        self.assertEqual(s["max_s"], 12.0)
        self.assertEqual(s["values_s"], [10.0, 12.0, 11.0])

    def test_failed_runs_excluded(self):
        runs = [{"ok": False}, {"ok": True,
                                "launch_to_marker_wall_s": 9.5},
                {"ok": True, "launch_to_marker_wall_s": None}]
        s = sb.summarize(runs)
        self.assertEqual(s["n"], 1)
        self.assertEqual(s["median_s"], 9.5)


class MarkerCase(unittest.TestCase):
    def setUp(self):
        self.dir = Path(tempfile.mkdtemp(prefix="marwanaos_bench_"))

    def test_snapshot_empty(self):
        self.assertEqual(sb.snapshot_markers(self.dir), {})

    def test_new_marker_detected(self):
        before = sb.snapshot_markers(self.dir)
        target = self.dir / "boot-ok-123.json"
        target.write_text(json.dumps(
            {"pid": 123, "version": "t", "timestamp": time.time()}))
        # read_marker with tiny timeout polls once
        found = sb.read_marker(self.dir, before, timeout_s=2.0)
        self.assertIsNotNone(found)
        self.assertEqual(found["pid"], 123)

    def test_existing_marker_ignored(self):
        target = self.dir / "boot-ok-1.json"
        target.write_text(json.dumps({"pid": 1, "timestamp": 1.0}))
        before = sb.snapshot_markers(self.dir)
        found = sb.read_marker(self.dir, before, timeout_s=0.3)
        self.assertIsNone(found)

    def test_changed_marker_detected(self):
        target = self.dir / "boot-ok-7.json"
        target.write_text(json.dumps({"pid": 7, "timestamp": 1.0}))
        before = sb.snapshot_markers(self.dir)
        time.sleep(0.02)
        target.write_text(json.dumps(
            {"pid": 7, "timestamp": 2.0, "pad": "x"}))
        found = sb.read_marker(self.dir, before, timeout_s=2.0)
        self.assertIsNotNone(found)
        self.assertEqual(found["timestamp"], 2.0)


class SafetyCase(unittest.TestCase):
    def test_app_running_detection_shape(self):
        # Must return a bool and not raise, regardless of platform.
        self.assertIsInstance(sb.app_running("definitely_not_running_"
                                             "xyz.exe"), bool)

    def test_refusal_path(self):
        # main() refuses when app_running() is True and no override.
        # Simulate by monkeypatching app_running + a bogus exe path.
        orig = sb.app_running
        sb.app_running = lambda *a, **k: True
        try:
            rc = sb.main(["--exe", "nonexistent.exe"])
            # exe check happens first -> 2; reorder check by patching
            # exe existence is not needed: code checks exe BEFORE
            # app_running, so use a real-ish path.
        finally:
            sb.app_running = orig
        # Direct logic check instead: with a real exe path the guard
        # must return 3 when running.
        self.assertIn(rc, (2, 3))

    def test_main_refuses_when_running(self):
        orig_run, orig_app = sb.app_running, None
        sb.app_running = lambda *a, **k: True
        try:
            rc = sb.main(["--exe", str(Path(__file__).resolve())])
            self.assertEqual(rc, 3)
        finally:
            sb.app_running = orig_run


if __name__ == "__main__":
    unittest.main()
