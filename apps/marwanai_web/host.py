"""MarwanAI web foundation host (R4a) — pywebview + loopback server.

Serves the design-system foundation page and exposes the Bridge Contract
v1 skeleton over ``window.pywebview.api``. Pattern proven in R2 spike and
identical in spirit to ``apps/whiteboard_window.py``: ephemeral
ThreadingHTTPServer on 127.0.0.1, whitelisted static + vendored MathLive
assets, ``private_mode=False``, isolated storage path.

Lifecycle: on window close the bridge cancels in-flight requests, the
HTTP server shuts down and the process exits normally — no os._exit.
"""
from __future__ import annotations

import json
import os
import re
import sys
import threading
import time
import urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

# STABLE-01: frozen builds — de webassets leven als PyInstaller-
# datas onder _MEIPASS (MarwanaOS.spec), niet naast __file__.
if getattr(sys, "frozen", False):
    _BASE = Path(getattr(sys, "_MEIPASS", "."))
    STATIC = _BASE / "apps" / "marwanai_web" / "static"
    VENDOR = _BASE / "whiteboard" / "app" / "vendor" / "mathlive"
    REPO = _BASE
    ROOT = _BASE / "apps" / "marwanai_web"
else:
    ROOT = Path(__file__).resolve().parent
    REPO = ROOT.parent.parent
    STATIC = ROOT / "static"
    VENDOR = REPO / "whiteboard" / "app" / "vendor" / "mathlive"
if str(REPO) not in sys.path:
    sys.path.insert(0, str(REPO))
WIN_TITLE = "MarwanAI"

VENDOR_FILES = {
    "mathlive.min.mjs",
    "mathlive-static.css",
    "mathlive-fonts.css",
}
VENDOR_FONT_RE = re.compile(r"^fonts/[A-Za-z0-9_.-]+\.woff2?$")
STATIC_TYPES = {
    "index.html": "text/html; charset=utf-8",
    "tokens.css": "text/css; charset=utf-8",
    "app.css": "text/css; charset=utf-8",
    "workspace.css": "text/css; charset=utf-8",
    "app.js": "text/javascript; charset=utf-8",
    "workspace.js": "text/javascript; charset=utf-8",
    "markdown.js": "text/javascript; charset=utf-8",
}


def _webview_storage() -> Path:
    base = Path(os.environ.get("LOCALAPPDATA")
                or Path.home() / "AppData" / "Local")
    p = base / "MarwanaOS" / "marwanai_webview"
    p.mkdir(parents=True, exist_ok=True)
    return p


def _safe_join(base: Path, rel: str) -> Path | None:
    try:
        p = (base / rel).resolve()
        p.relative_to(base.resolve())
        return p if p.is_file() else None
    except (ValueError, OSError):
        return None


def mock_ai_deps():
    """Deterministic provider-boundary fakes for --mock-ai selftests.

    Only the outermost seams are replaced (stream + routing decision +
    mode resolution + background title/chat calls); session storage,
    the bridge contract, markdown rendering and the event pipeline all
    run for real. No network, no Ollama, no cloud."""
    def fake_stream(model, history, message, cancel_event,
                    diagnostics, mode, **kwargs):
        diagnostics.setdefault("backend", "mock")
        text = ("Mock-antwoord op: " + str(message)[:80] +
                "\n\nMet formule: $x^2 + \\frac{1}{2}$")
        for i in range(0, len(text), 12):
            if cancel_event.is_set():
                return
            yield text[i:i + 12]

    def fake_plan_for_chat(*a, **kw):
        return None, False   # force the local path, no consent flow

    def fake_mode(name=None, models=None):
        return {"name": "Mock", "model": "mock-local",
                "available": True, "context_size": 8192,
                "temperature": 0.7}

    return {"ollama_chat_stream": fake_stream,
            "plan_for_chat": fake_plan_for_chat,
            "resolve_model_mode": fake_mode,
            "ollama_chat": lambda *a, **kw: "Mock titel",
            "remember_fact": lambda *a, **kw: True}


