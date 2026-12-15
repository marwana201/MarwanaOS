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
# WP-UNIFIED-APP-EXPERIENCE-01: single-instance tracking voor de
# WebView2-workspace. Zonder dit spawn-de élke activate_app een nieuw
# child-proces + venster (de Tk-windowregistry ziet subprocess-vensters
# niet). De workspace is een apart OS-venster: "reuseren" betekent hier
# focussen via Win32, niet via OPEN_WINDOWS.
_workspace_proc = None                   # Popen van de draaiende workspace
_workspace_port: int | None = None       # MWAIPORT uit de handshake
_launch_busy = False                     # spawn+handshake loopt


def last_error() -> str | None:
    return _last_error


def launch_in_progress() -> bool:
    """True terwijl een spawn+handshake loopt — callers mogen dan niet
    opnieuw spawnen (re-entrant clicks während des UI-pumps)."""
    return _launch_busy


def workspace_running() -> bool:
    return (_workspace_proc is not None
            and _workspace_proc.poll() is None)


def _find_workspace_hwnd(proc) -> int | None:
    """Top-level HWND van de child-workspace (pid + titel-match)."""
    try:
        import ctypes
        u32 = ctypes.WinDLL("user32")  # frisse instance — argtypes globaal
        pid = proc.pid
        hits: list[int] = []

        @ctypes.WINFUNCTYPE(ctypes.c_bool, ctypes.c_void_p,
                            ctypes.c_void_p)
        def _cb(hwnd, _lp):
            wpid = ctypes.c_ulong(0)
            u32.GetWindowThreadProcessId(hwnd, ctypes.byref(wpid))
            if wpid.value != pid or u32.GetWindow(hwnd, 4):
                return True
            n = u32.GetWindowTextLengthW(hwnd)
            if not n:
                return True
            buf = ctypes.create_unicode_buffer(n + 1)
            u32.GetWindowTextW(hwnd, buf, n + 1)
            if buf.value == "MarwanAI":
                hits.append(int(hwnd))
            return True

        u32.EnumWindows.argtypes = [ctypes.c_void_p, ctypes.c_void_p]
        u32.EnumWindows.restype = ctypes.c_bool
        u32.EnumWindows(ctypes.cast(_cb, ctypes.c_void_p), 0)
        return hits[0] if hits else None
    except Exception:
        return None


def _focus_workspace(proc) -> bool:
    """Breng het workspace-venster naar voren (Win32). Zelfde patroon
    als whiteboard's _force_foreground: SW_RESTORE + SetForegroundWindow
    met AttachThreadInput-fallback. Best-effort."""
    try:
        hwnd = _find_workspace_hwnd(proc)
        if not hwnd:
            return False
        import ctypes
        u32 = ctypes.windll.user32
        u32.ShowWindow(hwnd, 9)          # SW_RESTORE
        u32.SetForegroundWindow(hwnd)
        fg = u32.GetForegroundWindow()
        if fg and fg != hwnd:
            cur = ctypes.windll.kernel32.GetCurrentThreadId()
            ft = u32.GetWindowThreadProcessId(fg, None)
            if ft and ft != cur:
                u32.AttachThreadInput(cur, ft, True)
                u32.SetForegroundWindow(hwnd)
                u32.BringWindowToTop(hwnd)
                u32.AttachThreadInput(cur, ft, False)
        return True
    except Exception:
        return False


def _loader_status(text: str) -> None:
    """Update de actieve launch-loader (indien zichtbaar) met een echte
    startup-fase. No-op als er geen loader is."""
    try:
        from ui import app_loader
        app_loader.report_status(text)
    except Exception:
        pass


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


def _read_markers(proc, markers: dict, timeout: float,
                  tick=None, on_marker=None):
    """Collect stdout lines until every marker prefix is seen or the
    timeout hits. Returns {marker: line}.

    ``tick`` draait ~10x/sec (UI-pump zodat de loader tijdens de
    handshake blijft leven); ``on_marker(name, line)`` vuurt bij elke
    nieuw gevonden marker — callers tonen echte startup-fases."""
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
                        if on_marker is not None:
                            try:
                                on_marker(m, line)
                            except Exception:
                                pass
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
        if tick is not None:
            try:
                tick()
            except Exception:
                pass
        time.sleep(0.1)
    return found


