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
    POST /__wb_geometry  {"rect":[x,y,w,h]} — exact werkgebied-rect
                        (fysieke px) van de shell; venster positioneert
                        zich daarop i.p.v. te maximaliseren

De webapp (whiteboard/app) pollt /__wb_pending elke ~800 ms en roept
App.insertExternal() aan — zo werken inserts ook als het venster al
open is, zonder evaluate_js over procesgrenzen.

Dev:    python -m apps.whiteboard_window [port]
Frozen: MarwanaOS-Whiteboard.exe (zie MarwanaOS-Whiteboard.spec)
"""
from __future__ import annotations

import base64
import functools
import json
import os
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.request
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
_version_cache = None  # (timestamp, body) voor /__wb_version
_win = None
_win_ready = threading.Event()
_shown_once = False


def _find_wb_hwnd():
    """HWND van het zichtbare whiteboard-venster (titel-match), of None."""
    try:
        import ctypes
        user32 = ctypes.windll.user32
        hits = []

        @ctypes.WINFUNCTYPE(ctypes.c_bool, ctypes.c_void_p, ctypes.c_void_p)
        def _cb(hwnd, _lp):
            if not user32.IsWindowVisible(hwnd):
                return True
            n = user32.GetWindowTextLengthW(hwnd)
            if not n:
                return True
            buf = ctypes.create_unicode_buffer(n + 1)
            user32.GetWindowTextW(hwnd, buf, n + 1)
            if "whiteboard" in buf.value.lower():
                hits.append(hwnd)
            return True

        user32.EnumWindows(_cb, 0)
        return hits[0] if hits else None
    except Exception:
        return None


def _own_hwnd():
    """Eigen top-level HWND (pid-match + titel), óók als hij hidden is —
    `_find_wb_hwnd` filtert op visible en vindt de warmup-window dus niet."""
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
            # frame-apply en de first-show bleven dan falen en de
            # maximize()-fallback dekte de MarwanaOS-taakbalk. pid+titel
            # is binnen dit single-window proces al uniek.
            if wpid.value != pid:
                return True
            n = user32.GetWindowTextLengthW(hwnd)
            if not n:
                return True
            buf = ctypes.create_unicode_buffer(n + 1)
            user32.GetWindowTextW(hwnd, buf, n + 1)
            if "whiteboard" in buf.value.lower():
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
    """Win32-ownership (GWLP_HWNDPARENT) op de MarwanaOS-shell-window.

    De parent passed MARWANA_OWNER_HWND mee bij de spawn; daarmee geldt
    voor dit venster dezelfde z-order-regel als voor Tk-app-vensters die
    register_window() krijgen: altijd boven het desktop, geen 'losse
    externe window'-indruk. No-op zonder env of HWND. De /__wb_show-pad
    doet nog een extra poging voor trage WebView2-realities."""
    try:
        if not int(os.environ.get("MARWANA_OWNER_HWND") or 0):
            return
        import time as _t
        deadline = _t.time() + 60
        while _t.time() < deadline:
            if _apply_owner_once():
                return
            _t.sleep(0.25)
    except Exception:
        pass


# --- Werkgebied-geometrie (WP-UNIFIED-APP-EXPERIENCE-02) -----------------
# De parent(shell) berekent de exacte rect van het MarwanaOS-werkgebied —
# monitor-werkgebied met de onderrand op de interne taakbalk — en geeft
# 'm mee via MARWANA_WORK_RECT (spawn) of POST /__wb_geometry (live).
# Toegepast met SetWindowPos in físico pixels; géén maximize(), want dat
# de interne taakbalk overlapt.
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
    pixels — DPI-onafhankelijk). NOACTIVATE|NOZORDER: geen focus- of
    z-order-neveneffecten. True bij succes."""
    global _fs_on
    if _fs_on:
        # OS-fullscreen (F11/⛶): een geometrie-push mag het venster
        # nooit terugsnappen naar het kleinere werkgebied.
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
    """Poll tot de HWND bestaat (WebView2 realiseert laat) en pas de
    rect dan toe. Wordt ook vanuit /__wb_show en /__wb_geometry gebruikt."""
    if _current_work_rect() is None:
        return False
    deadline = time.time() + timeout
    while time.time() < deadline:
        if _apply_frame_once():
            return True
        time.sleep(0.2)
    return False


def _apply_frame_from_env() -> None:
    """Startup-pad: env-rect-loving toepassen zodra de HWND bestaat."""
    if _parse_rect_env() is None:
        return
    _apply_frame_with_retry(60)


def _monitor_rect(hwnd):
    """Volledige monitor-bounds (incl. taskbar) van het scherm van hwnd."""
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


_fs_on = False


def _toggle_os_fullscreen() -> None:
    """Echte fullscreen: dek de volledige monitor (incl. taskbar).

    pywebview's toggle_fullscreen zet WindowState=Maximized, wat
    Windows begrenst tot het werkgebied — de taskbar blijft zichtbaar.
    Na de toggle forceren we de Win32-rect naar de volledige monitor
    en zetten het venster tijdelijk TOPMOST zodat de taskbar echt
    achter het bord verdwijnt. Exit: NOTOPMOST + pywebview-restore.
    """
    global _fs_on
    try:
        import ctypes
        user32 = ctypes.windll.user32
        hwnd = _find_wb_hwnd()
        if hwnd is None:
            return
        if not _fs_on:
            if _win is not None:
                _win.toggle_fullscreen()
            time.sleep(0.3)  # borderless+maximize laten landen
            rect = _monitor_rect(hwnd)
            if rect:
                x, y, w, h = rect
                user32.SetWindowPos(hwnd, -1, x, y, w, h, 0x0040)
            _fs_on = True
        else:
            # eerst uit topmost, dan pywebview's eigen restore
            user32.SetWindowPos(hwnd, -2, 0, 0, 0, 0,
                                0x0001 | 0x0002 | 0x0040)
            _fs_on = False
            if _win is not None:
                _win.toggle_fullscreen()
            # pywebview's restore keert terug naar de geometrie van
            # vóór de fullscreen-toggle (vaak de aanmaak-size) — dwing
            # direct de actuele werkgebied-rect af (WP-02/03).
            _apply_frame_with_retry(5)
    except Exception:
        pass


