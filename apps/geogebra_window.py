"""GeoGebra Studio host-proces — pywebview-venster + static server + file-IPC.

Zelfde patroon als apps.whiteboard_window: pywebview eist de GUI-loop op
de main thread, dus GeoGebra Studio draait in een eigen proces dat door
apps.geogebra_studio wordt gespawned. De webapp (geogebra/) praat met
deze host via loopback-endpoints:

    GET  /__ggb_files          lijst opgeslagen constructies
    POST /__ggb_save           {name, data_b64, thumb_b64?} → .ggb opslaan
    POST /__ggb_open           {id} → {name, data_b64}
    POST /__ggb_delete         {id} → verwijderen
    POST /__ggb_autosave       {data_b64, thumb_b64?, name?} → laatste-state
    GET  /__ggb_autosave_state bestaat er een autosave?
    GET  /__ggb_autosave_load  autosave ophalen
    POST /__ggb_show           venster tonen/hergebruiken
    POST /__ggb_shutdown       graceful stop

Opslag: %LOCALAPPDATA%/MarwanaOS/geogebra/files/*.ggb (+ .png thumbs)
en autosave.gg b in dezelfde root. MARWANAOS_DATA_DIR wordt gehonoreerd
(test/sandbox).

De GeoGebra-engine zelf wordt van geogebra.org geladen (deployggb.js);
MarwanaOS bundle't GEEN GeoGebra-code (licentie: non-commercial via de
officiële servers is toegestaan; distributie is een apart juridisch
traject — zie docs/geogebra/LICENSING.md).

Dev:    python -m apps.geogebra_window [port]
"""
from __future__ import annotations

import base64
import json
import os
import re
import sys
import threading
import time
import uuid
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path


def _repo_root() -> Path:
    return Path(__file__).resolve().parents[1]


def _web_root() -> Path:
    p = _repo_root() / "geogebra"
    if p.is_dir():
        return p
    meipass = getattr(sys, "_MEIPASS", None)
    if meipass:
        q = Path(meipass) / "geogebra"
        if q.is_dir():
            return q
    return p


def _data_root() -> Path:
    # Dezelfde systeemroot-safeguard als _data_dir() — anders splitst de
    # storage (ggb-bestanden hier, webview-data daar) bij een onveilige
    # MARWANAOS_DATA_DIR.
    base = _data_dir()
    p = base / "geogebra"
    try:
        (p / "files").mkdir(parents=True, exist_ok=True)
    except Exception:
        import tempfile
        p = Path(tempfile.gettempdir()) / "marwanaos-geogebra"
        (p / "files").mkdir(parents=True, exist_ok=True)
    return p


MAX_GGB = 32 * 1024 * 1024        # 32 MB base64-invoer is ruim voldoende
MAX_THUMB = 4 * 1024 * 1024
_ID_RE = re.compile(r"^[a-z0-9][a-z0-9-]{0,60}$")
_NAME_RE = re.compile(r"[^\w\-. ()\[\]éèëïöüÉÈËÏÖÜß]+", re.UNICODE)


def _safe_name(raw: str, fallback: str = "constructie") -> str:
    name = _NAME_RE.sub(" ", str(raw or "")).strip()[:120]
    if not name:
        name = fallback
    if not name.lower().endswith((".ggb", ".ggs")):
        name += ".ggb"
    return name


def _files_dir() -> Path:
    return _data_root() / "files"


def _autosave_path() -> Path:
    return _data_root() / "autosave.gg"


def _thumb_path(file_id: str) -> Path:
    return _files_dir() / f"{file_id}.png"


def _read_meta() -> dict:
    try:
        return json.loads((_data_root() / "meta.json").read_text("utf-8"))
    except Exception:
        return {}


def _write_meta(meta: dict) -> None:
    try:
        (_data_root() / "meta.json").write_text(
            json.dumps(meta, ensure_ascii=False, indent=1), "utf-8")
    except Exception:
        pass


