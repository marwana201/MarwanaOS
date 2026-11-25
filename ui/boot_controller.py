"""MarwanaOS Signature Boot 2.2 — High-Precision Controller with Audio Synchronization.
Synchronized with wall-clock video playback at ~30 FPS and cinematic audio soundtrack.
"""

from __future__ import annotations

import math
import time
from typing import Any, Callable

from core.config import load_config
from ui.boot_audio import BootAudioPlayer
from ui.boot_status import checks


class BootController:
    """Coordinates video playback, audio soundtrack, diagnostic checks and smooth handoff."""

    FRAME_MS = 24  # ~42 FPS pacing for extra-smooth tweens

    AWAKENING_MS = 1400
    MOMENTUM_MS = 2200
    STATUS_STEP_MS = 500  # 5 steps * 500ms = 2500ms
    IDENTITY_MS = 1800
    TRANSITION_MS = 1600

    @classmethod
    def planned_duration_ms(cls, status_count: int = 5) -> int:
        return (cls.AWAKENING_MS + cls.MOMENTUM_MS
                + max(0, status_count) * cls.STATUS_STEP_MS
                + cls.IDENTITY_MS + cls.TRANSITION_MS)

    def __init__(self, app: Any, renderer: Any, on_complete: Callable[[], None], on_prepare: Callable[[], None] | None = None) -> None:
        self.app = app
        self.renderer = renderer
        self.on_complete = on_complete
        self.on_prepare = on_prepare

        self.jobs: list[str] = []
        self.statuses: list[tuple[str, str]] = []
        self.done = False
        self.desktop_prepared = False
        self._escape_binding: str | None = None
        self._start_time: float | None = None

        # Audio engine
        self.audio = BootAudioPlayer()

    def after(self, delay: int, callback: Callable[[], None]) -> str | None:
        if self.done:
            return None
        job = self.app.after(delay, callback)
        self.jobs.append(job)
        return job

    def cancel(self) -> None:
        for job in self.jobs:
            try:
                self.app.after_cancel(job)
            except Exception:
                pass
        self.jobs.clear()
        if self._escape_binding:
            try:
                self.app.unbind("<Escape>", self._escape_binding)
            except Exception:
                pass
            self._escape_binding = None

    def _get_elapsed(self) -> float:
        if self._start_time is None:
            return 0.0
        return max(0.0, time.perf_counter() - self._start_time)

    @staticmethod
    def _ease(t: float, kind: str) -> float:
        """Organic easing so motion accelerates and settles instead of moving linearly."""
        t = min(1.0, max(0.0, t))
        if kind == "out":
            return 1.0 - (1.0 - t) ** 3
        if kind == "in":
            return t * t * t
        if kind == "linear":
            return t
        # smoothstep — gentle ease-in and ease-out
        return t * t * (3.0 - 2.0 * t)

    def _tween(self, duration_ms: int, update: Callable[[float, float], None], complete: Callable[[], None], ease: str = "io") -> None:
        """Wall-clock synchronized frame pacing."""
        if duration_ms <= 0:
            update(1.0, self._get_elapsed())
            complete()
            return

        t_start = time.perf_counter()
        target_dur_sec = duration_ms / 1000.0

        def tick() -> None:
            if self.done:
                return
            now = time.perf_counter()
            elapsed_sec = now - t_start
            linear = min(1.0, elapsed_sec / target_dur_sec)
            eased = self._ease(linear, ease)

            update(eased, self._get_elapsed())

            if linear < 1.0:
                loop_took = (time.perf_counter() - now) * 1000.0
                delay = max(5, int(self.FRAME_MS - loop_took))
                self.after(delay, tick)
            else:
                complete()

        tick()

    def start(self) -> None:
        """Begin Phase 1: Awakening, start video decoder and synchronized soundtrack."""
        self._escape_binding = self.app.bind("<Escape>", self.skip, add="+")
        self._start_time = time.perf_counter()

        # Start video decoder
        if hasattr(self.renderer, "player") and self.renderer.player:
            w = max(self.renderer.canvas.winfo_width(), 1)
            h = max(self.renderer.canvas.winfo_height(), 1)
            self.renderer.player.set_target_resolution(w, h)
            self.renderer.player.start()

        settings = load_config()
        boot = settings.get("boot", {})
        motion = settings.get("motion", {})
        animated = (boot.get("enabled", True) and motion.get("enabled", True)
                    and not boot.get("reduced_motion", False))
        if not animated:
            self.verify(instant=True)
            return

        # Start audio playback synchronized with video start (400ms fade-in)
        self.audio.play(fade_in_ms=400)

        self.renderer.set_state(1, 0.0, elapsed=0.0)
        self._tween(self.AWAKENING_MS,
                    lambda prog, el: self.renderer.set_state(1, prog, elapsed=el),
                    self._start_momentum)

    def _start_momentum(self) -> None:
        if self.done:
            return
        self.renderer.set_state(2, 0.0, elapsed=self._get_elapsed())
        self._tween(self.MOMENTUM_MS,
                    lambda prog, el: self.renderer.set_state(2, prog, elapsed=el),
                    self.verify)

    def verify(self, instant: bool = False) -> None:
        tasks = checks()
        self.renderer.set_state(3, 0.0, statuses=self.statuses, elapsed=self._get_elapsed())

        def step(idx: int = 0) -> None:
            if self.done:
                return
            if idx >= len(tasks):
                self._start_identity(instant)
                return

            task_name, check_func = tasks[idx]
            try:
                state = "READY" if check_func() else "WARNING"
            except Exception:
                state = "WARNING"
            self.statuses.append((task_name, state))

            def update_progress(p: float, el: float) -> None:
                overall_progress = (idx + p) / len(tasks)
                self.renderer.set_state(3, overall_progress, statuses=self.statuses, elapsed=el)

            if instant:
                update_progress(1.0, self._get_elapsed())
                step(idx + 1)
            else:
                self._tween(self.STATUS_STEP_MS, update_progress, lambda: step(idx + 1))

        step()

    def _start_identity(self, instant: bool = False) -> None:
        if self.done:
            return
        # Build the desktop early — during the identity phase there is ~3.4 s
        # of headroom before the reveal, so the handoff never hitches.
        self._prepare_desktop()
        self.renderer.set_state(4, 0.0, statuses=self.statuses, elapsed=self._get_elapsed())
        duration = 0 if instant else self.IDENTITY_MS
        self._tween(duration,
                    lambda prog, el: self.renderer.set_state(4, prog, statuses=self.statuses, elapsed=el),
                    lambda: self._start_transition(instant))

    def _start_transition(self, instant: bool = False) -> None:
        if self.done:
            return
        self._prepare_desktop()

        # Fade out audio over the transition duration (~1400 ms)
        if not instant:
            self.audio.fadeout_and_stop(fade_ms=self.TRANSITION_MS - 200)

        self.renderer.set_state(5, 0.0, statuses=self.statuses, elapsed=self._get_elapsed())
        duration = 0 if instant else self.TRANSITION_MS
        self._tween(duration,
                    lambda prog, el: self.renderer.set_state(5, prog, statuses=self.statuses, elapsed=el),
                    self.finish)

    def _prepare_desktop(self) -> None:
        if self.desktop_prepared:
            return
        self.desktop_prepared = True
        if self.on_prepare:
            try:
                self.on_prepare()
            except Exception:
                pass

    def skip(self, _event: Any = None) -> str:
        # Immediate clean stop of audio on Escape
        self.audio.fadeout_and_stop(fade_ms=300)
        self.finish()
        return "break"

    def finish(self) -> None:
        if self.done:
            return
        self.done = True
        self.cancel()
        self._prepare_desktop()
        self.on_complete()
        # Heavy teardown (decoder thread join, audio device release) is deferred
        # until after the reveal animation so it can't stall the final frames.
        try:
            self.app.after(700, self._cleanup_resources)
        except Exception:
            self._cleanup_resources()

    def _cleanup_resources(self) -> None:
        try:
            self.audio.cleanup()
        except Exception:
            pass
        try:
            if hasattr(self.renderer, "cleanup"):
                self.renderer.cleanup()
        except Exception:
            pass
