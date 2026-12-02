"""Transition guards for the Lesson Controller state machine.

Guards are pure, independently testable predicates evaluated BEFORE
any state mutation. A rejected transition leaves state untouched and
produces no events. Fase 2.1 performs no external actions, so there is
deliberately no rollback engine yet — the contract reserves room for
``preconditions``/``verify`` callables in later phases.
"""
from __future__ import annotations

from typing import Callable

from core.lesson_controller.models import (
    EnvironmentMode,
    LessonMode,
)

# A guard receives (current_state, requested_environment_or_None) and
# returns None when the transition is allowed, or a rejection reason.
Guard = Callable[..., str | None]


def _require_mode(*allowed: LessonMode) -> Guard:
    def guard(state, *_args, **_kw) -> str | None:
        if state.mode not in allowed:
            return (f"cannot transition from {state.mode.value} "
                    f"(allowed: {', '.join(m.value for m in allowed)})")
        return None
    return guard


def _require_idle(state, *_args, **_kw) -> str | None:
    if state.mode != LessonMode.IDLE:
        return f"lesson already active ({state.mode.value})"
    return None


def _require_active(state, *_args, **_kw) -> str | None:
    if state.mode != LessonMode.ACTIVE:
        return f"environment change requires ACTIVE (now {state.mode.value})"
    return None


def _require_not_active(state, *_args, **_kw) -> str | None:
    if state.mode in (LessonMode.ACTIVE, LessonMode.PAUSED,
                      LessonMode.PREPARING, LessonMode.ENDING):
        return f"cannot start while {state.mode.value}"
    return None


def _valid_environment(state, env) -> str | None:
    try:
        EnvironmentMode(env)
    except (ValueError, TypeError):
        return f"unknown environment mode {env!r}"
    return None


def _different_environment(state, env) -> str | None:
    if env is None:
        return "environment mode required"
    if state.environment == EnvironmentMode(env):
        return "environment unchanged"
    return None


# ---------------------------------------------------------------------------
# Guard tables — evaluated in order; first failure rejects the transition.
# ---------------------------------------------------------------------------

LIFECYCLE_GUARDS: dict[str, list[Guard]] = {
    # name -> guards(current_state) -> reason|None
    "start": [_require_idle],
    "begin_active": [_require_mode(LessonMode.PREPARING)],
    "pause": [_require_mode(LessonMode.ACTIVE)],
    "resume": [_require_mode(LessonMode.PAUSED)],
    "end": [_require_mode(LessonMode.ACTIVE, LessonMode.PAUSED)],
    "finish": [_require_mode(LessonMode.ENDING)],
    "abort": [_require_mode(LessonMode.PREPARING)],
}

ENVIRONMENT_GUARDS: list[Guard] = [
    _require_active,
    _valid_environment,
    _different_environment,
]


def run_guards(guards: list[Guard], state, *args) -> str | None:
    """Evaluate guards in order; return first rejection reason."""
    for guard in guards:
        reason = guard(state, *args)
        if reason is not None:
            return reason
    return None
