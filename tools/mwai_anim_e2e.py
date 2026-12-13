"""ANIMATION_03 — Math Animation GUI acceptance (REAL WebView2).

Drives the REAL path: launcher.start_web_workspace -> subprocess
WebView2 host -> bridge -> chat engine -> animation flow ->
whiteboard.add_lesson -> real lesson document.

Phases (env-gated accept driver, MARWANAI_ACCEPT_MODE):
  1. anim_seed    : Pythagoras-request -> ANIMATIEVOORSTEL
                    (proposal blijft open in de store)
  2. kill + anim_resume : procesherstart -> 'ja' op de OPEN session
                    -> Math Studio moet openen (preview-persistentie
                    over procesgrens)
  3. animation    : volledige flow — request -> edit -> undo ->
                    preview -> 'zet in een nieuwe les' -> placement
  4. anim_cancel  : request -> 'annuleer' -> 'ja' mag niets openen

Resultaten -> tools/mwai_anim_e2e_result.json
"""
from __future__ import annotations

import json
import os
import sys
import tempfile
import threading
import time
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO))

import customtkinter as ctk  # noqa: E402

from apps.marwanai_web import launcher  # noqa: E402

REPORT = {"runs": {}, "notes": [],
          "started": time.strftime("%H:%M:%S")}
TMP = Path(tempfile.mkdtemp(prefix="mwai-anim-e2e-"))

# provider_mode nieteadjusten: animatie-flow is deterministisch
# (Pythagoras-builder) — geen provider-call nodig.

root = ctk.CTk()
root.withdraw()

ipc_port = launcher._start_tk_ipc(root)
REPORT["ipc_port"] = ipc_port
assert ipc_port, "Tk IPC endpoint failed to start"

# -- spy: real open_math_studio stays real, we only observe ------------
import apps.math_studio as ms_app  # noqa: E402

opened: list[dict] = []
_studios: list = []
_orig_open = ms_app.open_math_studio


def _spy(app, document_id=None, document=None):
    inst = _orig_open(app, document_id=document_id, document=document)
    opened.append({"inst": inst, "document": document,
                   "document_id": document_id})
    _studios.append(inst)
    return inst


ms_app.open_math_studio = _spy

CUR = {"proc": None, "out": None, "tag": None, "sid": None}


def _read_result(path: Path):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return None


def _start_accept(mode: str, tag: str, sid: str | None = None):
    out = TMP / f"{tag}.json"
    if out.exists():
        out.unlink()
    os.environ["MARWANAI_ACCEPT_OUT"] = str(out)
    os.environ["MARWANAI_ACCEPT_MODE"] = mode
    if sid:
        os.environ["MARWANAI_ACCEPT_SID"] = sid
    else:
        os.environ.pop("MARWANAI_ACCEPT_SID", None)
    proc = launcher.start_web_workspace(app=root)
    CUR.update(proc=proc, out=out, tag=tag, sid=sid,
               spawned_at=time.time(), settle_n=None,
               settle_hits=0)
    REPORT["runs"][tag] = {"mode": mode, "spawned": proc is not None,
                           "last_error": launcher.last_error(),
                           "opened_before": len(opened)}


def _kill_proc():
    proc = CUR.get("proc")
    if proc is None:
        return
    try:
        proc.wait(timeout=10)
    except Exception:
        try:
            proc.terminate()
            proc.wait(timeout=8)
        except Exception:
            try:
                proc.kill()
            except Exception:
                pass