def _remote_mathstudio_open(tk_port: int):
    """R4f: the workspace runs in a child process, so Math Studio must
    be opened on the Tk main thread — POST the document to the parent
    IPC endpoint instead of touching Tk from this process."""
    def _open(document):
        import urllib.request as _u
        data = json.dumps({"document": document},
                          ensure_ascii=False).encode("utf-8")
        req = _u.Request(
            f"http://127.0.0.1:{tk_port}/__mwai_mathstudio", data=data,
            headers={"Content-Type": "application/json"}, method="POST")
        _u.urlopen(req, timeout=10).read()
    return _open


class WebHost:
    """js_api surface: mwai_call(envelope) / mwai_cancel(id).

    The frontend sends raw Bridge Contract v1 envelopes; validation,
    routing, errors and cancellation all live in bridge.Bridge — the
    host is a dumb transport adapter (frontend is never trusted)."""

    def __init__(self, mock_ai: bool = False, app=None):
        try:
            from .bridge import Bridge
        except ImportError:  # direct script invocation
            from apps.marwanai_web.bridge import Bridge
        self.bridge = Bridge(event_sink=self._emit_event)
        self._win = None
        self._app = app
        # R4d: native file picker for attachments (resolved lazily —
        # the window is bound after construction).
        self.bridge.set_file_picker(self._pick_files)
        # R4c: real chat pipeline behind chat.send — provider boundaries
        # stay inside core/*; the engine only orchestrates + emits events.
        try:
            try:
                from .chat_engine import ChatEngine
            except ImportError:
                from apps.marwanai_web.chat_engine import ChatEngine
            deps = mock_ai_deps() if mock_ai else None
            if deps is None:
                deps = {}
            # R4f subprocess mode: Math Studio lives on the Tk side.
            tk_port = os.environ.get("MARWANAI_TK_PORT")
            if tk_port and app is None:
                try:
                    deps["mathstudio_open"] = _remote_mathstudio_open(
                        int(tk_port))
                except Exception:
                    pass
            self.engine = ChatEngine(self.bridge, deps=deps or None,
                                     app=app)
            self.bridge.attach_engine(self.engine)
        except Exception:
            self.engine = None

    def bind_window(self, win):
        self._win = win

    def _pick_files(self):
        """Native multi-select dialog; returns list[str] paths or []."""
        import webview
        if self._win is None:
            return []
        try:
            result = self._win.create_file_dialog(
                webview.OPEN_DIALOG, allow_multiple=True,
                file_types=(("Ondersteunde bestanden",
                             "*.txt *.md *.py *.js *.ts *.json *.csv "
                             "*.xml *.html *.css *.sql *.sh *.ps1 "
                             "*.yaml *.yml *.toml *.ini *.log *.cfg "
                             "*.png *.jpg *.jpeg *.gif *.bmp *.webp "
                             "*.svg"),
                            ("Alle bestanden", "*.*")))
        except Exception:
            return []
        if not result:
            return []
        if isinstance(result, (str, bytes)):
            return [result]
        return [str(p) for p in result]

    # -- js_api ---------------------------------------------------------
    def mwai_call(self, envelope):
        return self.bridge.dispatch(envelope)

    def mwai_ping(self):
        return {"ok": True}

    # -- events (Python -> JS) -------------------------------------------
    def _emit_event(self, env: dict):
        try:
            if self._win:
                self._win.evaluate_js(
                    "window.MarwanAI && window.MarwanAI._onEvent && "
                    f"window.MarwanAI._onEvent({json.dumps(env)})")
        except Exception:
            pass

    # -- lifecycle --------------------------------------------------------
    def shutdown(self):
        self.bridge.cancel_all()
        engine = getattr(self, "engine", None)
        if engine is not None:
            try:
                engine.shutdown()
            except Exception:
                pass


