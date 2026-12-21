"""MS-06bc — tests for poll-gap diagnostics in msix_tier3_smoke."""
import json
import sys
import time
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import msix_tier3_smoke as smoke  # noqa: E402


class TestWaitForGapLog(unittest.TestCase):
    def test_normal_intervals_recorded(self):
        log = []
        result = smoke._wait_for(
            lambda: False, timeout=0.06, interval=0.01, gap_log=log)
        self.assertIsNone(result)
        self.assertGreater(len(log), 1)
        # First gap ~0 (t0 == prev), later gaps ~10ms.
        self.assertLess(log[0]["gap_ms"], 50)
        later = [p["gap_ms"] for p in log[1:]]
        self.assertTrue(all(0 <= g < 100 for g in later))
        self.assertAlmostEqual(sum(later) / len(later), 10, delta=15)

    def test_artificial_gap_visible(self):
        calls = {"n": 0}

        def pred():
            calls["n"] += 1
            if calls["n"] == 3:
                time.sleep(0.08)  # simulate a stall inside predicate+sleep
            return False

        log = []
        smoke._wait_for(pred, timeout=0.3, interval=0.01, gap_log=log)
        gaps = [p["gap_ms"] for p in log]
        self.assertGreater(max(gaps), 50)

    def test_monotonic_timestamps(self):
        log = []
        smoke._wait_for(lambda: False, timeout=0.05,
                        interval=0.01, gap_log=log)
        times = [p["t_ms"] for p in log]
        self.assertEqual(times, sorted(times))
        self.assertEqual(log[0]["t_ms"], 0.0)
        for p in log:
            self.assertIn("poll", p)
            self.assertEqual(p["poll"], log.index(p))

    def test_predicate_true_returns_timestamp(self):
        log = []
        ticks = {"n": 0}

        def pred():
            ticks["n"] += 1
            return ticks["n"] >= 3

        result = smoke._wait_for(pred, timeout=5.0, interval=0.01,
                                 gap_log=log)
        self.assertIsNotNone(result)
        self.assertGreaterEqual(result, log[-1]["t_ms"] / 1000.0 - 1.0)

    def test_no_gap_log_keeps_old_signature(self):
        # Backwards compatibility: gap_log optional, behaviour identical.
        result = smoke._wait_for(lambda: True, timeout=1.0)
        self.assertIsNotNone(result)


class TestPollPhaseSummary(unittest.TestCase):
    def _polls(self, gaps):
        t = 0.0
        out = []
        for i, g in enumerate(gaps):
            t += g
            out.append({"poll": i, "t_ms": round(t, 1), "gap_ms": g})
        return out

    def test_summary_fields(self):
        polls = self._polls([0.0, 10.0, 10.0, 5000.0, 10.0])
        s = smoke._poll_phase_summary(polls, pid=4242, run_index=3,
                                      phase="window", interval_ms=250)
        self.assertEqual(s["phase"], "window")
        self.assertEqual(s["pid"], 4242)
        self.assertEqual(s["run"], 3)
        self.assertEqual(s["interval_ms"], 250)
        self.assertEqual(s["poll_count"], 5)
        self.assertEqual(s["max_gap_ms"], 5000.0)
        self.assertAlmostEqual(s["mean_gap_ms"], 1006.0, places=1)
        self.assertEqual(s["total_ms"], polls[-1]["t_ms"])
        self.assertEqual(s["polls"], polls)

    def test_empty_series(self):
        s = smoke._poll_phase_summary([], pid=1, run_index=1,
                                      phase="marker", interval_ms=250)
        self.assertEqual(s["poll_count"], 0)
        self.assertIsNone(s["max_gap_ms"])
        self.assertIsNone(s["mean_gap_ms"])
        self.assertEqual(s["total_ms"], 0.0)
        self.assertEqual(s["polls"], [])

    def test_json_serializable(self):
        polls = self._polls([0.0, 250.0, 8000.0])
        s = smoke._poll_phase_summary(polls, pid=7, run_index=2,
                                      phase="window", interval_ms=250)
        json.dumps({"poll_gaps": {"window": s}})


if __name__ == "__main__":
    unittest.main()
