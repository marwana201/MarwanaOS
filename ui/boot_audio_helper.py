"""MS-06bf-2 — isolated boot-audio helper process.

Owns the COMPLETE pygame/SDL mixer lifecycle outside the UI process so
``pygame.mixer.init()``'s ~8 s GIL-holding block (MS-06bd root cause:
pygame 2.6.1 ``_init()`` calls ``SDL_InitSubSystem``/``Mix_OpenAudioDevice``
without ``Py_BEGIN_ALLOW_THREADS``) can never starve the UI thread.

Communication: JSON-lines over stdin/stdout. stdout carries protocol
messages ONLY; all diagnostics go to stderr. stdin EOF == shutdown.

Ops (parent -> helper):
    {"op": "init",      "path": "<abs audio file>"} -> {"event":"ready"|"failed"}
    {"op": "play",      "fade_ms": int}              -> {"event":"ok"|"error"}
    {"op": "fadeout",   "fade_ms": int}              -> {"event":"ok"}
    {"op": "stop"}                                     -> {"event":"ok"}
    {"op": "shutdown"}                                 -> {"event":"bye"} + exit 0

Commands are processed strictly FIFO on the helper's single thread, so a
``play`` sent after ``init`` always runs after init completes; a ``play``
sent before any successful init gets a structured ``error`` reply and no
playback. A ``shutdown`` queued during a slow init is handled right after
init returns — the mixer is released immediately, never played late.

Entry points:
    ``python -m ui.boot_audio_helper``            (dev)
    ``MarwanaOS.exe --boot-audio-helper``         (frozen, wired in MS-06bf-3)

TESTING: ``HelperAudio`` accepts an injected pygame loader and
``run_helper`` accepts arbitrary streams, so unit tests never need real
pygame/SDL or real processes.
"""

from __future__ import annotations

import json
import os
import sys
from pathlib import Path
from typing import Any, TextIO

# Test-only hook: simulate the runner's ~8 s SDL endpoint-probe stall.
# Never set in production; documented for the MS-06bf test suite.
_INIT_DELAY_ENV = "MARWANAOS_AUDIO_INIT_DELAY_S"


def _err(msg: str) -> None:
    print(f"[boot-audio-helper] {msg}", file=sys.stderr, flush=True)


def _reply(out: TextIO, obj: dict) -> None:
    out.write(json.dumps(obj) + "\n")
    out.flush()


