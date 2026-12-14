#!/usr/bin/env python3
"""MarwanaOS Connected — infrastructure status overview.

Probes the public health/readiness endpoints and reports a practical
status overview:

  * API reachable (Render service up / spinning down / down)
  * Backend readiness (/ready — includes a live DB probe)
  * Database connectivity (inferred from /ready; Supabase itself is
    only observable through the backend — direct probing would need
    credentials and is intentionally not done here)
  * Latency per probe
  * Last successful health check + recent incidents, persisted in
    ``backend/data/infra_status.json`` (no secrets, public data only)

Usage:
    python backend/scripts/infra_status.py [--url URL] [--json]
        [--attempts N] [--watch SECONDS]

Exit code: 0 = online, 1 = degraded, 2 = unreachable.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import time
import urllib.error
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

DEFAULT_URL = os.environ.get(
    "MARWANA_CONNECTED_BASE_URL",
    "https://marwanaos-connected.onrender.com").rstrip("/")
STATE_PATH = Path(__file__).resolve().parents[1] / "data" / "infra_status.json"
MAX_HISTORY = 200


def _probe(base: str, path: str, timeout: float) -> dict:
    """One HTTP GET against a health endpoint. Never raises."""
    url = f"{base}/api/v1{path}"
    started = time.monotonic()
    try:
        req = urllib.request.Request(
            url, headers={"Accept": "application/json",
                          "User-Agent": "MarwanaOS-InfraStatus/1.0"})
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            raw = resp.read().decode("utf-8", "replace")
            try:
                body = json.loads(raw) if raw else {}
            except json.JSONDecodeError:
                body = {}
            return {"ok": True, "http": resp.status,
                    "latency_ms": round((time.monotonic() - started)
                                        * 1000),
                    "body": body}
    except urllib.error.HTTPError as err:
        return {"ok": False, "http": err.code,
                "latency_ms": round((time.monotonic() - started)
                                    * 1000),
                "error": f"HTTP {err.code}"}
    except Exception as err:  # URLError, TimeoutError, OSError, ...
        return {"ok": False, "http": None,
                "latency_ms": round((time.monotonic() - started)
                                    * 1000),
                "error": type(err).__name__}


def _classify(health: dict, ready: dict) -> tuple[str, str]:
    """Map probe results to a stable status + human explanation."""
    if not health["ok"]:
        if health.get("http") is None:
            return ("UNREACHABLE",
                    "API niet bereikbaar — service down of "
                    "cold-start (Render free spin-down).")
        return ("BACKEND_ERROR",
                f"Backend antwoordt HTTP {health.get('http')}.")
    status = (health.get("body") or {}).get("status")
    if status != "ok":
        return ("BACKEND_ERROR",
                f"Onverwacht health-antwoord: {status!r}.")
    if not ready["ok"]:
        if ready.get("http") is None:
            return ("DEGRADED",
                    "Backend up, maar /ready timeout — DB-probe "
                    "hangt (Supabase onbereikbaar?).")
        return ("DEGRADED",
                f"Backend up, /ready HTTP {ready.get('http')} — "
                "database niet ready.")
    if (ready.get("body") or {}).get("status") == "ready":
        return ("ONLINE", "Backend en database ready.")
    return ("DEGRADED", "Backend up, database niet ready.")


def _load_state() -> dict:
    try:
        return json.loads(STATE_PATH.read_text(encoding="utf-8"))
    except Exception:
        return {"history": []}


def _save_state(state: dict) -> None:
    try:
        STATE_PATH.parent.mkdir(parents=True, exist_ok=True)
        STATE_PATH.write_text(
            json.dumps(state, indent=2, ensure_ascii=False),
            encoding="utf-8")
    except OSError:
        pass


def run_check(base: str, attempts: int, timeout: float) -> dict:
    """Probe health+ready; retry the pair once on unreachable results
    so a spin-down wake-up isn't misclassified as an outage."""
    health = ready = None
    for i in range(max(1, attempts)):
        health = _probe(base, "/health", timeout)
        ready = (_probe(base, "/ready", timeout)
                 if health["ok"] else {"ok": False, "http": None,
                                       "latency_ms": 0,
                                       "error": "skipped"})
        status, _ = _classify(health, ready)
        if status != "UNREACHABLE" or i + 1 >= attempts:
            break
        time.sleep(5)  # give a waking instance a moment
    status, detail = _classify(health, ready)
    now = datetime.now(timezone.utc).isoformat(timespec="seconds")

    state = _load_state()
    history = state.setdefault("history", [])
    history.append({
        "at": now, "status": status,
        "health_ms": health["latency_ms"],
        "ready_ms": ready["latency_ms"],
        "detail": detail,
    })
    del history[:-MAX_HISTORY]
    ok_entries = [h for h in history if h["status"] == "ONLINE"]
    state["last_ok_at"] = ok_entries[-1]["at"] if ok_entries else None
    state["last_check_at"] = now
    # Incident = transition into a non-ONLINE state from ONLINE/none.
    if len(history) >= 2:
        prev, cur = history[-2]["status"], history[-1]["status"]
        if prev == "ONLINE" and cur != "ONLINE":
            state.setdefault("incidents", []).append(
                {"started_at": now, "status": cur, "detail": detail})
            state["incidents"] = state["incidents"][-50:]
        elif prev != "ONLINE" and cur == "ONLINE":
            if state.get("incidents"):
                state["incidents"][-1]["resolved_at"] = now
    _save_state(state)

    return {
        "checked_at": now, "base_url": base, "status": status,
        "detail": detail,
        "render_api": {"reachable": health["ok"],
                       "http": health.get("http"),
                       "latency_ms": health["latency_ms"],
                       "error": health.get("error")},
        "backend_ready": {"ready": bool(ready["ok"])
                          and (ready.get("body") or {}).get("status")
                          == "ready",
                          "http": ready.get("http"),
                          "latency_ms": ready["latency_ms"],
                          "error": ready.get("error")},
        "database": ("reachable" if status == "ONLINE"
                     else "unknown/unreachable — see backend_ready"),
        "last_ok_at": state["last_ok_at"],
        "recent_incidents": state.get("incidents", [])[-5:],
    }


