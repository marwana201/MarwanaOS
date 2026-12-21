"""MS-06f: packaged-runtime smoke + performance harness for CI runners.

Runs OUTSIDE the package on the CI runner against an installed,
test-signed MSIX. Launches the packaged ``MarwanaOS.exe`` N times with an
isolated synthetic ``MARWANAOS_DATA_DIR`` and measures:

* time until a visible top-level window owned by the process appears
  (cold start proxy),
* time until the ``boot-ok-<pid>.json`` marker lands (desktop-ready proxy),
* peak working set via psutil,
* crashes (process exits before window/marker),
* channel marker content (packaged + unregistered family -> "unknown").

Never touches the real ``%LOCALAPPDATA%\\MarwanaOS`` profile: every launch
gets its own synthetic data dir. No user data is read or written.

Usage:
    python tools/msix_tier3_smoke.py --exe <InstallLocation>\\MarwanaOS.exe \
        --workdir <temp> --runs 10 --out results.json
"""

from __future__ import annotations

import argparse
import ctypes
import json
import os
import subprocess
import sys
import time
from pathlib import Path

import psutil

_WINDOW_TIMEOUT = 90.0
_MARKER_TIMEOUT = 60.0
_DWELL_SECONDS = 12.0

_user32 = ctypes.windll.user32
_kernel32 = ctypes.windll.kernel32


def _window_pid(hwnd: int) -> int:
    pid = ctypes.c_ulong(0)
    _user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
    return int(pid.value)


def _visible_window_for(pid: int) -> bool:
    """True when pid owns at least one visible top-level window."""
    found = []

    @ctypes.WINFUNCTYPE(ctypes.c_bool, ctypes.c_void_p, ctypes.c_void_p)
    def _cb(hwnd, _lp):
        try:
            if _user32.IsWindowVisible(hwnd) and _window_pid(hwnd) == pid:
                length = _user32.GetWindowTextLengthW(hwnd)
                if length > 0:
                    found.append(hwnd)
        except Exception:
            pass
        return True

    _user32.EnumWindows(_cb, 0)
    return bool(found)


def _wait_for(predicate, timeout: float, interval: float = 0.25,
              gap_log: list | None = None) -> float | None:
    """Poll ``predicate`` until true/timeout. Returns monotonic timestamp.

    MS-06bc: when ``gap_log`` is a list, every poll appends
    ``{"poll", "t_ms", "gap_ms"}`` — actual elapsed ms since the previous
    poll vs the wall clock. Large gaps expose runner-wide stalls without
    changing detection, timeouts or sleep behaviour.
    """
    deadline = time.monotonic() + timeout
    t0 = time.monotonic()
    prev = t0
    poll = 0
    while time.monotonic() < deadline:
        now = time.monotonic()
        if gap_log is not None:
            gap_log.append({
                "poll": poll,
                "t_ms": round((now - t0) * 1000.0, 1),
                "gap_ms": round((now - prev) * 1000.0, 1),
            })
        prev = now
        poll += 1
        if predicate():
            return time.monotonic()
        time.sleep(interval)
    return None


def _poll_phase_summary(polls: list, pid: int, run_index: int,
                        phase: str, interval_ms: int) -> dict:
    """Compact per-phase poll-gap summary + the raw poll list (MS-06bc)."""
    gaps = [p["gap_ms"] for p in polls]
    return {
        "phase": phase,
        "pid": pid,
        "run": run_index,
        "interval_ms": interval_ms,
        "poll_count": len(polls),
        "max_gap_ms": max(gaps) if gaps else None,
        "mean_gap_ms": (round(sum(gaps) / len(gaps), 1) if gaps else None),
        "total_ms": polls[-1]["t_ms"] if polls else 0.0,
        "polls": polls,
    }


def _kill_tree(proc: subprocess.Popen) -> None:
    try:
        subprocess.run(
            ["taskkill", "/PID", str(proc.pid), "/T", "/F"],
            capture_output=True, timeout=15)
    except Exception:
        try:
            proc.kill()
        except Exception:
            pass
    try:
        proc.wait(timeout=10)
    except Exception:
        pass


def _boot_marker(data_dir: Path, pid: int) -> Path | None:
    marker_dir = data_dir / "boot-markers"
    if not marker_dir.is_dir():
        return None
    hits = list(marker_dir.glob(f"boot-ok-{pid}.json"))
    return hits[0] if hits else None


