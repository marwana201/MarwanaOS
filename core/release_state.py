"""Workflow state machine + persistent state for Release Management (R2).

Typed states, an explicit transition table, and atomic JSON persistence.
The state machine is UI-independent and contains no publication concepts:
the terminal success state is ``DRY_RUN_COMPLETED`` — a workflow can never
claim a release was published.
"""

from __future__ import annotations

import json
import os
import tempfile
import threading
from dataclasses import dataclass, field
from datetime import datetime, timezone
from enum import Enum
from pathlib import Path
from typing import Any

from core.release_config import default_workspace_root

SCHEMA_VERSION = 1
STATE_FILENAME = "release_state.json"
WORKFLOWS_DIRNAME = "_workflows"


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


# ---------------------------------------------------------------------------
# States
# ---------------------------------------------------------------------------

class WorkflowState(str, Enum):
    """Every state a local release workflow can occupy."""

    CREATED = "CREATED"
    # Stage 1 — configuration
    CONFIG_LOADING = "CONFIG_LOADING"
    CONFIG_VALIDATING = "CONFIG_VALIDATING"
    CONFIG_VALIDATED = "CONFIG_VALIDATED"
    # Stage 2 — workspace
    WORKSPACE_PREPARING = "WORKSPACE_PREPARING"
    WORKSPACE_READY = "WORKSPACE_READY"
    # Stage 3 — source inspection
    SOURCE_INSPECTING = "SOURCE_INSPECTING"
    SOURCE_READY = "SOURCE_READY"
    # Stage 4 — artifact discovery
    ARTIFACT_DISCOVERY = "ARTIFACT_DISCOVERY"
    ARTIFACTS_DISCOVERED = "ARTIFACTS_DISCOVERED"
    # Stage 5 — artifact validation
    ARTIFACT_VALIDATING = "ARTIFACT_VALIDATING"
    ARTIFACTS_VALIDATED = "ARTIFACTS_VALIDATED"
    # Stage 6 — manifest candidate
    MANIFEST_PREPARING = "MANIFEST_PREPARING"
    MANIFEST_PREPARED = "MANIFEST_PREPARED"
    # Stage 7 — preview
    PREVIEW_GENERATING = "PREVIEW_GENERATING"
    PREVIEW_READY = "PREVIEW_READY"
    # Terminal
    DRY_RUN_COMPLETED = "DRY_RUN_COMPLETED"
    BLOCKED = "BLOCKED"
    FAILED = "FAILED"
    CANCELLED = "CANCELLED"


TERMINAL_STATES = frozenset({
    WorkflowState.DRY_RUN_COMPLETED,
    WorkflowState.BLOCKED,
    WorkflowState.FAILED,
    WorkflowState.CANCELLED,
})

# Linear happy-path order (each "*_RUNNING-ish" state leads to its "*_done" state).
_HAPPY_PATH = [
    WorkflowState.CREATED,
    WorkflowState.CONFIG_LOADING,
    WorkflowState.CONFIG_VALIDATING,
    WorkflowState.CONFIG_VALIDATED,
    WorkflowState.WORKSPACE_PREPARING,
    WorkflowState.WORKSPACE_READY,
    WorkflowState.SOURCE_INSPECTING,
    WorkflowState.SOURCE_READY,
    WorkflowState.ARTIFACT_DISCOVERY,
    WorkflowState.ARTIFACTS_DISCOVERED,
    WorkflowState.ARTIFACT_VALIDATING,
    WorkflowState.ARTIFACTS_VALIDATED,
    WorkflowState.MANIFEST_PREPARING,
    WorkflowState.MANIFEST_PREPARED,
    WorkflowState.PREVIEW_GENERATING,
    WorkflowState.PREVIEW_READY,
    WorkflowState.DRY_RUN_COMPLETED,
]

# States where a validation gate may legitimately block the workflow.
_BLOCKABLE_STATES = frozenset({
    WorkflowState.CONFIG_LOADING,
    WorkflowState.CONFIG_VALIDATING,
    WorkflowState.WORKSPACE_PREPARING,
    WorkflowState.SOURCE_INSPECTING,
    WorkflowState.ARTIFACT_VALIDATING,
    WorkflowState.MANIFEST_PREPARING,
    WorkflowState.PREVIEW_GENERATING,
})