def _list_files() -> list:
    meta = _read_meta()
    out = []
    for f in sorted(_files_dir().glob("*.ggb"),
                    key=lambda p: p.stat().st_mtime, reverse=True):
        fid = f.stem
        m = meta.get(fid, {})
        st = f.stat()
        out.append({
            "id": fid,
            "name": m.get("name") or f.name,
            "mtime": int(st.st_mtime),
            "size": st.st_size,
            "has_thumb": _thumb_path(fid).is_file(),
        })
    return out


def _decode_b64(b64: str, cap: int) -> bytes | None:
    if not isinstance(b64, str) or not b64:
        return None
    try:
        raw = base64.b64decode(b64, validate=True)
    except Exception:
        return None
    if len(raw) > cap or len(raw) < 16:
        return None
    return raw


def _save_ggb(name: str, data_b64: str, thumb_b64: str | None,
              file_id: str | None = None) -> dict:
    raw = _decode_b64(data_b64, MAX_GGB)
    if raw is None:
        return {"ok": False, "error": "invalid_data"}
    fid = file_id if file_id and _ID_RE.match(file_id) else None
    if fid is None or not (_files_dir() / f"{fid}.ggb").is_file():
        fid = uuid.uuid4().hex[:12]
    (_files_dir() / f"{fid}.ggb").write_bytes(raw)
    thumb = _decode_b64(thumb_b64 or "", MAX_THUMB) if thumb_b64 else None
    if thumb:
        try:
            _thumb_path(fid).write_bytes(thumb)
        except Exception:
            pass
    meta = _read_meta()
    meta[fid] = {"name": _safe_name(name), "saved": time.time()}
    _write_meta(meta)
    return {"ok": True, "id": fid, "name": meta[fid]["name"]}


def _open_ggb(fid: str) -> dict:
    if not fid or not _ID_RE.match(fid):
        return {"ok": False, "error": "bad_id"}
    f = _files_dir() / f"{fid}.ggb"
    if not f.is_file():
        return {"ok": False, "error": "not_found"}
    try:
        meta = _read_meta().get(fid, {})
        return {"ok": True, "id": fid,
                "name": meta.get("name") or f.name,
                "data_b64": base64.b64encode(f.read_bytes()).decode("ascii")}
    except Exception:
        return {"ok": False, "error": "read_failed"}


def _import_ggb(file_id: str, name: str, data_b64: str) -> dict:
    """WP-GEOGEBRA-03: herstel een .ggb uit een .mwbd-archief met
    behoud van de originele fileId. Atomair (tmp+rename); een bestaand
    bestand met dezelfde id wordt NIET overschreven — import is
    additief, conflicten rapporteren we."""
    if not file_id or not _ID_RE.match(file_id):
        return {"ok": False, "error": "bad_id"}
    target = _files_dir() / f"{file_id}.ggb"
    if target.is_file():
        return {"ok": True, "id": file_id, "exists": True}
    raw = _decode_b64(data_b64, MAX_GGB)
    if raw is None or len(raw) < 4 or raw[:4] != b"PK\x03\x04":
        return {"ok": False, "error": "invalid_ggb"}
    try:
        tmp = target.with_suffix(".ggb.tmp")
        tmp.write_bytes(raw)
        os.replace(tmp, target)
    except Exception:
        try:
            tmp.unlink(missing_ok=True)
        except Exception:
            pass
        return {"ok": False, "error": "write_failed"}
    meta = _read_meta()
    meta[file_id] = {"name": _safe_name(name) or file_id,
                     "saved": time.time(), "imported": True}
    _write_meta(meta)
    return {"ok": True, "id": file_id, "name": meta[file_id]["name"]}


