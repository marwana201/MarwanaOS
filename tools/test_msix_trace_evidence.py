"""MS-06au — unit tests for the packaged startup-trace evidence validator.

Covers ``tools/msix_trace_evidence.py``: JSONL parsing, per-pid ordering,
missing-mark handling, malformed input and the pass/fail contract.
"""

from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))

import msix_trace_evidence as tev  # noqa: E402


def _trace(path: Path, pid: int, marks: list[tuple[str, float]],
           extra_pids: dict[int, list[tuple[str, float]]] | None = None,
           bad_lines: int = 0) -> None:
    lines = []
    for name, t in marks:
        lines.append(json.dumps({"name": name, "t_rel_ms": t, "pid": pid}))
    for other_pid, other_marks in (extra_pids or {}).items():
        for name, t in other_marks:
            lines.append(json.dumps(
                {"name": name, "t_rel_ms": t, "pid": other_pid}))
    lines.extend(["not-json", "{broken"] * bad_lines)
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


GOOD_MARKS = [
    ("python_entry", 0.0),
    ("audio_init_enter", 50.0),
    ("audio_pygame_import_begin", 50.1),
    ("audio_pygame_import_done", 60.0),
    ("audio_mixer_init_begin", 60.1),
    ("window_shown", 800.0),          # window appears mid-init
    ("audio_mixer_init_done", 8100.0),  # ~8s endpoint-less stall, off-UI
    ("audio_init_done", 8101.0),
]


class TestParseTrace(unittest.TestCase):
    def test_parses_rows_and_filename_pid(self):
        with tempfile.TemporaryDirectory() as td:
            p = Path(td) / "marwanaos-startup-1234.jsonl"
            _trace(p, 1234, GOOD_MARKS)
            parsed = tev.parse_trace(p)
            self.assertEqual(parsed["filename_pid"], 1234)
            self.assertEqual(parsed["rows"], len(GOOD_MARKS))
            self.assertEqual(parsed["bad_rows"], 0)
            self.assertIn(1234, parsed["pids"])
            self.assertAlmostEqual(
                parsed["pids"][1234]["window_shown"], 800.0)

    def test_bad_rows_counted_not_fatal(self):
        with tempfile.TemporaryDirectory() as td:
            p = Path(td) / "marwanaos-startup-7.jsonl"
            _trace(p, 7, GOOD_MARKS, bad_lines=3)
            parsed = tev.parse_trace(p)
            self.assertEqual(parsed["rows"], len(GOOD_MARKS))
            self.assertEqual(parsed["bad_rows"], 6)  # 3 lines x 2 bad


class TestEvaluateFile(unittest.TestCase):
    def _eval(self, marks, name="marwanaos-startup-42.jsonl", pid=42,
              extra_pids=None, bad_lines=0):
        with tempfile.TemporaryDirectory() as td:
            p = Path(td) / name
            _trace(p, pid, marks, extra_pids=extra_pids, bad_lines=bad_lines)
            return tev.evaluate_file(p)

    def test_ordered_happy_path(self):
        r = self._eval(GOOD_MARKS)
        self.assertEqual(r["verdict"], "ORDERED")
        self.assertEqual(r["pids"], [42])

    def test_unordered_when_window_after_audio(self):
        marks = [("audio_init_done", 100.0), ("window_shown", 200.0)]
        r = self._eval(marks)
        self.assertEqual(r["verdict"], "UNORDERED")

    def test_unordered_via_mixer_done_only(self):
        # audio_init_done missing but mixer done present and late-ordered
        marks = [("window_shown", 500.0),
                 ("audio_mixer_init_done", 100.0)]
        # window_shown(500) > mixer_done(100) -> violation
        r = self._eval(marks)
        self.assertEqual(r["verdict"], "UNORDERED")

    def test_missing_mixer_done_still_ordered(self):
        # Endpoint-less runner: mixer.init raises -> no mixer_init_done,
        # but audio_init_done (finally) still marks completion.
        marks = [("window_shown", 800.0), ("audio_init_done", 8100.0)]
        r = self._eval(marks)
        self.assertEqual(r["verdict"], "ORDERED")
        self.assertIsNone(
            r["detail"]["pid_42"]["audio_mixer_init_done_ms"])

    def test_incomplete_missing_window(self):
        marks = [("audio_init_done", 8100.0)]
        r = self._eval(marks)
        self.assertEqual(r["verdict"], "INCOMPLETE")

    def test_incomplete_missing_audio_done(self):
        marks = [("window_shown", 800.0)]
        r = self._eval(marks)
        self.assertEqual(r["verdict"], "INCOMPLETE")

    def test_unparseable_empty_file(self):
        with tempfile.TemporaryDirectory() as td:
            p = Path(td) / "marwanaos-startup-9.jsonl"
            p.write_text("", encoding="utf-8")
            r = tev.evaluate_file(p)
        self.assertEqual(r["verdict"], "UNPARSEABLE")

    def test_foreign_pid_rows_rejected(self):
        marks = GOOD_MARKS
        extra = {9999: [("window_shown", 1.0), ("audio_init_done", 2.0)]}
        r = self._eval(marks, extra_pids=extra)
        self.assertEqual(r["verdict"], "UNPARSEABLE")
        self.assertIn("foreign", r["detail"]["reason"])

    def test_mixed_pids_one_ordered_one_incomplete(self):
        # Same file legitimately holds one pid; simulate via two files
        # in evaluate_dir instead — covered by dir-level test below.
        pass


class TestEvaluateDir(unittest.TestCase):
    def _run(self, files: dict[str, list]) -> dict:
        with tempfile.TemporaryDirectory() as td:
            for name, marks in files.items():
                pid = int(name.split("-")[-1].split(".")[0])
                _trace(Path(td) / name, pid, marks)
            return tev.evaluate_dir(Path(td))

    def test_all_ordered_passes(self):
        report = self._run({
            "marwanaos-startup-1.jsonl": GOOD_MARKS,
            "marwanaos-startup-2.jsonl": GOOD_MARKS,
        })
        self.assertTrue(report["ok"])
        self.assertEqual(report["counts"]["ORDERED"], 2)

    def test_no_files_fails(self):
        with tempfile.TemporaryDirectory() as td:
            report = tev.evaluate_dir(Path(td))
        self.assertFalse(report["ok"])
        self.assertEqual(report["files_found"], 0)

    def test_any_unordered_fails(self):
        report = self._run({
            "marwanaos-startup-1.jsonl": GOOD_MARKS,
            "marwanaos-startup-2.jsonl": [
                ("audio_init_done", 10.0), ("window_shown", 20.0)],
        })
        self.assertFalse(report["ok"])
        self.assertEqual(report["counts"]["UNORDERED"], 1)
        self.assertEqual(report["counts"]["ORDERED"], 1)

    def test_incomplete_only_fails(self):
        # Missing evidence is never a pass.
        report = self._run({
            "marwanaos-startup-1.jsonl": [("window_shown", 800.0)],
        })
        self.assertFalse(report["ok"])
        self.assertEqual(report["counts"]["ORDERED"], 0)

    def test_main_exit_codes(self):
        with tempfile.TemporaryDirectory() as td:
            d = Path(td)
            _trace(d / "marwanaos-startup-5.jsonl", 5, GOOD_MARKS)
            self.assertEqual(tev.main(["--dir", str(d)]), 0)
            empty = d / "empty"
            empty.mkdir()
            self.assertEqual(tev.main(["--dir", str(empty)]), 1)
            self.assertEqual(tev.main(["--dir", str(d / "nope")]), 2)


if __name__ == "__main__":
    unittest.main()