def make_handler():
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *a, **k):
            pass

        def _send(self, code: int, body: bytes = b"",
                  ctype: str = "text/plain; charset=utf-8"):
            self.send_response(code)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            if body:
                self.wfile.write(body)

        def do_GET(self):
            u = urllib.parse.urlparse(self.path)
            path = u.path
            if path in ("/", "/index.html"):
                html = (STATIC / "index.html").read_text(encoding="utf-8")
                from core.webview_i18n import inject_webview_i18n
                html = inject_webview_i18n(
                    html, prefixes=("marwanai_f.", "marwanai_poc."))
                self._send(200, html.encode("utf-8"),
                           "text/html; charset=utf-8")
                return
            if path.startswith("/static/"):
                rel = path[len("/static/"):]
                if rel in STATIC_TYPES:
                    p = _safe_join(STATIC, rel)
                    if p:
                        self._send(200, p.read_bytes(), STATIC_TYPES[rel])
                        return
                self._send(404)
                return
            if path.startswith("/vendor/mathlive/"):
                rel = path[len("/vendor/mathlive/"):]
                ok = rel in VENDOR_FILES or bool(VENDOR_FONT_RE.match(rel))
                p = _safe_join(VENDOR, rel) if ok else None
                if p:
                    if rel.endswith(".css"):
                        ctype = "text/css; charset=utf-8"
                    elif rel.endswith(".mjs"):
                        ctype = "text/javascript; charset=utf-8"
                    elif rel.endswith(".woff2"):
                        ctype = "font/woff2"
                    else:
                        ctype = "application/octet-stream"
                    self._send(200, p.read_bytes(), ctype)
                    return
                self._send(404)
                return
            self._send(404)

        def do_POST(self):
            if self.path == "/__mwai_geometry":
                # Live werkgebied-update van de shell — zelfde contract
                # als /__wb_geometry in apps.whiteboard_window.
                try:
                    n = int(self.headers.get("Content-Length") or 0)
                    data = json.loads(self.rfile.read(n) or b"{}")
                    rect = (data.get("rect")
                            if isinstance(data, dict) else None)
                    ok = (isinstance(rect, list) and len(rect) == 4
                          and all(isinstance(v, int) for v in rect)
                          and rect[2] > 100 and rect[3] > 100)
                except Exception:
                    ok = False
                if ok:
                    _set_work_rect(rect)
                    threading.Thread(target=_apply_frame_with_retry,
                                     args=(8,), daemon=True).start()
                    self._send(204)
                else:
                    self._send(400)
                return
            if self.path == "/__mwai_fullscreen":
                # F11/⛶ vanuit de webapp: echte OS-fullscreen over álles
                # (zelfde contract als whiteboard's /__wb_fullscreen).
                threading.Thread(target=_toggle_os_fullscreen,
                                 daemon=True).start()
                self._send(204)
                return
            self._send(404)
    return Handler


def _report_handshake(win, port: int):
    """R4f subprocess handshake: announce the HTTP port immediately,
    then verify the js_api bridge is actually reachable inside the
    WebView2 page before declaring MWAIREADY. The parent launcher
    treats anything else as a failed startup -> Tk fallback."""
    print(f"MWAIPORT {port}", flush=True)

    def _probe():
        try:
            win.events.shown.wait(30)
        except Exception:
            pass
        deadline = time.time() + 30
        while time.time() < deadline:
            try:
                if win.evaluate_js(
                        "!!(window.pywebview && "
                        "window.pywebview.api && "
                        "typeof window.pywebview.api.mwai_call"
                        " === 'function')"):
                    print("MWAIREADY ok", flush=True)
                    return
            except Exception:
                pass
            time.sleep(0.4)
        print("MWAIREADY fail:bridge-timeout", flush=True)

    threading.Thread(target=_probe, daemon=True).start()


# --- Werkgebied-geometrie (WP-UNIFIED-APP-EXPERIENCE-02) -----------------
# Zelfde contract als apps.whiteboard_window: de shell geeft de exacte
# werkgebied-rect mee via MARWANA_WORK_RECT (spawn) of POST
# /__mwai_geometry (live). Toegepast met SetWindowPos in fysieke pixels;
# géén maximize() — dat overlapt de interne MarwanaOS-taakbalk.
_work_rect_lock = threading.Lock()
_work_rect = None  # (x, y, w, h) in fysieke pixels


def _parse_rect_env():
    raw = os.environ.get("MARWANA_WORK_RECT") or ""
    try:
        parts = [int(v) for v in raw.split(",")]
        if len(parts) == 4 and parts[2] > 100 and parts[3] > 100:
            return tuple(parts)
    except Exception:
        pass
    return None


def _set_work_rect(rect) -> None:
    global _work_rect
    with _work_rect_lock:
        _work_rect = tuple(int(v) for v in rect) if rect else None


def _current_work_rect():
    with _work_rect_lock:
        return _work_rect