# Explicit transition table. Every non-terminal state may move to FAILED
# (unexpected error) or CANCELLED (user); BLOCKED only from work states.
TRANSITIONS: dict[WorkflowState, frozenset[WorkflowState]] = {}
for _index, _state in enumerate(_HAPPY_PATH):
    allowed = set()
    if _index + 1 < len(_HAPPY_PATH):
        allowed.add(_HAPPY_PATH[_index + 1])
    if _state in _BLOCKABLE_STATES:
        allowed.add(WorkflowState.BLOCKED)
    if _state is not WorkflowState.CREATED:
        allowed |= {WorkflowState.FAILED, WorkflowState.CANCELLED}
    else:
        allowed.add(WorkflowState.CANCELLED)
    TRANSITIONS[_state] = frozenset(allowed)
for _terminal in TERMINAL_STATES:
    TRANSITIONS[_terminal] = frozenset()


class InvalidTransitionError(RuntimeError):
    """Raised when a state transition is not in the table."""


def can_transition(current: WorkflowState, target: WorkflowState) -> bool:
    return target in TRANSITIONS.get(current, frozenset())


def assert_transition(current: WorkflowState, target: WorkflowState) -> None:
    if not can_transition(current, target):
        raise InvalidTransitionError(f"Illegal workflow transition: {current.value} -> {target.value}")


# ---------------------------------------------------------------------------
# Persisted record
# ---------------------------------------------------------------------------

@dataclass
class StateHistoryEntry:
    state: str
    timestamp: str
    reason: str = ""

    def to_dict(self) -> dict:
        return {"state": self.state, "timestamp": self.timestamp, "reason": self.reason}

    @classmethod
    def from_dict(cls, data: dict) -> "StateHistoryEntry":
        return cls(str(data.get("state", "")), str(data.get("timestamp", "")), str(data.get("reason", "")))


@dataclass
class StageRecord:
    """Structured result of one completed (or failed/blocked) stage."""

    name: str
    status: str  # "completed" | "blocked" | "failed" | "skipped"
    started_at: str = ""
    finished_at: str = ""
    summary: str = ""
    data: dict = field(default_factory=dict)
    error: str = ""

    def to_dict(self) -> dict:
        return {
            "name": self.name, "status": self.status,
            "started_at": self.started_at, "finished_at": self.finished_at,
            "summary": self.summary, "data": self.data, "error": self.error,
        }

    @classmethod
    def from_dict(cls, data: dict) -> "StageRecord":
        return cls(
            name=str(data.get("name", "")), status=str(data.get("status", "")),
            started_at=str(data.get("started_at", "")), finished_at=str(data.get("finished_at", "")),
            summary=str(data.get("summary", "")), data=dict(data.get("data", {})),
            error=str(data.get("error", "")),
        )


@dataclass
class WorkflowRecord:
    """Serializable workflow state — the single authoritative record."""

    workflow_id: str
    version: str
    channel: str = "beta"
    schema_version: int = SCHEMA_VERSION
    state: WorkflowState = WorkflowState.CREATED
    created_at: str = field(default_factory=utc_now)
    updated_at: str = field(default_factory=utc_now)
    history: list[StateHistoryEntry] = field(default_factory=list)
    stages: dict[str, StageRecord] = field(default_factory=dict)
    artifacts: list[dict] = field(default_factory=list)
    preview_path: str = ""
    blocking_issues: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    cancel_requested: bool = False
    finished_at: str = ""

    def transition(self, target: WorkflowState, reason: str = "") -> None:
        assert_transition(self.state, target)
        self.state = target
        now = utc_now()
        self.updated_at = now
        self.history.append(StateHistoryEntry(target.value, now, reason))
        if target in TERMINAL_STATES:
            self.finished_at = now

    def record_stage(self, stage: StageRecord) -> None:
        self.stages[stage.name] = stage
        self.updated_at = utc_now()

    def to_dict(self) -> dict:
        return {
            "schema_version": self.schema_version,
            "workflow_id": self.workflow_id,
            "version": self.version,
            "channel": self.channel,
            "state": self.state.value,
            "created_at": self.created_at,
            "updated_at": self.updated_at,
            "finished_at": self.finished_at,
            "history": [h.to_dict() for h in self.history],
            "stages": {k: v.to_dict() for k, v in self.stages.items()},
            "artifacts": self.artifacts,
            "preview_path": self.preview_path,
            "blocking_issues": self.blocking_issues,
            "warnings": self.warnings,
            "cancel_requested": self.cancel_requested,
        }

    @classmethod
    def from_dict(cls, data: dict) -> "WorkflowRecord":
        if not isinstance(data, dict):
            raise ValueError("Workflow state must be a JSON object.")
        schema = int(data.get("schema_version", 0))
        if schema != SCHEMA_VERSION:
            raise ValueError(f"Unsupported workflow state schema_version {schema} (expected {SCHEMA_VERSION}).")
        try:
            state = WorkflowState(str(data.get("state", "")))
        except ValueError as exc:
            raise ValueError(f"Unknown workflow state '{data.get('state')}'.") from exc
        record = cls(
            workflow_id=str(data.get("workflow_id", "")),
            version=str(data.get("version", "")),
            channel=str(data.get("channel", "beta")),
            schema_version=schema,
            state=state,
            created_at=str(data.get("created_at", "")),
            updated_at=str(data.get("updated_at", "")),
            history=[StateHistoryEntry.from_dict(h) for h in data.get("history", []) if isinstance(h, dict)],
            stages={k: StageRecord.from_dict(v) for k, v in data.get("stages", {}).items() if isinstance(v, dict)},
            artifacts=[a for a in data.get("artifacts", []) if isinstance(a, dict)],
            preview_path=str(data.get("preview_path", "")),
            blocking_issues=[str(i) for i in data.get("blocking_issues", [])],
            warnings=[str(w) for w in data.get("warnings", [])],
            cancel_requested=bool(data.get("cancel_requested", False)),
            finished_at=str(data.get("finished_at", "")),
        )
        return record


