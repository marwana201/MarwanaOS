"""MarwanaOS Signature Boot 2.2 — Audio Engine (MS-06bf-3: helper process).

UI-thread façade for the isolated boot-audio helper process
(``ui/boot_audio_helper.py``). ALL pygame/SDL mixer calls now run inside a
dedicated child process, so ``pygame.mixer.init()``'s ~8 s GIL-holding SDL
block (MS-06bd root cause — pygame 2.6.1 ``_init()`` does not release the
GIL around ``SDL_InitSubSystem``/``Mix_OpenAudioDevice``) can never starve
Python execution in the main MarwanaOS process.

Parent-side model (unchanged public contract):
- The UI thread only writes small JSON-lines commands to the helper's
  stdin — non-blocking, bounded, never touches pygame.
- A daemon reader thread drains helper stdout: ``ready``/``failed``/
  ``ok``/``error``/``bye`` replies plus ``mark`` events which are
  forwarded into this process's startup trace (preserving the exact
  ``audio_*`` mark names the CI validator depends on).
- ``init_done`` is set on EVERY terminal init path: ready, failed,
  missing asset, helper crash, pipe EOF, spawn failure, session cancel.

Trace ownership note: ``audio_*`` marks are emitted with the MAIN
process pid at the moment the helper's phase event arrives over IPC
(~1–5 ms later than the helper's own clock). ``audio_worker_loop_enter``
is emitted locally when the reader thread starts — it now measures
spawn+reader readiness instead of in-process thread spawn. Meaning and
ordering are preserved; only the emitting process changed.
"""

from __future__ import annotations

import json
import logging
import re
import subprocess
import sys
import threading
from pathlib import Path

from core.config import resource_path

logger = logging.getLogger("MarwanaOS.BootAudio")

# Upper bound for the UI-thread wait during cleanup(). The helper may be
# inside an uninterruptible mixer.init(); we never wait for that — the
# helper finishes it, sees the shutdown command, releases the mixer and
# exits on its own. terminate()/kill() is the bounded fallback.
_SHUTDOWN_JOIN_S = 0.5

# Only well-formed audio_* mark names may be forwarded into the trace.
_MARK_NAME_RE = re.compile(r"^audio_[a-z0-9_]+$")

_HELPER_ARG = "--boot-audio-helper"


def _helper_command() -> list[str]:
    """Dev: ``python -m ui.boot_audio_helper``; frozen: exe self-spawn."""
    if getattr(sys, "frozen", False):
        return [sys.executable, _HELPER_ARG]
    return [sys.executable, "-m", "ui.boot_audio_helper"]


