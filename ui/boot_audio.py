"""MarwanaOS Signature Boot 2.2 — Audio Engine (MS-06aq: resilient worker).

Provides non-blocking, cinematic soundtrack playback for the OS boot experience:
- Zero extra external dependencies (uses pre-installed pygame.mixer)
- Smooth fade-in on startup (~400 ms)
- Smooth fade-out on desktop transition (~1200 ms) or Escape (~350 ms)
- Completely non-blocking and robust against missing files or audio driver issues
- Safe cleanup of resources without lingering background streams

MS-06ak Strategy C / MS-06aq: ALL pygame/SDL mixer calls run on ONE
dedicated daemon worker thread, driven by a bounded command queue. The UI
thread only enqueues commands — ``pygame.mixer.init()`` can block ~8 s on
hosts without an audio endpoint (MS-06ai) and must never sit on the startup
path. pygame.mixer is not internally serialized for multi-threaded callers,
so single-owner threading is the provably safe model.
"""

from __future__ import annotations

import logging
import queue
import threading
from pathlib import Path
from typing import Any

from core.config import resource_path

logger = logging.getLogger("MarwanaOS.BootAudio")

# Bounded command queue — the boot audio lifecycle issues only a handful of
# commands (init, play, fadeout, stop, shutdown); 32 is far beyond any real
# accumulation while guaranteeing the UI thread can never block on a full
# queue of stale work.
_CMD_QUEUE_MAX = 32
# Upper bound for the UI-thread wait during cleanup(). The worker may be
# inside an uninterruptible mixer.init(); we never wait for that — the
# daemon thread finishes it, sees the session is over, releases the mixer
# and exits on its own.
_SHUTDOWN_JOIN_S = 0.5


