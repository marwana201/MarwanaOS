"""Increment 5.6 — frozen-EXE startup benchmark harness.

Measures wall-clock time from process launch to the app's own
boot-marker file (written on first root <Map> — proof the Tk
event loop is live and the desktop is rendered/interactive).

Safety contract:
- Refuses to run while a MarwanaOS.exe process already exists
  (never competes with the single-instance mutex / user session).
- Only terminates the process tree IT spawned, after measurement.
- Read-only w.r.t. user config: the app writes its normal files;
  the harness writes only its own JSON report.

Usage:
    python tools/startup_benchmark.py --runs 3
    python tools/startup_benchmark.py --runs 5 --settle 6 --out out.json
"""
from __future__ import annotations

import argparse
import json
import os
import statistics
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DEFAULT_EXE = ROOT / "dist" / "MarwanaOS" / "MarwanaOS.exe"
DEFAULT_MARKER_DIR = (
    Path.home() / "AppData" / "Local" / "MarwanaOS" / "boot-markers")

POLL_INTERVAL_S = 0.05
DEFAULT_TIMEOUT_S = 90.0
DEFAULT_SETTLE_S = 4.0


def app_running(exe_name: str = "MarwanaOS.exe") -> bool:
    """True when a MarwanaOS.exe process exists (any path)."""
    try:
        out = subprocess.run(
            ["tasklist", "/FI", f"IMAGENAME eq {exe_name}",
             "/NH", "/FO", "CSV"],
            capture_output=True, text=True, timeout=15)
        return exe_name.lower() in out.stdout.lower()
    except Exception:
        return False  # cannot determine -> caller decides


def snapshot_markers(marker_dir: Path) -> dict:
    """filename -> (mtime, size) for existing boot markers."""
    snap = {}
    try:
        for p in marker_dir.glob("boot-ok-*.json"):
            try:
                st = p.stat()
                snap[p.name] = (st.st_mtime, st.st_size)
            except OSError:
                continue
    except OSError:
        pass
    return snap


def read_marker(marker_dir: Path, before: dict,
                timeout_s: float) -> dict | None:
    """Poll for a NEW or CHANGED boot-ok marker; return its payload."""
    deadline = time.monotonic() + timeout_s
    while time.monotonic() < deadline:
        snap = snapshot_markers(marker_dir)
        for name, (mtime, size) in snap.items():
            prev = before.get(name)
            if prev is None or (mtime, size) != prev:
                path = marker_dir / name
                try:
                    payload = json.loads(path.read_text("utf-8"))
                    payload["_file_mtime"] = mtime
                    payload["_file"] = name
                    return payload
                except Exception:
                    continue
        time.sleep(POLL_INTERVAL_S)
    return None


def kill_tree(pid: int) -> None:
    """Terminate ONLY the process tree this harness spawned."""
    try:
        subprocess.run(["taskkill", "/PID", str(pid), "/T", "/F"],
                       capture_output=True, timeout=15)
    except Exception:
        pass


def single_run(exe: Path, marker_dir: Path,
               settle_s: float, timeout_s: float) -> dict:
    """One launch -> measure -> terminate. Returns run record."""
    rec = {"exe": str(exe), "ok": False}
    before = snapshot_markers(marker_dir)
    wall0 = time.time()
    mono0 = time.monotonic()
    proc = subprocess.Popen([str(exe)])
    rec["pid"] = proc.pid
    try:
        marker = read_marker(marker_dir, before, timeout_s)
        detect_mono = time.monotonic()
        if marker is None:
            rec["error"] = "boot marker not seen within timeout"
            return rec
        rec["marker_timestamp"] = marker.get("timestamp")
        rec["marker_version"] = marker.get("version")
        rec["launch_to_marker_wall_s"] = round(
            marker["timestamp"] - wall0, 3) if marker.get(
                "timestamp") else None
        rec["launch_to_detect_s"] = round(detect_mono - mono0, 3)
        rec["ok"] = True
        # Settle so the desktop is fully mapped before we close it.
        time.sleep(settle_s)
    finally:
        if proc.poll() is None:
            kill_tree(proc.pid)
        try:
            proc.wait(timeout=10)
        except Exception:
            pass
        rec["terminated_by_harness"] = True
    return rec


def summarize(runs: list[dict]) -> dict:
    """Aggregate successful runs into median/min/max stats."""
    vals = [r["launch_to_marker_wall_s"] for r in runs
            if r.get("ok") and r.get("launch_to_marker_wall_s")]
    if not vals:
        return {"n": 0}
    return {
        "n": len(vals),
        "median_s": round(statistics.median(vals), 3),
        "min_s": round(min(vals), 3),
        "max_s": round(max(vals), 3),
        "mean_s": round(statistics.mean(vals), 3),
        "values_s": vals,
    }


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--exe", default=str(DEFAULT_EXE))
    ap.add_argument("--marker-dir", default=str(DEFAULT_MARKER_DIR))
    ap.add_argument("--runs", type=int, default=3)
    ap.add_argument("--settle", type=float, default=DEFAULT_SETTLE_S,
                    help="seconds to keep desktop up after marker")
    ap.add_argument("--timeout", type=float, default=DEFAULT_TIMEOUT_S)
    ap.add_argument("--out", default=None, help="JSON report path")
    ap.add_argument("--allow-running", action="store_true",
                    help="override the already-running safety check")
    args = ap.parse_args(argv)

    exe = Path(args.exe)
    marker_dir = Path(args.marker_dir)
    if not exe.exists():
        print(f"EXE not found: {exe}", file=sys.stderr)
        return 2
    if not args.allow_running and app_running():
        print("REFUSED: a MarwanaOS.exe process is already running. "
              "Close it first or pass --allow-running.", file=sys.stderr)
        return 3
    if not marker_dir.is_dir():
        marker_dir.mkdir(parents=True, exist_ok=True)

    runs = []
    for i in range(max(1, args.runs)):
        print(f"[run {i + 1}/{args.runs}] launching {exe.name} ...",
              flush=True)
        rec = single_run(exe, marker_dir, args.settle, args.timeout)
        runs.append(rec)
        print(f"  -> {'OK' if rec.get('ok') else 'FAIL'} "
              f"launch->marker={rec.get('launch_to_marker_wall_s')}s "
              f"detect={rec.get('launch_to_detect_s')}s "
              f"version={rec.get('marker_version')}", flush=True)
        if i + 1 < args.runs:
            time.sleep(2.0)  # brief cool-down between runs

    report = {
        "exe": str(exe),
        "exe_mtime": exe.stat().st_mtime if exe.exists() else None,
        "marker_dir": str(marker_dir),
        "runs": runs,
        "summary": summarize(runs),
        "warm_cache": True,   # OS file cache cannot be reliably cleared
        "generated": time.time(),
    }
    text = json.dumps(report, indent=2)
    print(text)
    if args.out:
        Path(args.out).write_text(text, encoding="utf-8")
        print(f"report -> {args.out}")
    return 0 if all(r.get("ok") for r in runs) else 1


if __name__ == "__main__":
    raise SystemExit(main())
