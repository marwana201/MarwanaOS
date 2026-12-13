"""Structured workflow events for Release Management (R2).

UI-independent: a future Release Manager subscribes to these events from a
background worker; nothing here imports Tkinter or touches application state.
"""

from __future__ import annotations

import itertools
import threading
from dataclasses import dataclass, field
from datetime import datetime, timezone
from enum import Enum
from typing import Any, Callable, Protocol


class EventType(str, Enum):
    WORKFLOW_STARTED = "WORKFLOW_STARTED"
    STAGE_STARTED = "STAGE_STARTED"
    STAGE_PROGRESS = "STAGE_PROGRESS"
    STAGE_COMPLETED = "STAGE_COMPLETED"
    VALIDATION_WARNING = "VALIDATION_WARNING"
    VALIDATION_FAILED = "VALIDATION_FAILED"
    STATE_CHANGED = "STATE_CHANGED"
    WORKFLOW_BLOCKED = "WORKFLOW_BLOCKED"
    WORKFLOW_FAILED = "WORKFLOW_FAILED"
    WORKFLOW_CANCELLED = "WORKFLOW_CANCELLED"
    PREVIEW_READY = "PREVIEW_READY"
    DRY_RUN_COMPLETED = "DRY_RUN_COMPLETED"
    # R3 — candidate identity, integrity gates, approval, publication plan
    CANDIDATE_CREATED = "CANDIDATE_CREATED"
    INTEGRITY_CHECK_STARTED = "INTEGRITY_CHECK_STARTED"
    INTEGRITY_CHECK_COMPLETED = "INTEGRITY_CHECK_COMPLETED"
    INTEGRITY_CHECK_FAILED = "INTEGRITY_CHECK_FAILED"
    GATE_PASSED = "GATE_PASSED"
    GATE_FAILED = "GATE_FAILED"
    APPROVAL_REQUESTED = "APPROVAL_REQUESTED"
    APPROVAL_CREATED = "APPROVAL_CREATED"
    APPROVAL_REJECTED = "APPROVAL_REJECTED"
    APPROVAL_REVOKED = "APPROVAL_REVOKED"
    APPROVAL_INVALIDATED = "APPROVAL_INVALIDATED"
    APPROVAL_REVALIDATED = "APPROVAL_REVALIDATED"
    PUBLICATION_PLAN_CREATED = "PUBLICATION_PLAN_CREATED"
    PUBLICATION_PLAN_BLOCKED = "PUBLICATION_PLAN_BLOCKED"
    # R4 — controlled publication execution (simulation during R4)
    EXECUTION_REQUESTED = "EXECUTION_REQUESTED"
    EXECUTION_PREFLIGHT_STARTED = "EXECUTION_PREFLIGHT_STARTED"
    EXECUTION_PREFLIGHT_COMPLETED = "EXECUTION_PREFLIGHT_COMPLETED"
    EXECUTION_BLOCKED = "EXECUTION_BLOCKED"
    APPROVAL_RESERVED = "APPROVAL_RESERVED"
    APPROVAL_CONSUMED = "APPROVAL_CONSUMED"
    DRAFT_CREATION_STARTED = "DRAFT_CREATION_STARTED"
    DRAFT_CREATION_COMPLETED = "DRAFT_CREATION_COMPLETED"
    ASSET_UPLOAD_STARTED = "ASSET_UPLOAD_STARTED"
    ASSET_UPLOAD_COMPLETED = "ASSET_UPLOAD_COMPLETED"
    ASSET_UPLOAD_FAILED = "ASSET_UPLOAD_FAILED"
    REMOTE_ASSET_VERIFIED = "REMOTE_ASSET_VERIFIED"
    RELEASE_PUBLICATION_STARTED = "RELEASE_PUBLICATION_STARTED"
    RELEASE_PUBLICATION_COMPLETED = "RELEASE_PUBLICATION_COMPLETED"
    MANIFEST_SIGNING_STARTED = "MANIFEST_SIGNING_STARTED"
    MANIFEST_SIGNING_COMPLETED = "MANIFEST_SIGNING_COMPLETED"
    MANIFEST_PUBLICATION_STARTED = "MANIFEST_PUBLICATION_STARTED"
    MANIFEST_PUBLICATION_COMPLETED = "MANIFEST_PUBLICATION_COMPLETED"
    FINAL_VERIFICATION_STARTED = "FINAL_VERIFICATION_STARTED"
    FINAL_VERIFICATION_COMPLETED = "FINAL_VERIFICATION_COMPLETED"
    REMOTE_RESULT_UNKNOWN = "REMOTE_RESULT_UNKNOWN"
    RECOVERY_REQUIRED = "RECOVERY_REQUIRED"
    RECOVERY_COMPLETED = "RECOVERY_COMPLETED"


_event_counter = itertools.count(1)
_counter_lock = threading.Lock()


def _next_event_id() -> str:
    with _counter_lock:
        return f"evt-{next(_event_counter):06d}"


@dataclass(frozen=True)
class ReleaseEvent:
    """One immutable workflow event."""

    event_id: str
    workflow_id: str
    timestamp: str
    type: EventType
    stage: str
    message: str
    metadata: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict:
        return {
            "event_id": self.event_id,
            "workflow_id": self.workflow_id,
            "timestamp": self.timestamp,
            "type": self.type.value,
            "stage": self.stage,
            "message": self.message,
            "metadata": self.metadata,
        }


class EventSink(Protocol):
    """Consumer of workflow events (CLI printer, UI bridge, test collector)."""

    def emit(self, event: ReleaseEvent) -> None: ...


class NullEventSink:
    """Default sink that discards events."""

    def emit(self, event: ReleaseEvent) -> None:
        return None


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


class EventBus:
    """Fan-out event emitter with pluggable sinks and a history buffer."""

    def __init__(self, sinks: list[EventSink] | None = None, *, keep_history: int = 500):
        self._sinks: list[EventSink] = list(sinks or [])
        self._history: list[ReleaseEvent] = []
        self._keep = keep_history
        self._lock = threading.Lock()

    def add_sink(self, sink: EventSink) -> None:
        self._sinks.append(sink)

    def remove_sink(self, sink: EventSink) -> None:
        with self._lock:
            self._sinks = [s for s in self._sinks if s is not sink]

    def emit(
        self,
        workflow_id: str,
        event_type: EventType,
        stage: str,
        message: str,
        metadata: dict[str, Any] | None = None,
    ) -> ReleaseEvent:
        event = ReleaseEvent(
            event_id=_next_event_id(),
            workflow_id=workflow_id,
            timestamp=utc_now_iso(),
            type=event_type,
            stage=stage,
            message=message,
            metadata=dict(metadata or {}),
        )
        with self._lock:
            self._history.append(event)
            if len(self._history) > self._keep:
                del self._history[: len(self._history) - self._keep]
            sinks = list(self._sinks)
        for sink in sinks:
            try:
                sink.emit(event)
            except Exception:
                pass  # a broken sink must never break the workflow
        return event

    @property
    def history(self) -> list[ReleaseEvent]:
        with self._lock:
            return list(self._history)


def event_to_dict_safe(event: ReleaseEvent) -> dict:
    """Serialize an event, coercing non-JSON metadata values to strings."""
    data = event.to_dict()
    safe_meta = {}
    for key, value in data["metadata"].items():
        try:
            import json
            json.dumps(value)
            safe_meta[key] = value
        except (TypeError, ValueError):
            safe_meta[key] = str(value)
    data["metadata"] = safe_meta
    return data
