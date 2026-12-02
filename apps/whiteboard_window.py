"""Whiteboard-3.0 host-proces — pywebview-venster + static server + insert-IPC.

Draait op z'n EIGEN main thread (pywebview eist dat) en wordt gespawned
door apps.whiteboard.open_whiteboard(). De parent communiceert via twee
localhost-endpoints:

    POST /__wb_insert   JSON-array met neutrale items → queue
    GET  /__wb_pending  queue ophalen én legen (de webapp pollt dit)
    POST /__wb_lesson   lespayload {request_id, payload} → queue
                        (G4.7.4; webapp roept insertLesson() aan)
    POST /__wb_lesson_result  resultaat van insertLesson() → cache
    GET  /__wb_lesson_result?request_id=…  resultaat ophalen
    GET  /__wb_state    laatste door de webapp gepushte docstate
    POST /__wb_state_report  webapp → docstate (G4.7.4 read-back)

De webapp (whiteboard/app) pollt /__wb_pending elke ~800 ms en roept
App.insertExternal() aan — zo werken inserts ook als het venster al
open is, zonder evaluate_js over procesgrenzen.

Dev:    python -m apps.whiteboard_window [port]
Frozen: MarwanaOS-Whiteboard.exe (zie MarwanaOS-Whiteboard.spec)
"""
from __future__ import annotations

import functools
import json
import os
import sys
import threading
import time
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path


def _web_root() -> Path:
    p = Path(__file__).resolve().parents[1] / "whiteboard"
    if p.is_dir():
        return p
    meipass = getattr(sys, "_MEIPASS", None)
    if meipass:
        q = Path(meipass) / "whiteboard"
        if q.is_dir():
            return q
    return p


_pending: list = []
_pending_lock = threading.Lock()
_win = None
_win_ready = threading.Event()
_shown_once = False

# G4.7.4 — lesson delivery + read-back.
# /__wb_lesson queues a {"__lesson__": …} item on the SAME pending
# queue (ordering preserved); the webapp drains it via insertLesson()
# and reports back to /__wb_lesson_result. /__wb_state serves the
# last /__wb_state_report pushed by the webapp.
_lesson_results: dict = {}
_lesson_results_lock = threading.Lock()
_state_report: dict = {}
_state_report_lock = threading.Lock()
# Idempotency: een request_id mag maar één lesjob queued worden.
# Retry's van dezelfde call leveren 202 zonder double insert;
# het resultaat blijft via /__wb_lesson_result opvraagbaar.
_lesson_rids: dict = {}
_lesson_rids_lock = threading.Lock()

# Math Studio Fase 2.2 — /app/formula.html post het
# openFormulaEditor-resultaat met request_id hiernaartoe; Python
# pollt GET /__wb_formula_result?request_id=… (request-specifiek,
# analoog aan het /__wb_lesson_result-contract).
_formula_results: dict = {}
_formula_results_lock = threading.Lock()

MAX_LESSON_PAYLOAD = 2 * 1024 * 1024   # 2 MB
MAX_STATE_REPORT = 64 * 1024


def _drain_oversize_body(handler, n: int,
                         cap: int = 8 * 1024 * 1024) -> None:
    """Discard (bounded) bytes of an oversized request body before
    answering 413. Responding while the body is still in flight makes
    Windows abort the connection (RST on close with unread data), so
    the client sees a reset instead of the status code."""
    try:
        handler.rfile.read(min(max(n, 0), cap))
    except Exception:
        pass


