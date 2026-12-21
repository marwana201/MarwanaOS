"""MS-06bf-1 feasibility spike — self-spawned JSON-lines helper process.

TEMPORARY / ISOLATED. Proves that the MarwanaOS executable can re-invoke
itself in a headless helper mode (``--boot-audio-helper-spike``) with a
bounded stdin/stdout JSON-lines protocol, without touching the normal UI
startup path. No pygame/SDL involved — this spike only validates process
spawn, argv dispatch, IPC, and clean termination.

Protocol (stdout, one JSON object per line — protocol channel ONLY):
    parent -> {"op": "ping"}              -> {"event": "pong", "pid": N}
    parent -> {"op": "shutdown"}          -> {"event": "bye"} then exit 0
    parent -> <anything else / malformed> -> {"event": "error", ...}
    stdin EOF                             -> exit 0
Diagnostics go to stderr only, never stdout.
"""

from __future__ import annotations

import json
import os
import queue as _queue
import subprocess
import sys
import threading
from typing import Any

SPIKE_ARG = "--boot-audio-helper-spike"


def _err(msg: str) -> None:
    print(f"[boot-audio-spike] {msg}", file=sys.stderr, flush=True)


def helper_main() -> int:
    """Headless helper loop. Runs BEFORE any UI/mutex/channel-marker work."""
    _err(f"helper started pid={os.getpid()}")
    out = sys.stdout
    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue
        try:
            msg = json.loads(line)
        except Exception as exc:
            reply = {"event": "error", "err": f"bad-json: {exc}"}
        else:
            op = msg.get("op") if isinstance(msg, dict) else None
            if op == "ping":
                reply = {"event": "pong", "pid": os.getpid()}
            elif op == "shutdown":
                out.write(json.dumps({"event": "bye"}) + "\n")
                out.flush()
                return 0
            else:
                reply = {"event": "error", "err": f"unknown-op: {op!r}"}
        out.write(json.dumps(reply) + "\n")
        out.flush()
    return 0  # stdin EOF -> clean exit


def _pump_lines(stream, q: "_queue.Queue", record: list | None = None) -> None:
    try:
        for line in stream:
            if record is not None:
                record.append(line)
            q.put(line)
    except Exception:
        pass
    finally:
        try:
            q.put(None)  # EOF sentinel
        except Exception:
            pass


class SpikeSession:
    """Parent-side handle: async spawn + bounded request/shutdown.

    A daemon reader thread drains child stdout into a queue so callers can
    wait with timeouts without blocking the UI thread.
    """

    def __init__(self, proc: subprocess.Popen, read_timeout: float = 5.0) -> None:
        self.proc = proc
        self.read_timeout = read_timeout
        self.raw_lines: list = []
        self._q: "_queue.Queue" = _queue.Queue()
        self._reader = threading.Thread(
            target=_pump_lines, args=(proc.stdout, self._q, self.raw_lines),
            daemon=True, name="boot-audio-spike-reader")
        self._reader.start()

    def _send(self, obj: dict) -> None:
        self.proc.stdin.write(json.dumps(obj) + "\n")
        self.proc.stdin.flush()

    def send_raw(self, line: str) -> None:
        """Write a raw protocol line (for malformed-input tests)."""
        self.proc.stdin.write(line + "\n")
        self.proc.stdin.flush()

    def request(self, msg: dict, timeout: float | None = None) -> dict:
        """Send one message, return first JSON reply or raise on failure."""
        self._send(msg)
        return self._recv(timeout if timeout is not None else self.read_timeout)

    def _recv(self, timeout: float) -> dict:
        try:
            line = self._q.get(timeout=timeout)
        except _queue.Empty as exc:
            raise TimeoutError("helper reply timeout") from exc
        if line is None:
            raise EOFError("helper stdout closed")
        try:
            return json.loads(line)
        except Exception as exc:
            raise ValueError(f"non-JSON protocol line: {line!r}") from exc

    def shutdown(self, timeout: float = 2.0) -> int:
        """Bounded shutdown: bye request, wait, terminate, kill, close."""
        try:
            self._send({"op": "shutdown"})
        except Exception:
            pass
        rc = -1
        try:
            rc = self.proc.wait(timeout=timeout)
        except subprocess.TimeoutExpired:
            rc = self._force_stop()
        finally:
            self._close_pipes()
        return rc

    def _force_stop(self) -> int:
        try:
            self.proc.terminate()
            return self.proc.wait(timeout=1.0)
        except Exception:
            pass
        try:
            self.proc.kill()
            return self.proc.wait(timeout=1.0)
        except Exception:
            return -1

    def _close_pipes(self) -> None:
        for stream in (self.proc.stdin, self.proc.stdout, self.proc.stderr):
            try:
                if stream:
                    stream.close()
            except Exception:
                pass


def spawn_helper(exe_path: str | None = None) -> SpikeSession:
    """Spawn the helper in the same context as the running process.

    Frozen (PyInstaller): ``sys.executable --boot-audio-helper-spike``.
    Dev: ``python.exe <repo>/main.py --boot-audio-helper-spike`` so the
    argv dispatch inside ``main()`` is exercised identically.
    """
    exe = exe_path or sys.executable
    if exe_path is None and not getattr(sys, "frozen", False):
        script = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                              "main.py")
        cmd = [exe, script, SPIKE_ARG]
    else:
        cmd = [exe, SPIKE_ARG]
    proc = subprocess.Popen(
        cmd,
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.DEVNULL,  # diagnostics never touch protocol stdout
        text=True,
        bufsize=1,
    )
    return SpikeSession(proc)