def _force_foreground() -> None:
    """Breng het whiteboard-venster naar voren op OS-niveau.

    pywebview's show()/restore() laten het venster soms achter het
   calling-venster achter of zonder taskbar-focus Endslaan; deze
    Win32-pass zoekt het venster bij titel en doet SW_RESTORE +
    SetForegroundWindow. Best-effort: faalt stil."""
    try:
        import ctypes
        user32 = ctypes.windll.user32
        hwnd = _find_wb_hwnd()
        if not hwnd:
            return
        user32.ShowWindow(hwnd, 9)      # SW_RESTORE
        user32.SetForegroundWindow(hwnd)
        # SetForegroundWindow mag falen als ons proces de foreground
        # niet bezit; AttachThreadInput-truc om het toch af te dwingen.
        fg = user32.GetForegroundWindow()
        if fg and fg != hwnd:
            cur = ctypes.windll.kernel32.GetCurrentThreadId()
            ft = user32.GetWindowThreadProcessId(fg, None)
            if ft and ft != cur:
                user32.AttachThreadInput(cur, ft, True)
                user32.SetForegroundWindow(hwnd)
                user32.BringWindowToTop(hwnd)
                user32.AttachThreadInput(cur, ft, False)
        # FG-lock blijft voor HTTP-threads gelden → TOPMOST-flash:
        # even boven álles (incl. taskbar vensters) paints het venster
        # zichtbaar, daarna normale z-order. Werkt uit élke thread.
        swp = 0x0001 | 0x0002 | 0x0040  # NOSIZE|NOMOVE|SHOWWINDOW
        try:
            user32.SetWindowPos(hwnd, -1, 0, 0, 0, 0, swp)   # TOPMOST
            time.sleep(0.6)
            user32.SetWindowPos(hwnd, -2, 0, 0, 0, 0, swp)   # NOTOPMOST
            user32.BringWindowToTop(hwnd)
            user32.SetForegroundWindow(hwnd)
        except Exception:
            pass
    except Exception:
        pass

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

# WP-Connected-4 — document-open delivery. /__wb_open_doc queues a
# {"__wb_doc__": …} envelope on the SAME pending queue (ordering
# preserved); the webapp drains it via openSharedDocument() and
# reports back to /__wb_doc_result — analoog aan het lescontract.
_doc_rids: dict = {}
_doc_rids_lock = threading.Lock()
_doc_results: dict = {}
_doc_results_lock = threading.Lock()

MAX_DOC_PAYLOAD = 8 * 1024 * 1024   # 8 MB — wb-documenten met pagina's

# Math Studio Fase 2.2 — /app/formula.html post het
# openFormulaEditor-resultaat met request_id hiernaartoe; Python
# pollt GET /__wb_formula_result?request_id=… (request-specifiek,
# analoog aan het /__wb_lesson_result-contract).
_formula_results: dict = {}
_formula_results_lock = threading.Lock()

MAX_LESSON_PAYLOAD = 2 * 1024 * 1024   # 2 MB
MAX_STATE_REPORT = 64 * 1024
MAX_SHARE_PAYLOAD = 40 * 1024 * 1024   # 40 MB — canonieke docs ≤25 MiB + base64


def wb_share_dispatch(data: dict) -> dict:
    """WP-SHARE-02: dispatch voor POST /__wb_share vanuit de webapp.

    Acties: status | publish | list | revoke_link | archive | save_live.
    Loopt op een HTTP-workerthread (nooit de GUI-thread). Geeft altijd
    een JSON-compatibel dict terug: {ok, code, message, data}.
    """
    action = data.get("action") if isinstance(data, dict) else None
    try:
        from core.connected.share import share_service
    except Exception as exc:  # frozen exe zonder core → nette fout
        return {"ok": False, "code": "unavailable",
                "message": f"Share niet beschikbaar: {exc}", "data": None}

    def res(r):
        return {"ok": bool(r.ok), "code": r.code or "",
                "message": r.message or "", "data": r.data,
                "offline": bool(getattr(r, "offline", False))}

    try:
        if action == "status":
            return {"ok": True, "code": "", "message": "",
                    "data": {"signed_in": share_service.is_available()},
                    "offline": False}
        if action == "config":
            # WP-SHARE-07: publieke basis-URL voor de 'early link'.
            return res(share_service.share_config())
        if action == "publish":
            import base64
            raw = base64.b64decode(str(data.get("content_b64") or ""))
            return res(share_service.publish_document(
                raw, data.get("title"), str(data.get("mode") or ""),
                client_token=data.get("doc_token") or None,
                link_token=data.get("link_token") or None))
        if action == "check_public":
            # WP-SHARE-07: beschikbaarheidscheck van de echte
            # publieke share-URL (website). Geen auth, geen body; alleen
            # http-status terug — tokens nooit in messages/logs.
            return _check_public_url(str(data.get("url") or ""))
        if action == "list":
            return res(share_service.list_publications())
        if action == "revoke_link":
            return res(share_service.revoke_link(
                str(data.get("doc_id") or ""),
                str(data.get("link_id") or "")))
        if action == "archive":
            return res(share_service.archive_document(
                str(data.get("doc_id") or "")))
        if action == "save_live":
            import base64
            raw = base64.b64decode(str(data.get("content_b64") or ""))
            return res(share_service.save_content(
                str(data.get("doc_id") or ""), raw,
                int(data.get("base_version") or 0)))
        if action == "open":
            # "Publicatie openen" — alleen http(s), geen credentials of
            # javascript:-URL's; de webapp is trusted maar defensief.
            import webbrowser
            from urllib.parse import urlparse
            url = str(data.get("url") or "")
            pu = urlparse(url)
            if pu.scheme not in ("http", "https") or not pu.hostname:
                return {"ok": False, "code": "bad_url",
                        "message": "Ongeldige URL.", "data": None,
                        "offline": False}
            try:
                webbrowser.open(url)
            except Exception as exc:
                return {"ok": False, "code": "open_failed",
                        "message": str(exc), "data": None,
                        "offline": False}
            return {"ok": True, "code": "", "message": "",
                    "data": None, "offline": False}
        return {"ok": False, "code": "bad_action",
                "message": f"Onbekende share-actie: {action}",
                "data": None, "offline": False}
    except Exception as exc:
        return {"ok": False, "code": "error", "message": str(exc),
                "data": None, "offline": False}


