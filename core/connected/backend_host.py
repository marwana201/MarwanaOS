"""Local backend lifecycle supervisor (development mode).

The Connected backend is a separate local process
(``uvicorn app.main:app`` in ``backend/``). Nothing else in the desktop
app starts it, so a fresh boot reaches the login screen with the API
unreachable — the exact "backend is unreachable" failure users hit.

This module closes that gap *only* for the local-development topology:

* the configured base URL is localhost/127.0.0.1/::1 over http, AND
* the ``backend/`` source tree exists next to the repo root.

It never starts a second process: ``ensure_ready`` probes health first
and spawns at most one uvicorn child per desktop session (guarded by a
lock + recorded Popen handle). Remote base URLs, packaged builds
without the backend tree, and test runs are left untouched — callers
get an honest "unavailable"/"remote" state instead of a fake online.

States returned by :func:`ensure_ready`:

``online``       health endpoint answered
``starting``     spawn attempted, health not yet green within timeout
``unavailable``  cannot start (no backend tree, process died, remote URL)
``remote``       non-local base URL — supervisor does not apply
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
import threading
import time
import urllib.request
from pathlib import Path
from urllib.parse import urlparse

from core.connected.config import get_config

_LOCAL_HOSTS = {"localhost", "127.0.0.1", "::1"}

_lock = threading.Lock()
_proc: subprocess.Popen | None = None
_starting = False
_last_state = "unknown"
_last_error = ""
_log_path: Path | None = None

# Bound the wait so a hung backend can't stall a worker thread forever.
DEFAULT_TIMEOUT = 30.0
_POLL_SECONDS = 0.75


def _in_test_runner() -> bool:
    return "pytest" in sys.modules or bool(os.environ.get("PYTEST_CURRENT_TEST"))


def backend_dir() -> Path | None:
    """Locate the backend source tree, or None when absent (e.g. frozen)."""
    root = Path(__file__).resolve().parents[2]
    candidate = root / "backend"
    if (candidate / "app" / "main.py").is_file():
        return candidate
    # Packaged/dev variants: also accept a backend dir next to the exe.
    exe_dir = Path(sys.executable).resolve().parent
    candidate = exe_dir / "backend"
    if (candidate / "app" / "main.py").is_file():
        return candidate
    return None


def _local_target() -> tuple[str, int] | None:
    """(host, port) when the configured API is a local http backend."""
    cfg = get_config()
    parsed = urlparse(cfg.base_url)
    if parsed.scheme != "http" or parsed.hostname not in _LOCAL_HOSTS:
        return None
    port = parsed.port or 80
    return parsed.hostname, port


def health_url() -> str:
    cfg = get_config()
    return cfg.base_url.rstrip("/") + "/api/v1/health"


def _health_ok(timeout: float = 1.5) -> bool:
    try:
        req = urllib.request.Request(health_url(), method="GET",
                                     headers={"Accept": "application/json"})
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            if resp.status != 200:
                return False
            try:
                payload = json.loads(resp.read().decode("utf-8"))
            except Exception:
                return True  # reachable even if body is odd
            return payload.get("status") in (None, "ok")
    except Exception:
        return False


def last_state() -> str:
    return _last_state


def last_error() -> str:
    return _last_error


def _set_state(state: str, error: str = "") -> None:
    global _last_state, _last_error
    _last_state = state
    _last_error = error[:300]


def _spawn(port: int, directory: Path) -> subprocess.Popen:
    """Start uvicorn for the local backend. Caller holds ``_lock``."""
    global _proc, _log_path
    env = dict(os.environ)
    env["PYTHONPATH"] = str(directory) + os.pathsep + env.get(
        "PYTHONPATH", "")
    log = directory / "backend_host.log"
    _log_path = log
    log_fh = open(log, "a", encoding="utf-8")
    try:
        _proc = subprocess.Popen(
            [sys.executable, "-m", "uvicorn", "app.main:app",
             "--host", "127.0.0.1", "--port", str(port)],
            cwd=str(directory), env=env,
            stdout=log_fh, stderr=subprocess.STDOUT,
            stdin=subprocess.DEVNULL,
            creationflags=(subprocess.CREATE_NO_WINDOW
                           if os.name == "nt" else 0))
    finally:
        # Child inherited the handle; parent copy can be closed.
        try:
            log_fh.close()
        except Exception:
            pass
    # Bind the backend to the kill-on-close Job so a crashed/killed shell
    # cannot leave an orphaned uvicorn behind (same guard as the
    # whiteboard host — see core/proc_guard.py).
    try:
        from core.proc_guard import assign_kill_on_close
        assign_kill_on_close(_proc)
    except Exception:
        pass
    return _proc


def ensure_ready(timeout: float = DEFAULT_TIMEOUT) -> str:
    """Make the local backend reachable; return a state string.

    Safe to call from worker threads; never raises, never blocks the
    GUI thread (callers must already be off it). Idempotent and
    single-flight: concurrent callers share one spawn attempt.
    """
    global _starting
    if _in_test_runner():
        _set_state("disabled")
        return "disabled"
    target = _local_target()
    if target is None:
        _set_state("remote" if get_config().base_url.startswith("http")
                   else "unavailable")
        return _last_state
    host, port = target
    del host  # uvicorn binds 127.0.0.1; hostname only validated above

    if _health_ok(timeout=1.5):
        _set_state("online")
        return "online"

    directory = backend_dir()
    if directory is None:
        _set_state("unavailable", "backend source tree not found")
        return "unavailable"

    with _lock:
        # Re-check inside the lock — another caller may have finished.
        if _health_ok(timeout=1.5):
            _set_state("online")
            return "online"
        if _proc is not None and _proc.poll() is not None:
            _set_state("unavailable",
                       f"backend process exited {_proc.returncode}")
            return "unavailable"
        if _proc is None:
            try:
                _spawn(port, directory)
            except Exception as err:
                _set_state("unavailable", f"spawn failed: {err}")
                return "unavailable"
        _starting = True

    deadline = time.time() + timeout
    try:
        while time.time() < deadline:
            if _health_ok(timeout=1.5):
                _set_state("online")
                return "online"
            with _lock:
                alive = _proc is not None and _proc.poll() is None
            if not alive:
                code = _proc.returncode if _proc is not None else "?"
                _set_state("unavailable", f"backend exited ({code}); "
                           f"see {directory / 'backend_host.log'}")
                return "unavailable"
            time.sleep(_POLL_SECONDS)
        _set_state("starting", "backend still starting")
        return "starting"
    finally:
        with _lock:
            _starting = False


def shutdown_backend(timeout: float = 3.0) -> None:
    """Stop the uvicorn child spawned by this session, if any.

    Called from the shell's destroy path. ``terminate()`` is a hard kill
    on Windows — acceptable for a stateless dev backend; the Job Object
    assigned at spawn covers crash paths. Never raises.
    """
    global _proc
    with _lock:
        proc = _proc
        _proc = None
    if proc is None or proc.poll() is not None:
        return
    try:
        proc.terminate()
        proc.wait(timeout=timeout)
    except Exception:
        try:
            proc.kill()
        except Exception:
            pass


def warm_start() -> None:
    """Background entry point: begin ensuring the backend at app boot."""
    def _run() -> None:
        try:
            ensure_ready(timeout=45.0)
        except Exception:
            pass
    threading.Thread(target=_run, daemon=True,
                     name="backend-host-warm").start()