def start_web_workspace(app=None):
    """Try to launch the WebView2 workspace as a child process.

    Returns the Popen handle on success (new spawn óf hergebruik van de
    reeds draaiende workspace — dan wordt alleen gefocust), ``None``
    when the caller must fall back to the Tkinter interface. Nooit
    raising."""
    global _last_error, _web_cooldown, _workspace_proc, _workspace_port
    global _launch_busy
    _last_error = None
    # CONFIG -> PREF
    if ui_engine_pref() != "web":
        return None
    # SINGLE-INSTANCE: een draaiende workspace wordt hergebruikt — het
    # venster focussen is de "open"-actie (geen dubbele child-processen,
    # want OPEN_WINDOWS ziet subprocess-vensters niet).
    if workspace_running():
        _focus_workspace(_workspace_proc)
        return _workspace_proc
    if _launch_busy:
        # Re-entrant call (bv. uit de UI-pump tijdens de handshake van
        # de lopende launch). Nooit blokkkeren — de lopende call toont
        # het venster zelf; open_marwana_chat vangt dit via
        # launch_in_progress() af vóórdat het hier komt.
        _last_error = "launch_in_progress"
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
    _launch_busy = True
    try:
        tk_port = _start_tk_ipc(app)
        env = os.environ.copy()
        if tk_port:
            env["MARWANAI_TK_PORT"] = str(tk_port)
        # Win32-ownership doorgeven: het child-venster gedraagt zich als
        # de andere managed app-vensters (boven desktop, zelfde
        # z-order-regels). 0 = shell niet gevonden → geen owner.
        try:
            from core.window_manager import shell_owner_hwnd
            owner = shell_owner_hwnd()
            if owner:
                env["MARWANA_OWNER_HWND"] = str(owner)
        except Exception:
            pass
        # Exact werkgebied-rect (monitor-werkgebied minus interne
        # taakbalk) → child positioneert erop i.p.v. te maximaliseren.
        try:
            from core.window_manager import work_rect_env
            wr = work_rect_env(app)
            if wr:
                env["MARWANA_WORK_RECT"] = wr
        except Exception:
            pass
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
        _loader_status("Process started")
        # HANDSHAKE: MWAIPORT (server up) then MWAIREADY ok (js_api live)
        def _tick():
            # Houd de Tk-loop levend tijdens de handshake: de launch-
            # loader blijft renderen en de desktop "not responding"
            # vermijdt. Re-entrante launches zijn via _launch_busy
            # afgevangen.
            if app is not None and hasattr(app, "update"):
                try:
                    app.update()
                except Exception:
                    pass

        def _on_marker(_name, _line):
            if _name == "MWAIPORT ":
                _loader_status("Window created")
            elif _name == "MWAIREADY ":
                _loader_status("Application ready")

        try:
            found = _read_markers(
                proc, {"MWAIPORT ", "MWAIREADY "},
                PORT_TIMEOUT_S + READY_TIMEOUT_S,
                tick=_tick, on_marker=_on_marker)
        except Exception:
            found = {}
        port_line = next((v for k, v in found.items()
                          if k == "MWAIPORT "), None)
        ready_line = next((v for k, v in found.items()
                           if k == "MWAIREADY "), None)
        if port_line and ready_line and " ok" in ready_line \
                and proc.poll() is None:
            _workspace_proc = proc
            try:
                _workspace_port = int(port_line.split()[1])
            except Exception:
                _workspace_port = None
            # De web-host is de geometry-sink: '/__mwai_geometry'
            # receiving exacte rect-pushes; direct één push meegeven
            # voor het geval env bij spawn ontbrak.
            try:
                from core.window_manager import (
                    push_work_rect, register_geometry_sink)
                register_geometry_sink(
                    "marwanai", _workspace_port, "/__mwai_geometry")
                push_work_rect(app)
            except Exception:
                pass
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
    finally:
        _launch_busy = False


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
    """Test hook: clear cooldown/error/instance state."""
    global _last_error, _web_cooldown, _workspace_proc, _workspace_port
    global _launch_busy
    _last_error = None
    _web_cooldown = False
    _workspace_proc = None
    _workspace_port = None
    _launch_busy = False
    try:
        from core.window_manager import reset_geometry_for_tests
        reset_geometry_for_tests()
    except Exception:
        pass