def _check_public_url(url: str) -> dict:
    """WP-SHARE-07: HEAD/GET op de publieke share-URL via urllib.

    Voer alleen http(s) zonder credentials toe; timeout ~8s. Geeft
    {ok, reachable, http_status} terug — de URL (met token) komt
    nooit in het antwoord of in logs terecht.
    """
    from urllib.parse import urlparse
    pu = urlparse(url)
    host = (pu.hostname or "").lower()
    if pu.scheme != "https" or not host or pu.username or pu.password:
        # http alleen voor localhost-dev toegestaan
        if not (pu.scheme == "http" and host in ("127.0.0.1", "localhost")):
            return {"ok": False, "code": "bad_url",
                    "message": "Ongeldige URL.", "data": None,
                    "offline": False}
    import urllib.request
    import urllib.error
    req = urllib.request.Request(url, method="GET",
                                 headers={"User-Agent": "MarwanaOS-Share/1"})
    try:
        with urllib.request.urlopen(req, timeout=8) as resp:
            return {"ok": True, "code": "", "message": "",
                    "data": {"reachable": True,
                             "http_status": resp.status},
                    "offline": False}
    except urllib.error.HTTPError as e:
        # HTTP-fout is nog steeds 'reachable' — de server antwoordde;
        # 404/503 etc. bepaalt de aanroeper via http_status.
        return {"ok": True, "code": "", "message": "",
                "data": {"reachable": True,
                         "http_status": e.code},
                "offline": False}
    except Exception:
        return {"ok": True, "code": "", "message": "",
                "data": {"reachable": False, "http_status": 0},
                "offline": True}


# WP-MARWANAOS-GEOGEBRA-02 — GeoGebra-brug.
# /__wb_geogebra_notify: GeoGebra Studio meld een geslaagde Opslaan;
# wordt als {__geogebra__}-item op de pending-queue gezet.
# /__wb_geogebra/<actie>: proxy naar de GeoGebra-host (eigen proces op
# poort 47833), die hier lazily spawned wordt — zelfde patroon als de
# whiteboard-host zelf. Zo heeft de webapp altijd een stable origin.
MAX_GEO_NOTIFY = 8 * 1024 * 1024
_geo_proc = None
_geo_port = None
_geo_lock = threading.Lock()


def _geo_host_cmd() -> list:
    if getattr(sys, "frozen", False):
        exe = Path(sys.executable).with_name("MarwanaOS-Geogebra.exe")
        return [str(exe)]
    return [sys.executable, "-m", "apps.geogebra_window"]


def _geo_alive(port: int | None) -> bool:
    if not port:
        return False
    try:
        with urllib.request.urlopen(
                f"http://127.0.0.1:{port}/__ggb_version", timeout=2) as r:
            return r.status == 200
    except Exception:
        return False


def _geo_read_port(proc, timeout: float = 15.0) -> int | None:
    result = {}

    def _reader():
        try:
            for line in proc.stdout:
                line = line.strip()
                if line.startswith("GGBPORT "):
                    result["port"] = int(line.split()[1])
                    return
        except Exception:
            pass

    t = threading.Thread(target=_reader, daemon=True)
    t.start()
    t.join(timeout)
    return result.get("port")


def _geo_ensure() -> int | None:
    """Start of hergebruik de GeoGebra-host; retourneert de poort."""
    global _geo_proc, _geo_port
    with _geo_lock:
        if _geo_proc is not None and _geo_proc.poll() is None \
                and _geo_alive(_geo_port):
            return _geo_port
        # al draaiende host (vorige sessie) op de voorkeurspoort?
        if _geo_alive(47833):
            _geo_proc, _geo_port = None, 47833
            return 47833
        _geo_proc, _geo_port = None, None
    try:
        proc = subprocess.Popen(
            _geo_host_cmd(), stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL, text=True,
            cwd=str(Path(__file__).resolve().parents[1]))
    except Exception:
        return None
    port = _geo_read_port(proc)
    if port is None:
        try:
            proc.kill()
        except Exception:
            pass
        return None
    with _geo_lock:
        _geo_proc, _geo_port = proc, port
    return port


