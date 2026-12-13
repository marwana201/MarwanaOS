"""Shared subtle motion helpers for MarwanaOS surfaces.

Everything respects the user's ``motion`` settings (enabled + speed) so the
OS stays calm when reduced motion is requested. Only ``after`` callbacks —
no extra threads, fully cancellable by widget destruction.
"""
from __future__ import annotations

from typing import Any, Callable

from core.config import load_config

SPEEDS = {"fast": 120, "normal": 190, "calm": 300, "minimal": 60}

# WP-DS-01: ~60 ms is the design baseline for subtle interaction
# feedback (hover/press/state ticks). It is the "minimal" speed tier's
# total transition budget — a reference for new micro-interactions,
# not a mandated duration for entrances/transitions (those scale with
# transition_ms()). Reduced-motion users get 0 via motion_enabled().
INTERACTION_MS = SPEEDS["minimal"]


def _settings() -> dict:
    try:
        return load_config().get("motion", {})
    except Exception:
        return {}


def motion_enabled() -> bool:
    """Master switch for nonessential interface motion.

    ``core.config`` folds the legacy ``boot.reduced_motion`` flag into
    ``motion.enabled`` at merge time, so this single query is the
    authoritative reduced-motion preference for the whole OS.
    """
    return bool(_settings().get("enabled", True))


def motion_speed() -> str:
    """Normalized motion speed: ``fast`` | ``normal`` | ``calm`` |
    ``minimal`` (VLOEIENDHEID F-18 — near-instant eased feedback,
    the intermediate tier between full motion and disabled)."""
    speed = _settings().get("speed", "normal")
    return speed if speed in SPEEDS else "normal"


def transition_ms() -> int:
    """Total transition duration in ms for the configured speed."""
    return SPEEDS.get(motion_speed(), SPEEDS["normal"])


def _duration() -> int:
    return transition_ms()


def _steps(count: int) -> int:
    """Scale animation step count by the adaptive performance profile.

    LIGHT renders fewer steps per tween — same duration, less per-frame
    work. Balanced/high keep the requested count. Floor of 3 keeps the
    easing readable.
    """
    try:
        from core.perf_profile import animation_budget
        return max(3, round(count * animation_budget()))
    except Exception:
        return count


