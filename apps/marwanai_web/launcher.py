"""R4f — controlled migration: WebView2 workspace as the default UI.

Parent-side startup state machine for the new MarwanAI interface.
The WebView2 workspace runs in a CHILD PROCESS (same pattern as the
Whiteboard host): pywebview requires webview.start() on the process's
main thread, which the Tkinter shell already owns — an in-process
start was verified to fail with "Main window failed to start".

State machine::

    CONFIG -> PREF -> RUNTIME_CHECK -> SPAWN -> HANDSHAKE -> OK
                                     -> FAIL(code) -> Tk fallback

Rules:
- ``marwanai_ui_engine`` config key: ``"web"`` (default, incl. absent
  key = migrated installs) or ``"tk"`` (explicit classic choice).
- A startup failure NEVER rewrites the user's preference — fallback is
  runtime-only. A per-process cooldown prevents respawn loops: after
  one failed spawn in this process, later opens go straight to Tk.
- Startup is idempotent: nothing is written to config on the happy
  path; repeated opens simply re-read the same preference.
- The Tk side exposes a tiny loopback IPC endpoint so the child's
  worksheet flow can still open Math Studio on the Tk main thread.
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
import threading
import time
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent.parent
PREF_KEY = "marwanai_ui_engine"          # "web" (default) | "tk"
PORT_TIMEOUT_S = 15.0
READY_TIMEOUT_S = 45.0

_last_error: str | None = None
_web_cooldown = False                    # per-process anti-loop guard
_active: dict = {}                       # port -> ThreadingHTTPServer (IPC)


def last_error() -> str | None:
    return _last_error


def ui_engine_pref() -> str:
    """Effective UI preference: 'web' unless the user explicitly chose
    'tk'. Absent/invalid values resolve to the new default."""
    try:
        from core.config import load_config
        v = (load_config() or {}).get(PREF_KEY)
    except Exception:
        v = None
    return "tk" if v == "tk" else "web"


def set_ui_engine_pref(engine: str) -> bool:
    """Persist the interface preference. Takes effect on next launch —
    callers must tell the user a restart is required."""
    try:
        from core.config import load_config, save_config
        cfg = load_config() or {}
        # same semantics as ui_engine_pref: only the exact string "tk"
        # selects the classic interface; anything else is the default.
        cfg[PREF_KEY] = "tk" if engine == "tk" else "web"
        save_config(cfg)
        return True
    except Exception:
        return False


def webview2_runtime_present() -> bool:
    """Probe the WebView2 Evergreen runtime (Windows registry)."""
    if os.name != "nt":
        return True
    try:
        import winreg
        for root, sub in (
                (winreg.HKEY_LOCAL_MACHINE,
                 r"SOFTWARE\WOW6432Node\Microsoft\EdgeUpdate\Clients"
                 r"\{F3017226-FE2A-4295-8BDF-00C3A9A7E4C5}"),
                (winreg.HKEY_LOCAL_MACHINE,
                 r"SOFTWARE\Microsoft\EdgeUpdate\Clients"
                 r"\{F3017226-FE2A-4295-8BDF-00C3A9A7E4C5}"),
                (winreg.HKEY_CURRENT_USER,
                 r"SOFTWARE\Microsoft\EdgeUpdate\Clients"
                 r"\{F3017226-FE2A-4295-8BDF-00C3A9A7E4C5}")):
            try:
                with winreg.OpenKey(root, sub) as k:
                    pv, _ = winreg.QueryValueEx(k, "pv")
                    if pv:
                        return True
            except OSError:
                continue
        return False
    except Exception:
        return True    # probe inconclusive -> let spawn decide


# ------------------------------------------------------------------
# Tk-side IPC: Math Studio opener for the child process
# ------------------------------------------------------------------

def _start_tk_ipc(app) -> int | None:
    """Loopback endpoint the child POSTs Math-Studio documents to.
    The actual open_math_studio call is marshalled onto the Tk main
    thread via ``app.after`` — Tk is not thread-safe."""
    if app is None or not hasattr(app, "after"):
        return None

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def do_POST(self):
            if self.path != "/__mwai_mathstudio":
                self.send_response(404); self.end_headers(); return
            try:
                n = int(self.headers.get("Content-Length") or 0)
                doc = json.loads(self.rfile.read(n) or b"{}")
                document = doc.get("document")
                if not isinstance(document, dict):
                    self.send_response(400)
                    self.send_header("Content-Type", "application/json")
                    self.end_headers()
                    self.wfile.write(b'{"ok":false,"error":"invalid_document"}')
                    return

                def _open():
                    try:
                        from apps.math_studio import open_math_studio
                        open_math_studio(app, document=document)
                    except Exception:
                        pass
                app.after(0, _open)
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.end_headers()
                self.wfile.write(b'{"ok":true}')
            except Exception:
                try:
                    self.send_response(500); self.end_headers()
                except Exception:
                    pass

    try:
        httpd = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    except OSError:
        return None
    port = httpd.server_address[1]
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    _active[port] = httpd
    return port


def _stop_tk_ipc():
    for httpd in list(_active.values()):
        try:
            httpd.shutdown()
        except Exception:
            pass
    _active.clear()


# ------------------------------------------------------------------
# spawn + handshake
# ------------------------------------------------------------------

def _spawn_cmd() -> list[str]:
    if getattr(sys, "frozen", False):
        # frozen build: same exe re-enters via --marwanai-web
        return [sys.executable, "--marwanai-web"]
    return [sys.executable, "-m", "apps.marwanai_web.host",
            "--workspace"]


def _read_markers(proc, markers: dict, timeout: float):
    """Collect stdout lines until every marker prefix is seen or the
    timeout hits. Returns {marker: line}."""
    found: dict[str, str] = {}
    done = threading.Event()
    deadline = time.time() + timeout

    def _reader():
        try:
            for line in proc.stdout:
                line = line.strip()
                for m in markers:
                    if line.startswith(m) and m not in found:
                        found[m] = line
        except Exception:
            pass
        finally:
            done.set()

    t = threading.Thread(target=_reader, daemon=True)
    t.start()
    # EOF on stdout means no more markers can ever arrive -> stop early
    while time.time() < deadline and len(found) < len(markers):
        if done.is_set() or proc.poll() is not None:
            break
        time.sleep(0.1)
    return found


def start_web_workspace(app=None):
    """Try to launch the WebView2 workspace as a child process.

    Returns the Popen handle on success, ``None`` when the caller must
    fall back to the Tkinter interface. Never raises."""
    global _last_error, _web_cooldown
    _last_error = None
    # CONFIG -> PREF
    if ui_engine_pref() != "web":
        return None
    # anti-loop: one failed spawn per process -> stay on Tk
    if _web_cooldown:
        _last_error = "cooldown"
        return None
    # RUNTIME_CHECK
    if not webview2_runtime_present():
        _last_error = "NO_WEBVIEW2_RUNTIME"
        _web_cooldown = True
        return None
    # SPAWN
    tk_port = _start_tk_ipc(app)
    env = os.environ.copy()
    if tk_port:
        env["MARWANAI_TK_PORT"] = str(tk_port)
    try:
        proc = subprocess.Popen(
            _spawn_cmd(), cwd=str(REPO), env=env,
            stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
            text=True)
    except Exception as exc:
        _last_error = f"SPAWN_FAIL:{type(exc).__name__}"
        _web_cooldown = True
        return None
    try:
        from core.proc_guard import assign_kill_on_close
        assign_kill_on_close(proc)
    except Exception:
        pass
    # HANDSHAKE: MWAIPORT (server up) then MWAIREADY ok (js_api live)
    try:
        found = _read_markers(proc, {"MWAIPORT ", "MWAIREADY "},
                              PORT_TIMEOUT_S + READY_TIMEOUT_S)
    except Exception:
        found = {}
    port_line = next((v for k, v in found.items()
                      if k == "MWAIPORT "), None)
    ready_line = next((v for k, v in found.items()
                       if k == "MWAIREADY "), None)
    if port_line and ready_line and " ok" in ready_line \
            and proc.poll() is None:
        return proc
    # FAIL: kill partial startup, restore clean state
    _last_error = (
        "EARLY_EXIT" if proc.poll() is not None
        else "NO_PORT" if not port_line
        else f"HANDSHAKE_FAIL:{(ready_line or 'timeout')[:60]}")
    try:
        proc.kill()
    except Exception:
        pass
    _web_cooldown = True
    return None


def notify_fallback(app):
    """Quiet notice that the classic interface is active because the
    WebView2 workspace could not start."""
    try:
        from core.notification_service import notification_service
        notification_service.notify(
            "MarwanAI: klassieke interface actief",
            f"De nieuwe interface kon niet starten "
            f"({_last_error or 'onbekend'}). Je werkt nu in de "
            "klassieke interface; de voorkeur is niet gewijzigd.",
            source_app="MarwanAI", priority="normal",
            category="system", persistent=False)
    except Exception:
        pass


def reset_for_tests():
    """Test hook: clear cooldown/error state."""
    global _last_error, _web_cooldown
    _last_error = None
    _web_cooldown = False