def _geo_request(method: str, path: str, body: bytes | None = None,
                 ctype: str | None = None) -> tuple:
    """Proxy-call naar de GeoGebra-host → (status, content_type, bytes)."""
    port = _geo_ensure()
    if port is None:
        return 503, "application/json", b'{"ok":false,"error":"geogebra_host_onbereikbaar"}'
    try:
        req = urllib.request.Request(
            f"http://127.0.0.1:{port}{path}", data=body, method=method)
        if ctype:
            req.add_header("Content-Type", ctype)
        with urllib.request.urlopen(req, timeout=30) as r:
            return r.status, r.headers.get("Content-Type", ""), r.read()
    except urllib.error.HTTPError as e:
        try:
            return e.code, e.headers.get("Content-Type", ""), e.read()
        except Exception:
            return e.code, "", b""
    except Exception:
        return 502, "application/json", b'{"ok":false,"error":"geogebra_onbereikbaar"}'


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

    def end_headers(self):
        # No-store: de WebView2/browser-cache mag JS-modules van vóór
        # een fix blijven serveren. Een gemengde cache (nieuwe
        # index.js + oude palette.js) gaf een module-SyntaxError en
        # dus een volledig dode whiteboard-pagina.
        self.send_header("Cache-Control", "no-store")
        # Clear-Site-Data op HTML: no-store voorkomt NIEUWE cache-
        #.entries, maar een reeds gecachte oude module (van vóór
        # no-store) kan heuristic served blijven — precies de
        # "nieuwe main.js + oude config.js"-mix die we_live zag.
        # "cache" wist alleen de HTTP-cache, nooit localStorage.
        if self.path.split("?", 1)[0].endswith(".html"):
            self.send_header("Clear-Site-Data", '"cache"')
        super().end_headers()

    def do_GET(self):
        if self.path == "/__wb_version":
            # Fingerprint van de webapp-bestanden (mtime-max). De pagina
            # pollt dit endpoint; is de host nieuwer gaan dan was de
            # pagina bij warmup met oudere JS geladen → hij herlaadt
            # zichzelf. Zo zijn JS-fixes zichtbaar zónder herstart.
            global _version_cache
            now = time.time()
            if _version_cache and now - _version_cache[0] < 10:
                body = _version_cache[1]
            else:
                try:
                    root = _web_root()
                    fp = 0
                    for sub in ("app", "quickdraw"):
                        base = root / sub
                        if not base.is_dir():
                            continue
                        for f in base.rglob("*"):
                            if (f.is_file() and f.suffix.lower()
                                    in (".js", ".css", ".html")):
                                fp = max(fp, int(f.stat().st_mtime * 1000))
                    body = json.dumps({"v": fp}).encode()
                except Exception:
                    body = b'{"v":0}'
                _version_cache = (now, body)
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
            return
        if self.path == "/__wb_window_rect":
            # WP-GEOGEBRA-03 (live-modus): venstergeometrie in
            # schermcoördinaten zodat de GeoGebra-host zijn Studio
            # ernaast kan docken. pywebview's x/y/width/height zijn de
            # randposities van het native venster.
            rect = {"x": 0, "y": 0, "w": 0, "h": 0, "ok": False}
            if _win is not None:
                try:
                    rect = {"x": int(_win.x or 0), "y": int(_win.y or 0),
                            "w": int(_win.width or 0), "h": int(_win.height or 0),
                            "ok": True}
                except Exception:
                    pass
            body = json.dumps(rect).encode()
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
            return
        if self.path.startswith("/__wb_eval"):
            # Live-diagnostiek: evaluated een JS-expressie in het
            # webview en returned het resultaat. Voor debug/read-back
            # (bv. window.__wbProbe()). Alleen localhost-bereikbaar.
            from urllib.parse import urlparse, parse_qs
            qs = parse_qs(urlparse(self.path).query)
            expr = (qs.get("expr") or [""])[0][:8000]
            result = None
            if _win is not None and expr:
                try:
                    result = _win.evaluate_js(expr)
                except Exception as exc:
                    result = f"__eval_error__ {exc}"
            body = json.dumps({"ok": result is not None,
                               "result": result}).encode()
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
            return
        if self.path.startswith("/__wb_open_url"):
            # "Open in externe browser" voor ingesloten externe sites
            # (bv. MathDa). Strikte allowlist: alleen HTTPS op
            # mathda.com — de webapp kan hier niet willekeurige URL's of
            # lokale routeslaten openen.
            import webbrowser
            from urllib.parse import urlparse, parse_qs
            qs = parse_qs(urlparse(self.path).query)
            url = (qs.get("url") or [""])[0]
            host = (urlparse(url).hostname or "").lower()
            ok = (urlparse(url).scheme == "https"
                  and (host == "mathda.com" or host.endswith(".mathda.com")))
            if ok:
                try:
                    webbrowser.open(url)
                except Exception:
                    ok = False
            body = json.dumps({"ok": ok}).encode()
            self.send_response(200 if ok else 400)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
            return
        if self.path == "/__wb_info":
            # Owner-token (WP-REL-04a): identiteitsdict van deze host.
            # Read-only, localhost-only zoals de rest van /__wb_*.
            body = json.dumps(_host_info()).encode()
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
            return
        if self.path == "/__wb_animlib" or \
                self.path.startswith("/__wb_animlib?"):
            # ANIMATION_24D: standalone animatiebibliotheek —
            # read-only lijst; ?id=… levert de volledige spec voor
            # invoeging. Zelfde localhost-contract als de rest.
            from urllib.parse import urlparse, parse_qs
            qs = parse_qs(urlparse(self.path).query)
            eid = (qs.get("id") or [""])[0]
            try:
                from core import animation_library as alib
                if eid:
                    entry = alib.get(eid)
                    body = json.dumps(
                        {"ok": entry is not None,
                         "entry": entry}).encode()
                else:
                    items = alib.list_entries()
                    body = json.dumps(
                        {"ok": True, "items": items}).encode()
            except Exception as exc:
                body = json.dumps({"ok": False,
                                   "error": str(exc)}).encode()
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
            return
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
        if self.path.startswith("/__wb_doc_result"):
            from urllib.parse import urlparse, parse_qs
            qs = parse_qs(urlparse(self.path).query)
            rid = (qs.get("request_id") or [""])[0]
            with _doc_results_lock:
                res = _doc_results.get(rid)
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
        if self.path.startswith("/__wb_geogebra/"):
            # WP-GEOGEBRA-02: proxy naar de GeoGebra-host.
            # status|files|thumb?id=…  (GET)
            sub = self.path[len("/__wb_geogebra"):]
            if sub.startswith("/status"):
                port = _geo_ensure()
                body = json.dumps({"ok": port is not None,
                                   "running": port is not None,
                                   "port": port}).encode()
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)
                return
            # WP-04: whitelist — de proxy mag GEEN arbitraire __ggb_*
            # endpoints doorgeven (/eval zou JS-injectie in de Studio-
            # webview vanaf de whiteboard-origin mogelijk maken).
            gsub = "/" + sub.lstrip("/").split("?", 1)[0].split("/", 1)[-1]
            if gsub not in ("/files", "/thumb", "/download"):
                self.send_response(404)
                self.end_headers()
                return
            status, ctype, raw = _geo_request("GET", "/__ggb_" + sub[1:])
            self.send_response(status)
            self.send_header("Content-Type", ctype or "application/octet-stream")
            self.send_header("Content-Length", str(len(raw)))
            self.end_headers()
            self.wfile.write(raw)
            return
        clean_path = self.path.split("?", 1)[0]
        if clean_path.endswith(".html"):
            fs_path = Path(self.translate_path(clean_path))
            if fs_path.is_file():
                try:
                    from core.webview_i18n import inject_webview_i18n

                    html_text = fs_path.read_text(encoding="utf-8")
                    body = inject_webview_i18n(html_text, prefixes=("whiteboard.",)).encode("utf-8")
                    self.send_response(200)
                    self.send_header("Content-Type", "text/html; charset=utf-8")
                    self.send_header("Content-Length", str(len(body)))
                    self.end_headers()
                    self.wfile.write(body)
                    return
                except Exception:
                    pass
        return super().do_GET()

    def do_POST(self):
        global _shown_once
        if self.path == "/__wb_animlib":
            # ANIMATION_24E: beheer-acties op de bibliotheek —
            # {"action":"rename"|"delete", "id":…, "name":…}.
            # Alleen deze twee acties; de spec zelf is read-only
            # via GET (invoeging maakt een snapshot).
            try:
                n = int(self.headers.get("Content-Length") or 0)
                data = json.loads(self.rfile.read(n) or b"{}")
                from core import animation_library as alib
                action = data.get("action")
                eid = str(data.get("id") or "")
                if action == "rename":
                    entry = alib.rename(eid, str(data.get("name") or ""))
                    ok = entry is not None
                elif action == "delete":
                    ok = alib.delete(eid)
                else:
                    ok = False
                body = json.dumps({"ok": ok}).encode()
            except Exception as exc:
                body = json.dumps({"ok": False,
                                   "error": str(exc)}).encode()
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
            return
        if self.path == "/__wb_geometry":
            # Live werkgebied-update van de shell (rect wijzigde na
            # spawn, of warmup-host had geen env). Sla op en pas direct
            # toe — de HWND kan nog niet bestaan, dan retry't de helper.
            try:
                n = int(self.headers.get("Content-Length") or 0)
                data = json.loads(self.rfile.read(n) or b"{}")
                rect = data.get("rect") if isinstance(data, dict) else None
                ok = (isinstance(rect, list) and len(rect) == 4
                      and all(isinstance(v, int) for v in rect)
                      and rect[2] > 100 and rect[3] > 100)
            except Exception:
                ok = False
            if ok:
                _set_work_rect(rect)
                threading.Thread(target=_apply_frame_with_retry,
                                 args=(8,), daemon=True).start()
                self.send_response(204)
            else:
                self.send_response(400)
            self.end_headers()
            return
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
                global _shown_once, _fs_on
                try:
                    # 'shown'-event kan uitblijven voor hidden-vensters;
                    # wacht max 30s maar toon sowieso — de gate hier
                    # blokkeerde het venster eeuwig onzichtbaar.
                    _win_ready.wait(30)
                    # Self-heal: de pagina is bij warmup éénmalig
                    # geladen en wordt daarna nooit herladen. Was de
                    # webapp op dat moment kapot (bv. syntaxfout
                    # tijdens development) dan blijft het venster
                    # eeuwig dood. Check of de app echt bootte;
                    # zo niet → herlaad. evaluate_js faalt stil bij
                    # navigatie/mid-load → dan niet herladen.
                    try:
                        healthy = _win.evaluate_js(
                            "!!(window.__wb"
                            " && document.querySelector('#board'))")
                    except Exception:
                        healthy = True
                    # None = evaluatie niet mogelijk (mid-load e.d.)
                    # → niet herladen; alleen een expliciete
                    # 'app niet geboot' triggert de reload.
                    if healthy is False or healthy == "false":
                        try:
                            _win.evaluate_js("location.reload()")
                        except Exception:
                            pass
                    _win.show()
                    if not _shown_once:
                        # Open als regulier app-venster op het exacte
                        # MarwanaOS-werkgebied (onderrand op de interne
                        # taakbalk). Zonder rect: maximize in het
                        # Windows-werkgebied als fallback. Pas bij
                        # F11/⛶ (/__wb_fullscreen) échte fullscreen.
                        _shown_once = True
                        if not _apply_frame_with_retry(5):
                            _win.maximize()
                    else:
                        _win.restore()
                        # Herstel na minimaliseren/sleep: rect opnieuw
                        # afdwingen zodat het venster niet afdrijft.
                        _apply_frame_with_retry(3)
                    # Herstel-pad: zal een eventuele fullscreen/topmost
                    # state opruimen zodat het venster niet TOPMOST
                    # blijft hangen na een show-cycle.
                    if _fs_on:
                        try:
                            import ctypes as _ct
                            _u = _ct.windll.user32
                            _h = _find_wb_hwnd()
                            if _h:
                                _u.SetWindowPos(
                                    _h, -2, 0, 0, 0, 0,
                                    0x0001 | 0x0002 | 0x0040)
                        except Exception:
                            pass
                        _fs_on = False
                    # venster eindigt soms achter de opener of
                    # zonder taskbar-aandacht → force foreground
                    _force_foreground()
                    # Ownership tardief seguro: de poll-thread kan de
                    # HWND al voor zijn descript dat WebView2 tard is.
                    _apply_owner_once()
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
        if self.path == "/__wb_fullscreen":
            # F11/toolbar-knop → echte OS-fullscreen over álles, inkl.
            # taskbar (pywebview's maximize blijft in het werkgebied).
            def _do():
                _toggle_os_fullscreen()
            threading.Thread(target=_do, daemon=True).start()
            self.send_response(204)
            self.end_headers()
            return
        if self.path == "/__wb_save":
            # Bestands-export vanuit de webapp: WebView2 levert
            # anchor-downloads niet betrouwbaar af, dus de bytes komen
            # hier binnen en worden direct naar de Downloads-map
            # geschreven. Antwoord bevat het echte pad voor de toast.
            try:
                n = int(self.headers.get("Content-Length") or 0)
                if n > 96 * 1024 * 1024:
                    self.rfile.read(min(n, 96 * 1024 * 1024))
                    self.send_response(413)
                    self.end_headers()
                    return
                data = json.loads(self.rfile.read(n) or b"{}")
            except Exception:
                data = None
            name = data.get("name") if isinstance(data, dict) else None
            b64 = data.get("data") if isinstance(data, dict) else None
            ok = False
            path = ""
            if isinstance(name, str) and isinstance(b64, str) and b64:
                safe = "".join(
                    c for c in name if c.isalnum() or c in "._- ()")[:120]
                ext = Path(safe).suffix.lower()
                if ext not in (".pdf", ".mwbd", ".png", ".jpg", ".jpeg"):
                    self.send_response(400)
                    self.end_headers()
                    return
                try:
                    raw = base64.b64decode(b64)
                    outdir = Path.home() / "Downloads"
                    try:
                        outdir.mkdir(parents=True, exist_ok=True)
                    except Exception:
                        outdir = Path.home() / "Documents"
                        outdir.mkdir(parents=True, exist_ok=True)
                    target = outdir / safe
                    stem, suf = target.stem, target.suffix
                    i = 1
                    while target.exists():
                        target = outdir / f"{stem} ({i}){suf}"
                        i += 1
                    target.write_bytes(raw)
                    ok = True
                    path = str(target)
                except Exception:
                    ok = False
            body = json.dumps({"ok": ok, "path": path}).encode()
            self.send_response(200 if ok else 500)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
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
        if self.path == "/__wb_open_doc":
            # WP-Connected-4: queue a full-document open request. The
            # webapp validates the doc AGAIN before touching the store;
            # we only enforce envelope shape + size + idempotency.
            try:
                n = int(self.headers.get("Content-Length") or 0)
                if n > MAX_DOC_PAYLOAD:
                    _drain_oversize_body(self, n)
                    self.send_response(413)
                    self.end_headers()
                    return
                data = json.loads(self.rfile.read(n) or b"{}")
            except Exception:
                data = None
            rid = data.get("request_id") if isinstance(data, dict) else None
            doc = data.get("doc") if isinstance(data, dict) else None
            if not isinstance(rid, str) or not rid or len(rid) > 80                     or not isinstance(doc, dict):
                self.send_response(400)
                self.end_headers()
                return
            with _doc_rids_lock:
                dup = rid in _doc_rids
                if not dup:
                    _doc_rids[rid] = True
                    while len(_doc_rids) > 100:
                        _doc_rids.pop(next(iter(_doc_rids)))
            if not dup:
                with _pending_lock:
                    _pending.append({"__wb_doc__": True,
                                     "request_id": rid,
                                     "doc": doc})
            self.send_response(202)
            self.end_headers()
            return
        if self.path == "/__wb_doc_result":
            try:
                n = int(self.headers.get("Content-Length") or 0)
                if n > 64 * 1024:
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
            with _doc_results_lock:
                _doc_results[rid] = data
                while len(_doc_results) > 50:
                    _doc_results.pop(next(iter(_doc_results)))
            self.send_response(204)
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
        if self.path == "/__wb_geogebra_notify":
            # WP-GEOGEBRA-02: GeoGebra Studio meldt een geslaagde
            # Opslaan. Strikte envelope-validatie; de webapp beslist
            # (pending-insert of thumb-refresh).
            try:
                n = int(self.headers.get("Content-Length") or 0)
                if n > MAX_GEO_NOTIFY:
                    _drain_oversize_body(self, n, MAX_GEO_NOTIFY)
                    self.send_response(413)
                    self.end_headers()
                    return
                data = json.loads(self.rfile.read(n) or b"{}")
            except Exception:
                data = None
            fid = data.get("fileId") if isinstance(data, dict) else None
            if not isinstance(fid, str) or not fid or len(fid) > 80:
                self.send_response(400)
                self.end_headers()
                return
            item = {"__geogebra__": True, "fileId": fid,
                    "name": str(data.get("name") or "")[:200]}
            tb = data.get("thumb_b64")
            if isinstance(tb, str) and tb and len(tb) < 8 * 1024 * 1024:
                item["thumb_b64"] = tb
            with _pending_lock:
                _pending.append(item)
            self.send_response(204)
            self.end_headers()
            return
        if self.path.startswith("/__wb_geogebra/"):
            # WP-GEOGEBRA-02: POST-proxy (open|clone) met body doorvoer.
            sub = self.path[len("/__wb_geogebra"):]
            # WP-04: POST-whitelist — alleen de.acties die de webapp
            # nodig heeft; geen doorgeefluik naar bv. /__ggb_delete of
            # /__ggb_save metnandere payloads.
            gsub = "/" + sub.lstrip("/").split("?", 1)[0].split("/", 1)[-1]
            if gsub not in ("/open", "/clone", "/import"):
                self.send_response(404)
                self.end_headers()
                return
            # /open is een studio-actie (venster + optionele load), geen
            # file-content call — map expliciet.
            gpath = "/__ggb_studio_open" if sub == "/open" else "/__ggb_" + sub[1:]
            n = int(self.headers.get("Content-Length") or 0)
            if n > MAX_GEO_NOTIFY:
                _drain_oversize_body(self, n, MAX_GEO_NOTIFY)
                self.send_response(413)
                self.end_headers()
                return
            body = self.rfile.read(n) if n else None
            status, ctype, raw = _geo_request(
                "POST", gpath, body,
                "application/json" if body else None)
            self.send_response(status)
            self.send_header("Content-Type", ctype or "application/json")
            self.send_header("Content-Length", str(len(raw)))
            self.end_headers()
            self.wfile.write(raw)
            return
        if self.path == "/__wb_share":
            # WP-SHARE-02: publicatie-API voor de Delen-dialoog. SYNCHROON
            # — de HTTP-call kan seconden duren; de webapp await't.
            try:
                n = int(self.headers.get("Content-Length") or 0)
                if n > MAX_SHARE_PAYLOAD:
                    _drain_oversize_body(self, n)
                    self.send_response(413)
                    self.end_headers()
                    return
                data = json.loads(self.rfile.read(n) or b"{}")
            except Exception:
                data = None
            if not isinstance(data, dict):
                self.send_response(400)
                self.end_headers()
                return
            out = wb_share_dispatch(data)
            body = json.dumps(out).encode()
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
            return
        self.send_response(404)
        self.end_headers()