def _delete_ggb(fid: str) -> dict:
    if not fid or not _ID_RE.match(fid):
        return {"ok": False, "error": "bad_id"}
    f = _files_dir() / f"{fid}.ggb"
    if f.is_file():
        try:
            f.unlink()
        except Exception:
            pass
    t = _thumb_path(fid)
    if t.is_file():
        try:
            t.unlink()
        except Exception:
            pass
    meta = _read_meta()
    if fid in meta:
        meta.pop(fid, None)
        _write_meta(meta)
    return {"ok": True}


def _write_autosave(data_b64: str, thumb_b64: str | None,
                    name: str | None) -> dict:
    raw = _decode_b64(data_b64, MAX_GGB)
    if raw is None:
        return {"ok": False, "error": "invalid_data"}
    p = _autosave_path()
    # Atomair: tmp + rename — een crash mid-write corruptte voorheen de
    # autosave (zelfde patroon als _import_ggb).
    tmp = p.with_name(p.name + ".tmp")
    try:
        tmp.write_bytes(raw)
        os.replace(tmp, p)
    except Exception:
        try:
            tmp.unlink(missing_ok=True)
        except Exception:
            pass
        return {"ok": False, "error": "write_failed"}
    thumb = _decode_b64(thumb_b64 or "", MAX_THUMB) if thumb_b64 else None
    tp = _data_root() / "autosave.png"
    if thumb:
        try:
            tp.write_bytes(thumb)
        except Exception:
            pass
    meta = _read_meta()
    meta["__autosave__"] = {"name": _safe_name(name or "", "autosave"),
                            "saved": time.time()}
    _write_meta(meta)
    return {"ok": True}


_win = None
_win_ready = threading.Event()
_shown_once = False
_win_shown = False   # WP-05A: eigen shown-state voor /__ggb_eval


def _force_foreground() -> None:
    """Zelfde Win32-foreground-truc als de whiteboard-host."""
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
            if "geogebra" in buf.value.lower():
                hits.append(hwnd)
            return True

        user32.EnumWindows(_cb, 0)
        if not hits:
            return
        hwnd = hits[0]
        user32.ShowWindow(hwnd, 9)
        user32.SetForegroundWindow(hwnd)
        swp = 0x0001 | 0x0002 | 0x0040
        try:
            user32.SetWindowPos(hwnd, -1, 0, 0, 0, 0, swp)
            time.sleep(0.6)
            user32.SetWindowPos(hwnd, -2, 0, 0, 0, 0, swp)
            user32.BringWindowToTop(hwnd)
            user32.SetForegroundWindow(hwnd)
        except Exception:
            pass
    except Exception:
        pass


