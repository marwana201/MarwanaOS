"""B6-MS4 — physical roundtrip-acceptatie: Math Studio-document →
échte Whiteboard-3.0 host (pywebview).

Spawn `python -m apps.whiteboard_window` als echt subprocess, bouwt
een representatief v2-document om via ``document_to_items`` (dezelfde
functie als ``send_to_whiteboard``), POST de items naar ``/__wb_insert``,	oont het venster via ``/__wb_show`` (polling start pas bij visible),
wart tot de webapp de queue drained en verifieert de read-back via
``/__wb_state``. Graceful shutdown via ``/__wb_shutdown``.

Bewijs-plafond: pending-drain + state-report bewijst dat de webapp
de items ophaalde en verwerkte; per-object insertie isiodeert via
item-level try/catch in insertExternal en is hier niet telbaar.
Contracttests (tools/test_math_whiteboard_roundtrip.py) dekken de
item-vorm; deze script dekt de echte proces-/IPC-keten.

Gebruik:  .venv/Scripts/python.exe tools/_b6ms4_wb_roundtrip_acceptance.py
Exit 0 = PASS, 1 = FAIL.
"""
from __future__ import annotations

import json
import os
import socket
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT))
os.environ.setdefault("MARWANAOS_DATA_DIR",
                      tempfile.mkdtemp(prefix="ms4_accept_"))

HOST_MODULE = "apps.whiteboard_window"


def _http(port: int, path: str, method: str = "GET",
          payload=None, timeout: float = 10.0):
    data = None
    headers = {}
    if payload is not None:
        data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        headers["Content-Type"] = "application/json"
    req = urllib.request.Request(
        f"http://127.0.0.1:{port}{path}", data=data,
        headers=headers, method=method)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return r.status, r.read()
    except urllib.error.HTTPError as e:
        return e.code, e.read()
    except Exception as e:
        return None, str(e).encode()


def _build_document():
    """Representatief doc: tekst, vraag+antwoord+steps, grafiek,
    figuur, pure LaTeX — alle grande overdrachtstypen."""
    from core import math_studio as ms

    def blk(kind, prompt="", answer="", explanation="", **kw):
        return ms.new_block(kind, prompt, answer=answer,
                            explanation=explanation, **kw)

    q = blk("question", "Wat is de waarde van x in 2x + 3 = 7?",
            answer="x = 2", explanation="Trek 3 af, deel door 2")
    q["answer"]["steps"] = [
        {"expr": "2x = 4", "explanation": "3 naar rechts",
         "verified_by": "manual"},
        {"expr": "x = 2", "explanation": "deel door 2",
         "verified_by": "manual"}]
    latex_q = blk("question", "p")
    ms.set_block_formula(latex_q, "prompt", r"\frac{a+b}{c}",
                         replace=True)
    return {
        "title": "B6-MS4 Acceptatie",
        "subtitle": "Roundtrip-proef",
        "blocks": [
            blk("text", "Dit blok is een inleidende tekst."),
            q,
            blk("graph", "Lineaire functie", slope=2, intercept=-1),
            blk("geometry", "Figuur met rechthoek", figure="rectangle"),
            latex_q,
            blk("hint", "Let op de haakjes"),
        ],
    }


def main() -> int:
    ok = True

    def check(name, cond, detail=""):
        nonlocal ok
        ok &= bool(cond)
        print(f"[accept] {'PASS' if cond else 'FAIL'}  {name}"
              f"{('  — ' + detail) if detail else ''}")

    # Ephemere poort (zelfde reden als wb_host_smoke: SO_REUSEADDR)
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]

    env = dict(os.environ, PYTHONUTF8="1", PYTHONIOENCODING="utf-8")
    cmd = [sys.executable, "-m", HOST_MODULE, str(port)]
    print(f"[accept] host: {' '.join(cmd)}")
    proc = subprocess.Popen(
        cmd, cwd=str(REPO_ROOT), stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT, text=True, encoding="utf-8",
        errors="replace", env=env)

    wbport = None
    captured: list[str] = []
    deadline = time.monotonic() + 60
    while time.monotonic() < deadline:
        line = proc.stdout.readline() if proc.stdout else ""
        if line:
            captured.append(line.rstrip())
            print(f"[host] {line.rstrip()}")
            if line.startswith("WBPORT "):
                wbport = int(line.split()[1])
                break
        elif proc.poll() is not None:
            break
        else:
            time.sleep(0.05)
    if wbport is None:
        print("[accept] FAIL: geen WBPORT binnen 60s")
        print("\n".join(captured[-30:]))
        proc.kill()
        return 1
    print(f"[accept] WBPORT {wbport}")

    try:
        # Document → items via de échte bridge
        from core.whiteboard_bridge import document_to_items
        doc = _build_document()
        items = document_to_items(doc, include_answers=True)
        check("document_to_items levert items", len(items) > 10,
              f"{len(items)} items")
        kinds = {i.get("kind") for i in items}
        check("alleen bekende item-kinds",
              kinds <= {"text", "formula", "expressie", "function",
                        "segment", "circle", "triangle", "polygon",
                        "ellipse"}, str(sorted(kinds)))

        # Venster tonen → webapp-polling start (document.hidden-gate)
        st, _ = _http(wbport, "/__wb_show", method="POST")
        check("/__wb_show geaccepteerd", st in (200, 204), f"HTTP {st}")
        time.sleep(2.0)  # boot + eerste poll-cyclus

        # Items injecteren via hetzelfde pad als open_whiteboard
        st, _ = _http(wbport, "/__wb_insert", method="POST",
                      payload=items)
        check("/__wb_insert geaccepteerd", st in (200, 204),
              f"HTTP {st}")

        # Wachten tot de webapp de queue drained (poll ~800ms)
        drained = False
        for _ in range(20):
            time.sleep(0.5)
            st, body = _http(wbport, "/__wb_pending")
            if st == 200:
                try:
                    if json.loads(body) == []:
                        drained = True
                        break
                except Exception:
                    pass
        check("webapp drained /__wb_pending", drained,
              "queue leeg = insertExternal gedraind")

        # Read-back: webapp rapporteert docstate
        state = None
        for _ in range(10):
            st, body = _http(wbport, "/__wb_state")
            if st == 200:
                try:
                    state = json.loads(body)
                    break
                except Exception:
                    pass
            time.sleep(0.5)
        check("/__wb_state read-back", state is not None,
              json.dumps(state, ensure_ascii=False)[:160]
              if state else "geen state")
    finally:
        st, _ = _http(wbport, "/__wb_shutdown", method="POST")
        print(f"[accept] /__wb_shutdown -> {st}")
        try:
            rc = proc.wait(timeout=30)
            graceful = rc == 0
        except subprocess.TimeoutExpired:
            proc.kill()
            rc = proc.wait()
            graceful = False
        time.sleep(1.0)
        orphan = proc.poll() is None
        check("graceful shutdown", graceful and not orphan,
              f"rc={rc} orphan={orphan}")

    print(f"[accept] {'PASS' if ok else 'FAIL'}")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