# ---------------------------------------------------------------------------
# Atomic persistence
# ---------------------------------------------------------------------------

def atomic_write_json(path: Path, payload: dict) -> None:
    """Write JSON atomically: temp file in same dir -> flush -> os.replace.

    The previous valid file survives any failure before the replace.
    """
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    text = json.dumps(payload, indent=2) + "\n"
    fd, tmp_name = tempfile.mkstemp(prefix=path.name + ".", suffix=".tmp", dir=str(path.parent))
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as handle:
            handle.write(text)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(tmp_name, path)
    except BaseException:
        try:
            os.unlink(tmp_name)
        except OSError:
            pass
        raise


class WorkflowStore:
    """Persists WorkflowRecords under ``<workspace_root>/_workflows/``."""

    def __init__(self, root: str | Path | None = None):
        self._root = Path(root) if root is not None else default_workspace_root()

    @property
    def workflows_dir(self) -> Path:
        return self._root / WORKFLOWS_DIRNAME

    def path_for(self, workflow_id: str) -> Path:
        safe = "".join(c for c in workflow_id if c.isalnum() or c in "-_.")
        if not safe or safe != workflow_id:
            raise ValueError(f"Unsafe workflow id: {workflow_id!r}")
        return self.workflows_dir / f"{safe}.json"

    def save(self, record: WorkflowRecord) -> Path:
        path = self.path_for(record.workflow_id)
        atomic_write_json(path, record.to_dict())
        return path

    def load(self, workflow_id: str) -> WorkflowRecord:
        path = self.path_for(workflow_id)
        if not path.is_file():
            raise FileNotFoundError(f"No persisted workflow '{workflow_id}' at {path}")
        return WorkflowRecord.from_dict(json.loads(path.read_text(encoding="utf-8")))

    def exists(self, workflow_id: str) -> bool:
        try:
            return self.path_for(workflow_id).is_file()
        except ValueError:
            return False

    def list_ids(self) -> list[str]:
        if not self.workflows_dir.is_dir():
            return []
        return sorted(p.stem for p in self.workflows_dir.glob("*.json"))


# ---------------------------------------------------------------------------
# Concurrency guard — narrow per-workflow locks, no global workflow lock.
# ---------------------------------------------------------------------------

class WorkflowBusyError(RuntimeError):
    """Raised when the same workflow id is already executing."""


_ACTIVE_LOCK = threading.Lock()
_ACTIVE: dict[str, threading.Lock] = {}


def acquire_workflow(workflow_id: str) -> threading.Lock:
    """Non-blocking acquire of the per-workflow execution lock."""
    with _ACTIVE_LOCK:
        lock = _ACTIVE.setdefault(workflow_id, threading.Lock())
    if not lock.acquire(blocking=False):
        raise WorkflowBusyError(f"Workflow '{workflow_id}' is already running.")
    return lock


def release_workflow(workflow_id: str, lock: threading.Lock) -> None:
    try:
        lock.release()
    finally:
        with _ACTIVE_LOCK:
            if workflow_id in _ACTIVE and not _ACTIVE[workflow_id].locked():
                _ACTIVE.pop(workflow_id, None)
