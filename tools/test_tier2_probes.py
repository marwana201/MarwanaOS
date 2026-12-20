"""Tests for tools/tier2_probes.py — probe logic, classification, schema.

These tests exercise the pure/deterministic parts. The full probe suite
is executed by CI (.github/workflows/tier2-probes.yml) and locally via
``python tools/tier2_probes.py``; on non-Windows hosts DPAPI/Job Object
probes report BLOCKED rather than FAIL.
"""

import json
import os
import sys
import unittest
from pathlib import Path
from unittest import mock

PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

import tools.tier2_probes as probes


class TestArchReporting(unittest.TestCase):
    def test_arch_nonempty_and_labelled(self):
        arch = probes._arch()
        self.assertTrue(arch)
        self.assertTrue(any(token in arch for token in ("ARM64", "AMD64", "X86")))


class TestChannelDetection(unittest.TestCase):
    def _detect(self, env_extra, marker=None):
        env = {k: v for k, v in os.environ.items() if not k.startswith("MARWANAOS_")}
        env.update(env_extra)
        with mock.patch.dict(os.environ, env, clear=True):
            import tempfile
            with tempfile.TemporaryDirectory() as tmp:
                if marker is not None:
                    (Path(tmp) / "channel.marker").write_text(marker, encoding="utf-8")
                return probes._detect_channel(tmp if marker is not None else None)

    def test_unknown_when_nothing_set(self):
        result = self._detect({})
        self.assertEqual(result["channel"], "unknown")
        self.assertFalse(result["updater_allowed"])

    def test_github_env_allows_updater(self):
        result = self._detect({"MARWANAOS_CHANNEL": "github"})
        self.assertEqual(result["channel"], "github")
        self.assertTrue(result["updater_allowed"])

    def test_store_env_disables_updater(self):
        result = self._detect({"MARWANAOS_CHANNEL": "store"})
        self.assertEqual(result["channel"], "store")
        self.assertFalse(result["updater_allowed"])

    def test_bogus_env_fails_safe(self):
        result = self._detect({"MARWANAOS_CHANNEL": "bogus"})
        self.assertEqual(result["channel"], "unknown")
        self.assertFalse(result["updater_allowed"])

    def test_github_marker_without_env(self):
        result = self._detect({}, marker="github")
        if result["packaged"]:
            # Host Python itself runs packaged (e.g. Store Python): package
            # identity wins over the marker — fail-safe, updater stays off.
            self.assertNotEqual(result["channel"], "github")
            self.assertFalse(result["updater_allowed"])
        else:
            self.assertEqual(result["channel"], "github")
            self.assertTrue(result["updater_allowed"])


class TestResultSchema(unittest.TestCase):
    def test_record_fields(self):
        probes.RESULTS.clear()
        probes.rec("T1", "synthetic", "x", "y", "PASS", "runtime", "ev")
        entry = probes.RESULTS[-1]
        for key in ("id", "name", "expected", "actual", "status",
                    "arch", "python_arch", "kind", "evidence"):
            self.assertIn(key, entry)
        self.assertEqual(entry["status"], "PASS")


if __name__ == "__main__":
    unittest.main()