def _under_system_root(p: Path) -> bool:
    """True als p in een Windows-systeemroot ligt (Program Files,
    WindowsApps, SystemRoot). msedgewebview2.exe is unpackaged en
    kan daar NIET schrijven — Python's mkdir slaagt er wel door
    MSIX-virtualisatie, wat een 'Edge can't read and write to its
    data directory'-dialog geeft."""
    try:
        rp = p.resolve()
    except Exception:
        rp = p
    roots = []
    for key in ("SystemRoot", "ProgramFiles", "ProgramFiles(x86)",
                "ProgramW6432"):
        v = os.environ.get(key)
        if v:
            try:
                roots.append(Path(v).resolve())
            except Exception:
                pass
    for root in roots:
        try:
            rp.relative_to(root)
            return True
        except ValueError:
            pass
    return any(part.lower() == "windowsapps" for part in rp.parts)


def _data_dir() -> Path:
    """MARWANAOS_DATA_DIR met safeguard: een pad in een systeemroot
    is onbruikbaar als WebView2 user-data-dir → terugval op de
    standaard data-dir."""
    default = Path.home() / "AppData" / "Local" / "MarwanaOS"
    raw = os.environ.get("MARWANAOS_DATA_DIR")
    if raw:
        cand = Path(raw)
        if not _under_system_root(cand):
            return cand
        print(f"MARWANAOS_DATA_DIR geweigerd (systeemroot): {raw}",
              file=sys.stderr, flush=True)
    return default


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
    base = _data_dir()
    p = base / "whiteboard-webview"
    try:
        p.mkdir(parents=True, exist_ok=True)
    except Exception:
        import tempfile
        t = Path(tempfile.gettempdir())
        # tempdir kan zelf in een systeemroot liggen (Store-Python TMP)
        base2 = (Path.home() / "AppData" / "Local" / "MarwanaOS"
                 if _under_system_root(t) else t)
        p = base2 / "marwanaos-whiteboard-webview"
        p.mkdir(parents=True, exist_ok=True)
    return str(p)


