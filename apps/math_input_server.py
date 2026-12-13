"""M6-6 — lokale MathLive-editorserver voor de MarwanAI-chat.

Klein, tijdelijk ``ThreadingHTTPServer`` op ``127.0.0.1:0`` dat:

- ``GET /``                      → de MathLive-editorpagina
- ``GET /vendor/mathlive/<file>``→ alleen whitelisted vendored assets
- ``GET /__math_init?sid=…``     → initiële LaTeX voor bewerken
- ``POST /__math_result``        → {sid, latex, display} → invoegen
- ``POST /__math_close``         → sessie netjes afsluiten

Beveiliging (browser-input is onbetrouwbaar):
- bind alleen 127.0.0.1, dynamische poort;
- strikte path-whitelist (geen directory traversal, geen arbitrary
  filesystem-toegang);
- POST-content-limiet + strikte JSON-validatie;
- ``sid`` moet overeenkomen met een actieve sessie;
- cleanup via idle-timeout + expliciete close + ``close()``.
"""
from __future__ import annotations

import json
import re
import secrets
import threading
import time
import urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
VENDOR_DIR = ROOT / "whiteboard" / "app" / "vendor" / "mathlive"
EDITOR_HTML = (Path(__file__).resolve().parent
               / "marwana_chat_parts" / "math_editor.html")

_MAX_POST = 256 * 1024          # 256 KiB — ruimschoots voor LaTeX
_MAX_LATEX = 20_000             # tekens
_IDLE_TIMEOUT = 30 * 60         # 30 min zonder POST → auto-close
_MAX_SESSIONS = 4               # concurrente editoren per chat

# Whitelist van bestanden onder /vendor/mathlive/ — exacte namen plus
# fonts/* (woff2/woff). Geen directory-listing, geen ../ escapades.
_VENDOR_FILES = {
    "mathlive.min.mjs",
    "mathlive-static.css",
    "mathlive-fonts.css",
}
# Fonts: alleen [A-Za-z0-9_-]+.woff2 direct onder fonts/ — naam-patroon
# verhindert traversal; geen directory-listing.

_CONTENT_TYPES = {
    ".html": "text/html; charset=utf-8",
    ".mjs": "text/javascript; charset=utf-8",
    ".css": "text/css; charset=utf-8",
    ".woff2": "font/woff2",
    ".woff": "font/woff",
}


def _safe_join(base: Path, rel: str) -> Path | None:
    """Resolve ``rel`` onder ``base``; None bij escapade/ongevalideerd."""
    try:
        p = (base / rel).resolve()
        if base.resolve() not in p.parents and p != base.resolve():
            return None
        return p
    except Exception:
        return None


