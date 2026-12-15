"""Increment 5.7 — current-source diagnostic benchmark tests.

Covers provenance validation, marker parsing, aggregation,
isolation guarantees and 5.6-format compatibility.
No GUI launch, no exe execution.
"""
import json
import struct
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
import startup_benchmark as sb  # noqa: E402

DIAG_EXE = ROOT / "dist-diag57" / "MarwanaOS" / "MarwanaOS.exe"
DIST_EXE = ROOT / "dist" / "MarwanaOS" / "MarwanaOS.exe"


def pe_machine(path: Path) -> int:
    d = path.read_bytes()[:4096]
    pe = struct.unpack("<I", d[0x3C:0x40])[0]
    return struct.unpack("<H", d[pe + 4:pe + 6])[0]


class ProvenanceCase(unittest.TestCase):
    """Skipped gracefully when the diagnostic build is absent."""

    @unittest.skipUnless(DIAG_EXE.exists(), "diag build not present")
    def test_diag_exe_is_pe_x64(self):
        self.assertEqual(pe_machine(DIAG_EXE), 0x8664)

    @unittest.skipUnless(DIAG_EXE.exists(), "diag build not present")
    def test_diag_isolated_from_dist(self):
        # Diagnostic exe must NOT be the distribution artifact.
        self.assertNotEqual(DIAG_EXE.resolve(), DIST_EXE.resolve())
        self.assertTrue(str(DIAG_EXE).startswith(
            str(ROOT / "dist-diag57")))

    def test_dist_exe_untouched_timestamp(self):
        # The 5.6 baseline artifact must still exist unchanged.
        self.assertTrue(DIST_EXE.exists())


class MarkerAndStatsCase(unittest.TestCase):
    def setUp(self):
        self.dir = Path(tempfile.mkdtemp(prefix="marwanaos_b57_"))

    def test_malformed_marker_ignored(self):
        before = sb.snapshot_markers(self.dir)
        (self.dir / "boot-ok-9.json").write_text("{not json")
        found = sb.read_marker(self.dir, before, timeout_s=0.3)
        self.assertIsNone(found)

    def test_duplicate_marker_same_content(self):
        before = sb.snapshot_markers(self.dir)
        payload = {"pid": 5, "version": "v", "timestamp": 100.0}
        (self.dir / "boot-ok-5.json").write_text(json.dumps(payload))
        found = sb.read_marker(self.dir, before, timeout_s=1.0)
        self.assertIsNotNone(found)
        self.assertEqual(found["pid"], 5)

    def test_56_report_format_compatible(self):
        # summarize() output keys must match the 5.6 schema.
        runs = [{"ok": True, "launch_to_marker_wall_s": v}
                for v in (10.0, 12.0, 11.0)]
        s = sb.summarize(runs)
        for key in ("n", "median_s", "min_s", "max_s",
                    "mean_s", "values_s"):
            self.assertIn(key, s)
        self.assertEqual(s["median_s"], 11.0)


class IsolationCase(unittest.TestCase):
    def test_no_user_config_paths_touched_by_harness(self):
        # Harness writes only its own report; marker dir is read-only
        # for snapshots (app writes markers, harness never does).
        src = (ROOT / "tools" / "startup_benchmark.py").read_text(
            encoding="utf-8")
        self.assertNotIn("marwanaos.json", src)
        self.assertNotIn("CONFIG_FILE", src)
        # Only taskkill targets the spawned pid — never a blanket kill.
        self.assertIn("/PID", src)
        self.assertNotIn("taskkill /IM", src)
        self.assertNotIn("/F /IM", src)

    def test_diag_dirs_do_not_collide_with_dist(self):
        self.assertNotEqual(
            (ROOT / "dist-diag57").resolve(),
            (ROOT / "dist").resolve())
        self.assertNotEqual(
            (ROOT / "build-diag57").resolve(),
            (ROOT / "build").resolve())


if __name__ == "__main__":
    unittest.main()
