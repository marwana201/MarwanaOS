"""GeoGebra Studio — parent-side launcher voor de pywebview-host.

Zelfde patroon als apps.whiteboard: pywebview eist de GUI-loop op de
main thread, dus de host draait in een eigen proces
(``python -m apps.geogebra_window`` in dev, ``MarwanaOS-Geogebra.exe``
frozen). De tkinter-app communiceert via eenstabiele loopback-poort.

Openen: ``open_geogebra_studio()`` → host spawn/hergebruik → /__ggb_show.
Sluiten gebeurt via het venster zelf of MarwanaOS-shutdown
(``shutdown_geogebra_studio()`` uit core/app_lifecycle aanhaken indien
gewenst — safest is de parent-watchdog in de host).
"""
from __future__ import annotations

import json
import subprocess
import sys
import threading
import urllib.request
from pathlib import Path

GGB_PREFERRED_PORT = 47833
_lock = threading.Lock()
_proc: subprocess.Popen | None = None
_port: int | None = None


def _host_cmd() -> list[str]:
    if getattr(sys, "frozen", False):
        exe = Path(sys.executable).with_name("MarwanaOS-Geogebra.exe")
        return [str(exe)]
    return [sys.executable, "-m", "apps.geogebra_window"]


def _read_port(proc: subprocess.Popen, timeout: float = 15.0) -> int | None:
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


def _post(port: int, path: str, payload=None, timeout: float = 5.0) -> bool:
    try:
        data = json.dumps(payload if payload is not None else {},
                          ensure_ascii=False).encode()
        req = urllib.request.Request(
            f"http://127.0.0.1:{port}{path}", data=data,
            headers={"Content-Type": "application/json"}, method="POST")
        urllib.request.urlopen(req, timeout=timeout).read()
        return True
    except Exception:
        return False


def _host_alive(port: int | None) -> bool:
    if port is None:
        return False
    try:
        with urllib.request.urlopen(
                f"http://127.0.0.1:{port}/__ggb_version", timeout=2) as r:
            return r.status == 200
    except Exception:
        return False


def _ensure_host() -> int | None:
    """Start of hergebruik de GeoGebra-host; retourneert de poort."""
    global _proc, _port
    with _lock:
        if _proc is not None and _proc.poll() is None and _host_alive(_port):
            return _port
        # Vreemde host op de Voorkeurspoort (vorige sessie georphaned)?
        if _host_alive(GGB_PREFERRED_PORT):
            _proc, _port = None, GGB_PREFERRED_PORT
            return _port
        _proc, _port = None, None
    cmd = _host_cmd()
    try:
        proc = subprocess.Popen(
            cmd, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
            text=True, cwd=str(Path(__file__).resolve().parents[1]))
    except Exception:
        return None
    port = _read_port(proc)
    if port is None:
        try:
            proc.kill()
        except Exception:
            pass
        return None
    with _lock:
        _proc, _port = proc, port
    return port


def open_geogebra_studio(app=None):
    """Open of hergebruik het GeoGebra Studio-venster."""
    port = _ensure_host()
    if port is None:
        # fallback: browser-pad — de host serve't dezelfde pagina's
        import webbrowser
        try:
            webbrowser.open("https://www.geogebra.org")
        except Exception:
            pass
        return None
    _post(port, "/__ggb_show")
    return _proc


def shutdown_geogebra_studio(timeout: float = 3.0) -> None:
    """Graceful stop — analoog aan shutdown_whiteboard(). Nooit raise.

    Ook een "geadopteerde" host (_proc=None, wel _port gezet door
    _ensure_host) krijgt /__ggb_shutdown — voorheen returnde deze
    functie direct en bleef zo'n orphan draaien tot zijn eigen
    parent-watchdog ingreep."""
    global _proc, _port
    with _lock:
        proc, port = _proc, _port
        _proc, _port = None, None
    if port:
        _post(port, "/__ggb_shutdown", timeout=2.0)
    if proc is None or proc.poll() is not None:
        return
    try:
        proc.wait(timeout=timeout)
        return
    except Exception:
        pass
    try:
        proc.terminate()
        proc.wait(timeout=1.5)
    except Exception:
        try:
            proc.kill()
        except Exception:
            pass


def geogebra_status() -> dict:
    """Korte status voor settings/diagnostics."""
    with _lock:
        proc, port = _proc, _port
    running = proc is not None and proc.poll() is None
    if not running and port:
        # Geadopteerde/ge-orphaned host (_proc=None) telt ook mee.
        running = _host_alive(port)
    return {"running": running, "port": port}
