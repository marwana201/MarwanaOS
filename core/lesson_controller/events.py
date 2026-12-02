"""Event publishers for the Lesson Controller.

Event names live in ``core.event_catalog.LessonEvents``. Publishing
happens ONLY after a successful state commit, and outside the state
lock. Every publish is best-effort — the EventBus must never break a
transition.
"""
from __future__ import annotations

from typing import Any

from core.event_catalog import LessonEvents

PUBLISHER = "lesson_controller"


def _publish(name: str, data: dict[str, Any]) -> None:
    try:
        from core.event_bus import event_bus
        event_bus.publish(name, data=data, publisher=PUBLISHER)
    except Exception:
        pass


def _payload(state: Any) -> dict[str, Any]:
    """Compact state hint — consumers re-read snapshot() for truth."""
    return {
        "mode": state.mode.value,
        "environment": state.environment.value,
        "revision": state.revision,
        "started_at": state.started_at,
        "last_transition_at": state.last_transition_at,
    }


def publish_started(state: Any) -> None:
    _publish(LessonEvents.STARTED, _payload(state))


def publish_paused(state: Any) -> None:
    _publish(LessonEvents.PAUSED, _payload(state))


def publish_resumed(state: Any) -> None:
    _publish(LessonEvents.RESUMED, _payload(state))


def publish_ending(state: Any) -> None:
    _publish(LessonEvents.ENDING, _payload(state))


def publish_ended(state: Any) -> None:
    _publish(LessonEvents.ENDED, _payload(state))


def publish_mode_changed(previous: Any, current: Any) -> None:
    _publish(LessonEvents.MODE_CHANGED, {
        "from": previous.mode.value,
        "to": current.mode.value,
        "revision": current.revision,
    })


def publish_environment_changed(previous_env: str, current: Any) -> None:
    _publish(LessonEvents.ENVIRONMENT_CHANGED, {
        "from": previous_env,
        "to": current.environment.value,
        "mode": current.mode.value,
        "revision": current.revision,
    })