class _Handler(SimpleHTTPRequestHandler):
    def __init__(self, *a, **k):
        super().__init__(*a, directory=str(_web_root()), **k)

    def log_message(self, *a, **k):  # stil
        pass

    def do_GET(self):
        if self.path == "/__wb_pending":
            with _pending_lock:
                items = _pending[:]
                _pending.clear()
            body = json.dumps(items).encode()
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
            return
        if self.path == "/__wb_state":
            with _state_report_lock:
                if not _state_report:
                    self.send_response(404)
                    self.end_headers()
                    return
                body = json.dumps(_state_report).encode()
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
            return
        if self.path.startswith("/__wb_lesson_result"):
            from urllib.parse import urlparse, parse_qs
            qs = parse_qs(urlparse(self.path).query)
            rid = (qs.get("request_id") or [""])[0]
            with _lesson_results_lock:
                res = _lesson_results.get(rid)
            if res is None:
                self.send_response(404)
                self.end_headers()
                return
            body = json.dumps(res).encode()
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
            return
        if self.path.startswith("/__wb_formula_result"):
            from urllib.parse import urlparse, parse_qs
            qs = parse_qs(urlparse(self.path).query)
            rid = (qs.get("request_id") or [""])[0]
            with _formula_results_lock:
                res = _formula_results.get(rid) if rid else None
            if res is None:
                self.send_response(404)
                self.end_headers()
                return
            body = json.dumps(res).encode()
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
            return
        return super().do_GET()

    def do_POST(self):
        global _shown_once
        if self.path == "/__wb_shutdown":
            # Graceful stop requested by the parent shell: close the
            # pywebview window so webview.start() returns and main()
            # exits cleanly. Respond first, then destroy off-thread.
            def _do():
                try:
                    time.sleep(0.2)
                    if _win is not None:
                        _win.destroy()
                except Exception:
                    pass
            threading.Thread(target=_do, daemon=True).start()
            self.send_response(204)
            self.end_headers()
            return
        if self.path == "/__wb_show":
            # Venster is hidden aangemaakt; parent vraagt 'open'.
            # show()/maximize() zijn thread-safe (WinForms Invoke).
            def _do():
                global _shown_once
                try:
                    if _win_ready.wait(30):
                        _win.show()
                        if not _shown_once:
                            _win.maximize()
                            _shown_once = True
                        else:
                            _win.restore()
                except Exception:
                    pass
            threading.Thread(target=_do, daemon=True).start()
            self.send_response(204)
            self.end_headers()
            return
        if self.path == "/__wb_insert":
            try:
                n = int(self.headers.get("Content-Length") or 0)
                items = json.loads(self.rfile.read(n) or b"[]")
            except Exception:
                items = []
            if isinstance(items, list):
                with _pending_lock:
                    _pending.extend(items)
            self.send_response(204)
            self.end_headers()
            return
        if self.path == "/__wb_lesson":
            # G4.7.4: queue a lesson payload for insertLesson() in the
            # webapp. Validation is structural only — the JS side
            # re-validates before touching the document model.
            try:
                n = int(self.headers.get("Content-Length") or 0)
                if n > MAX_LESSON_PAYLOAD:
                    _drain_oversize_body(self, n)
                    self.send_response(413)
                    self.end_headers()
                    return
                data = json.loads(self.rfile.read(n) or b"{}")
            except Exception:
                data = None
            rid = data.get("request_id") if isinstance(data, dict) else None
            payload = data.get("payload") if isinstance(data, dict) else None
            if not isinstance(rid, str) or not rid or len(rid) > 80 \
                    or not isinstance(payload, dict):
                self.send_response(400)
                self.end_headers()
                return
            with _lesson_rids_lock:
                dup = rid in _lesson_rids
                if not dup:
                    _lesson_rids[rid] = True
                    while len(_lesson_rids) > 200:
                        _lesson_rids.pop(next(iter(_lesson_rids)))
            if not dup:
                with _pending_lock:
                    _pending.append({"__lesson__": True,
                                     "request_id": rid,
                                     "payload": payload})
            self.send_response(202)
            self.end_headers()
            return
        if self.path == "/__wb_lesson_result":
            try:
                n = int(self.headers.get("Content-Length") or 0)
                if n > 256 * 1024:
                    _drain_oversize_body(self, n)
                    self.send_response(413)
                    self.end_headers()
                    return
                data = json.loads(self.rfile.read(n) or b"{}")
            except Exception:
                data = None
            rid = data.get("request_id") if isinstance(data, dict) else None
            if not isinstance(rid, str) or not rid or len(rid) > 80:
                self.send_response(400)
                self.end_headers()
                return
            with _lesson_results_lock:
                _lesson_results[rid] = data
                # keep the map bounded: drop oldest-ish entries
                while len(_lesson_results) > 50:
                    _lesson_results.pop(next(iter(_lesson_results)))
            self.send_response(204)
            self.end_headers()
            return
        if self.path == "/__wb_state_report":
            try:
                n = int(self.headers.get("Content-Length") or 0)
                if n > MAX_STATE_REPORT:
                    _drain_oversize_body(self, n)
                    self.send_response(413)
                    self.end_headers()
                    return
                data = json.loads(self.rfile.read(n) or b"{}")
            except Exception:
                data = None
            if isinstance(data, dict):
                with _state_report_lock:
                    _state_report.clear()
                    _state_report.update(data)
                    _state_report["_reported_at"] = time.time()
            self.send_response(204)
            self.end_headers()
            return
        if self.path == "/__wb_formula_result":
            try:
                n = int(self.headers.get("Content-Length") or 0)
                if n > 256 * 1024:
                    _drain_oversize_body(self, n)
                    self.send_response(413)
                    self.end_headers()
                    return
                data = json.loads(self.rfile.read(n) or b"{}")
            except Exception:
                data = None
            rid = data.get("request_id") if isinstance(data, dict) else None
            if not isinstance(rid, str) or not rid or len(rid) > 80:
                self.send_response(400)
                self.end_headers()
                return
            # structurele validatie: status is verplicht enum-achtig
            if not isinstance(data.get("ok"), bool):
                self.send_response(400)
                self.end_headers()
                return
            with _formula_results_lock:
                _formula_results[rid] = data
                while len(_formula_results) > 50:
                    _formula_results.pop(next(iter(_formula_results)))
            self.send_response(204)
            self.end_headers()
            return
        self.send_response(404)
        self.end_headers()


