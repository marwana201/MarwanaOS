"""MS-06au — validate packaged startup-trace JSONL evidence (CI-only).

Reads ``marwanaos-startup-<pid>.jsonl`` files produced by
``core.startup_trace`` inside the test-signed MSIX smoke runs and checks,
per process, that the visible window was shown before boot-audio
initialization completed — the MS-06aq non-blocking contract.

Each trace file is per-process by construction (the filename embeds the
pid and ``startup_trace`` opens it in append mode for that process only),
but every JSONL row also carries a ``pid`` field; rows are grouped by the
pid field and cross-checked against the filename pid. Ordering is only
ever compared within a single pid — timestamps from different processes
are meaningless to each other.

Verdicts per file:

- ``ORDERED``      — window_shown and audio_init_done both present and
                     window_shown.t_rel_ms < audio_init_done.t_rel_ms;
                     when audio_mixer_init_done is also present it must
                     satisfy the same ordering.
- ``UNORDERED``    — both marks present but window_shown is NOT before
                     the audio completion mark(s). Indicates audio init
                     ran before/blocked the window — the MS-06aq
                     regression this check exists to catch.
- ``INCOMPLETE``   — file parsed but lacks window_shown or
                     audio_init_done (e.g. process killed early).
- ``UNPARSEABLE``  — no valid JSONL rows at all.

Exit code is 0 only when at least one file is ORDERED and no file is
UNORDERED or UNPARSEABLE. Missing evidence is never a pass: zero usable
traces exits 1.

Usage:
    python tools/msix_trace_evidence.py --dir <evidence-dir> \
        --out trace-evidence-report.json
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

WINDOW_MARK = "window_shown"
AUDIO_INIT_DONE = "audio_init_done"
AUDIO_MIXER_INIT_DONE = "audio_mixer_init_done"

_TRACE_GLOB = "marwanaos-startup-*.jsonl"


def _filename_pid(path: Path) -> int | None:
    """Extract the pid embedded in ``marwanaos-startup-<pid>.jsonl``."""
    stem = path.name[len("marwanaos-startup-"):-len(".jsonl")]
    try:
        return int(stem)
    except ValueError:
        return None


def parse_trace(path: Path) -> dict:
    """Parse one JSONL trace file into per-pid mark maps.

    Returns ``{"pids": {pid: {name: t_rel_ms}}, "rows": int,
    "bad_rows": int, "filename_pid": int|None}``.
    """
    pids: dict[int, dict[str, float]] = {}
    rows = 0
    bad_rows = 0
    for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
        line = line.strip()
        if not line:
            continue
        try:
            rec = json.loads(line)
            name = rec["name"]
            t = float(rec["t_rel_ms"])
            pid = int(rec["pid"])
        except (json.JSONDecodeError, KeyError, TypeError, ValueError):
            bad_rows += 1
            continue
        rows += 1
        marks = pids.setdefault(pid, {})
        # First occurrence wins — marks are unique per process anyway.
        marks.setdefault(name, t)
    return {
        "pids": pids,
        "rows": rows,
        "bad_rows": bad_rows,
        "filename_pid": _filename_pid(path),
    }


def _audio_completion_times(marks: dict[str, float]) -> list[float]:
    """Timestamps at which audio initialization is known complete.

    ``audio_mixer_init_done`` is only emitted when mixer.init succeeds;
    on hosts without an audio endpoint init raises and only
    ``audio_init_done`` (emitted unconditionally in ``finally``) marks
    completion. Both are completion marks; ordering must hold against
    whichever exist.
    """
    out = []
    for mark in (AUDIO_MIXER_INIT_DONE, AUDIO_INIT_DONE):
        if mark in marks:
            out.append(marks[mark])
    return out


def evaluate_file(path: Path) -> dict:
    """Return the evidence verdict for one trace file."""
    parsed = parse_trace(path)
    result = {
        "file": path.name,
        "filename_pid": parsed["filename_pid"],
        "rows": parsed["rows"],
        "bad_rows": parsed["bad_rows"],
        "pids": sorted(parsed["pids"]),
        "verdict": None,
        "detail": {},
    }

    if parsed["rows"] == 0:
        result["verdict"] = "UNPARSEABLE"
        result["detail"]["reason"] = "no valid JSONL rows"
        return result

    # A per-process trace file must contain exactly the rows of its own
    # pid; extra pids would mean cross-process contamination.
    expected = parsed["filename_pid"]
    foreign = [p for p in parsed["pids"] if expected is not None and p != expected]
    if foreign:
        result["verdict"] = "UNPARSEABLE"
        result["detail"]["reason"] = (
            f"rows from foreign pids {foreign} in file for pid {expected}")
        return result

    # Evaluate every pid present (normally exactly one).
    verdicts = []
    for pid, marks in parsed["pids"].items():
        window_t = marks.get(WINDOW_MARK)
        audio_done = _audio_completion_times(marks)
        entry = {
            "pid": pid,
            "window_shown_ms": window_t,
            "audio_init_done_ms": marks.get(AUDIO_INIT_DONE),
            "audio_mixer_init_done_ms": marks.get(AUDIO_MIXER_INIT_DONE),
        }
        result["detail"][f"pid_{pid}"] = entry
        if window_t is None or not audio_done:
            verdicts.append("INCOMPLETE")
            continue
        # window_shown must precede EVERY audio completion mark present.
        if all(window_t < t for t in audio_done):
            verdicts.append("ORDERED")
        else:
            verdicts.append("UNORDERED")

    if not verdicts:
        result["verdict"] = "UNPARSEABLE"
    elif "UNORDERED" in verdicts:
        result["verdict"] = "UNORDERED"
    elif "INCOMPLETE" in verdicts and "ORDERED" not in verdicts:
        result["verdict"] = "INCOMPLETE"
    elif "INCOMPLETE" in verdicts:
        # Mixed: at least one pid ordered, another incomplete — report
        # the weaker signal but keep it visible.
        result["verdict"] = "INCOMPLETE"
    else:
        result["verdict"] = "ORDERED"
    return result


def evaluate_dir(trace_dir: Path) -> dict:
    files = sorted(trace_dir.glob(_TRACE_GLOB))
    results = [evaluate_file(p) for p in files]
    counts = {"ORDERED": 0, "UNORDERED": 0, "INCOMPLETE": 0, "UNPARSEABLE": 0}
    for r in results:
        counts[r["verdict"]] += 1
    return {
        "trace_dir": str(trace_dir),
        "files_found": len(results),
        "counts": counts,
        "files": results,
        # Pass only with real positive evidence and no contradiction.
        "ok": counts["ORDERED"] > 0
        and counts["UNORDERED"] == 0
        and counts["UNPARSEABLE"] == 0,
    }


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--dir", type=Path, required=True,
                    help="directory containing marwanaos-startup-*.jsonl")
    ap.add_argument("--out", type=Path, default=None,
                    help="optional JSON report path")
    args = ap.parse_args(argv)

    if not args.dir.is_dir():
        print(f"FATAL: trace dir not found: {args.dir}", file=sys.stderr)
        return 2

    report = evaluate_dir(args.dir)
    if args.out:
        args.out.write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(json.dumps({k: report[k] for k in
                      ("files_found", "counts", "ok")}, indent=2))
    for f in report["files"]:
        print(f"  {f['verdict']:>11}  {f['file']}  {f.get('detail', '')}")

    if not report["ok"]:
        print("TRACE EVIDENCE: FAIL (missing, unordered or unparseable)",
              file=sys.stderr)
        return 1
    print("TRACE EVIDENCE: PASS")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