class _Handler(SimpleHTTPRequestHandler):
    def __init__(self, *a, **k):
        super().__init__(*a, directory=str(_web_root()), **k)

    def log_message(self, *a, **k):
        pass

    def end_headers(self):
        # No-store: zoals de whiteboard-host — geen stale-module-mix.
        self.send_header("Cache-Control", "no-store")
        if self.path.split("?", 1)[0].endswith(".html"):
            self.send_header("Clear-Site-Data", '"cache"')
        super().end_headers()

    def _json(self, obj, code: int = 200):
        body = json.dumps(obj).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _body(self) -> dict:
        try:
            n = int(self.headers.get("Content-Length") or 0)
            if n > MAX_GGB + MAX_THUMB + 4096:
                return {}
            data = json.loads(self.rfile.read(n) or b"{}")
            return data if isinstance(data, dict) else {}
        except Exception:
            return {}

    def _host_allowed(self) -> bool:
        """Alleen échte localhost-clients op de /__ggb_*-API.

        Zonder deze check kan elke website via fetch/POST naar
        127.0.0.1:47833 CSRF-payloads sturen — o.a. /__ggb_eval voert
        willkeurige JS uit in de GeoGebra-pagina, waarna same-origin
        requests alle opgeslagen constructies kunnen lezen/schrappen.
        Browsers kunnen de Host-header niet forgen; DNS-rebinding stuurt
        het-domein gewoon mee → die weigeren we hier.
        """
        host = (self.headers.get("Host") or "").split(":", 1)[0].strip("[]").lower()
        return host in ("127.0.0.1", "localhost", "::1")

    def do_GET(self):
        if self.path.startswith("/__ggb_") and not self._host_allowed():
            return self._json({"ok": False, "error": "bad_host"}, 403)
        if self.path == "/__ggb_version":
            try:
                fp = max((int(f.stat().st_mtime * 1000)
                          for f in _web_root().rglob("*")
                          if f.is_file()), default=0)
            except Exception:
                fp = 0
            return self._json({"v": fp})
        if self.path.startswith("/__ggb_eval"):
            # Live-diagnostiek: eval JS in het webview (alleen localhost).
            # WP-05A: evaluate_js kan oneindig blokkeren terwijl de
            # renderer busy is (hidden venster + engine-load). Daarom:
            # worker-thread + harde timeout; een timeout is NOOIT een
            # succes-resultaat. states: no_window|empty_expr|timeout|
            # eval_error|ok — plus window_state (shown/hidden/unknown).
            from urllib.parse import urlparse, parse_qs
            qs = parse_qs(urlparse(self.path).query)
            expr = (qs.get("expr") or [""])[0][:8000]
            try:
                tout = float((qs.get("timeout") or ["15"])[0])
                tout = min(60.0, max(1.0, tout))
            except (TypeError, ValueError):
                tout = 15.0
            state = {"ok": False, "result": None, "state": "no_window"}
            try:
                state["window_state"] = "shown" if _win_shown else "hidden"
            except Exception:
                state["window_state"] = "unknown"
            if _win is None:
                return self._json(state)
            if not expr:
                state["state"] = "empty_expr"
                return self._json(state)
            result, st = _eval_js_bounded(expr, tout)
            state["state"] = st
            state["ok"] = st == "ok" and result is not None
            state["result"] = result
            return self._json(state)
        if self.path == "/__ggb_files":
            return self._json({"ok": True, "files": _list_files()})
        if self.path == "/__ggb_autosave_state":
            p = _autosave_path()
            meta = _read_meta().get("__autosave__", {})
            return self._json({"ok": True, "exists": p.is_file(),
                               "mtime": int(p.stat().st_mtime) if p.is_file() else 0,
                               "name": meta.get("name", "")})
        if self.path == "/__ggb_autosave_load":
            p = _autosave_path()
            if not p.is_file():
                return self._json({"ok": False, "error": "not_found"}, 404)
            try:
                meta = _read_meta().get("__autosave__", {})
                return self._json({"ok": True, "id": "__autosave__",
                                   "name": meta.get("name") or "autosave",
                                   "data_b64": base64.b64encode(
                                       p.read_bytes()).decode("ascii")})
            except Exception:
                return self._json({"ok": False, "error": "read_failed"}, 500)
        if self.path.startswith("/__ggb_thumb"):
            # WP-GEOGEBRA-02: PNG-thumbnail voor Whiteboard-previews.
            from urllib.parse import urlparse, parse_qs
            qs = parse_qs(urlparse(self.path).query)
            fid = (qs.get("id") or [""])[0]
            if fid == "__autosave__":
                p = _data_root() / "autosave.png"
            elif fid and _ID_RE.match(fid):
                p = _thumb_path(fid)
            else:
                p = None
            if p and p.is_file():
                try:
                    raw = p.read_bytes()
                except Exception:
                    raw = b""
                if raw:
                    self.send_response(200)
                    self.send_header("Content-Type", "image/png")
                    self.send_header("Content-Length", str(len(raw)))
                    self.end_headers()
                    self.wfile.write(raw)
                    return
            self.send_response(404)
            self.end_headers()
            return
        if self.path.startswith("/__ggb_download"):
            # WP-GEOGEBRA-03: rauwe .ggb-bytes voor .mwbd-export
            from urllib.parse import urlparse, parse_qs
            qs = parse_qs(urlparse(self.path).query)
            fid = (qs.get("id") or [""])[0]
            if not fid or not _ID_RE.match(fid):
                return self._json({"ok": False, "error": "bad_id"}, 400)
            f = _files_dir() / f"{fid}.ggb"
            if not f.is_file():
                return self._json({"ok": False, "error": "not_found"}, 404)
            try:
                raw = f.read_bytes()
            except Exception:
                return self._json({"ok": False, "error": "read_failed"}, 500)
            self.send_response(200)
            self.send_header("Content-Type", "application/octet-stream")
            self.send_header("Content-Length", str(len(raw)))
            self.send_header("X-GeoGebra-Id", fid)
            self.end_headers()
            self.wfile.write(raw)
            return
        return super().do_GET()

    def do_POST(self):
        global _shown_once
        if self.path.startswith("/__ggb_") and not self._host_allowed():
            return self._json({"ok": False, "error": "bad_host"}, 403)
        if self.path == "/__ggb_shutdown":
            def _do():
                try:
                    time.sleep(0.2)
                    if _win is not None:
                        _win.destroy()
                except Exception:
                    pass
            def _kill():
                # WP-05A: destroy() desde thread HTTP puede bloquear
                # (mismo hang que evaluate_js). Fallback INDEPENDIENTE:
                # si el proceso sigue vivo a los 5s, salida forzada.
                # Si destroy() funcionó, el proceso ya terminó antes.
                time.sleep(5)
                os._exit(0)
            threading.Thread(target=_do, daemon=True).start()
            threading.Thread(target=_kill, daemon=True).start()
            self.send_response(204)
            self.end_headers()
            return
        if self.path == "/__ggb_show":
            def _do():
                global _shown_once, _win_shown
                try:
                    _win_ready.wait(30)
                    _win.show()
                    _win_shown = True
                    if not _shown_once:
                        _win.maximize()
                        _shown_once = True
                    else:
                        _win.restore()
                    _force_foreground()
                except Exception:
                    pass
            threading.Thread(target=_do, daemon=True).start()
            self.send_response(204)
            self.end_headers()
            return
        if self.path == "/__ggb_save":
            d = self._body()
            res = _save_ggb(str(d.get("name") or ""),
                            str(d.get("data_b64") or ""),
                            d.get("thumb_b64") if isinstance(d.get("thumb_b64"), str) else None,
                            file_id=str(d.get("id") or "") or None)
            if res.get("ok"):
                _notify_whiteboard(res.get("id"), res.get("name"),
                                   d.get("thumb_b64"),
                                   str(d.get("prev_id") or "") or None)
            return self._json(res, 200 if res.get("ok") else 400)
        if self.path == "/__ggb_studio_open":
            # WP-GEOGEBRA-02: venster tonen; bij fileId de constructie
            # laden. aparte route zodat /__ggb_open (file-content)
            # onaangeroerd blijft.
            d = self._body()
            fid = str(d.get("fileId") or "")
            dock = d.get("dock") if isinstance(d.get("dock"), dict) else None
            def _do():
                global _win_shown
                try:
                    _win_ready.wait(30)
                    _win.show()
                    _win_shown = True
                    # WP-GEOGEBRA-03 live-modus: optionele docking next
                    # to the whiteboard window (screen coordinates).
                    if dock:
                        try:
                            dx, dy = int(dock.get("x") or 0), int(dock.get("y") or 0)
                            dw = min(4000, max(400, int(dock.get("w") or 0)))
                            dh = min(3000, max(300, int(dock.get("h") or 0)))
                            if dw and dh:
                                dx, dy, dw, dh = _clamp_dock(dx, dy, dw, dh)
                                _win.resize(dw, dh)
                                _win.move(dx, dy)
                        except Exception:
                            pass
                    if fid and _ID_RE.match(fid):
                        time.sleep(0.4)  # pagina moet ____ggbLoadFile hebben
                        try:
                            _win.evaluate_js(
                                f"window.__ggbLoadFile ? window.__ggbLoadFile({json.dumps(fid)}) : null")
                        except Exception:
                            pass
                    else:
                        try:
                            _win.evaluate_js(
                                "window.__ggbNewConstructie ? window.__ggbNewConstructie() : null")
                        except Exception:
                            pass
                    _force_foreground()
                except Exception:
                    pass
            threading.Thread(target=_do, daemon=True).start()
            return self._json({"ok": True})
        if self.path == "/__ggb_dock":
            # WP-GEOGEBRA-03: verplaats/herrangschik het Studio-venster
            # (live-modus). Selfde clamps als studio_open.dock.
            d = self._body()
            dock = d if isinstance(d, dict) else {}
            def _do_dock():
                global _win_shown
                try:
                    _win_ready.wait(30)
                    _win.show()
                    _win_shown = True
                    dx, dy = int(dock.get("x") or 0), int(dock.get("y") or 0)
                    dw = min(4000, max(400, int(dock.get("w") or 0)))
                    dh = min(3000, max(300, int(dock.get("h") or 0)))
                    if dw and dh:
                        dx, dy, dw, dh = _clamp_dock(dx, dy, dw, dh)
                        _win.resize(dw, dh)
                        _win.move(dx, dy)
                    _force_foreground()
                except Exception:
                    pass
            threading.Thread(target=_do_dock, daemon=True).start()
            return self._json({"ok": True})
        if self.path == "/__ggb_load":
            # WP-GEOGEBRA-02: Whiteboard vraagt de constructie te laden.
            # evaluate_js is — de webapp's __ggbLoadFile doet de
            # fetch+setBase64 zelf (zelfde-origin, geen payload-limiet).
            fid = str(self._body().get("id") or "")
            if not fid or not _ID_RE.match(fid):
                return self._json({"ok": False, "error": "bad_id"}, 400)
            try:
                # WP-05A: begrensd — evaluate_js kan anders oneindig
                # blokkeren (hidden venster tijdens engine-load).
                res, st = _eval_js_bounded(
                    f"window.__ggbLoadFile ? window.__ggbLoadFile({json.dumps(fid)}) : 'no-hook'",
                    15.0)
            except Exception:
                res, st = None, "eval_error"
            # eval_error/timeout zijn GEEN succes — check de state,
            # niet alleen de return-waarde (die dan "__eval_error__ .." is).
            return self._json({"ok": st == "ok" and res != "no-hook",
                               "queued": True})
        if self.path == "/__ggb_clone":
            # WP-GEOGEBRA-02: onafhankelijke kopie voor whiteboard-
            # duplicaten — pure byte-kopie, geen engine nodig.
            fid = str(self._body().get("fileId") or "")
            if not fid or not _ID_RE.match(fid):
                return self._json({"ok": False, "error": "bad_id"}, 400)
            src = _files_dir() / f"{fid}.ggb"
            if not src.is_file():
                return self._json({"ok": False, "error": "not_found"}, 404)
            meta = _read_meta().get(fid, {})
            try:
                raw = base64.b64encode(src.read_bytes()).decode("ascii")
                name = str(meta.get("name") or src.name)
                if not name.lower().endswith(".ggb"):
                    name += ".ggb"
                base = name[:-4]
                res = _save_ggb(f"{base} kopie.ggb", raw, None)
            except Exception:
                res = {"ok": False, "error": "clone_failed"}
            return self._json(res, 200 if res.get("ok") else 500)
        if self.path == "/__ggb_open":
            return self._json(_open_ggb(str(self._body().get("id") or "")))
        if self.path == "/__ggb_import":
            # WP-GEOGEBRA-03: .ggb uit .mwbd herstellen met fileId-behoud
            d = self._body()
            res = _import_ggb(str(d.get("fileId") or ""),
                              str(d.get("name") or ""),
                              str(d.get("data_b64") or ""))
            return self._json(res, 200 if res.get("ok") else 400)
        if self.path == "/__ggb_delete":
            return self._json(_delete_ggb(str(self._body().get("id") or "")))
        if self.path == "/__ggb_autosave":
            d = self._body()
            res = _write_autosave(str(d.get("data_b64") or ""),
                                  d.get("thumb_b64") if isinstance(d.get("thumb_b64"), str) else None,
                                  str(d.get("name") or "") or None)
            return self._json(res, 200 if res.get("ok") else 400)
        self.send_response(404)
        self.end_headers()