def run_once(exe: Path, run_dir: Path, run_index: int) -> dict:
    data_dir = run_dir / f"run-{run_index}"
    data_dir.mkdir(parents=True, exist_ok=True)
    env = dict(os.environ)
    env["MARWANAOS_DATA_DIR"] = str(data_dir)
    env["PYTHONUTF8"] = "1"

    t0 = time.monotonic()
    proc = subprocess.Popen(
        [str(exe)], cwd=str(exe.parent), env=env,
        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    rec = {"run": run_index, "pid": proc.pid}
    peak_rss = 0

    def alive_and_sample():
        nonlocal peak_rss
        if proc.poll() is not None:
            return False
        try:
            rss = psutil.Process(proc.pid).memory_info().rss
            peak_rss = max(peak_rss, rss)
        except (psutil.NoSuchProcess, psutil.AccessDenied):
            pass
        return True

    # Phase 1: window appears.
    window_polls: list = []
    t_window = _wait_for(
        lambda: alive_and_sample() and _visible_window_for(proc.pid),
        _WINDOW_TIMEOUT, gap_log=window_polls)
    rec["t_window_s"] = round(t_window - t0, 3) if t_window else None
    rec.setdefault("poll_gaps", {})["window"] = _poll_phase_summary(
        window_polls, proc.pid, run_index, "window", 250)

    # Phase 2: boot marker (desktop-ready proxy) + dwell with RSS sampling.
    marker_polls: list = []
    marker_seen = _wait_for(
        lambda: alive_and_sample() and _boot_marker(data_dir, proc.pid) is not None,
        _MARKER_TIMEOUT, gap_log=marker_polls) if t_window else None
    rec["t_boot_marker_s"] = round(marker_seen - t0, 3) if marker_seen else None
    rec.setdefault("poll_gaps", {})["marker"] = _poll_phase_summary(
        marker_polls, proc.pid, run_index, "marker", 250)

    dwell_end = time.monotonic() + _DWELL_SECONDS
    while time.monotonic() < dwell_end and alive_and_sample():
        time.sleep(0.5)
    rec["peak_rss_mb"] = round(peak_rss / (1024 * 1024), 1)
    rec["exit_code"] = proc.poll()

    _kill_tree(proc)
    rec["killed_cleanly"] = proc.poll() is not None

    # Channel marker written by the packaged instance.
    marker = data_dir / ".channel"
    rec["channel_marker"] = (
        marker.read_text(encoding="utf-8", errors="replace").strip()
        if marker.is_file() else None)
    rec["boot_marker_present"] = _boot_marker(data_dir, proc.pid) is not None
    rec["data_dir_populated"] = any(data_dir.iterdir())
    rec["crashed"] = t_window is None
    return rec


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--exe", type=Path, required=True)
    ap.add_argument("--workdir", type=Path, required=True)
    ap.add_argument("--runs", type=int, default=10)
    ap.add_argument("--out", type=Path, required=True)
    args = ap.parse_args()

    exe = args.exe.resolve()
    if not exe.is_file():
        print(f"FATAL: exe not found: {exe}", file=sys.stderr)
        return 2
    args.workdir.mkdir(parents=True, exist_ok=True)
    args.workdir = args.workdir.resolve()

    runs = [run_once(exe, args.workdir, i) for i in range(1, args.runs + 1)]

    windows = sorted(r["t_window_s"] for r in runs if r["t_window_s"] is not None)
    markers = sorted(r["t_boot_marker_s"] for r in runs if r["t_boot_marker_s"] is not None)

    def pct(vals, q):
        if not vals:
            return None
        idx = min(len(vals) - 1, int(round((len(vals) - 1) * q)))
        return vals[idx]

    channels = {r["channel_marker"] for r in runs}
    report = {
        "exe": str(exe),
        "runs": runs,
        "summary": {
            "cold_start_window_p50_s": pct(windows, 0.50),
            "cold_start_window_p95_s": pct(windows, 0.95),
            "boot_marker_p50_s": pct(markers, 0.50),
            "boot_marker_p95_s": pct(markers, 0.95),
            "peak_rss_mb_max": max((r["peak_rss_mb"] for r in runs), default=0),
            "peak_rss_mb_p50": pct(sorted(r["peak_rss_mb"] for r in runs), 0.50),
            "crashes": sum(1 for r in runs if r["crashed"]),
            "channel_markers": sorted(c for c in channels if c),
            "all_data_isolated": all(r["data_dir_populated"] for r in runs),
            "all_boot_markers": all(r["boot_marker_present"] for r in runs),
        },
    }
    args.out.write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(json.dumps(report["summary"], indent=2))

    s = report["summary"]
    ok = (s["crashes"] == 0 and s["cold_start_window_p50_s"] is not None
          and s["cold_start_window_p50_s"] < 5.0
          and s["peak_rss_mb_max"] < 1536)
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