class BootAudioPlayer:
    """UI-thread façade; the helper process owns every pygame/mixer call."""

    def __init__(self, audio_path: str | Path | None = None,
                 _spawn_fn=None) -> None:
        if audio_path is None:
            audio_path = Path(resource_path("assets", "boot",
                                            "signature_audio.mp3"))
        self.audio_path = Path(audio_path)
        self.is_available = False
        self._session_active = True
        self._proc_dead = False
        # Set once the init attempt has completed (success or failure) —
        # deterministic test/diagnostic hook, no UI use.
        self.init_done = threading.Event()
        self._init_terminal = False

        self._marks_seen: set[str] = set()
        self._proc: subprocess.Popen | None = None
        self._reader: threading.Thread | None = None
        self._stderr_reader: threading.Thread | None = None
        self._spawn_fn = _spawn_fn or self._default_spawn

        try:
            self._spawn_and_start()
        except Exception as err:  # spawn failure must never crash startup
            logger.debug("Boot audio helper spawn failed: %s", err)
            self._mark("audio_init_done")
            self._terminate_init()

    # ------------------------------------------------------------------
    # Spawn / reader architecture
    # ------------------------------------------------------------------

    def _default_spawn(self) -> subprocess.Popen:
        # cwd = repo root so `python -m ui.boot_audio_helper` resolves the
        # package in dev; harmless for the frozen self-spawn.
        cwd = str(Path(__file__).resolve().parent.parent)
        return subprocess.Popen(
            _helper_command(),
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            bufsize=1,
            cwd=cwd,
        )

    def _spawn_and_start(self) -> None:
        self._proc = self._spawn_fn()
        # Drain helper stderr (diagnostics) so the pipe can never fill.
        self._stderr_reader = threading.Thread(
            target=self._pump_stderr, daemon=True,
            name="marwanaos-boot-audio-stderr")
        self._stderr_reader.start()
        self._reader = threading.Thread(
            target=self._pump_stdout, daemon=True,
            name="marwanaos-boot-audio-reader")
        self._reader.start()
        # ≈ old audio_worker_loop_enter: the command channel is live.
        self._mark("audio_worker_loop_enter")
        self._send({"op": "init", "path": str(self.audio_path)})

    def _pump_stderr(self) -> None:
        proc = self._proc
        if proc is None or proc.stderr is None:
            return
        try:
            for line in proc.stderr:
                line = line.strip()
                if line:
                    logger.debug("boot-audio-helper: %s", line)
        except Exception:
            pass

    def _pump_stdout(self) -> None:
        proc = self._proc
        if proc is None or proc.stdout is None:
            self._on_helper_eof()
            return
        try:
            for line in proc.stdout:
                line = line.strip()
                if not line:
                    continue
                try:
                    msg = json.loads(line)
                except Exception:
                    logger.debug("boot audio: non-JSON helper line: %r",
                                 line[:120])
                    continue
                if not isinstance(msg, dict):
                    continue
                self._on_event(msg)
        except Exception as err:
            logger.debug("boot audio reader failed: %s", err)
        finally:
            self._on_helper_eof()

    def _on_event(self, msg: dict) -> None:
        event = msg.get("event")
        if event == "mark":
            name = msg.get("name")
            if isinstance(name, str) and _MARK_NAME_RE.match(name):
                self._forward_mark(name)
        elif event == "ready":
            self.is_available = True
            self._terminate_init()
        elif event == "failed":
            logger.debug("boot audio helper init failed: %s",
                         msg.get("err"))
            self.is_available = False
            self._terminate_init()
        elif event == "bye":
            self._proc_dead = True
        elif event in ("ok", "error"):
            if event == "error":
                logger.debug("boot audio command error: %s", msg.get("err"))
        else:
            logger.debug("boot audio: unknown helper event %r", event)

    def _on_helper_eof(self) -> None:
        """Helper stdout closed — process exited or pipes broke."""
        self._proc_dead = True
        self.is_available = False
        # Guarantee the validator's terminal mark even if the helper died
        # mid-init (crash/kill): audio_init_done is emitted
        # unconditionally in the old worker's finally — preserve that.
        self._mark("audio_init_done")
        self._terminate_init()

    def _terminate_init(self) -> None:
        if not self._init_terminal:
            self._init_terminal = True
            self.init_done.set()

    def _mark(self, name: str) -> None:
        """Emit a startup-trace mark once per name (parent pid)."""
        if name in self._marks_seen:
            return
        self._marks_seen.add(name)
        try:
            from core.startup_trace import mark as _startup_mark
            _startup_mark(name)
        except Exception:
            pass

    def _forward_mark(self, name: str) -> None:
        """Forward a helper phase mark into this process's trace file."""
        self._mark(name)

    def _send(self, obj: dict) -> bool:
        proc = self._proc
        if proc is None or self._proc_dead or proc.stdin is None:
            return False
        try:
            proc.stdin.write(json.dumps(obj) + "\n")
            proc.stdin.flush()
            return True
        except (OSError, ValueError) as err:
            logger.debug("boot audio send failed: %s", err)
            self._on_helper_eof()
            return False

    # ------------------------------------------------------------------
    # UI-thread API (non-blocking command writes only — never pygame)
    # ------------------------------------------------------------------

    def play(self, fade_in_ms: int = 400) -> bool:
        """Request soundtrack playback with a gentle fade-in."""
        if not self._session_active:
            return True  # dropped silently, same as old worker-side guard
        self._send({"op": "play", "fade_ms": int(fade_in_ms)})
        return True

    def fadeout_and_stop(self, fade_ms: int = 1000) -> None:
        """Request a gradual fade-out (helper-side, non-blocking)."""
        if not self._session_active:
            return
        self._send({"op": "fadeout", "fade_ms": int(fade_ms)})

    def stop(self) -> None:
        """Request immediate playback stop."""
        if not self._session_active:
            return
        self._send({"op": "stop"})

    def end_session(self) -> None:
        """Terminate the audio session without waiting (cancel/destroy).

        Idempotent and non-blocking: marks the session inactive and sends
        the terminal shutdown command. The helper performs the actual
        pygame teardown on its own process.
        """
        if not self._session_active:
            return
        self._session_active = False
        self._send({"op": "shutdown"})

    def cleanup(self) -> None:
        """End the session and wait (bounded) for helper teardown."""
        self.end_session()
        proc = self._proc
        if proc is not None:
            try:
                proc.wait(timeout=_SHUTDOWN_JOIN_S)
            except subprocess.TimeoutExpired:
                self._force_stop(proc)
        self.is_available = False
        self._close_pipes()

    def _force_stop(self, proc: subprocess.Popen) -> None:
        try:
            proc.terminate()
            proc.wait(timeout=1.0)
            return
        except Exception:
            pass
        try:
            proc.kill()
            proc.wait(timeout=1.0)
        except Exception:
            pass

    def _close_pipes(self) -> None:
        proc = self._proc
        if proc is None:
            return
        for stream in (proc.stdin, proc.stdout, proc.stderr):
            try:
                if stream:
                    stream.close()
            except Exception:
                pass