def _print_report(result: dict) -> None:
    print(f"MarwanaOS Connected — infra status")
    print(f"  Target        : {result['base_url']}")
    print(f"  Checked at    : {result['checked_at']}")
    print(f"  Overall       : {result['status']} — {result['detail']}")
    print(f"  Render API    : {'up' if result['render_api']['reachable'] else 'DOWN/unreachable'}"
          f" (HTTP {result['render_api']['http']},"
          f" {result['render_api']['latency_ms']} ms)")
    print(f"  Backend ready : {'yes' if result['backend_ready']['ready'] else 'no'}"
          f" ({result['backend_ready']['latency_ms']} ms)")
    print(f"  Database      : {result['database']}")
    print(f"  Last OK check : {result['last_ok_at'] or 'never recorded'}")
    incidents = result["recent_incidents"]
    if incidents:
        print("  Recent incidents:")
        for inc in incidents:
            print(f"    - {inc['started_at']} {inc['status']}"
                  f" {inc.get('detail', '')}"
                  + (f" → resolved {inc['resolved_at']}"
                     if inc.get("resolved_at") else " (ongoing)"))
    else:
        print("  Recent incidents: none recorded")


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--url", default=DEFAULT_URL,
                    help="Backend base URL (no /api/v1 suffix)")
    ap.add_argument("--json", action="store_true",
                    help="Machine-readable output")
    ap.add_argument("--attempts", type=int, default=2,
                    help="Probe attempts on unreachable results")
    ap.add_argument("--timeout", type=float, default=20.0,
                    help="Per-request timeout seconds")
    ap.add_argument("--watch", type=float, default=0.0,
                    help="Repeat every N seconds (0 = once)")
    args = ap.parse_args()

    while True:
        result = run_check(args.url.rstrip("/"), args.attempts,
                           args.timeout)
        if args.json:
            print(json.dumps(result, indent=2, ensure_ascii=False))
        else:
            _print_report(result)
        if args.watch <= 0:
            break
        time.sleep(args.watch)
    return {"ONLINE": 0, "DEGRADED": 1}.get(result["status"], 2)


if __name__ == "__main__":
    sys.exit(main())