def _virtual_screen():
    """Virtuele desktop-bounds (multi-monitor, incl. negative origins)
    via Win32 GetSystemMetrics. None als niet-Windows/onnodig."""
    try:
        import ctypes
        u = ctypes.windll.user32
        x, y = u.GetSystemMetrics(76), u.GetSystemMetrics(77)   # XV/YVIRTUALSCREEN
        w, h = u.GetSystemMetrics(78), u.GetSystemMetrics(79)   # CX/CYVIRTUALSCREEN
        if w > 0 and h > 0:
            return x, y, w, h
    except Exception:
        pass
    return None


def _eval_js_bounded(expr: str, timeout: float):
    """WP-05A: evaluate_js kan oneindig blokkeren (hidden venster +
    renderer busy). Worker-thread + harde timeout. Retourneert
    (result, state) met state in ok|eval_error|timeout."""
    box = {}

    def _run():
        try:
            box["r"] = _win.evaluate_js(expr)
        except Exception as exc:
            box["e"] = str(exc)

    t = threading.Thread(target=_run, daemon=True)
    t.start()
    t.join(timeout)
    if t.is_alive():
        return None, "timeout"
    if "e" in box:
        return f"__eval_error__ {box['e']}", "eval_error"
    return box.get("r"), "ok"


def _clamp_dock(dx: int, dy: int, dw: int = 0, dh: int = 0):
    """Houd het dock-venster ten minste grotendeels binnen het zichtbare
    virtuele desktop — whiteboard op secundair/off-screen scherm de
    Studio buiten beeld te plaatsen. Voorheen clamped alleen de
    linkerbovenhoek: een 4000px-venster op een 1920-scherm hing voor
    ~55% buiten beeld. Nu ook de SIZE begrensd. Retourneert (x, y, w, h)."""
    vs = _virtual_screen()
    if not vs:
        return dx, dy, dw, dh
    vx, vy, vw, vh = vs
    if dw:
        dw = min(dw, max(320, vw - 40))
    if dh:
        dh = min(dh, max(240, vh - 40))
    dx = min(max(dx, vx), vx + vw - 120)
    dy = min(max(dy, vy), vy + vh - 120)
    return dx, dy, dw, dh