# ---------- owner-token (WP-REL-04a) ----------
# De spawnende MarwanaOS valideert via GET /__wb_info of deze host nog
# bij haar proces en data-profiel hoort vóór hergebruik. pid+create_time
# identificeren dit proces (PID-reuse detectie); parent_pid+
# parent_create_time identificeren de eigenaar; data_dir_hash scheidt
# MARWANAOS_DATA_DIR-profielen. Geen paden of secrets in de output.

def _proc_create_time(pid: int):
    """Processtarttijd (epoch) via psutil; None bij failure."""
    try:
        import psutil
        return float(psutil.Process(int(pid)).create_time())
    except Exception:
        return None


def _dir_hash() -> str:
    """Korte hash van het actieve data-profiel (geen pad)."""
    import hashlib
    try:
        raw = os.path.normcase(str(_data_dir().resolve()))
    except Exception:
        raw = os.path.normcase(str(_data_dir()))
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()[:16]


_HOST_INFO_CACHE = None


def _host_info() -> dict:
    """Identiteit van deze host voor owner-token-validatie.

    MARWANA_PARENT_CT wordt door de parent bij spawn gezet (aanvulling
    op MARWANA_PARENT_PID uit de lifecycle-WP); zonder die env valt de
    parent_create_time terug op None en verifieert de client alleen
    pid-existentie.
    """
    global _HOST_INFO_CACHE
    if _HOST_INFO_CACHE is None:
        try:
            parent_pid = int(os.environ.get("MARWANA_PARENT_PID") or 0)
        except Exception:
            parent_pid = 0
        if not parent_pid:
            try:
                parent_pid = os.getppid()
            except Exception:
                parent_pid = 0
        try:
            parent_ct = float(os.environ.get("MARWANA_PARENT_CT") or 0) or None
        except Exception:
            parent_ct = None
        _HOST_INFO_CACHE = {
            "wb": 1,
            "pid": os.getpid(),
            "create_time": _proc_create_time(os.getpid()),
            "parent_pid": parent_pid or None,
            "parent_create_time": parent_ct,
            "data_dir_hash": _dir_hash(),
        }
    return _HOST_INFO_CACHE


