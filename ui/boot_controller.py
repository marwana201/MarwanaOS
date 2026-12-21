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

    FRAME_MS = 33  # ~30 FPS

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
        from core.startup_trace import mark as _startup_mark
        _startup_mark("boot_controller_init_enter")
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

        # Audio engine — MS-06aq: construction only spawns the worker and
        # enqueues init; pygame/mixer work happens off the UI thread.
        self.audio = BootAudioPlayer()
        _startup_mark("boot_audio_player_constructed")
        _startup_mark("boot_controller_init_done")

    def after(self, delay: int, callback: Callable[[], None]) -> str | None:
        if self.done:
            return None
        job = self.app.after(delay, callback)
        self.jobs.append(job)
        return job

    def cancel(self) -> None:
        # MS-06aq: end the audio session on EVERY cancel path — including
        # MarwanaOS.destroy() when finish() never ran — so the audio
        # worker shuts down instead of lingering until process exit.
        # Non-blocking enqueue only; finish() still calls audio.cleanup()
        # for the bounded join.
        audio = getattr(self, "audio", None)
        if audio is not None:
            try:
                audio.end_session()
            except Exception:
                pass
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

    def _tween(self, duration_ms: int, update: Callable[[float, float], None], complete: Callable[[], None]) -> None:
        """Wall-clock synchronized frame pacing."""
        if duration_ms <= 0:
            update(1.0, self._get_elapsed())
            complete()
            return

        t_start = time.perf_counter()
        target_dur_sec = duration_ms / 1000.0
        pace_ms = float(self.FRAME_MS)

        def tick() -> None:
            nonlocal pace_ms
            if self.done:
                return
            now = time.perf_counter()
            elapsed_sec = now - t_start
            linear = min(1.0, elapsed_sec / target_dur_sec)

            update(linear, self._get_elapsed())

            if linear < 1.0:
                loop_took = (time.perf_counter() - now) * 1000.0
                # Adaptive pacing: when a draw+decode-poll cycle can't fit
                # the 33 ms budget (slower CPU / HiDPI canvas), back off to
                # ~21 fps instead of letting stale frames bunch up — the
                # judder users saw on weaker laptops. Recovers to 30 fps
                # when the machine can keep up again.
                if loop_took > pace_ms * 0.75:
                    pace_ms = min(48.0, pace_ms + 4.0)
                else:
                    pace_ms = max(float(self.FRAME_MS), pace_ms - 1.0)
                delay = max(5, int(pace_ms - loop_took))
                self.after(delay, tick)
            else:
                complete()

        tick()

    def start(self) -> None:
        """Begin Phase 1: Awakening, start video decoder and synchronized soundtrack."""
        from core.startup_trace import mark as _startup_mark
        _startup_mark("boot_controller_start_begin")
        _startup_mark("boot_controller_start_enter")
        self._escape_binding = self.app.bind("<Escape>", self.skip, add="+")
        self._start_time = time.perf_counter()

        # Start video decoder. MS-06am: the canvas is not mapped yet at this
        # point, so winfo_width/height report 1x1 — seed from the real
        # screen geometry instead; the first Configure corrects it anyway.
        if hasattr(self.renderer, "player") and self.renderer.player:
            canvas = self.renderer.canvas
            _startup_mark("boot_controller_resolution_begin")
            w = canvas.winfo_screenwidth() or canvas.winfo_width()
            h = canvas.winfo_screenheight() or canvas.winfo_height()
            self.renderer.player.set_target_resolution(max(int(w), 2), max(int(h), 2))
            _startup_mark("boot_controller_resolution_done")
            _startup_mark("boot_controller_player_start_begin")
            self.renderer.player.start()
            _startup_mark("boot_controller_player_start_done")

        _startup_mark("boot_controller_config_begin")
        settings = load_config()
        boot = settings.get("boot", {})
        # VLOEIENDHEID F-01: motion_enabled() is the single authority —
        # the legacy boot.reduced_motion flag is already folded into
        # motion.enabled by the config merge.
        from ui.motion import motion_enabled
        animated = (boot.get("enabled", True) and motion_enabled())
        _startup_mark("boot_controller_config_done")
        if not animated:
            self.verify(instant=True)
            _startup_mark("boot_controller_start_done")
            return

        # Start audio playback synchronized with video start (400ms fade-in)
        self.audio.play(fade_in_ms=400)

        _startup_mark("boot_controller_set_state_begin")
        self.renderer.set_state(1, 0.0, elapsed=0.0)
        _startup_mark("boot_controller_set_state_done")
        self._tween(self.AWAKENING_MS,
                    lambda prog, el: self.renderer.set_state(1, prog, elapsed=el),
                    self._start_momentum)
        # tick() executes synchronously once inside _tween before it returns.
        _startup_mark("boot_controller_first_tick")
        _startup_mark("boot_controller_start_done")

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

        # Ensure audio and video resources are cleanly halted and closed
        self.audio.cleanup()

        if hasattr(self.renderer, "cleanup"):
            try:
                self.renderer.cleanup()
            except Exception:
                pass
        self._prepare_desktop()
        self.on_complete()