class MathInputServer:
    """Één editor-sessie: html + vendor + result/close endpoints."""

    def __init__(self, initial_latex: str = ""):
        self.sid = secrets.token_hex(8)
        self.initial_latex = (initial_latex or "")[:_MAX_LATEX]
        self.port: int | None = None
        self._results: list[dict] = []
        self._results_lock = threading.Lock()
        self._closed = threading.Event()
        self._last_activity = time.monotonic()
        self._httpd: ThreadingHTTPServer | None = None
        self._thread: threading.Thread | None = None
        # vervang-bereik in de invoer (heropenen/bewerken)
        self.replace_range: tuple | None = None

    # ------------------------------------------------------------------
    def start(self) -> bool:
        """Bind + serve. False als de poort niet beschikbaar is."""
        if self._httpd is not None:
            return True
        server = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *a, **k):
                pass

            def _send(self, code: int, body: bytes = b"",
                      ctype: str = "text/plain; charset=utf-8"):
                try:
                    self.send_response(code)
                    self.send_header("Content-Type", ctype)
                    self.send_header("Content-Length", str(len(body)))
                    self.send_header("Cache-Control", "no-store")
                    self.end_headers()
                    if body:
                        self.wfile.write(body)
                except Exception:
                    pass

            def _sid_ok(self, sid: str) -> bool:
                return bool(sid) and secrets.compare_digest(sid, server.sid)

            # ------------------------------ GET -------------------------
            def do_GET(self):
                server._last_activity = time.monotonic()
                try:
                    parsed = urllib.parse.urlparse(self.path)
                except Exception:
                    self._send(400)
                    return
                path = parsed.path
                qs = urllib.parse.parse_qs(parsed.query)

                if path in ("/", "/index.html"):
                    try:
                        from core.i18n import tr
                        from core.webview_i18n import inject_webview_i18n

                        html_text = EDITOR_HTML.read_text(encoding="utf-8")
                        html_text = inject_webview_i18n(
                            html_text, prefixes=("math_editor.",)
                        )
                        html = html_text.encode("utf-8")
                    except Exception:
                        from core.i18n import tr

                        self._send(500, tr("math_editor.unavailable").encode("utf-8"))
                        return
                    self._send(200, html, "text/html; charset=utf-8")
                    return

                if path == "/__math_init":
                    sid = (qs.get("sid") or [""])[0]
                    if not self._sid_ok(sid):
                        self._send(403, b"onbekende sessie")
                        return
                    body = json.dumps(
                        {"latex": server.initial_latex}).encode()
                    self._send(200, body, "application/json")
                    return

                if path.startswith("/vendor/mathlive/"):
                    rel = path[len("/vendor/mathlive/"):]
                    name = rel.rsplit("/", 1)[-1]
                    if "/" in rel.strip("/") or ".." in rel:
                        self._send(403)
                        return
                    if name in _VENDOR_FILES:
                        f = _safe_join(VENDOR_DIR, name)
                    elif rel.startswith("fonts/") and re.fullmatch(
                            r"[A-Za-z0-9_\-]+\.woff2", name):
                        f = _safe_join(VENDOR_DIR, rel)
                    else:
                        self._send(404)
                        return
                    if f is None or not f.is_file():
                        self._send(404)
                        return
                    ctype = _CONTENT_TYPES.get(f.suffix.lower(),
                                                "application/octet-stream")
                    try:
                        self._send(200, f.read_bytes(), ctype)
                    except Exception:
                        self._send(500)
                    return

                self._send(404)

            # ------------------------------ POST ------------------------
            def do_POST(self):
                server._last_activity = time.monotonic()
                try:
                    parsed = urllib.parse.urlparse(self.path)
                except Exception:
                    self._send(400)
                    return
                path = parsed.path
                if path not in ("/__math_result", "/__math_close"):
                    self._send(404)
                    return
                try:
                    n = int(self.headers.get("Content-Length") or 0)
                except Exception:
                    n = 0
                if n <= 0 or n > _MAX_POST:
                    try:
                        self.rfile.read(min(max(n, 0), 8 * 1024 * 1024))
                    except Exception:
                        pass
                    self._send(413 if n > _MAX_POST else 400)
                    return
                try:
                    data = json.loads(self.rfile.read(n) or b"{}")
                except Exception:
                    data = None
                if not isinstance(data, dict):
                    self._send(400)
                    return
                sid = data.get("sid")
                if not isinstance(sid, str) or not self._sid_ok(sid):
                    self._send(403, b"onbekende sessie")
                    return

                if path == "/__math_close":
                    server._closed.set()
                    self._send(204)
                    return

                latex = data.get("latex")
                display = data.get("display", False)
                if not isinstance(latex, str) or not latex.strip() \
                        or len(latex) > _MAX_LATEX \
                        or not isinstance(display, bool):
                    self._send(400, b"ongeldige formule")
                    return
                # besturingstekens strippen; latex blijft verder vrij
                clean = "".join(
                    ch for ch in latex
                    if ch == "\n" or ch == "\t" or ord(ch) >= 32)
                with server._results_lock:
                    server._results.append(
                        {"latex": clean.strip(), "display": display})
                self._send(204)

        try:
            self._httpd = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
            self.port = self._httpd.server_address[1]
        except Exception:
            self._httpd = None
            self.port = None
            return False
        self._thread = threading.Thread(
            target=self._httpd.serve_forever,
            kwargs={"poll_interval": 0.2}, daemon=True)
        self._thread.start()
        return True

    # ------------------------------------------------------------------
    @property
    def url(self) -> str:
        return f"http://127.0.0.1:{self.port}/?sid={self.sid}"

    def poll(self) -> list[dict]:
        """Nog niet verwerkte resultaten ophalen (UI-thread veilig)."""
        with self._results_lock:
            out = list(self._results)
            self._results.clear()
        return out

    def is_closed(self) -> bool:
        return self._closed.is_set()

    def idle_expired(self) -> bool:
        return (time.monotonic() - self._last_activity) > _IDLE_TIMEOUT

    def close(self) -> None:
        self._closed.set()
        httpd = self._httpd
        if httpd is not None:
            try:
                httpd.shutdown()
            except Exception:
                pass
            try:
                httpd.server_close()
            except Exception:
                pass
            self._httpd = None


