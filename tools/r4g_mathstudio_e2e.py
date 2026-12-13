"""R4g — Math Studio IPC end-to-end acceptance (REAL GUI, ARM64).

Drives the REAL migration path: launcher.start_web_workspace ->
subprocess WebView2 host -> bridge -> chat engine -> worksheet
B6-MS5 flow -> IPC POST -> Tk parent -> app.after -> real
MathStudio CTkToplevel.

Runs (all through the real launcher, env-gated accept driver):
  A. worksheet  : request -> preview -> 'ja'  -> Math Studio opens
  B. cancel     : request -> preview -> 'annuleer' -> nothing opens
  C. ipc_fail   : preview seen -> IPC server stopped -> 'ja'
                  -> engine must report open-failure, no document
  D. IPC edge   : invalid JSON / empty payload / GET / double POST
                  directly against the real loopback endpoint
  E. fallback   : runtime probe forced off -> None -> notify ->
                  real MarwanaChat(window) on Tk -> destroy

Writes a JSON report to tools/r4g_e2e_result.json and stdout.
"""
from __future__ import annotations

import json
import os
import sys
import tempfile
import threading
import time
import urllib.error
import urllib.request
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO))

import customtkinter as ctk  # noqa: E402

from apps.marwanai_web import launcher  # noqa: E402

REPORT = {"runs": {}, "ipc_edge": {}, "fallback": {},
          "notes": [], "started": time.strftime("%H:%M:%S")}
TMP = Path(tempfile.mkdtemp(prefix="r4g-e2e-"))

# R4h: stray provider sends (double/spam/walkthrough) moeten lokaal
# blijven — geen cloud-consent-stall, geen paid calls. De originele
# provider_mode wordt aan het einde exact hersteld.
_ORIG_PROVIDER_MODE = None
try:
    from core.config import load_config, save_config as _save_cfg
    _cfg = load_config()
    _ORIG_PROVIDER_MODE = _cfg.get("ai", {}).get("provider_mode")
    _cfg.setdefault("ai", {})["provider_mode"] = "local_only"
    _save_cfg(_cfg)
    REPORT["notes"].append(
        f"provider_mode temporary local_only (was "
        f"{_ORIG_PROVIDER_MODE})")
except Exception as exc:  # noqa: BLE001
    REPORT["notes"].append(f"provider_mode override failed: {exc}")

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

_notifications: list[dict] = []
try:
    from core import notification_service as _ns
    _orig_notify = _ns.notification_service.notify

    def _notify_spy(*a, **kw):
        _notifications.append({"args": [str(x)[:120] for x in a],
                               "kw": {k: str(v)[:120]
                                      for k, v in kw.items()}})
        return _orig_notify(*a, **kw)
    _ns.notification_service.notify = _notify_spy
except Exception as exc:  # noqa: BLE001
    REPORT["notes"].append(f"notify spy unavailable: {exc}")


# ----------------------------------------------------------------------
# IPC edge tests (direct HTTP against the real endpoint)
# ----------------------------------------------------------------------

def _ipc_post(body: bytes, ctype="application/json"):
    req = urllib.request.Request(
        f"http://127.0.0.1:{ipc_port}/__mwai_mathstudio", data=body,
        headers={"Content-Type": ctype}, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=10) as r:
            return r.status, r.read()[:200]
    except urllib.error.HTTPError as e:
        return e.code, e.read()[:200]
    except Exception as e:  # noqa: BLE001
        return None, f"{type(e).__name__}: {e}"


def _ipc_get():
    try:
        with urllib.request.urlopen(
                f"http://127.0.0.1:{ipc_port}/__mwai_mathstudio",
                timeout=10) as r:
            return r.status
    except urllib.error.HTTPError as e:
        return e.code
    except Exception as e:  # noqa: BLE001
        return f"{type(e).__name__}"