def _apply_frame_once() -> bool:
    """Zet de eigen HWND op de werkgebied-rect (SetWindowPos, fysieke
    pixels). NOACTIVATE|NOZORDER: geen focus- of z-order-neveneffecten."""
    global _fs_on
    if _fs_on:
        # OS-fullscreen (F11): geometrie-pushes mogen nooit terugsnappen.
        return False
    rect = _current_work_rect()
    if not rect:
        return False
    hwnd = _own_hwnd()
    if not hwnd:
        return False
    try:
        import ctypes
        u32 = ctypes.windll.user32
        x, y, w, h = rect
        return bool(u32.SetWindowPos(hwnd, 0, x, y, w, h,
                                     0x0010 | 0x0004))
    except Exception:
        return False


def _apply_frame_with_retry(timeout: float = 10.0) -> bool:
    if _current_work_rect() is None:
        return False
    deadline = time.time() + timeout
    while time.time() < deadline:
        if _apply_frame_once():
            return True
        time.sleep(0.2)
    return False


def _apply_frame_from_env() -> None:
    if _parse_rect_env() is None:
        return
    _apply_frame_with_retry(60)


# --- OS-fullscreen (F11) — zelfde patroon als apps.whiteboard_window ---
_fs_on = False
_win_ref = None  # pywebview Window voor toggle_fullscreen()


def _monitor_rect(hwnd):
    """Volledige monitor-bounds (incl. taakbalken) van het scherm van hwnd."""
    try:
        import ctypes
        from ctypes import wintypes
        user32 = ctypes.windll.user32

        class MONITORINFO(ctypes.Structure):
            _fields_ = [
                ("cbSize", wintypes.DWORD),
                ("rcMonitor", wintypes.RECT),
                ("rcWork", wintypes.RECT),
                ("dwFlags", wintypes.DWORD),
            ]

        hmon = user32.MonitorFromWindow(hwnd, 2)  # MONITOR_DEFAULTTONEAREST
        if not hmon:
            return None
        mi = MONITORINFO()
        mi.cbSize = ctypes.sizeof(MONITORINFO)
        if not user32.GetMonitorInfoW(hmon, ctypes.byref(mi)):
            return None
        r = mi.rcMonitor
        return r.left, r.top, r.right - r.left, r.bottom - r.top
    except Exception:
        return None


def _toggle_os_fullscreen() -> None:
    """Echte fullscreen: dek de volledige monitor (incl. beide
    taakbalken). pywebview's toggle_fullscreen zet WindowState=Maximized
    — Windows begrenst dat tot het werkgebied, dus forceren we de
    Win32-rect naar de monitor en TOPMOST voor de animatieduur. Exit:
    NOTOPMOST + restore + herkrachting van de werkgebied-rect."""
    global _fs_on
    try:
        import ctypes
        user32 = ctypes.windll.user32
        hwnd = _own_hwnd()
        if hwnd is None:
            return
        if not _fs_on:
            if _win_ref is not None:
                _win_ref.toggle_fullscreen()
            time.sleep(0.3)  # borderless+maximize laten landen
            rect = _monitor_rect(hwnd)
            if rect:
                x, y, w, h = rect
                user32.SetWindowPos(hwnd, -1, x, y, w, h, 0x0040)
            _fs_on = True
        else:
            user32.SetWindowPos(hwnd, -2, 0, 0, 0, 0,
                                0x0001 | 0x0002 | 0x0040)
            _fs_on = False
            if _win_ref is not None:
                _win_ref.toggle_fullscreen()
            _apply_frame_with_retry(5)
    except Exception:
        pass