def main() -> None:
    # DPI-awareness VÓÓR pywebview: pywebview zet alleen
    # SetProcessDPIAware (system-aware); de shell-rect die we via
    # MARWANA_WORK_RECT /__wb_geometry krijgen is in FYSIEKE pixels
    # (PER_MONITOR_AWARE_V2). Zelfde awareness ⇒ zelfde eenheid;
    # op multi-DPI-monitoren geen afrondingsfouten. Inline ctypes:
    # core.display_geometry is niet meebundeld in de frozen exe.
    try:
        import ctypes as _ct
        _u = _ct.WinDLL("user32")
        _u.SetProcessDpiAwarenessContext(_ct.c_void_p(-4))
    except Exception:
        pass
    # webview-import VOOR de server/WBPORT: als pywebview ontbreekt, exit
    # het proces zonder poort → de parent valt terug op de browser.
    import webview

    port = int(sys.argv[1]) if len(sys.argv) > 1 else 0
    if not port:
        # Voorkeurspoort: localStorage is origin-keyed op de poort —
        # een stabiele poort is vereist voor persist-over-herstart.
        # B-3/Optie-A: GEEN port-0-fallback in productie. Een host op een
        # willekeurige poort krijgt een andere origin → bestaande
        # documenten onzichtbaar (data intact, onbereikbaar). De parent
        # (apps.whiteboard._ensure_host) checkt de poort vooraf; dreigt
        # er toch een conflict dan exit deze host met een foutcode en
        # valt de parent terug op het zichtbare browser-pad.
        # Let op: apps.whiteboard is niet meebundeld in deze exe;
        # de constante wordt hier gedupliceerd (hou synchron met
        # apps/whiteboard.py:WB_PREFERRED_PORT).
        port = 47832
        try:
            # WP-04: allow_reuse_address=False — op Windows laat SO_REUSEADDR
            # een tweede bind op dezelfde poort SILENT slagen → requests
            # splitsen over twee hosts met verschillende storage (gevaarlijke
            # cross-talk). Faalt de bind, exit(2) → parent hergebruikt de
            # bestaande host correct.
            class _ExclusiveServer(ThreadingHTTPServer):
                allow_reuse_address = False
            server = _ExclusiveServer(("127.0.0.1", port), _Handler)
        except OSError as exc:
            print(f"WBERR foreseen-poort {port} bezet: {exc}",
                  file=sys.stderr, flush=True)
            sys.exit(2)
    else:
        # Expliciete poort = test-/diagnosticpad (wb_host_smoke,
        # wb_workload, wb_crash_recovery). Geen origin-eisen.
        server = ThreadingHTTPServer(("127.0.0.1", port), _Handler)
    port = server.server_address[1]
    # parent leest deze regel uit stdout om de URL te leren
    print(f"WBPORT {port}", flush=True)
    threading.Thread(target=server.serve_forever, daemon=True).start()

    # Verborgen venster aanmaken: WebView2 + pagina laden wordt dan bij
    # MarwanaOS-opstart (warmup) al gedaan; /__wb_show toont het instant.
    global _win
    # MARWANAOS_WB_PAGE: test/diagnostic-pad om een andere app-pagina te
    # laden (bv. /app/test/storage-bq2.html). Strikt gevalideerd —
    # alleen /app/*.html, geen padtraversal; default blijft index.html.
    page = os.environ.get("MARWANAOS_WB_PAGE", "/app/index.html")
    if not (page.startswith("/app/") and page.endswith(".html")
            and ".." not in page):
        page = "/app/index.html"
    _win = webview.create_window(
        "MarwanaOS Whiteboard",
        f"http://127.0.0.1:{port}{page}",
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
    threading.Thread(target=_apply_owner_from_env, daemon=True).start()
    _set_work_rect(_parse_rect_env())
    threading.Thread(target=_apply_frame_from_env, daemon=True).start()

    def _parent_watchdog():
        """Exit when the spawning MarwanaOS process is gone.

        The hidden warmup window means the host outlives every app run
        unless it notices its parent died — otherwise each launch leaves
        an orphaned MarwanaOS-Whiteboard.exe behind.
        """
        # MARWANA_PARENT_PID: de spawnende shell-expliciet meegegeven —
        # overleeft .venv/python-shim-lagen waarbij getppid() de shim
        # teruggeeft die even lang leeft als de interpreter zelf.
        try:
            ppid = int(os.environ.get("MARWANA_PARENT_PID") or 0)
        except Exception:
            ppid = 0
        if not ppid:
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
