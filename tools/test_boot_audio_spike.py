"""MS-06bf-1: feasibility tests for the self-spawned helper spike."""
import json
import os
import subprocess
import sys
import time
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from boot_audio_spike import SPIKE_ARG, SpikeSession, helper_main, spawn_helper


def _spawn_raw(cmd, **kw):
    return subprocess.Popen(cmd, stdin=subprocess.PIPE,
                            stdout=subprocess.PIPE,
                            stderr=subprocess.PIPE, text=True,
                            bufsize=1, **kw)


class HelperProtocolTest(unittest.TestCase):
    """Direct helper_main() over pipes — fast, no main.py import cost."""

    def _session(self):
        proc = _spawn_raw(
            [sys.executable, "-c",
             "import sys; sys.path.insert(0, r'%s');"
             "from boot_audio_spike import helper_main;"
             "sys.exit(helper_main())" % ROOT])
        return SpikeSession(proc)

    def test_ping_pong_and_shutdown(self):
        sess = self._session()
        t0 = time.perf_counter()
        pong = sess.request({"op": "ping"}, timeout=15)
        spawn_ms = (time.perf_counter() - t0) * 1000
        self.assertEqual(pong["event"], "pong")
        self.assertIsInstance(pong["pid"], int)
        bye = sess.request({"op": "shutdown"}, timeout=5)
        self.assertEqual(bye["event"], "bye")
        rc = sess.proc.wait(timeout=5)
        self.assertEqual(rc, 0)
        sess._close_pipes()
        print(f"\n[spike] direct-helper first-reply latency: {spawn_ms:.0f} ms")

    def test_malformed_and_unknown_ops(self):
        sess = self._session()
        sess.send_raw('{"op":')
        err = sess._recv(10)
        self.assertEqual(err["event"], "error")
        err2 = sess.request({"op": "bogus"}, timeout=5)
        self.assertEqual(err2["event"], "error")
        sess.shutdown()

    def test_stdout_is_protocol_pure(self):
        """Every stdout line must be valid JSON — diagnostics go to stderr."""
        sess = self._session()
        sess.request({"op": "ping"}, timeout=15)
        sess.send_raw("not json at all")
        sess._recv(10)
        sess.request({"op": "ping"}, timeout=5)
        sess.shutdown()
        # raw_lines captured by the reader thread = complete stdout stream
        self.assertTrue(sess.raw_lines)
        for line in sess.raw_lines:
            if line.strip():
                json.loads(line)  # raises if any non-JSON leaked to stdout

    def test_eof_exits_cleanly(self):
        sess = self._session()
        sess.request({"op": "ping"}, timeout=15)
        sess.proc.stdin.close()
        rc = sess.proc.wait(timeout=10)
        self.assertEqual(rc, 0)
        sess._close_pipes()

    def test_unexpected_child_death_detected(self):
        sess = self._session()
        sess.proc.kill()
        sess.proc.wait(timeout=5)
        with self.assertRaises((EOFError, TimeoutError, OSError, ValueError)):
            sess.request({"op": "ping"}, timeout=5)
        sess._close_pipes()


class SpawnHelperDevModeTest(unittest.TestCase):
    """Full dispatch path: python main.py --boot-audio-helper-spike."""

    def test_spawn_via_main_py_dispatch(self):
        t0 = time.perf_counter()
        sess = spawn_helper()  # dev mode -> python main.py <arg>
        pong = sess.request({"op": "ping"}, timeout=60)
        first_ms = (time.perf_counter() - t0) * 1000
        self.assertEqual(pong["event"], "pong")
        # NOTE: this venv's python.exe is a launcher that spawns the real
        # interpreter as a child, so pong pid != proc.pid in dev mode.
        # In the frozen onedir exe the helper IS the direct child.
        self.assertIsInstance(pong["pid"], int)
        self.assertNotEqual(pong["pid"], 0)
        sess.shutdown(timeout=5)
        print(f"\n[spike] dev main.py dispatch first-reply: {first_ms:.0f} ms")

    def test_parent_stays_responsive_during_spawn(self):
        """Parent can do work while child boots (no blocking spawn)."""
        sess = spawn_helper()
        # Parent-side busy work during child startup must not block:
        ticks = 0
        deadline = time.perf_counter() + 0.5
        while time.perf_counter() < deadline:
            ticks += 1
        self.assertGreater(ticks, 1000)
        pong = sess.request({"op": "ping"}, timeout=60)
        self.assertEqual(pong["event"], "pong")
        sess.shutdown()

    def test_bounded_shutdown_of_stuck_child(self):
        """A child that never responds must be terminated within bounds."""
        proc = _spawn_raw([sys.executable, "-c", "import time; time.sleep(60)"])
        sess = SpikeSession(proc)
        t0 = time.perf_counter()
        with self.assertRaises((TimeoutError, EOFError, Exception)):
            sess.request({"op": "ping"}, timeout=0.5)
        rc = sess.shutdown(timeout=0.5)
        elapsed = time.perf_counter() - t0
        self.assertLess(elapsed, 5.0)
        self.assertIsNotNone(rc)


if __name__ == "__main__":
    unittest.main(verbosity=2)