def _finish_run():
    tag = CUR["tag"]
    data = _read_result(CUR["out"]) or {}
    res = data.get("results") or {}
    run = REPORT["runs"].setdefault(tag, {})
    run["phase"] = data.get("phase")
    run["steps"] = res.get("steps")
    run["error"] = res.get("error")
    run["last_messages"] = res.get("last_messages")
    run["session_id"] = res.get("session_id")
    run["flows"] = res.get("flows")
    opened_before = run.get("opened_before", len(opened))
    new_docs = opened[opened_before:]
    run["new_mathstudio_opens"] = len(new_docs)
    run["doc_ids"] = [
        (o["document"] or {}).get("id")
        if isinstance(o["document"], dict) else o["document_id"]
        for o in new_docs]
    live = [o for o in new_docs
            if o["inst"] is not None and o["inst"].window.winfo_exists()]
    run["live_studio_windows"] = len(live)

    if tag == "anim_seed":
        f0 = ((res.get("flows") or [{}])[0] or {})
        run["seed_sid"] = f0.get("sid") or res.get("session_id")
        run["verdict"] = ("PASS" if f0.get("preview_text") == "PASS"
                          else "FAIL")
    elif tag == "anim_resume":
        ok = (len(new_docs) >= 1 and live)
        run["verdict"] = "PASS" if ok else "FAIL"
        run["note"] = ("procesherstart-herstel: 'ja' op open "
                       "session heropende Math Studio")
    elif tag == "animation":
        f0 = ((res.get("flows") or [{}])[0] or {})
        must = ("send_request", "first_done",
                "preview_text", "edit_send", "edit_done",
                "edit_applied", "undo_send", "undo_done",
                "undo_applied", "preview_send", "preview_done",
                "preview_reply", "lesson_send", "lesson_done",
                "placement_result")
        fails = {k: f0.get(k) for k in must
                 if f0.get(k) != "PASS"}
        run["flow_failures"] = fails
        ok = (not fails and f0.get("lesson_placed") == "PASS")
        run["verdict"] = "PASS" if ok else "FAIL"
        run["lesson_reply"] = f0.get("lesson_reply")
    elif tag == "anim_cancel":
        f0 = ((res.get("flows") or [{}])[0] or {})
        ok = (f0.get("cancel_reply") == "PASS"
              and len(new_docs) == 0)
        run["verdict"] = "PASS" if ok else "FAIL"
        run["note"] = ("annuleren + post-cancel 'ja' opende niets")
    _kill_proc()
    CUR.update(proc=None, out=None, tag=None, sid=None,
               settle_n=None, settle_hits=0)


# fases: seed -> kill -> resume(op zelfde sid) -> volledige flow ->
# cancel. seed/resume zijn aparte launcher-processen = echte
# procesherstart.
PHASES = ["anim_seed", "anim_resume", "animation", "anim_cancel"]
_phase_i = 0


def _poll():
    global _phase_i
    if _phase_i >= len(PHASES):
        _all_done()
        return
    phase = PHASES[_phase_i]
    if CUR["tag"] is None:
        sid = None
        if phase == "anim_resume":
            sid = REPORT["runs"].get("anim_seed", {}).get("seed_sid")
            if not sid:
                REPORT["runs"][phase]["verdict"] = "FAIL:no_seed_sid"
                _phase_i += 1
                root.after(300, _poll)
                return
        _start_accept({"anim_seed": "anim_seed",
                       "anim_resume": "anim_resume",
                       "animation": "animation",
                       "anim_cancel": "anim_cancel"}[phase],
                      phase, sid=sid)
        if CUR["proc"] is None:
            REPORT["runs"][phase]["verdict"] = "FAIL:spawn"
            _phase_i += 1
    else:
        data = _read_result(CUR["out"]) if CUR["out"] else None
        ph = (data or {}).get("phase", "")
        if ph == "done" or ph.startswith("fail"):
            n_open = len(opened)
            if CUR.get("settle_n") != n_open:
                CUR["settle_n"] = n_open
                CUR["settle_hits"] = 1
            else:
                CUR["settle_hits"] = CUR.get("settle_hits", 0) + 1
            if CUR["settle_hits"] >= 8 or CUR.get("settle_age", 0) > 60:
                _finish_run()
                _phase_i += 1
            else:
                CUR["settle_age"] = CUR.get("settle_age", 0) + 1
        elif CUR.get("spawned_at") and \
                time.time() - CUR["spawned_at"] > 560:
            REPORT["runs"][phase]["verdict"] = "FAIL:timeout"
            _kill_proc()
            CUR.update(proc=None, out=None, tag=None, sid=None,
                       settle_n=None, settle_hits=0)
            _phase_i += 1
    root.after(400, _poll)


def _all_done():
    try:
        launcher._stop_tk_ipc()
    except Exception:
        pass
    for inst in list(_studios):
        try:
            if inst is not None and inst.window.winfo_exists():
                inst.window.destroy()
        except Exception:
            pass
    REPORT["finished"] = time.strftime("%H:%M:%S")
    REPORT["opened_total"] = len(opened)
    out = REPO / "tools" / "mwai_anim_e2e_result.json"
    out.write_text(json.dumps(REPORT, indent=2, ensure_ascii=False,
                              default=str), encoding="utf-8")
    print("MWAI_ANIM_E2E_RESULT " + json.dumps(
        REPORT["runs"], ensure_ascii=False, default=str))
    root.after(500, root.destroy)


root.after(300, _poll)
root.mainloop()
