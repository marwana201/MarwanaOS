"""R4g — lange-duur stabiliteit (ARM64).

Deel A: engine-stress in-process (mock provider boundaries):
  40 iteraties van send/wacht, rapid-send (busy), cancel-mid-stream,
  sessiewissel, regenerate, variant-flip, session-delete, attachments.
  Metingen: RSS (psutil), thread-aantal, bridge-waiters, events.

Deel B: subprocess-cycli via de echte launcher (4× spawn -> terminate
  -> wacht) met procescontrole op 'marwanai_web'-links.

Schrijft tools/r4g_stability_result.json.
"""
from __future__ import annotations

import json
import os
import sys
import tempfile
import threading
import time
from pathlib import Path
from types import SimpleNamespace

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO))

import psutil  # noqa: E402

RESULT = {"engine_stress": {}, "subprocess_cycles": {},
          "notes": [], "started": time.strftime("%H:%M:%S")}


def _fake_stream(text="Antwoord met deployme", chunk=5, delay=0.002):
    def stream(model, history, message, cancel_event, diagnostics,
               mode, **kwargs):
        diagnostics.setdefault("backend", "mock")
        for i in range(0, len(text), chunk):
            if cancel_event.is_set():
                return
            time.sleep(delay)
            yield text[i:i + chunk]
    return stream


def _deps():
    return {
        "ollama_chat_stream": _fake_stream(),
        "plan_for_chat": lambda *a, **kw: (None, False),
        "resolve_model_mode": lambda name=None, models=None: {
            "name": "Mock", "model": "mock-local", "available": True,
            "context_size": 8192, "temperature": 0.7},
        "ollama_chat": lambda *a, **kw: "Mock titel",
        "remember_fact": lambda *a, **kw: True,
    }


def env(op, payload=None, rid="r", session=None):
    return {"v": 1, "id": rid, "op": op, "session": session,
            "payload": payload or {}}


def wait_for(pred, timeout=20.0, interval=0.02):
    t0 = time.time()
    while time.time() - t0 < timeout:
        if pred():
            return True
        time.sleep(interval)
    return False


def part_engine():
    tmp = Path(tempfile.mkdtemp(prefix="r4g-stress-"))
    import core.chat_sessions as cs
    cs.SESSIONS_FILE = tmp / "chat_sessions.json"

    from apps.marwanai_web.bridge import Bridge
    from apps.marwanai_web.chat_engine import ChatEngine

    events = []
    bridge = Bridge(event_sink=events.append)
    engine = ChatEngine(bridge, deps=_deps())
    bridge.attach_engine(engine)

    proc = psutil.Process()
    rss0 = proc.memory_info().rss
    thr0 = threading.active_count()
    ev0 = len(events)
    sids = []
    done_count = 0
    cancels = 0
    busy_rejects = 0
    errors = []

    def wait_done(n_done, timeout=20):
        nonlocal done_count
        target = done_count + n_done
        ok = wait_for(lambda: sum(
            1 for e in events if e.get("type") == "stream.done")
            >= target, timeout=timeout)
        done_count = sum(1 for e in events
                         if e.get("type") == "stream.done")
        return ok

    t_start = time.time()
    try:
        for i in range(40):
            mode = i % 5
            if mode == 0:                       # normal send + wait
                r = bridge.dispatch(env(
                    "chat.send",
                    {"text": f"stress {i} vraag", "session": None},
                    rid=f"s{i}"))
                if r.get("data", {}).get("accepted"):
                    sids.append(r["data"]["session_id"])
                    wait_done(1)
            elif mode == 1:                     # rapid double send
                r = bridge.dispatch(env(
                    "chat.send",
                    {"text": "een", "session": sids[-1] if sids else None},
                    rid=f"a{i}"))
                if r.get("data", {}).get("accepted"):
                    sids.append(r["data"]["session_id"])
                r2 = bridge.dispatch(env(
                    "chat.send", {"text": "twee"}, rid=f"b{i}"))
                if r2.get("data", {}).get("reason") == "busy":
                    busy_rejects += 1
                wait_done(1)
            elif mode == 2:                     # cancel mid-stream
                r = bridge.dispatch(env(
                    "chat.send", {"text": "annuleer mij"}, rid=f"c{i}"))
                if r.get("data", {}).get("accepted"):
                    time.sleep(0.01)
                    bridge.dispatch(env(
                        "chat.cancel",
                        {"request_id": r["data"].get("request_id")},
                        rid=f"cc{i}"))
                    cancels += 1
                    wait_for(lambda: not engine._active, 15)
            elif mode == 3 and sids:            # session switch + regen
                sid = sids[i % len(sids)]
                bridge.dispatch(env("session.get", {"id": sid},
                                    rid=f"g{i}"))
                rr = bridge.dispatch(env(
                    "chat.regenerate", {}, rid=f"rg{i}", session=sid))
                if rr.get("ok") and rr.get("data", {}).get("accepted"):
                    wait_done(1)
            elif mode == 4 and len(sids) > 2:   # delete oldest
                victim = sids.pop(0)
                bridge.dispatch(env("session.delete", {"id": victim},
                                    rid=f"d{i}"))
                time.sleep(0.05)
        wait_for(lambda: not engine._active, 20)
    except Exception as exc:  # noqa: BLE001
        errors.append(f"{type(exc).__name__}: {exc}")

    # attachment op smoke
    try:
        att = tmp / "note.txt"
        att.write_text("hallo", encoding="utf-8")
        bridge.dispatch(env("attachments.add", {"path": str(att)},
                            rid="att1"))
        bridge.dispatch(env("attachments.list", {}, rid="att2"))
    except Exception as exc:  # noqa: BLE001
        errors.append(f"attachments: {exc}")

    time.sleep(1.0)   # late callbacks settle
    rss1 = proc.memory_info().rss
    thr1 = threading.active_count()
    engine.shutdown()
    bridge.cancel_all()
    time.sleep(0.5)

    RESULT["engine_stress"] = {
        "iterations": 40,
        "sessions_created": len(sids),
        "stream_done_events": done_count,
        "total_events": len(events) - ev0,
        "cancels": cancels,
        "busy_rejects": busy_rejects,
        "errors": errors,
        "rss_start_mb": round(rss0 / 1e6, 1),
        "rss_end_mb": round(rss1 / 1e6, 1),
        "rss_delta_mb": round((rss1 - rss0) / 1e6, 1),
        "threads_start": thr0,
        "threads_end": thr1,
        "engine_active_after": bool(engine._active),
        "bridge_waiters": len(getattr(bridge, "_waiters", {}) or {}),
        "duration_s": round(time.time() - t_start, 1),
    }
    ok = (not errors and not engine._active
          and RESULT["engine_stress"]["bridge_waiters"] == 0
          and (rss1 - rss0) < 400e6)
    RESULT["engine_stress"]["verdict"] = "PASS" if ok else "REVIEW"


