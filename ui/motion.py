"""Shared subtle motion helpers for MarwanaOS surfaces.

Everything respects the user's ``motion`` settings (enabled + speed) so the
OS stays calm when reduced motion is requested. Only ``after`` callbacks —
no extra threads, fully cancellable by widget destruction.
"""
from __future__ import annotations

from typing import Any, Callable

from core.config import load_config

_SPEEDS = {"fast": 120, "normal": 190, "calm": 300}


def _settings() -> dict:
    try:
        return load_config().get("motion", {})
    except Exception:
        return {}


def motion_enabled() -> bool:
    return bool(_settings().get("enabled", True))


def _duration() -> int:
    return _SPEEDS.get(_settings().get("speed"), 190)


def fade_in(widget: Any, steps: int = 10, step_ms: int | None = None,
            on_done: Callable[[], None] | None = None) -> None:
    """Fade a toplevel/window from transparent to fully opaque."""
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


def slide_rise(widget: Any, dy: int = 14, steps: int = 5,
               step_ms: int = 20) -> None:
    """Geometry-only vertical slide for toplevels — no alpha channel.

    ``-alpha`` per frame forces expensive layered-window updates on
    Windows; pure window moves are dramatically cheaper on weak GPUs.
    """
    if not motion_enabled():
        return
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


def animate_popup(widget: Any, dy: int = -14, steps: int = 8) -> None:
    """Standard entrance for app dialogs/popups: gentle drop + fade."""
    try:
        slide_fade_in(widget, dy=dy, steps=steps, step_ms=max(10, _duration() // steps))
    except Exception:
        pass


def slide_widget(widget: Any, attr: str, start: int, end: int, steps: int = 10,
                 step_ms: int | None = None, on_done: Callable[[], None] | None = None) -> None:
    """Animate a numeric place/pack option (e.g. ``y`` or ``x``) with ease-out."""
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