def _own_hwnd():
    """Eigen top-level HWND (pid-match + titel), óók als hij hidden is."""
    try:
        import ctypes
        user32 = ctypes.windll.user32
        pid = os.getpid()
        hits = []

        @ctypes.WINFUNCTYPE(ctypes.c_bool, ctypes.c_void_p, ctypes.c_void_p)
        def _cb(hwnd, _lp):
            wpid = ctypes.c_ulong(0)
            user32.GetWindowThreadProcessId(hwnd, ctypes.byref(wpid))
            # GEEN GetWindow(GW_OWNER)-filter: _apply_owner_once zet
            # GWLP_HWNDPARENT (=owner) op dit venster, waarna een
            # owner-check het voor élke latere call onvindbaar maakt —
            # frame-apply en de shown/maximize-pad bleven dan falen en
            # win.maximize() dekte de MarwanaOS-taakbalk. pid+titel is
            # binnen dit single-window proces al uniek.
            if wpid.value != pid:
                return True
            n = user32.GetWindowTextLengthW(hwnd)
            if not n:
                return True
            buf = ctypes.create_unicode_buffer(n + 1)
            user32.GetWindowTextW(hwnd, buf, n + 1)
            if buf.value == WIN_TITLE:
                hits.append(int(hwnd))
            return True

        user32.EnumWindows(_cb, 0)
        return hits[0] if hits else None
    except Exception:
        return None


def _apply_owner_once() -> bool:
    """Één ownership-poging: vind eigen HWND en zet GWLP_HWNDPARENT op
    de shell (MARWANA_OWNER_HWND). True bij succes."""
    try:
        owner = int(os.environ.get("MARWANA_OWNER_HWND") or 0)
        if not owner:
            return False
        hwnd = _own_hwnd()
        if not hwnd:
            return False
        import ctypes
        user32 = ctypes.windll.user32
        user32.SetWindowLongPtrW(hwnd, -8, owner)
        user32.SetWindowPos(hwnd, 0, 0, 0, 0, 0,
                            0x0001 | 0x0002 | 0x0010 | 0x0200)
        return True
    except Exception:
        return False


def _apply_owner_from_env() -> None:
    """Win32-ownership (GWLP_HWNDPARENT) op de MarwanaOS-shell-window —
    zelfde z-order-contract als register_window() voor Tk-app-vensters.
    De parent passed MARWANA_OWNER_HWND mee bij de spawn. De
    shown/maximize-pad doet nog een extra poging voor trage
    WebView2-realities."""
    try:
        if not int(os.environ.get("MARWANA_OWNER_HWND") or 0):
            return
        deadline = time.time() + 60
        while time.time() < deadline:
            if _apply_owner_once():
                return
            time.sleep(0.25)
    except Exception:
        pass


def open_marwanai_web(app=None, width: int = 1280,
                      height: int = 800, mock_ai: bool = False,
                      handshake_report: bool = False):
    """Open the workspace window. Returns the pywebview Window."""
    import webview
    host = WebHost(mock_ai=mock_ai, app=app)
    httpd = ThreadingHTTPServer(("127.0.0.1", 0), make_handler())
    port = httpd.server_address[1]
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    win = webview.create_window(
        WIN_TITLE, f"http://127.0.0.1:{port}/",
        width=width, height=height, js_api=host, text_select=True)
    host.bind_window(win)
    global _win_ref
    _win_ref = win
    threading.Thread(target=_apply_owner_from_env, daemon=True).start()
    _set_work_rect(_parse_rect_env())
    threading.Thread(target=_apply_frame_from_env, daemon=True).start()

    def _maximize_when_shown():
        # Exact werkgebied-rect als de shell die meegaf (onderrand op de
        # interne taakbalk); anders klassiek maximizen in het
        # Windows-werkgebied. Geen marquee-ander dan andere apps.
        try:
            win.events.shown.wait(30)
            if not _apply_frame_with_retry(5):
                win.maximize()
            _apply_owner_once()   # HWND bestaat hier zeker
        except Exception:
            pass

    threading.Thread(target=_maximize_when_shown, daemon=True).start()
    if handshake_report:
        _report_handshake(win, port)

    def _on_closed():
        host.shutdown()
        try:
            httpd.shutdown()
        except Exception:
            pass

    win.events.closed += _on_closed
    return win