def _notify_whiteboard(file_id: str, name: str,
                       thumb_b64: str | None,
                       prev_id: str | None = None) -> None:
    """WP-GEOGEBRA-02: meld een geslaagde Opslaan aan de Whiteboard-host.

    De whiteboard-webapp entscheidet wat damit te doen (pending-insert
    of thumbnail-refresh). Fire-and-forget op een eigen thread — een
    onbereikbare whiteboard-host mag Opslaan nooit blokkeren.
    """
    port = int(os.environ.get("MARWANAOS_WB_PORT", "47832") or 47832)
    payload = {"fileId": file_id, "name": name or "",
               "thumb_b64": thumb_b64 if isinstance(thumb_b64, str) else None}
    if prev_id and _ID_RE.match(prev_id):
        payload["prevId"] = prev_id

    def _do():
        try:
            import urllib.request
            data = json.dumps(payload, ensure_ascii=False).encode()
            req = urllib.request.Request(
                f"http://127.0.0.1:{port}/__wb_geogebra_notify",
                data=data,
                headers={"Content-Type": "application/json"}, method="POST")
            urllib.request.urlopen(req, timeout=4).read()
        except Exception:
            pass

    threading.Thread(target=_do, daemon=True).start()


def _under_system_root(p: Path) -> bool:
    """True als p in een Windows-systeemroot ligt — msedgewebview2.exe
    is unpackaged en kan daar niet schrijven (MSIX-virtualisatie
    laat Python's mkdir wel slagen → Edge data-directory-dialog)."""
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
    """MARWANAOS_DATA_DIR met safeguard tegen systeemroot-paden."""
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
    base = _data_dir()
    p = base / "geogebra-webview"
    try:
        p.mkdir(parents=True, exist_ok=True)
    except Exception:
        import tempfile
        t = Path(tempfile.gettempdir())
        base2 = (Path.home() / "AppData" / "Local" / "MarwanaOS"
                 if _under_system_root(t) else t)
        p = base2 / "marwanaos-geogebra-webview"
        p.mkdir(parents=True, exist_ok=True)
    return str(p)