def run_ipc_edge():
    edge = REPORT["ipc_edge"]
    before = len(opened)
    st, _ = _ipc_post(b"{not json")
    edge["invalid_json_status"] = st          # expect 500
    st, _ = _ipc_post(b"{}")
    edge["empty_payload_status"] = st         # 200, document=None
    st, body = _ipc_post(json.dumps(
        {"document": {"id": "r4g-edge-doc", "title": "R4g edge",
                      "blocks": [{"type": "text",
                                  "text": "edge-case"}]}}).encode())
    edge["valid_doc_status"] = st
    edge["valid_doc_response"] = body.decode("utf-8", "replace")[:80]
    st, _ = _ipc_post(b'{"document": "not-a-dict"}')
    edge["wrong_type_status"] = st            # 200; open may fail inside
    edge["get_status"] = _ipc_get()           # expect 501
    # double POST of the same document -> IPC layer has no dedup
    doc = {"document": {"id": "r4g-edge-doc2", "title": "R4g edge 2",
                        "blocks": []}}
    payload = json.dumps(doc).encode()
    _ipc_post(payload)
    _ipc_post(payload)
    edge["double_post_status"] = "sent x2"
    # let app.after callbacks run on the Tk mainloop (already alive);
    # NEVER call root.update() from this worker thread. MathStudio
    # windows are heavy (~2-4s each on ARM64) — 5 opens need headroom.
    # late app.after-opens (bv. wrong_type-payload) mogen niet in de
    # volgende run lekken — wacht tot de spy-count stabiel is
    last_n, stable = -1, time.time()
    edge_deadline = time.time() + 30
    while time.time() < edge_deadline:
        n = len(opened)
        if n != last_n:
            last_n, stable = n, time.time()
        elif time.time() - stable >= 4.0:
            break
        time.sleep(0.5)
    new = opened[before:]
    edge["opens_after_edge"] = len(new)
    edge["edge_doc_ids"] = [
        (o["document"] or {}).get("id") if isinstance(o["document"], dict)
        else o["document_id"] for o in new]
    edge["blank_opened_for_empty_payload"] = any(
        o["document"] is None for o in new)
    edge["verdict"] = (
        "PASS" if (edge["invalid_json_status"] == 500
                   and edge["valid_doc_status"] == 200
                   and edge["get_status"] == 501
                   and len(new) >= 3) else "REVIEW")


# ----------------------------------------------------------------------
# accept runs through the REAL launcher
# ----------------------------------------------------------------------

CUR = {"proc": None, "out": None, "tag": None, "ipc_killed": False}


def _read_result(path: Path):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return None


def _start_accept(mode: str, tag: str):
    out = TMP / f"{tag}.json"
    if out.exists():
        out.unlink()
    os.environ["MARWANAI_ACCEPT_OUT"] = str(out)
    os.environ["MARWANAI_ACCEPT_MODE"] = mode
    proc = launcher.start_web_workspace(app=root)
    CUR.update(proc=proc, out=out, tag=tag, ipc_killed=False,
               spawned_at=time.time(), settle_n=None,
               settle_hits=0, settle_age=0)
    REPORT["runs"][tag] = {"mode": mode, "spawned": proc is not None,
                           "last_error": launcher.last_error(),
                           "opened_before": len(opened)}


