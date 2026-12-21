"""MS-06bc — bounded Windows Event Log snapshot for CI stall diagnostics.

Collects a SMALL, filtered set of recent events from the System and
Application logs using only inbox ``wevtutil`` (``/f:xml``) — no installs,
no service changes, no admin requirement beyond what log reading already
needs.

Relevant-event filter (client-side, after a bounded reverse-chronological
fetch):

- Provider names matching audio / display / dwm / hang / service control.
- Specific high-signal IDs: TDR 4101 (Display), Application Hang 1002,
  Application Error 1000, WER 1001, SCM service lifecycle failures.

Output is one JSON document with per-log status + compact event rows
(timestamp, provider, id, level, truncated message). Collection problems
(access denied, missing log, wevtutil failure) are recorded as status —
the tool NEVER fails the pipeline because diagnostics are best-effort.

Usage:
    python tools/msix_event_snapshot.py --phase post \
        --out eventlog-post.json --within-minutes 30
"""

from __future__ import annotations

import argparse
import datetime as _dt
import json
import re
import subprocess
import sys
import xml.etree.ElementTree as ET

_LOGS = ("System", "Application")
_MAX_EVENTS_PER_LOG = 200
_MESSAGE_MAX = 500
_EVT_NS = "{http://schemas.microsoft.com/win/2004/08/events/event}"

_PROVIDER_RE = re.compile(
    r"audio|display|dwm|hang|service control manager", re.IGNORECASE)
_RELEVANT_IDS = {
    4101,   # Display driver TDR ("Display driver stopped responding")
    1002,   # Application Hang
    1000,   # Application Error (crash)
    1001,   # Windows Error Reporting
    7030, 7031, 7034, 7000, 7005, 7009, 7011,
    7022, 7023, 7024, 7026,  # SCM service lifecycle failures
}


def _wevtutil_events(log: str, within_minutes: int,
                     max_events: int) -> list[dict]:
    """Fetch recent events via inbox wevtutil; return normalized dicts."""
    minutes = max(1, int(within_minutes))
    xpath = ("*[System[TimeCreated[timediff(@SystemTime) <= "
             f"{minutes * 60000}]]]")
    cmd = [
        "wevtutil", "qe", log,
        f"/q:{xpath}",
        "/f:xml", "/rd:true", f"/c:{max_events}",
    ]
    proc = subprocess.run(
        cmd, capture_output=True, text=True, timeout=60)
    if proc.returncode != 0:
        raise RuntimeError(
            f"wevtutil exit {proc.returncode}: "
            f"{(proc.stderr or proc.stdout or '').strip()[:300]}")
    text = proc.stdout.strip()
    if not text:
        return []
    # wevtutil emits concatenated <Event> fragments without a single
    # document root — wrap them before parsing.
    root = ET.fromstring(f"<Events>{text}</Events>")
    events = []
    for ev in root.iter(f"{_EVT_NS}Event"):
        sys_el = ev.find(f"{_EVT_NS}System")
        if sys_el is None:
            continue
        provider_el = sys_el.find(f"{_EVT_NS}Provider")
        id_el = sys_el.find(f"{_EVT_NS}EventID")
        level_el = sys_el.find(f"{_EVT_NS}Level")
        time_el = sys_el.find(f"{_EVT_NS}TimeCreated")
        try:
            event_id = int(id_el.text) if id_el is not None else 0
        except (TypeError, ValueError):
            event_id = 0
        data_el = ev.find(f"{_EVT_NS}EventData")
        message = ""
        if data_el is not None:
            parts = [d.text for d in data_el.iter(f"{_EVT_NS}Data")
                     if d.text]
            message = " | ".join(parts)
        events.append({
            "time": (time_el.get("SystemTime") if time_el is not None
                     else None),
            "provider": (provider_el.get("Name")
                         if provider_el is not None else ""),
            "id": event_id,
            "level": (level_el.text if level_el is not None else None),
            "message": message,
        })
    return events


def _is_relevant(event: dict) -> bool:
    return bool(_PROVIDER_RE.search(str(event.get("provider") or ""))) \
        or event.get("id") in _RELEVANT_IDS


def _compact(event: dict) -> dict:
    return {
        "time": event.get("time"),
        "provider": event.get("provider"),
        "id": event.get("id"),
        "level": event.get("level"),
        "message": str(event.get("message") or "")[:_MESSAGE_MAX],
    }


def collect(phase: str, within_minutes: int,
            max_events: int = _MAX_EVENTS_PER_LOG) -> dict:
    report = {
        "tool": "msix_event_snapshot",
        "phase": phase,
        "generated_utc": _dt.datetime.now(
            _dt.timezone.utc).isoformat(timespec="seconds"),
        "within_minutes": within_minutes,
        "logs": {},
        "errors": [],
    }
    for log in _LOGS:
        entry = {"status": "ok", "events": []}
        try:
            events = _wevtutil_events(log, within_minutes, max_events)
            relevant = [_compact(e) for e in events if _is_relevant(e)]
            entry["fetched"] = len(events)
            entry["events"] = relevant[:max_events]
            entry["relevant_count"] = len(relevant)
        except Exception as exc:  # access denied, missing log, parse...
            entry["status"] = "error"
            entry["error"] = str(exc)[:300]
            report["errors"].append(f"{log}: {exc}")
        report["logs"][log] = entry
    return report


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--phase", default="snapshot")
    ap.add_argument("--out", type=str, required=True)
    ap.add_argument("--within-minutes", type=int, default=30)
    ap.add_argument("--max-events", type=int,
                    default=_MAX_EVENTS_PER_LOG)
    args = ap.parse_args()

    report = collect(args.phase, args.within_minutes, args.max_events)
    try:
        with open(args.out, "w", encoding="utf-8") as fh:
            json.dump(report, fh, indent=2, ensure_ascii=False)
    except Exception as exc:
        # Even a failed write must not break the pipeline.
        print(f"event snapshot write failed: {exc}", file=sys.stderr)
        return 0
    total = sum(len(v.get("events", []))
                for v in report["logs"].values())
    print(f"event snapshot [{args.phase}]: {total} relevant event(s) "
          f"-> {args.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
