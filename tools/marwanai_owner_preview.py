"""WP-06 owner delivery — start de échte MarwanAI WebView2-workspace,
drijf de animatie-flow aan tot de preview open is, maak een
screenshot en BLJF leven tot de owner MarwanAI sluit.

Let op: launcher.start_web_workspace koppelt het host-proces via een
Job Object (kill-on-close) — dit script mag dus niet exitten zolang
de preview aan moet blijven.

Gebruik: .venv\\Scripts\\python.exe tools/marwanai_owner_preview.py
"""
from __future__ import annotations

import json
import os
import sys
import tempfile
import time
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO))

import customtkinter as ctk  # noqa: E402

from apps.marwanai_web import launcher  # noqa: E402

OUT = Path(tempfile.mkdtemp(prefix="mwai-owner-")) / "result.json"
SHOT = REPO / "tools" / "qa_artifacts" / "owner_preview.png"
SHOT.parent.mkdir(parents=True, exist_ok=True)

os.environ["MARWANAI_ACCEPT_OUT"] = str(OUT)
# WP-24A-FIX: mode mag van buitenaf gezet zijn (bv. lesson24a);
# default blijft de animatie-owner-preview.
os.environ.setdefault("MARWANAI_ACCEPT_MODE", "anim_owner_preview")
os.environ["MARWANAI_ACCEPT_KEEP_OPEN"] = "1"
os.environ.pop("MARWANAI_ACCEPT_SID", None)

root = ctk.CTk()
root.withdraw()

ipc_port = launcher._start_tk_ipc(root)
print("[owner-preview] ipc_port:", ipc_port, flush=True)

proc = launcher.start_web_workspace(app=root)
print("[owner-preview] spawned:", proc is not None,
      "err:", launcher.last_error(), flush=True)
if proc is None:
    sys.exit(2)


def _read():
    try:
        return json.loads(OUT.read_text(encoding="utf-8"))
    except Exception:
        return {}


def _flows(data):
    return ((data.get("results") or {}).get("flows")
            or data.get("flows") or [])


def _ready(data):
    return bool((data.get("results") or {}).get("owner_ready"))


def _screenshot():
    try:
        from PIL import ImageGrab
        im = ImageGrab.grab()
        im.save(SHOT)
        print("[owner-preview] screenshot ->", SHOT, im.size, flush=True)
    except Exception as e:  # noqa: BLE001
        print("[owner-preview] screenshot failed:", e, flush=True)


def _poll():
    data = _read()
    phase = data.get("phase")
    flows = _flows(data)
    ready = _ready(data) or any(
        f.get("preview_done") == "PASS" for f in flows)
    print("[owner-preview] phase:", phase,
          "flows:", json.dumps(flows, ensure_ascii=False)[:300],
          flush=True)
    if ready:
        _screenshot()
        print("[owner-preview] READY — preview open, process alive", flush=True)
        return True
    if phase and str(phase).startswith("fail"):
        print("[owner-preview] FAILED:", phase, flush=True)
        _screenshot()
        return True
    if proc.poll() is not None:
        print("[owner-preview] host exited early rc=", proc.returncode,
              flush=True)
        _screenshot()
        return True
    return False


# poll tot ready/fail (max ~7 min: request ~5min + preview ~1.5min)
deadline = time.time() + 420
done = False
while time.time() < deadline and not done:
    done = _poll()
    if not done:
        time.sleep(5)

if not done:
    print("[owner-preview] TIMEOUT — leaving app open anyway", flush=True)
    _screenshot()

# Blijf leven: host-proces is via Job Object aan ons leven gebonden.
# Poll tot de owner MarwanAI afsluit, dan pas exitten.
print("[owner-preview] holding process open — sluit MarwanAI om "
      "deze helper te laten stoppen", flush=True)
while proc.poll() is None:
    time.sleep(2)
print("[owner-preview] host exited rc=", proc.returncode, flush=True)
try:
    launcher._stop_tk_ipc()
except Exception:
    pass
try:
    root.destroy()
except Exception:
    pass