def fade_in(widget: Any, steps: int = 10, step_ms: int | None = None,
            on_done: Callable[[], None] | None = None) -> None:
    """Fade a toplevel/window from transparent to fully opaque."""
    steps = _steps(steps)
    if not motion_enabled():
        if on_done:
            on_done()
        return
    try:
        widget.wm_attributes("-alpha", 0.0)
    except Exception:
        if on_done:
            on_done()
        return
    if step_ms is None:
        step_ms = max(12, _duration() // steps)

    def tick(i: int) -> None:
        try:
            if not widget.winfo_exists():
                return
            widget.wm_attributes("-alpha", min(1.0, i / steps))
            if i < steps:
                widget.after(step_ms, lambda: tick(i + 1))
            elif on_done:
                on_done()
        except Exception:
            pass

    widget.after(step_ms, lambda: tick(1))


def slide_fade_in(widget: Any, dy: int = -28, steps: int = 10,
                  step_ms: int | None = None) -> None:
    """Fade in a toplevel while sliding it vertically by ``dy`` pixels.

    The widget's current geometry is captured on the first idle tick, then
    the window animates from ``y + dy`` to ``y`` while fading in.
    """
    steps = _steps(steps)
    if not motion_enabled():
        return
    try:
        widget.wm_attributes("-alpha", 0.0)
    except Exception:
        return
    if step_ms is None:
        step_ms = max(12, _duration() // steps)
    state: dict[str, Any] = {}

    def start() -> None:
        try:
            if not widget.winfo_exists():
                return
            geo = widget.geometry()  # e.g. "680x460+120+80"
            parts = geo.replace("x", " ").replace("+", " ").split()
            if len(parts) >= 4:
                state["x"], state["y"] = int(parts[2]), int(parts[3])
            else:
                state["x"], state["y"] = 0, 0
        except Exception:
            state["x"], state["y"] = 0, 0
        tick(1)

    def tick(i: int) -> None:
        try:
            if not widget.winfo_exists():
                return
            t = i / steps
            eased = (1 - ((1 - t) ** 3))  # ease-out cubic
            widget.wm_attributes("-alpha", min(1.0, t))
            widget.geometry(f"+{state['x']}+{round(state['y'] + dy * (1 - eased))}")
            if i < steps:
                widget.after(step_ms, lambda: tick(i + 1))
        except Exception:
            pass

    widget.after_idle(start)


def slide_fade_out(widget: Any, dy: int = 20, steps: int = 6,
                   on_done: Callable[[], None] | None = None) -> None:
    """Fade a toplevel out while sliding it ``dy`` px down, then ``on_done``.

    Counterpart of :func:`slide_fade_in` for close animations. The final
    callback fires exactly once, even when the widget dies mid-animation.
    """
    fired = {"done": False}

    def finish() -> None:
        if not fired["done"]:
            fired["done"] = True
            if on_done:
                try:
                    on_done()
                except Exception:
                    pass

    steps = _steps(steps)
    if not motion_enabled():
        finish()
        return
    step_ms = max(12, _duration() // steps)
    state: dict[str, Any] = {}

    def start() -> None:
        try:
            if not widget.winfo_exists():
                finish()
                return
            geo = widget.geometry()
            parts = geo.replace("x", " ").replace("+", " ").split()
            state["x"], state["y"] = (
                (int(parts[2]), int(parts[3])) if len(parts) >= 4 else (0, 0))
        except Exception:
            state["x"], state["y"] = 0, 0
        tick(1)

    def tick(i: int) -> None:
        try:
            if not widget.winfo_exists():
                finish()
                return
            t = i / steps
            eased = t * t * (3 - 2 * t)  # smoothstep
            widget.wm_attributes("-alpha", max(0.0, 1.0 - t))
            widget.geometry(f"+{state['x']}+{round(state['y'] + dy * eased)}")
            if i < steps:
                widget.after(step_ms, lambda: tick(i + 1))
            else:
                finish()
        except Exception:
            finish()

    widget.after_idle(start)


def slide_rise(widget: Any, dy: int = 14, steps: int = 5,
               step_ms: int | None = None) -> None:
    """Geometry-only vertical slide for toplevels — no alpha channel.

    ``-alpha`` per frame forces expensive layered-window updates on
    Windows; pure window moves are dramatically cheaper on weak GPUs.
    ``step_ms=None`` derives the step interval from the configured
    motion speed so the total duration follows the user preference.
    """
    steps = _steps(steps)
    if not motion_enabled():
        return
    if step_ms is None:
        step_ms = max(12, _duration() // steps)
    state: dict[str, Any] = {}

    def start() -> None:
        try:
            if not widget.winfo_exists():
                return
            geo = widget.geometry()
            parts = geo.replace("x", " ").replace("+", " ").split()
            state["x"], state["y"] = (
                (int(parts[2]), int(parts[3])) if len(parts) >= 4 else (0, 0))
            widget.geometry(f"+{state['x']}+{state['y'] + dy}")
        except Exception:
            state["x"], state["y"] = 0, 0
        tick(1)

    def tick(i: int) -> None:
        try:
            if not widget.winfo_exists():
                return
            t = i / steps
            eased = 1 - ((1 - t) ** 3)
            widget.geometry(
                f"+{state['x']}+{round(state['y'] + dy * (1 - eased))}")
            if i < steps:
                widget.after(step_ms, lambda: tick(i + 1))
        except Exception:
            pass

    widget.after_idle(start)


def slide_drop(widget: Any, dy: int = 16, steps: int = 5,
               step_ms: int | None = None, on_done: Callable[[], None] | None = None) -> None:
    """Geometry-only downward slide for toplevels — cheap window moves,
    no ``-alpha`` (which forces expensive layered-window updates).
    ``step_ms=None`` derives the step interval from the configured
    motion speed."""
    steps = _steps(steps)
    if not motion_enabled():
        if on_done:
            on_done()
        return
    if step_ms is None:
        step_ms = max(12, _duration() // steps)
    state: dict[str, Any] = {}

    def start() -> None:
        try:
            if not widget.winfo_exists():
                if on_done:
                    on_done()
                return
            geo = widget.geometry()
            parts = geo.replace("x", " ").replace("+", " ").split()
            state["x"], state["y"] = (
                (int(parts[2]), int(parts[3])) if len(parts) >= 4 else (0, 0))
        except Exception:
            state["x"], state["y"] = 0, 0
        tick(1)

    def tick(i: int) -> None:
        try:
            if not widget.winfo_exists():
                if on_done:
                    on_done()
                return
            t = i / steps
            eased = t * t  # ease-in — accelerating away feels natural
            widget.geometry(
                f"+{state['x']}+{round(state['y'] + dy * eased)}")
            if i < steps:
                widget.after(step_ms, lambda: tick(i + 1))
            elif on_done:
                on_done()
        except Exception:
            if on_done:
                on_done()

    widget.after_idle(start)


def animate_popup(widget: Any, dy: int = -14, steps: int = 8) -> None:
    """Standard entrance for app dialogs/popups: gentle drop + fade."""
    try:
        slide_fade_in(widget, dy=dy, steps=steps, step_ms=max(10, _duration() // steps))
    except Exception:
        pass


def slide_widget(widget: Any, attr: str, start: int, end: int, steps: int = 10,
                 step_ms: int | None = None, on_done: Callable[[], None] | None = None) -> None:
    """Animate a numeric place/pack option (e.g. ``y`` or ``x``) with ease-out."""
    steps = _steps(steps)
    if not motion_enabled():
        try:
            widget.place_configure(**{attr: end})
        except Exception:
            pass
        if on_done:
            on_done()
        return
    if step_ms is None:
        step_ms = max(12, _duration() // steps)

    def tick(i: int) -> None:
        try:
            if not widget.winfo_exists():
                return
            t = i / steps
            eased = 1 - ((1 - t) ** 3)
            widget.place_configure(**{attr: round(start + (end - start) * eased)})
            if i < steps:
                widget.after(step_ms, lambda: tick(i + 1))
            elif on_done:
                on_done()
        except Exception:
            pass

    widget.after_idle(lambda: tick(1))