def _webview_storage() -> str:
    """Persistente WebView2 user-data map voor whiteboard-documenten.

    pywebview 6.x default private_mode=True → tempfile-UDF per
    proces → localStorage (en dus álle whiteboard-documenten)
    verdween bij elke herstart. private_mode=False + een stabiele
    storage_path herstelt de bedoelde persistentie (documenten
    leven in localStorage; zie docs/PERFORMANCE_OPTIMIZATION_PHASE_3).
    """
    # core.config is niet meebundeld in de frozen Whiteboard-exe;
    # MARWANAOS_DATA_DIR direct lezen dekt dev én frozen.
    base = Path(os.environ.get(
        "MARWANAOS_DATA_DIR",
        str(Path.home() / "AppData" / "Local" / "MarwanaOS")))
    p = base / "whiteboard-webview"
    try:
        p.mkdir(parents=True, exist_ok=True)
    except Exception:
        import tempfile
        p = Path(tempfile.gettempdir()) / "marwanaos-whiteboard-webview"
        p.mkdir(parents=True, exist_ok=True)
    return str(p)


def main() -> None:
    # webview-import VOOR de server/WBPORT: als pywebview ontbreekt, exit
    # het proces zonder poort → de parent valt terug op de browser.
    import webview

    port = int(sys.argv[1]) if len(sys.argv) > 1 else 0
    if not port:
        # Voorkeurspoort: localStorage is origin-keyed op de poort —
        # een stabiele poort is vereist voor persist-over-herstart.
        # Let op: apps.whiteboard is niet meebundeld in deze exe;
        # de constante wordt hier gedupliceerd (hou synchron met
        # apps/whiteboard.py:WB_PREFERRED_PORT).
        candidates = [47832, 0]
        server = None
        for p in candidates:
            try:
                server = ThreadingHTTPServer(("127.0.0.1", p), _Handler)
                break
            except OSError:
                continue
        if server is None:
            raise RuntimeError("geen whiteboard-poort beschikbaar")
    else:
        server = ThreadingHTTPServer(("127.0.0.1", port), _Handler)
    port = server.server_address[1]
    # parent leest deze regel uit stdout om de URL te leren
    print(f"WBPORT {port}", flush=True)
    threading.Thread(target=server.serve_forever, daemon=True).start()

    # Verborgen venster aanmaken: WebView2 + pagina laden wordt dan bij
    # MarwanaOS-opstart (warmup) al gedaan; /__wb_show toont het instant.
    global _win
    _win = webview.create_window(
        "MarwanaOS Whiteboard",
        f"http://127.0.0.1:{port}/app/index.html",
        width=1440, height=900,
        hidden=True,
        text_select=True,
    )

    def _mark_ready():
        try:
            _win.events.shown.wait(30)
        except Exception:
            pass
        _win_ready.set()
    threading.Thread(target=_mark_ready, daemon=True).start()

    def _parent_watchdog():
        """Exit when the spawning MarwanaOS process is gone.

        The hidden warmup window means the host outlives every app run
        unless it notices its parent died — otherwise each launch leaves
        an orphaned MarwanaOS-Whiteboard.exe behind.
        """
        ppid = os.getppid()
        while True:
            time.sleep(2)
            try:
                import psutil
                if not psutil.pid_exists(ppid):
                    os._exit(0)
            except ImportError:
                # psutil ontbreekt: val terug op OpenProcess-controle.
                import ctypes
                h = ctypes.windll.kernel32.OpenProcess(0x1000, False, ppid)
                if not h:
                    os._exit(0)
                ctypes.windll.kernel32.CloseHandle(h)
            except Exception:
                pass

    threading.Thread(target=_parent_watchdog, daemon=True).start()

    webview.start(private_mode=False,
                  storage_path=_webview_storage())  # blokkeert tot
    # het venster sluit → proces exited


if __name__ == "__main__":
    main()