def _kill_proc():
    proc = CUR.get("proc")
    if proc is None:
        return
    try:
        proc.wait(timeout=15)
    except Exception:
        try:
            proc.terminate()
            proc.wait(timeout=10)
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
    opened_before = run.get("opened_before", len(opened))
    new_docs = opened[opened_before:]
    run["new_mathstudio_opens"] = len(new_docs)
    run["doc_ids"] = [
        (o["document"] or {}).get("id") if isinstance(o["document"], dict)
        else o["document_id"] for o in new_docs]
    live = [o for o in new_docs
            if o["inst"] is not None and o["inst"].window.winfo_exists()]
    run["live_studio_windows"] = len(live)
    # wsFlow-resultaten leven in res.flows[0]; res.steps is bij de
    # worksheet/cancel-modes leeg (alleen multi/double/spam/walkthrough
    # vullen steps direct)
    flow0 = ((res.get("flows") or [{}])[0]
             if isinstance((res.get("flows") or [{}])[0], dict)
             else {})
    fprev = flow0.get("preview")
    fconf = flow0.get("confirm_send")
    fdone = flow0.get("second_done")
    if tag == "worksheet":
        ok = (fprev == "PASS" and fconf == "PASS"
              and fdone == "PASS"
              and len(new_docs) >= 1 and live)
        doc = new_docs[-1]["document"] if new_docs else None
        run["doc_blocks"] = (len(doc.get("blocks", []))
                             if isinstance(doc, dict) else None)
        run["doc_title"] = doc.get("title") if isinstance(doc, dict) \
            else None
        run["verdict"] = "PASS" if ok else "FAIL"
    elif tag == "cancel":
        run["verdict"] = ("PASS" if fprev == "PASS"
                          and len(new_docs) == 0 else "FAIL")
    elif tag in ("multi", "double", "spam"):
        steps = res.get("steps") or {}
        flows = res.get("flows") or []
        run["flows"] = [{k: f.get(k) for k in
                         ("tag", "preview", "confirm_send",
                          "second_done", "spam_results",
                          "last_messages")} for f in flows]
        if tag == "multi":
            ok = (len(new_docs) >= 2
                  and steps.get("second_preview") == "PASS"
                  and steps.get("second_confirm") == "PASS")
            run["verdict"] = "PASS" if ok else "FAIL"
        elif tag == "double":
            ok = (len(new_docs) == 1
                  and steps.get("double_send") == "PASS")
            run["verdict"] = "PASS" if ok else "FAIL"
            run["note"] = ("2nd 'ja' wordt na wf-pop een normaal "
                           "chatbericht (provider) — zelfde als Tk")
        elif tag == "spam":
            spam_flows = [f for f in flows
                          if isinstance(f, dict)
                          and f.get("spam_results")]
            accepted = sum(1 for s in
                           ((spam_flows[0].get("spam_results")
                             if spam_flows else []) or [])
                           if s.get("accepted"))
            run["spam_accepted"] = accepted
            ok = (len(new_docs) == 1)
            run["verdict"] = "PASS" if ok else "FAIL"
            run["note"] = ("busy-gate: hooguit 1 accept; extra "
                           "'ja' na open = provider-bericht")
    elif tag == "walkthrough":
        steps = res.get("steps") or {}
        run["steps"] = steps
        core = all(steps.get(k) == "PASS" for k in
                   ("ping", "session_list", "session_create",
                    "chat_send", "chat_done", "chat_persisted",
                    "wt_send_request", "wt_preview", "wt_confirm_send",
                    "wt_second_done",
                    "provider_state", "attachments"))
        model_dep = [k for k, v in steps.items()
                     if isinstance(v, str)
                     and v.startswith("MODEL-DEPENDENT")]
        run["model_dependent"] = model_dep
        run["verdict"] = "PASS" if core else "FAIL"
    elif tag == "ipc_fail":
        last = " ".join(str(m.get("content", ""))
                        for m in (res.get("last_messages") or []))
        run["last_text"] = last[:300]
        run["verdict"] = ("PASS" if len(new_docs) == 0
                          and ("Math Studio" in last
                               or "werkblad" in last.lower())
                          else "REVIEW")
    _kill_proc()
    CUR.update(proc=None, out=None, tag=None, ipc_killed=False,
               settle_n=None, settle_hits=0, settle_age=0)


PHASES = ["ipc_edge", "worksheet", "cancel", "ipc_fail",
          "multi", "double", "spam", "walkthrough", "fallback"]
_phase_i = 0
_busy = {"v": False}

_PHASE_MODE = {"worksheet": "worksheet", "cancel": "cancel",
               "ipc_fail": "worksheet", "multi": "multi",
               "double": "double", "spam": "spam",
               "walkthrough": "walkthrough"}


def _fallback_test():
    fb = REPORT["fallback"]
    try:
        launcher.reset_for_tests()
        orig_probe = launcher.webview2_runtime_present
        launcher.webview2_runtime_present = lambda: False
        try:
            proc = launcher.start_web_workspace(app=root)
        finally:
            launcher.webview2_runtime_present = orig_probe
        fb["spawn_returned_none"] = proc is None
        fb["first_error"] = launcher.last_error()
        launcher.notify_fallback(root)
        # cooldown: second attempt must not respawn
        launcher.webview2_runtime_present = lambda: False
        try:
            proc2 = launcher.start_web_workspace(app=root)
        finally:
            launcher.webview2_runtime_present = orig_probe
        fb["cooldown_second_none"] = proc2 is None
        fb["cooldown_error"] = launcher.last_error()
        launcher.reset_for_tests()
        root.update()
        fb["notify_called"] = len(_notifications) > 0
        # real Tk window as fallback UI
        from apps.marwana_chat import MarwanaChat
        chat = MarwanaChat(root)
        root.update()
        fb["tk_window_exists"] = bool(
            chat.window and chat.window.winfo_exists())
        chat.window.destroy()
        root.update()
        fb["tk_window_destroyed"] = not chat.window.winfo_exists()
        fb["verdict"] = ("PASS" if fb.get("spawn_returned_none")
                         and fb.get("cooldown_second_none")
                         and fb.get("tk_window_exists") else "FAIL")
    except Exception as exc:  # noqa: BLE001
        fb["error"] = f"{type(exc).__name__}: {exc}"
        fb["verdict"] = "FAIL"


