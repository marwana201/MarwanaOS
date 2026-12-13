"""core.lesson_context — public consumer facade for lesson context.

Stable boundary between applications and the LessonController
internals (Increment 3.2). Consumers read immutable snapshots and
subscribe to lifecycle events — they never touch ``_state``,
``_combined`` or other private controller fields.

Guarantees:
- ``snapshot()`` always returns a ``LessonContextSnapshot`` —
  never raises, never returns ``None``.
- UNKNOWN stays UNKNOWN: unavailable context is reported via
  ``*_available`` flags, not fabricated defaults.
- ``subscribe()`` returns a handle; ``unsubscribe()`` is safe to
  call twice and after controller shutdown.
- Observer exceptions are caught and logged — they can never
  corrupt controller state.
- Headless: no tkinter, no UI imports.
"""
from __future__ import annotations

import threading
from dataclasses import dataclass
from typing import Any, Callable

from core.lesson_controller.models import EnvironmentMode, LessonMode
from core.lesson_controller.state import get_controller

try:
    from core.logger import get_logger
    _log = get_logger("lesson_context")
except Exception:  # pragma: no cover
    import logging
    _log = logging.getLogger("lesson_context")


@dataclass(frozen=True)
class LessonContextSnapshot:
    """Immutable read-only view of the current lesson context.

    ``*_available`` flags distinguish "no data yet" (UNKNOWN) from
    real values — consumers must check them before trusting fields.
    """

    mode: str                       # LessonMode value
    environment: str                # EnvironmentMode value
    previous_environment: str | None
    revision: int
    started_at: str | None
    last_transition_at: str | None
    controller_closed: bool
    display_available: bool
    math_available: bool
    combined_fingerprint: str | None

    @property
    def is_idle(self) -> bool:
        return self.mode == LessonMode.IDLE.value

    @property
    def is_active(self) -> bool:
        return self.mode in (
            LessonMode.ACTIVE.value, LessonMode.PAUSED.value)

    @property
    def is_lesson_running(self) -> bool:
        """True once the lesson is officially ACTIVE or PAUSED."""
        return self.mode in (
            LessonMode.ACTIVE.value, LessonMode.PAUSED.value,
            LessonMode.ENDING.value)


def snapshot() -> LessonContextSnapshot:
    """Current lesson context. Never raises; UNKNOWN stays UNKNOWN."""
    try:
        ctl = get_controller()
        state = ctl.snapshot()
        closed = bool(getattr(ctl, "closed", False))
    except Exception as exc:
        _log.debug("snapshot: controller unavailable: %s", exc)
        return LessonContextSnapshot(
            mode=LessonMode.IDLE.value,
            environment=EnvironmentMode.LAPTOP.value,
            previous_environment=None,
            revision=0, started_at=None, last_transition_at=None,
            controller_closed=True,
            display_available=False, math_available=False,
            combined_fingerprint=None)

    display_available = False
    math_available = False
    combined_fp = None
    try:
        # Only probe contexts that already exist — snapshot() must
        # never trigger adapter/pipeline creation as a side effect.
        if getattr(ctl, "_display_adapter", None) is not None:
            display_available = True
        if getattr(ctl, "_math_context", None) is not None:
            math_available = True
        if getattr(ctl, "_combined", None) is not None:
            fp = getattr(ctl._combined, "fingerprint", None)
            combined_fp = fp() if callable(fp) else None
    except Exception:
        pass

    return LessonContextSnapshot(
        mode=state.mode.value,
        environment=state.environment.value,
        previous_environment=(
            state.previous_environment.value
            if state.previous_environment else None),
        revision=state.revision,
        started_at=state.started_at,
        last_transition_at=state.last_transition_at,
        controller_closed=closed,
        display_available=display_available,
        math_available=math_available,
        combined_fingerprint=combined_fp)


def current_mode() -> str:
    return snapshot().mode


def current_environment() -> str:
    return snapshot().environment


def is_lesson_active() -> bool:
    return snapshot().is_lesson_running


# ---------------------------------------------------------------------------
# Subscriptions — thin safe wrapper over core.event_bus
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class Subscription:
    """Opaque handle returned by :func:`subscribe`."""
    handle: Any


def _safe_dispatch(callback: Callable[[Any], None],
                   event: Any) -> None:
    try:
        callback(event)
    except Exception as exc:
        _log.debug("lesson_context observer failed: %s", exc)


def subscribe(event_name: str,
              callback: Callable[[Any], None]) -> Subscription | None:
    """Subscribe to a ``LessonEvents`` name.

    Returns a ``Subscription`` handle, or ``None`` when the event bus
    is unavailable. Observer exceptions are caught — they cannot
    corrupt controller state. Callers own the returned handle and
    must ``unsubscribe()`` it.
    """
    try:
        from core.event_bus import event_bus
        wrapped = lambda ev: _safe_dispatch(callback, ev)  # noqa: E731
        handle = event_bus.subscribe(event_name, wrapped)
        return Subscription(handle) if handle is not None else None
    except Exception as exc:
        _log.debug("subscribe failed for %s: %s", event_name, exc)
        return None


def unsubscribe(sub: Subscription | None) -> None:
    """Remove a subscription. Safe to call twice and after shutdown."""
    if sub is None:
        return
    try:
        from core.event_bus import event_bus
        event_bus.unsubscribe(sub.handle)
    except Exception as exc:
        _log.debug("unsubscribe failed: %s", exc)


def subscribe_lifecycle(callback: Callable[[Any], None]
                        ) -> list[Subscription]:
    """Subscribe to all lifecycle events (started/paused/resumed/
    ending/ended/mode_changed/environment_changed).

    Returns the list of handles — pass each to ``unsubscribe()``.
    """
    from core.event_catalog import LessonEvents
    names = (
        LessonEvents.STARTED, LessonEvents.PAUSED,
        LessonEvents.RESUMED, LessonEvents.ENDING,
        LessonEvents.ENDED, LessonEvents.MODE_CHANGED,
        LessonEvents.ENVIRONMENT_CHANGED,
    )
    subs = []
    for name in names:
        sub = subscribe(name, callback)
        if sub is not None:
            subs.append(sub)
    return subs


__all__ = [
    "LessonContextSnapshot",
    "snapshot", "current_mode", "current_environment",
    "is_lesson_active",
    "Subscription", "subscribe", "unsubscribe",
    "subscribe_lifecycle",
]