def main() -> None:
    import webview  # pywebview ontbreekt → exit zonder poort (parent-fallback)

    port = int(sys.argv[1]) if len(sys.argv) > 1 else 0
    if not port:
        # Voorkeurspoort voor stabiele origin (consistent met whiteboard).
        port = 47833
        try:
            # WP-04: geen SO_REUSEADDR — Windows staat anders een tweede
            # stille bind toe → twee GeoGebra-hosts met aparte storage
            # (cross-talk, verloren saves). Bind-fout → exit(2) → de
            # aanroeper (_geo_ensure) hergebruikt de bestaande host.
            class _ExclusiveServer(ThreadingHTTPServer):
                allow_reuse_address = False
            server = _ExclusiveServer(("127.0.0.1", port), _Handler)
        except OSError as exc:
            print(f"GGBERR foreseen-poort {port} bezet: {exc}",
                  file=sys.stderr, flush=True)
            sys.exit(2)
    else:
        server = ThreadingHTTPServer(("127.0.0.1", port), _Handler)
    port = server.server_address[1]
    print(f"GGBPORT {port}", flush=True)
    threading.Thread(target=server.serve_forever, daemon=True).start()

    global _win
    _win = webview.create_window(
        "GeoGebra Studio",
        f"http://127.0.0.1:{port}/index.html",
        width=1280, height=800,
        hidden=True,
        text_select=False,
    )

    def _mark_ready():
        try:
            _win.events.shown.wait(30)
        except Exception:
            pass
        _win_ready.set()
    threading.Thread(target=_mark_ready, daemon=True).start()

    def _autosave_on_close():
        """Laatste-kans opslaan: sync-export via evaluate_js.
        WP-05A: bounded — een hangende renderer (bv. sluiten tijdens
        engine-load) mag het sluiten niet oneindig blokkeren."""
        try:
            b64, st = _eval_js_bounded(
                "window.__ggbSyncExport ? window.__ggbSyncExport() : null",
                8.0)
            if st == "ok" and isinstance(b64, str) and b64:
                thumb, _st2 = _eval_js_bounded(
                    "window.__ggbSyncThumb ? window.__ggbSyncThumb() : null",
                    5.0)
                _write_autosave(b64, thumb if isinstance(thumb, str) else None,
                                "autosave")
        except Exception:
            pass
        return True  # sluit altijd door

    try:
        _win.events.closing += _autosave_on_close
    except Exception:
        pass

    def _parent_watchdog():
        ppid = os.getppid()
        while True:
            time.sleep(2)
            try:
                import psutil
                if not psutil.pid_exists(ppid):
                    os._exit(0)
            except ImportError:
                import ctypes
                h = ctypes.windll.kernel32.OpenProcess(0x1000, False, ppid)
                if not h:
                    os._exit(0)
                ctypes.windll.kernel32.CloseHandle(h)
            except Exception:
                pass

    threading.Thread(target=_parent_watchdog, daemon=True).start()

    webview.start(private_mode=False,
                  storage_path=_webview_storage())


if __name__ == "__main__":
    main()