class BootAudioPlayer:
    """UI-thread façade; the worker thread owns every pygame/mixer call."""

    def __init__(self, audio_path: str | Path | None = None) -> None:
        if audio_path is None:
            audio_path = Path(resource_path("assets", "boot", "signature_audio.mp3"))
        self.audio_path = Path(audio_path)
        self.is_available = False
        self._mixer_initialized_here = False
        self._playing = False

        # Session lifecycle: False once end_session()/cleanup() runs.
        # The worker checks it before any audible action and immediately
        # releases a mixer that finished initializing after session end.
        self._session_active = True
        # Set once the init attempt has completed (success or failure) —
        # deterministic test/diagnostic hook, no UI use.
        self.init_done = threading.Event()

        self._cmd_q: "queue.Queue[tuple[str, Any]]" = queue.Queue(maxsize=_CMD_QUEUE_MAX)
        self._worker = threading.Thread(
            target=self._worker_loop, daemon=True, name="marwanaos-boot-audio")
        self._worker.start()
        self._submit("init", None)

    # ------------------------------------------------------------------
    # UI-thread API (non-blocking enqueues only — never touches pygame)
    # ------------------------------------------------------------------

    def _submit(self, op: str, arg: Any = None) -> None:
        try:
            self._cmd_q.put_nowait((op, arg))
        except queue.Full:
            logger.debug("Boot audio command queue full; dropped %s", op)

    def play(self, fade_in_ms: int = 400) -> bool:
        """Request soundtrack playback with a gentle fade-in."""
        self._submit("play", fade_in_ms)
        return True

    def fadeout_and_stop(self, fade_ms: int = 1000) -> None:
        """Request a gradual fade-out (SDL-side, non-blocking)."""
        self._submit("fadeout", fade_ms)

    def stop(self) -> None:
        """Request immediate playback stop."""
        self._submit("stop", None)

    def end_session(self) -> None:
        """Terminate the audio session without waiting (cancel/destroy path).

        Idempotent and non-blocking: marks the session inactive and queues
        the terminal shutdown command. The worker performs the actual
        pygame teardown on its own thread.
        """
        if not self._session_active:
            return
        self._session_active = False
        self._submit("shutdown", None)

    def cleanup(self) -> None:
        """End the session and wait (bounded) for worker teardown."""
        self.end_session()
        self._worker.join(timeout=_SHUTDOWN_JOIN_S)
        self.is_available = False

    # ------------------------------------------------------------------
    # Worker thread — sole owner of every pygame/mixer call
    # ------------------------------------------------------------------

    def _worker_loop(self) -> None:
        # MS-06az: thread spawn -> loop entry latency (scheduler evidence).
        from core.startup_trace import mark as _startup_mark
        _startup_mark("audio_worker_loop_enter")
        while True:
            try:
                op, arg = self._cmd_q.get()
            except Exception:
                continue
            try:
                if op == "init":
                    self._do_init()
                elif op == "play":
                    self._do_play(arg if isinstance(arg, int) else 400)
                elif op == "fadeout":
                    self._do_fadeout(arg if isinstance(arg, int) else 1000)
                elif op == "stop":
                    self._do_stop()
                elif op == "shutdown":
                    self._do_shutdown()
                    return
            except Exception as err:  # never let a command kill the worker
                logger.debug("Boot audio worker command %s failed: %s", op, err)

    def _do_init(self) -> None:
        """Check asset, import pygame, init mixer — all off the UI thread."""
        from core.startup_trace import mark as _startup_mark
        _startup_mark("audio_init_enter")
        try:
            if not self.audio_path.is_file():
                logger.debug("Signature boot audio file not found: %s", self.audio_path)
                return
            try:
                _startup_mark("audio_pygame_import_begin")
                import pygame
                _startup_mark("audio_pygame_import_done")
                mixer = pygame.mixer
                if not mixer.get_init():
                    # Initialize pygame mixer with standard high quality parameters
                    # buffer=1024 ensures ultra-low latency without pops
                    _startup_mark("audio_mixer_init_begin")
                    mixer.init(frequency=44100, size=-16, channels=2, buffer=1024)
                    self._mixer_initialized_here = True
                    _startup_mark("audio_mixer_init_done")
            except Exception as err:
                logger.debug("Audio mixer initialization failed (safe fallback to visual-only boot): %s", err)
                self.is_available = False
                return

            if self._session_active:
                self.is_available = True
            else:
                # Init finished after the boot session ended — release the
                # mixer immediately, never allow late playback.
                self._release_mixer(pygame)
        finally:
            self.init_done.set()
            _startup_mark("audio_init_done")

    def _do_play(self, fade_in_ms: int) -> None:
        if not self.is_available or not self._session_active or self._playing:
            return
        from core.startup_trace import mark as _startup_mark
        _startup_mark("audio_play_enter")
        try:
            import pygame
            _startup_mark("audio_music_load_begin")
            pygame.mixer.music.load(str(self.audio_path))
            _startup_mark("audio_music_load_done")
            pygame.mixer.music.set_volume(0.85)
            pygame.mixer.music.play(loops=0, start=0.0, fade_ms=fade_in_ms)
            _startup_mark("audio_play_done")
            self._playing = True
        except Exception as err:
            logger.debug("Failed to play boot audio: %s", err)
            self._playing = False

    def _do_fadeout(self, fade_ms: int) -> None:
        if not self.is_available or not self._playing or not self._session_active:
            return
        try:
            import pygame
            if pygame.mixer.get_init() and pygame.mixer.music.get_busy():
                pygame.mixer.music.fadeout(fade_ms)
        except Exception:
            pass

    def _do_stop(self) -> None:
        self._playing = False
        if not self.is_available:
            return
        try:
            import pygame
            if pygame.mixer.get_init():
                pygame.mixer.music.stop()
                pygame.mixer.music.unload()
        except Exception:
            pass

    def _release_mixer(self, pygame: Any) -> None:
        """Quit the mixer only if THIS instance initialized it."""
        if not self._mixer_initialized_here:
            return
        try:
            if pygame.mixer.get_init():
                pygame.mixer.quit()
        except Exception:
            pass
        self._mixer_initialized_here = False
        self.is_available = False

    def _do_shutdown(self) -> None:
        """Terminal command: stop playback, release mixer, exit worker."""
        self._playing = False
        self._session_active = False
        try:
            import pygame
            if pygame.mixer.get_init():
                pygame.mixer.music.stop()
                pygame.mixer.music.unload()
            self._release_mixer(pygame)
        except Exception:
            pass
        self.is_available = False