def _marwanai_procs():
    me = os.getpid()
    out = []
    for p in psutil.process_iter(["pid", "name", "cmdline"]):
        try:
            if p.info["pid"] == me:
                continue
            cmd = " ".join(p.info.get("cmdline") or [])
            if "marwanai_web" in cmd and "python" in (
                    p.info.get("name") or "").lower():
                out.append(p.info["pid"])
        except Exception:
            pass
    return out


def part_subprocess():
    from apps.marwanai_web import launcher
    launcher.reset_for_tests()
    before = set(_marwanai_procs())
    cycles = []
    for i in range(4):
        t0 = time.time()
        proc = launcher.start_web_workspace(app=None)
        spawn_s = time.time() - t0
        if proc is None:
            cycles.append({"i": i, "spawn": "FAIL",
                           "error": launcher.last_error()})
            continue
        time.sleep(2.0)                       # window settles
        alive = proc.poll() is None
        rss_mb = None
        try:
            rss_mb = round(
                psutil.Process(proc.pid).memory_info().rss / 1e6, 1)
        except Exception:
            pass
        t1 = time.time()
        proc.terminate()
        try:
            proc.wait(timeout=15)
            stop_s = round(time.time() - t1, 1)
        except Exception:
            proc.kill()
            proc.wait(timeout=10)
            stop_s = -1
        cycles.append({"i": i, "spawn_s": round(spawn_s, 1),
                       "alive_2s": alive, "rss_mb": rss_mb,
                       "stop_s": stop_s})
    time.sleep(3)
    after = set(_marwanai_procs())
    RESULT["subprocess_cycles"] = {
        "cycles": cycles,
        "orphan_python_mwanai_procs": sorted(after - before),
        "preexisting": sorted(before),
    }
    ok = all(c.get("spawn_s") for c in cycles) and \
        not (after - before)
    RESULT["subprocess_cycles"]["verdict"] = "PASS" if ok else "REVIEW"


def main():
    part_engine()
    part_subprocess()
    RESULT["finished"] = time.strftime("%H:%M:%S")
    out = REPO / "tools" / "r4g_stability_result.json"
    out.write_text(json.dumps(RESULT, indent=2, ensure_ascii=False),
                   encoding="utf-8")
    print(json.dumps(RESULT, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