def run_selftest(out_path: Path | None = None, mock_ai: bool = False):
    """One real-GUI cycle: open -> JS self-test -> close.

    ``mock_ai=True`` swaps provider boundaries for deterministic fakes
    (no Ollama/cloud needed); the bridge, sessions and rendering stay
    real."""
    import webview
    host = WebHost(mock_ai=mock_ai)
    httpd = ThreadingHTTPServer(("127.0.0.1", 0), make_handler())
    port = httpd.server_address[1]
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    win = webview.create_window(
        WIN_TITLE, f"http://127.0.0.1:{port}/",
        width=1280, height=800, js_api=host, text_select=True)
    host.bind_window(win)
    report = {"checks": {}, "console_errors": []}
    done = threading.Event()

    def _worker():
        try:
            for _ in range(150):
                try:
                    if win.evaluate_js(
                            "!!(window.pywebview && window.pywebview.api)"):
                        break
                except Exception:
                    pass
                time.sleep(0.1)
            win.evaluate_js(
                "window.__foundation_selftest && "
                "window.__foundation_selftest()")
            # R4d selftest does real chat round-trips + session-switch
            # waits — real Ollama can need minutes on cold model load.
            for _ in range(3600):
                raw = win.evaluate_js("window.__foundation_results || null")
                if raw:
                    data = (json.loads(raw) if isinstance(raw, str)
                            else raw)
                    report["checks"].update(
                        {f"js_{k}": v for k, v in data.items()})
                    break
                time.sleep(0.1)
            else:
                report["checks"]["js_suite"] = "FAIL:timeout"
        except Exception as exc:
            report["checks"]["driver"] = f"FAIL:{exc}"
        finally:
            done.set()
            try:
                win.destroy()
            except Exception:
                pass

    threading.Thread(target=_worker, daemon=True).start()
    # Watchdog must outlive the worker's own budget: bridge-ready wait
    # (~15s) + JS suite wait (360s) + margin. A 60s watchdog used to
    # kill healthy real-Ollama runs mid-suite (R4e finding).
    watchdog = threading.Timer(
        420, lambda: done.set() or _safe_destroy(win))
    watchdog.daemon = True   # must not hold the process open
    watchdog.start()
    webview.start(private_mode=False,
                  storage_path=str(_webview_storage()))
    watchdog.cancel()
    done.wait(2)
    if out_path:
        out_path.write_text(json.dumps(report, indent=2),
                            encoding="utf-8")
    print(json.dumps(report, indent=2))
    host.shutdown()
    httpd.shutdown()
    return report


def _safe_destroy(win):
    try:
        win.destroy()
    except Exception:
        pass


def main():
    if "--selftest" in sys.argv:
        out = ROOT / "foundation_selftest.json"
        run_selftest(out, mock_ai="--mock-ai" in sys.argv)
        return
    import webview
    host = WebHost()
    httpd = ThreadingHTTPServer(("127.0.0.1", 0), make_handler())
    port = httpd.server_address[1]
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    win = webview.create_window(
        WIN_TITLE, f"http://127.0.0.1:{port}/",
        width=1280, height=800, js_api=host, text_select=True)
    host.bind_window(win)
    win.events.closed += (lambda: (host.shutdown(), httpd.shutdown()))
    webview.start(private_mode=False,
                  storage_path=str(_webview_storage()))


def workspace_main():
    """R4f: entrypoint for the spawned workspace process
    (``python -m apps.marwanai_web.host --workspace`` or the frozen
    ``--marwanai-web`` route). Runs webview.start() on THIS process's
    main thread — pywebview cannot start on a worker thread — and
    reports MWAIPORT/MWAIREADY on stdout for the parent launcher."""
    # DPI-awareness VÓÓR pywebview (die zelf alleen system-aware zet):
    # de shell-rect via MARWANA_WORK_RECT/__mwai_geometry is in FYSIEKE
    # pixels; PER_MONITOR_AWARE_V2 geeft exact die eenheid, ook op
    # multi-DPI-monitoren. Inline ctypes — geen core-afhankelijkheid.
    try:
        import ctypes as _ct
        _u = _ct.WinDLL("user32")
        _u.SetProcessDpiAwarenessContext(_ct.c_void_p(-4))
    except Exception:
        pass
    import webview
    win = open_marwanai_web(handshake_report=True)
    # R4g acceptance driver — only active when MARWANAI_ACCEPT_OUT is
    # set in the environment; normal launches skip this entirely.
    try:
        try:
            from .accept_driver import maybe_start as _accept_start
        except ImportError:
            from apps.marwanai_web.accept_driver import (
                maybe_start as _accept_start)
        _accept_start(win)
    except Exception:
        pass
    webview.start(private_mode=False,
                  storage_path=str(_webview_storage()))


if __name__ == "__main__":
    if "--workspace" in sys.argv:
        workspace_main()
    else:
        main()