__all__ = ["MathInputServer", "build_math_snippet"]


def build_math_snippet(latex: str, display: bool = False) -> str:
    """LaTeX-bron → chat-token. Voorkomt dubbele delimiters: bron wordt
    ontdaan van een eventuele zelfde delimiter-wrap."""
    src = (latex or "").strip()
    if display:
        if src.startswith("$$") and src.endswith("$$") and len(src) > 4:
            src = src[2:-2].strip()
        elif src.startswith("\\[") and src.endswith("\\]") and len(src) > 4:
            src = src[2:-2].strip()
        return f"$${src}$$"
    if src.startswith("$") and src.endswith("$") and len(src) > 2:
        src = src[1:-1].strip()
    elif src.startswith("\\(") and src.endswith("\\)") and len(src) > 4:
        src = src[2:-2].strip()
    return f"${src}$"


def extract_math_selection(text: str) -> str | None:
    """Selectie → LaTeX-bron als het een math-expressie is, anders None."""
    s = (text or "").strip()
    if not s:
        return None
    for open_d, close_d in (("$$", "$$"), ("\\[", "\\]"), ("\\(", "\\)"),
                            ("$", "$")):
        if s.startswith(open_d) and s.endswith(close_d) \
                and len(s) > len(open_d) + len(close_d):
            return s[len(open_d):-len(close_d)].strip() or None
    # kale latex-selectie (bijv. \frac{a}{b}) — alleen als het math-achtig is
    if ("\\" in s or "^" in s or "_" in s or "{" in s) and len(s) <= _MAX_LATEX:
        return s
    return None


class MathInputRegistry:
    """Beheert actieve editor-sessies voor één MarwanaChat."""

    def __init__(self):
        self._servers: list[MathInputServer] = []
        self._lock = threading.Lock()

    def open(self, initial_latex: str = "",
             replace_range: tuple | None = None) -> MathInputServer | None:
        with self._lock:
            # oudste sluit bij overflow
            while len(self._servers) >= _MAX_SESSIONS:
                old = self._servers.pop(0)
                try:
                    old.close()
                except Exception:
                    pass
            srv = MathInputServer(initial_latex)
            srv.replace_range = replace_range
            if not srv.start():
                return None
            self._servers.append(srv)
            return srv

    def poll_all(self) -> list[tuple[MathInputServer, dict]]:
        out = []
        with self._lock:
            servers = list(self._servers)
        for srv in servers:
            for res in srv.poll():
                out.append((srv, res))
        return out

    def sweep(self) -> list[MathInputServer]:
        """Gesloten/verlopen servers verwijderen en closen."""
        done = []
        with self._lock:
            keep = []
            for srv in self._servers:
                if srv.is_closed() or srv.idle_expired():
                    done.append(srv)
                else:
                    keep.append(srv)
            self._servers = keep
        for srv in done:
            try:
                srv.close()
            except Exception:
                pass
        return done

    def close_all(self) -> None:
        with self._lock:
            servers = list(self._servers)
            self._servers.clear()
        for srv in servers:
            try:
                srv.close()
            except Exception:
                pass


__all__ += ["MathInputRegistry", "extract_math_selection"]
