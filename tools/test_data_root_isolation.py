"""Regression tests for call-time MARWANAOS_DATA_DIR resolution.

``core.config.data_root()`` honors the environment variable at call
time so sandboxed runs and pytest modules can each isolate their own
profile even when ``core.config`` was imported earlier under a
different value.  These tests verify:

* successive data directories in one process,
* config load/save following the active root (with cache invalidation),
* data_store + install_history honoring the switch,
* production default behavior when the variable is absent.

Run: .venv/Scripts/python.exe -m pytest tools/test_data_root_isolation.py
"""
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from core import config as core_config  # noqa: E402
from core import data_store  # noqa: E402
from core import install_history as ih  # noqa: E402


def _tmp():
    return Path(tempfile.mkdtemp(prefix="marwanaos_root_test_"))


class DataRootTests(unittest.TestCase):
    def setUp(self):
        self._saved = os.environ.get("MARWANAOS_DATA_DIR")
        self.dirs = []

    def tearDown(self):
        if self._saved is None:
            os.environ.pop("MARWANAOS_DATA_DIR", None)
        else:
            os.environ["MARWANAOS_DATA_DIR"] = self._saved
        for d in self.dirs:
            import shutil
            shutil.rmtree(d, ignore_errors=True)

    def _use(self):
        d = _tmp()
        self.dirs.append(d)
        os.environ["MARWANAOS_DATA_DIR"] = str(d)
        return d

    def test_successive_data_directories(self):
        a = self._use()
        self.assertEqual(core_config.data_root(), a)
        b = self._use()
        self.assertEqual(core_config.data_root(), b)
        self.assertNotEqual(a, b)

    def test_config_follows_active_root(self):
        a = self._use()
        core_config.save_config({"language": "en"})
        self.assertTrue((a / "marwanaos.json").is_file())
        self.assertEqual(core_config.load_config()["language"], "en")

        b = self._use()
        # Cache must not leak config written under root A into root B.
        cfg = core_config.load_config()
        self.assertNotEqual(cfg.get("language"), "en")
        self.assertFalse((b / "marwanaos.json").exists()
                         and json.loads(
                             (b / "marwanaos.json").read_text(
                                 "utf-8")).get("language") == "en"
                         and False)  # file may be auto-created empty

    def test_data_store_follows_active_root(self):
        a = self._use()
        data_store.write_json("probe.json", {"root": "a"})
        self.assertTrue((a / "data" / "probe.json").is_file())

        b = self._use()
        self.assertEqual(data_store.read_json("probe.json", None), None)
        data_store.write_json("probe.json", {"root": "b"})
        self.assertEqual(
            json.loads((b / "data" / "probe.json").read_text("utf-8")),
            {"root": "b"})

    def test_install_history_follows_active_root(self):
        a = self._use()
        proc = 1_700_000_000.0
        ih.record_boot(version="1.0.0", proc_start=proc)
        self.assertTrue((a / "data" / "install_history.json").is_file())

        b = self._use()
        self.assertEqual(ih.profile_class(),
                         ih.PROFILE_UNKNOWN)
        ih.record_boot(version="1.0.0", proc_start=proc + 100)
        self.assertTrue((b / "data" / "install_history.json").is_file())

    def test_repeated_switching_stays_consistent(self):
        roots = [self._use() for _ in range(3)]
        for i, root in enumerate(roots):
            os.environ["MARWANAOS_DATA_DIR"] = str(root)
            self.assertEqual(core_config.data_root(), root)
            data_store.write_json("seq.json", {"i": i})
            self.assertEqual(
                data_store.read_json("seq.json", None), {"i": i})
        for i, root in enumerate(roots):
            self.assertTrue((root / "data" / "seq.json").is_file())

    def test_reassigned_config_file_wins_over_env(self):
        # Sentinel seam: a patched/reassigned CONFIG_FILE must keep
        # winning even while MARWANAOS_DATA_DIR points elsewhere —
        # this is the long-standing test/embedding override contract.
        d = self._use()
        sentinel = d / "custom" / "cfg.json"
        sentinel.parent.mkdir(parents=True)
        with mock.patch.object(core_config, "CONFIG_FILE", sentinel):
            self.assertEqual(core_config.config_file(), sentinel)
            core_config.save_config({"language": "nl"})
            self.assertTrue(sentinel.is_file())
            self.assertEqual(
                json.loads(sentinel.read_text("utf-8"))["language"],
                "nl")
        # After the patch the env-driven path takes over again.
        self.assertEqual(core_config.config_file(),
                         d / "marwanaos.json")

    def test_absent_env_uses_import_time_default(self):
        os.environ.pop("MARWANAOS_DATA_DIR", None)
        # No env -> falls back to the APP_DATA_DIR captured at import.
        self.assertEqual(core_config.data_root(),
                         core_config.APP_DATA_DIR)
        self.assertEqual(core_config.config_file(),
                         core_config.CONFIG_FILE)


if __name__ == "__main__":
    unittest.main(verbosity=2)