class HelperAudio:
    """Sole owner of every pygame/mixer call inside the helper process."""

    def __init__(self, pygame_loader=None) -> None:
        self._pygame_loader = pygame_loader or self._import_pygame
        self.pygame: Any = None
        self.audio_path: Path | None = None
        self.mixer_ready = False
        self._mixer_initialized_here = False
        self._playing = False
        self._shutdown = False
        # Async protocol-event sink, wired by run_helper before the loop.
        # Used to forward audio_* phase marks to the parent process, which
        # re-emits them in ITS startup trace (validator contract, MS-06bf-3).
        self._emit_event = lambda _d: None

    def _emit_mark(self, name: str) -> None:
        try:
            self._emit_event({"event": "mark", "name": name})
        except Exception:
            pass

    @staticmethod
    def _import_pygame():
        import pygame  # noqa: PLC0415 — deliberate lazy import, helper-only
        return pygame

    def _load_pygame_silencing_stdout(self):
        """Import pygame with stdout silenced on BOTH levels.

        ``import pygame`` prints its banner ("pygame 2.6.1 ... Hello from
        the pygame community", pygame/__init__.py) via Python ``print`` to
        ``sys.stdout`` — the protocol channel. SDL may additionally write
        C-level ``printf`` output to fd 1. Both are redirected for the
        duration of the import only; ``run_helper`` keeps its own ``out``
        reference, so protocol replies are unaffected.
        """
        sys.stdout.flush()
        saved_stdout = sys.stdout
        saved_fd = None
        sys.stdout = sys.stderr
        try:
            try:
                saved_fd = os.dup(1)
                os.dup2(2, 1)
            except OSError:
                saved_fd = None
            return self._pygame_loader()
        finally:
            sys.stdout = saved_stdout
            if saved_fd is not None:
                try:
                    os.dup2(saved_fd, 1)
                    os.close(saved_fd)
                except OSError:
                    pass

    # -- lifecycle -----------------------------------------------------

    def do_init(self, path: str) -> dict:
        """Import pygame + mixer.init. Returns the ready/failed reply.

        Emits the same audio_* phase marks the old in-process worker did;
        the parent forwards them into the app's startup trace.
        """
        self._emit_mark("audio_init_enter")
        try:
            self.audio_path = Path(path)
            if not self.audio_path.is_file():
                _err(f"audio file not found: {path}")
                return {"event": "failed", "err": "audio-file-missing"}

            delay = float(os.environ.get(_INIT_DELAY_ENV, "0") or 0)
            if delay > 0:
                import time
                time.sleep(delay)

            self._emit_mark("audio_pygame_import_begin")
            pg = self._load_pygame_silencing_stdout()
            self._emit_mark("audio_pygame_import_done")
            self.pygame = pg
            mixer = pg.mixer
            if not mixer.get_init():
                # Initialize pygame mixer with standard high quality parameters
                # buffer=1024 ensures ultra-low latency without pops
                self._emit_mark("audio_mixer_init_begin")
                mixer.init(frequency=44100, size=-16, channels=2, buffer=1024)
                self._mixer_initialized_here = True
                self._emit_mark("audio_mixer_init_done")
            self.mixer_ready = True
            _err(f"mixer ready (init_here={self._mixer_initialized_here})")
            return {"event": "ready"}
        except Exception as exc:  # never crash the helper on audio failure
            _err(f"init failed: {exc}")
            self.mixer_ready = False
            return {"event": "failed", "err": str(exc)}
        finally:
            # Unconditional terminal mark — mirrors the old worker's
            # ``finally: mark(audio_init_done)`` contract exactly.
            self._emit_mark("audio_init_done")

    def do_play(self, fade_ms: int) -> dict:
        if self._shutdown:
            return {"event": "error", "err": "session-closed"}
        if not self.mixer_ready or self.pygame is None:
            return {"event": "error", "err": "audio-not-ready"}
        if self._playing:
            return {"event": "ok"}  # idempotent — already playing
        try:
            self._emit_mark("audio_play_enter")
            mixer = self.pygame.mixer
            self._emit_mark("audio_music_load_begin")
            mixer.music.load(str(self.audio_path))
            self._emit_mark("audio_music_load_done")
            mixer.music.set_volume(0.85)
            mixer.music.play(loops=0, start=0.0, fade_ms=fade_ms)
            self._emit_mark("audio_play_done")
            self._playing = True
            return {"event": "ok"}
        except Exception as exc:
            _err(f"play failed: {exc}")
            self._playing = False
            return {"event": "error", "err": str(exc)}

    def do_fadeout(self, fade_ms: int) -> dict:
        if not self.mixer_ready or self.pygame is None or not self._playing:
            return {"event": "ok"}
        try:
            mixer = self.pygame.mixer
            if mixer.get_init() and mixer.music.get_busy():
                mixer.music.fadeout(fade_ms)
        except Exception as exc:
            _err(f"fadeout failed: {exc}")
        return {"event": "ok"}

    def do_stop(self) -> dict:
        was_playing = self._playing
        self._playing = False
        if (not self.mixer_ready or self.pygame is None or not was_playing):
            return {"event": "ok"}
        try:
            mixer = self.pygame.mixer
            if mixer.get_init():
                mixer.music.stop()
                mixer.music.unload()
        except Exception:
            pass
        return {"event": "ok"}

    def do_shutdown(self) -> dict:
        """Terminal: stop playback, release mixer, mark session closed."""
        self._shutdown = True
        self._playing = False
        if self.pygame is not None:
            try:
                mixer = self.pygame.mixer
                if mixer.get_init():
                    mixer.music.stop()
                    mixer.music.unload()
                self._release_mixer()
            except Exception as exc:
                _err(f"shutdown cleanup failed: {exc}")
        return {"event": "bye"}

    def _release_mixer(self) -> None:
        """Quit the mixer only if THIS helper initialized it."""
        if not self._mixer_initialized_here or self.pygame is None:
            return
        try:
            if self.pygame.mixer.get_init():
                self.pygame.mixer.quit()
        except Exception:
            pass
        self._mixer_initialized_here = False
        self.mixer_ready = False


def run_helper(inp: TextIO, out: TextIO, audio: HelperAudio) -> int:
    """JSON-lines command loop. Returns process exit code.

    Pure stream logic — fully unit-testable without subprocesses.
    """
    audio._emit_event = lambda d: _reply(out, d)
    for line in inp:
        line = line.strip()
        if not line:
            continue
        try:
            msg = json.loads(line)
        except Exception as exc:
            _reply(out, {"event": "error", "err": f"bad-json: {exc}"})
            continue
        if not isinstance(msg, dict):
            _reply(out, {"event": "error", "err": "message-not-object"})
            continue
        op = msg.get("op")
        try:
            if op == "init":
                path = msg.get("path")
                if not isinstance(path, str) or not path:
                    _reply(out, {"event": "error", "err": "init-missing-path"})
                    continue
                _reply(out, audio.do_init(path))
            elif op == "play":
                fade = msg.get("fade_ms", 400)
                _reply(out, audio.do_play(fade if isinstance(fade, int) else 400))
            elif op == "fadeout":
                fade = msg.get("fade_ms", 1000)
                _reply(out, audio.do_fadeout(fade if isinstance(fade, int) else 1000))
            elif op == "stop":
                _reply(out, audio.do_stop())
            elif op == "shutdown":
                reply = audio.do_shutdown()
                _reply(out, reply)
                return 0
            else:
                _reply(out, {"event": "error", "err": f"unknown-op: {op!r}"})
        except Exception as exc:  # a command must never kill the helper
            _err(f"command {op!r} failed: {exc}")
            _reply(out, {"event": "error", "err": str(exc)})
    return 0  # stdin EOF -> clean shutdown


def helper_main() -> int:
    """Production entry — real stdin/stdout, real pygame."""
    _err(f"helper started pid={os.getpid()}")
    audio = HelperAudio()
    rc = run_helper(sys.stdin, sys.stdout, audio)
    _err(f"helper exiting rc={rc}")
    return rc


if __name__ == "__main__":
    sys.exit(helper_main())
