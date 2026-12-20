"""Tests for core.data_lock + P3b channel marker (MS-06d.1).

All tests use synthetic MARWANAOS_DATA_DIR temp trees — never real
user data.
"""
import json
import os
import subprocess
import sys
import tempfile
import textwrap
import time
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))


def _env(td: str) -> dict:
    env = dict(os.environ)
    env["MARWANAOS_DATA_DIR"] = td
    return env


class TestDataLockPath(unittest.TestCase):
    def test_lock_path_under_data_root(self):
        with tempfile.TemporaryDirectory() as td:
            os.environ["MARWANAOS_DATA_DIR"] = td
            try:
                from core.data_lock import data_lock_path
                p = data_lock_path()
                self.assertEqual(p.parent.name, ".locks")
                self.assertEqual(p.name, "data.lock")
                self.assertTrue(str(p).startswith(td))
            finally:
                os.environ.pop("MARWANAOS_DATA_DIR", None)


class TestDataLockBasic(unittest.TestCase):
    def setUp(self):
        self._td = tempfile.TemporaryDirectory()
        self._old = os.environ.get("MARWANAOS_DATA_DIR")
        os.environ["MARWANAOS_DATA_DIR"] = self._td.name

    def tearDown(self):
        if self._old is None:
            os.environ.pop("MARWANAOS_DATA_DIR", None)
        else:
            os.environ["MARWANAOS_DATA_DIR"] = self._old
        self._td.cleanup()

    def test_sequential_acquire_release(self):
        from core.data_lock import data_lock
        with data_lock(timeout_ms=500):
            pass
        with data_lock(timeout_ms=500):
            pass  # re-acquire after release works

    def test_nested_reentrant_no_deadlock(self):
        from core.data_lock import data_lock
        with data_lock(timeout_ms=500):
            with data_lock(timeout_ms=500):
                pass

    def test_lockfile_created_under_locks_dir(self):
        from core.data_lock import data_lock, data_lock_path
        with data_lock(timeout_ms=500):
            pass
        self.assertTrue(data_lock_path().is_file())

    def test_timeout_when_held_by_thread(self):
        # Same-thread nesting is re-entrant; use a subprocess to hold.
        from core.data_lock import data_lock, DataLockTimeout
        holder = subprocess.Popen(
            [sys.executable, "-c", textwrap.dedent(f"""
                import sys, time
                sys.path.insert(0, {str(ROOT)!r})
                import os
                os.environ["MARWANAOS_DATA_DIR"] = {self._td.name!r}
                from core.data_lock import data_lock
                with data_lock(timeout_ms=30000):
                    print("HELD", flush=True)
                    time.sleep(4)
            """)],
            stdout=subprocess.PIPE, stderr=subprocess.PIPE,
            env=_env(self._td.name), text=True)
        try:
            # wait for HELD
            line = holder.stdout.readline()
            self.assertIn("HELD", line)
            t0 = time.monotonic()
            with self.assertRaises(DataLockTimeout):
                with data_lock(timeout_ms=400):
                    pass
            elapsed = time.monotonic() - t0
            self.assertLess(elapsed, 3.0)  # bounded, no infinite wait
        finally:
            holder.wait(timeout=10)

    def test_lock_released_on_process_death(self):
        from core.data_lock import data_lock
        # Holder killed abruptly — OS must release the byte-range lock.
        holder = subprocess.Popen(
            [sys.executable, "-c", textwrap.dedent(f"""
                import sys, time
                sys.path.insert(0, {str(ROOT)!r})
                import os
                os.environ["MARWANAOS_DATA_DIR"] = {self._td.name!r}
                from core.data_lock import data_lock
                with data_lock(timeout_ms=30000):
                    print("HELD", flush=True)
                    time.sleep(30)
            """)],
            stdout=subprocess.PIPE, stderr=subprocess.PIPE,
            env=_env(self._td.name), text=True)
        try:
            self.assertIn("HELD", holder.stdout.readline())
            holder.kill()
            holder.wait(timeout=10)
            # Acquisition must succeed promptly after death.
            t0 = time.monotonic()
            with data_lock(timeout_ms=2000):
                pass
            self.assertLess(time.monotonic() - t0, 2.0)
        finally:
            if holder.poll() is None:
                holder.kill()

    def test_concurrent_increment_no_lost_update(self):
        """Two processes each increment a JSON counter 25x under the lock;
        final value must equal the sum — proves serialization."""
        counter = Path(self._td.name) / "counter.json"
        counter.write_text("0", encoding="utf-8")

        worker = textwrap.dedent(f"""
            import sys, os, json
            sys.path.insert(0, {str(ROOT)!r})
            os.environ["MARWANAOS_DATA_DIR"] = {self._td.name!r}
            from core.data_lock import data_lock
            from core.storage import read_json, write_json
            for _ in range(25):
                with data_lock(timeout_ms=10000):
                    v = read_json({str(counter)!r}, default=0)
                    write_json({str(counter)!r}, int(v) + 1)
        """)
        procs = [subprocess.Popen([sys.executable, "-c", worker],
                                  env=_env(self._td.name))
                 for _ in range(2)]
        for p in procs:
            self.assertEqual(p.wait(timeout=60), 0)
        self.assertEqual(json.loads(counter.read_text()), 50)


class TestChannelMarker(unittest.TestCase):
    def setUp(self):
        self._td = tempfile.TemporaryDirectory()
        self._old = os.environ.get("MARWANAOS_DATA_DIR")
        os.environ["MARWANAOS_DATA_DIR"] = self._td.name

    def tearDown(self):
        if self._old is None:
            os.environ.pop("MARWANAOS_DATA_DIR", None)
        else:
            os.environ["MARWANAOS_DATA_DIR"] = self._old
        self._td.cleanup()

    def test_write_and_read_marker(self):
        from core.distribution_channel import (
            read_channel_marker, write_channel_marker)
        self.assertTrue(write_channel_marker("github"))
        self.assertEqual(read_channel_marker(), "github")
        self.assertTrue(write_channel_marker("store"))
        self.assertEqual(read_channel_marker(), "store")

    def test_marker_sanitized(self):
        from core.distribution_channel import read_channel_marker
        marker = Path(self._td.name) / ".channel"
        marker.write_text("bogus-value\n", encoding="utf-8")
        self.assertEqual(read_channel_marker(), "")
        marker.write_text("../../etc/passwd", encoding="utf-8")
        self.assertEqual(read_channel_marker(), "")

    def test_marker_missing_returns_empty(self):
        from core.distribution_channel import read_channel_marker
        self.assertEqual(read_channel_marker(), "")


if __name__ == "__main__":
    unittest.main()
