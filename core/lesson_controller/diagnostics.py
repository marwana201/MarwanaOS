"""Compact diagnostics for the Lesson Controller.

Surfaces only what later phases (Display Guard integration panel,
automated tests) need: current mode/environment, transition counters,
last success/rejection and lifecycle status. No dashboard.
"""
from __future__ import annotations

from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:  # pragma: no cover
    from core.lesson_controller.state import LessonController


def describe(controller: "LessonController") -> dict[str, Any]:
    state = controller.snapshot()
    uptime = None
    if controller._started_monotonic:  # noqa: SLF001 - internal diag
        import time
        uptime = round(time.monotonic() - controller._started_monotonic, 1)
    return {
        "mode": state.mode.value,
        "environment": state.environment.value,
        "previous_environment": (
            state.previous_environment.value
            if state.previous_environment else None),
        "started_at": state.started_at,
        "last_transition_at": state.last_transition_at,
        "revision": state.revision,
        "pending_transition": state.pending_transition,
        "active_seconds": uptime,
        "transitions_ok": controller._transitions_ok,      # noqa: SLF001
        "transitions_failed": controller._transitions_failed,  # noqa: SLF001
        "last_success": controller._last_success,          # noqa: SLF001
        "last_rejected": controller._last_rejected,        # noqa: SLF001
        "closed": controller.closed,
    }
