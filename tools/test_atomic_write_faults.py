"""MS-06d.2 Fase 1 — atomic_write fault-injection tests.

Verifies core.storage.atomic_write failure semantics with isolated
temp files only:

* failure BEFORE the replace (temp-create / write / fsync) -> False,
  target untouched, no temp litter
* failure DURING the replace (os.replace raises) -> False, target
  untouched, temp cleaned
* target content is never partially overwritten
* data_lock is still released when the write fails inside it

Run: python -m unittest tools.test_atomic_write_faults -v
"""
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from core import storage  # noqa: E402


class TestAtomicWriteFaults(unittest.TestCase):
    def setUp(self):
        self._td = tempfile.TemporaryDirectory()
        self.dir = Path(self._td.name)
        self.target = self.dir / "data.json"
        self.target.write_text('{"original": true}', encoding="utf-8")

    def tearDown(self):
        self._td.cleanup()

    def _tmp_files(self):
        return [p for p in self.dir.iterdir() if p.name != "data.json"]

    def test_replace_failure_preserves_target_and_cleans_temp(self):
        with mock.patch.object(storage.os, "replace",
                               side_effect=OSError("disk gone")):
            ok = storage.atomic_write(self.target, '{"new": 1}')
        self.assertFalse(ok)
        self.assertEqual(self.target.read_text(encoding="utf-8"),
                         '{"original": true}')
        self.assertEqual(self._tmp_files(), [],
                         "temp file leaked after replace failure")

    def test_fsync_failure_preserves_target(self):
        real_fsync = os.fsync

        def boom(fd):
            raise OSError("fsync failed")

        with mock.patch.object(storage.os, "fsync", side_effect=boom):
            ok = storage.atomic_write(self.target, '{"new": 1}')
        self.assertFalse(ok)
        self.assertEqual(self.target.read_text(encoding="utf-8"),
                         '{"original": true}')
        self.assertEqual(self._tmp_files(), [])

    def test_temp_create_failure_returns_false(self):
        with mock.patch.object(
                storage.tempfile, "NamedTemporaryFile",
                side_effect=OSError("cannot create temp")):
            ok = storage.atomic_write(self.target, '{"new": 1}')
        self.assertFalse(ok)
        self.assertEqual(self.target.read_text(encoding="utf-8"),
                         '{"original": true}')

    def test_unwritable_target_dir_returns_false(self):
        # A file where the parent dir should be -> mkdir fails.
        blocker = self.dir / "blocker"
        blocker.write_text("x", encoding="utf-8")
        bad = blocker / "data.json"
        ok = storage.atomic_write(bad, "{}")
        self.assertFalse(ok)
        self.assertEqual(blocker.read_text(encoding="utf-8"), "x")

    def test_write_failure_mid_stream_preserves_target(self):
        class FailingWriter:
            def __init__(self, real):
                self._real = real
            def __enter__(self):
                return self
            def __exit__(self, *a):
                return self._real.__exit__(*a)
            def write(self, content):
                raise OSError("write failed mid-stream")
            @property
            def name(self):
                return self._real.name
            def fileno(self):
                return self._real.fileno()
            def flush(self):
                return self._real.flush()

        real_ntf = storage.tempfile.NamedTemporaryFile

        def wrapped(*a, **kw):
            return FailingWriter(real_ntf(*a, **kw))

        with mock.patch.object(storage.tempfile, "NamedTemporaryFile",
                               side_effect=wrapped):
            ok = storage.atomic_write(self.target, '{"new": 1}')
        self.assertFalse(ok)
        self.assertEqual(self.target.read_text(encoding="utf-8"),
                         '{"original": true}')
        self.assertEqual(self._tmp_files(), [])

    def test_lock_released_after_write_failure(self):
        """A failed atomic_write inside data_lock must still release."""
        os.environ["MARWANAOS_DATA_DIR"] = self._td.name
        try:
            from core.data_lock import data_lock, data_lock_path
            with mock.patch.object(storage.os, "replace",
                                   side_effect=OSError("disk gone")):
                with data_lock(timeout_ms=1000):
                    ok = storage.atomic_write(self.target, '{"x": 1}')
                    self.assertFalse(ok)
            # Lock must be acquirable again immediately.
            with data_lock(timeout_ms=1000):
                pass
            self.assertTrue(data_lock_path().is_file())
        finally:
            os.environ.pop("MARWANAOS_DATA_DIR", None)

    def test_success_still_replaces_atomically(self):
        self.assertTrue(storage.atomic_write(self.target, '{"new": 2}'))
        self.assertEqual(self.target.read_text(encoding="utf-8"),
                         '{"new": 2}')
        self.assertEqual(self._tmp_files(), [])


if __name__ == "__main__":
    unittest.main()