def _edge_then_next():
    try:
        run_ipc_edge()
    except Exception as exc:  # noqa: BLE001
        REPORT["ipc_edge"]["error"] = f"{type(exc).__name__}: {exc}"
    global _phase_i
    _phase_i += 1
    _busy["v"] = False


def _poll():
    global _phase_i
    if _phase_i >= len(PHASES):
        _all_done()
        return
    phase = PHASES[_phase_i]
    if phase == "ipc_edge":
        if not _busy["v"]:
            _busy["v"] = True
            threading.Thread(target=_edge_then_next, daemon=True
                             ).start()
    elif phase in ("worksheet", "cancel", "ipc_fail",
                   "multi", "double", "spam", "walkthrough"):
        if CUR["tag"] is None:
            _start_accept(_PHASE_MODE[phase], phase)
            if CUR["proc"] is None:
                # spawn failed -> record and move on, never deadlock
                REPORT["runs"][phase]["verdict"] = "FAIL:spawn"
                _phase_i += 1
        else:
            data = _read_result(CUR["out"]) if CUR["out"] else None
            ph = (data or {}).get("phase", "")
            if (phase == "ipc_fail" and ph.startswith("preview_seen")
                    and not CUR["ipc_killed"]):
                CUR["ipc_killed"] = True
                launcher._stop_tk_ipc()
                REPORT["runs"][phase]["ipc_killed_at_preview"] = True
            if ph == "done" or ph.startswith("fail"):
                # MathStudio-open loopt async via app.after — wacht tot
                # de spy-count ~3s stabiel is voor de snapshot
                n_open = len(opened)
                if CUR.get("settle_n") != n_open:
                    CUR["settle_n"] = n_open
                    CUR["settle_hits"] = 1
                else:
                    CUR["settle_hits"] = CUR.get("settle_hits", 0) + 1
                if CUR["settle_hits"] >= 8 or \
                        CUR.get("settle_age", 0) > 60:
                    _finish_run()
                    _phase_i += 1
                else:
                    CUR["settle_age"] = CUR.get("settle_age", 0) + 1
            elif CUR.get("spawned_at") and \
                    time.time() - CUR["spawned_at"] > 560:
                # stale run: driver watchdog is 480s + spawn margin
                REPORT["runs"][phase]["verdict"] = "FAIL:timeout"
                _kill_proc()
                CUR.update(proc=None, out=None, tag=None,
                           ipc_killed=False)
                _phase_i += 1
    elif phase == "fallback":
        if not _busy["v"]:
            _busy["v"] = True
            try:
                # sluit alle test-gestarte MathStudio-vensters: te veel
                # open Toplevels exhaust de Tk-menuresources
                # ("No more menus can be allocated") en vervuilen de
                # fallback-metingen
                for inst in list(_studios):
                    try:
                        if inst is not None and \
                                inst.window.winfo_exists():
                            inst.window.destroy()
                    except Exception:
                        pass
                root.update()
                _fallback_test()
            finally:
                _phase_i += 1
                _busy["v"] = False
    root.after(400, _poll)


def _all_done():
    global _ORIG_PROVIDER_MODE
    try:
        if _ORIG_PROVIDER_MODE is not None:
            from core.config import load_config, save_config as _sc
            cfg = load_config()
            cfg.setdefault("ai", {})["provider_mode"] = \
                _ORIG_PROVIDER_MODE
            _sc(cfg)
            REPORT["notes"].append(
                f"provider_mode restored to {_ORIG_PROVIDER_MODE}")
    except Exception as exc:  # noqa: BLE001
        REPORT["notes"].append(f"provider_mode restore failed: {exc}")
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
    out = REPO / "tools" / "r4g_e2e_result.json"
    out.write_text(json.dumps(REPORT, indent=2, ensure_ascii=False,
                              default=str), encoding="utf-8")
    print("R4G_E2E_RESULT " + json.dumps(
        {k: REPORT[k] for k in ("runs", "ipc_edge", "fallback")},
        ensure_ascii=False, default=str))
    root.after(500, root.destroy)


root.after(300, _poll)
root.mainloop()
