"""MarwanaOS Signature Boot 2.2 — Audio Engine.
Provides non-blocking, cinematic soundtrack playback for the OS boot experience:
- Zero extra external dependencies (uses pre-installed pygame.mixer)
- Smooth fade-in on startup (~400 ms)
- Smooth fade-out on desktop transition (~1200 ms) or Escape (~350 ms)
- Completely non-blocking and robust against missing files or audio driver issues
- Safe cleanup of resources without lingering background streams
"""

from __future__ import annotations

import logging
from pathlib import Path
from typing import Any

from core.config import resource_path

logger = logging.getLogger("MarwanaOS.BootAudio")


class BootAudioPlayer:
    """Manages playback, volume transitions and resource teardown for the boot theme."""

    def __init__(self, audio_path: str | Path | None = None) -> None:
        if audio_path is None:
            audio_path = Path(resource_path("assets", "boot", "signature_audio.mp3"))
        self.audio_path = Path(audio_path)
        self.is_available = False
        self._mixer_initialized_here = False
        self._playing = False

        self._init_audio()

    def _init_audio(self) -> None:
        """Safely check and prepare audio driver without throwing exceptions."""
        from core.startup_trace import mark as _startup_mark
        _startup_mark("audio_init_enter")
        if not self.audio_path.is_file():
            logger.debug("Signature boot audio file not found: %s", self.audio_path)
            _startup_mark("audio_init_done")
            return

        try:
            _startup_mark("audio_pygame_import_begin")
            import pygame
            _startup_mark("audio_pygame_import_done")
            if not pygame.mixer.get_init():
                # Initialize pygame mixer with standard high quality parameters
                # buffer=1024 ensures ultra-low latency without pops
                _startup_mark("audio_mixer_init_begin")
                pygame.mixer.init(frequency=44100, size=-16, channels=2, buffer=1024)
                self._mixer_initialized_here = True
                _startup_mark("audio_mixer_init_done")
            self.is_available = True
        except Exception as err:
            logger.debug("Audio mixer initialization failed (safe fallback to visual-only boot): %s", err)
            self.is_available = False
        _startup_mark("audio_init_done")

    def play(self, fade_in_ms: int = 400) -> bool:
        """Start playing the audio track with a gentle fade-in."""
        if not self.is_available:
            return False
        if self._playing:
            return True

        from core.startup_trace import mark as _startup_mark
        _startup_mark("audio_play_enter")
        try:
            _startup_mark("audio_music_load_begin")
            import pygame
            pygame.mixer.music.load(str(self.audio_path))
            _startup_mark("audio_music_load_done")
            pygame.mixer.music.set_volume(0.85)
            pygame.mixer.music.play(loops=0, start=0.0, fade_ms=fade_in_ms)
            _startup_mark("audio_play_done")
            self._playing = True
            return True
        except Exception as err:
            logger.debug("Failed to play boot audio: %s", err)
            self._playing = False
            return False

    def fadeout_and_stop(self, fade_ms: int = 1000) -> None:
        """Gradually fade out audio without blocking the caller."""
        if not self.is_available or not self._playing:
            return
        self._playing = False
        try:
            import pygame
            if pygame.mixer.get_init() and pygame.mixer.music.get_busy():
                pygame.mixer.music.fadeout(fade_ms)
        except Exception:
            pass

    def stop(self) -> None:
        """Immediately cease playback and free audio channel."""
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

    def cleanup(self) -> None:
        """Clean up audio engine resources."""
        self.stop()
        if self._mixer_initialized_here:
            try:
                import pygame
                if pygame.mixer.get_init():
                    pygame.mixer.quit()
            except Exception:
                pass
            self._mixer_initialized_here = False
        self.is_available = False
