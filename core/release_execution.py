"""Publication execution model for MarwanaOS Release Management (R4A).

Coordinates — but does not itself perform — publication: preflight
revalidation, approval consumption binding, execution locking, and the
operation plan. All remote interaction goes through an injected
``PublicationAdapter`` (see ``core/release_publication_client.py``).

During R4 the ONLY permitted mode is ``SIMULATED``. ``LIVE`` exists as a
typed mode but requires an explicit ``LiveCapability`` object that cannot
be constructed from configuration defaults or environment variables —
and the R4 CLI never offers it.
"""

from __future__ import annotations

import threading
import uuid
from dataclasses import dataclass, field
from datetime import datetime, timezone
from enum import Enum
from pathlib import Path
from typing import Any, Protocol

from core.release_approval import ApprovalRecord, ApprovalStore, ApprovalStatus, evaluate_approval_status
from core.release_candidate import ReleaseCandidate, build_candidate
from core.release_events import EventBus, EventType
from core.release_gates import evaluate_gates
from core.release_publication_plan import PublicationPlan
from core.release_state import WorkflowRecord, WorkflowStore, atomic_write_json

EXECUTION_SCHEMA_VERSION = 1
EXECUTION_DIRNAME = "execution"
EXECUTION_FILENAME = "executions.jsonl"


class ExecutionMode(str, Enum):
    SIMULATED = "SIMULATED"
    LIVE = "LIVE"


class ExecutionState(str, Enum):
    REQUESTED = "REQUESTED"
    PREFLIGHT = "PREFLIGHT"
    RESERVED = "RESERVED"
    RUNNING = "RUNNING"
    COMPLETED = "COMPLETED"
    FAILED = "FAILED"
    BLOCKED = "BLOCKED"
    REMOTE_RESULT_UNKNOWN = "REMOTE_RESULT_UNKNOWN"


class LiveCapability:
    """Explicit runtime authorization for LIVE mode.

    There is deliberately NO constructor path from config/env/CLI. A live
    execution must receive an instance created by a separately authorized
    code path (future phase). Merely importing this module grants nothing.
    """

    __slots__ = ("_token",)

    def __init__(self, token: str):
        if not token or len(token) < 16:
            raise ValueError("LiveCapability requires a strong explicit token")
        self._token = token

    def verify(self, token: str) -> bool:
        return bool(token) and token == self._token


@dataclass(frozen=True)
class ExecutionRequest:
    """Typed, immutable request to execute a publication plan."""

    execution_id: str
    workflow_id: str
    plan_id: str
    candidate_id: str
    candidate_digest: str
    approval_id: str
    version: str
    repository: str
    mode: ExecutionMode
    requested_at: str
    schema_version: int = EXECUTION_SCHEMA_VERSION

    def to_dict(self) -> dict:
        return {
            "execution_schema_version": self.schema_version,
            "execution_id": self.execution_id,
            "workflow_id": self.workflow_id,
            "plan_id": self.plan_id,
            "candidate_id": self.candidate_id,
            "candidate_digest": self.candidate_digest,
            "approval_id": self.approval_id,
            "version": self.version,
            "repository": self.repository,
            "mode": self.mode.value,
            "requested_at": self.requested_at,
        }

    @classmethod
    def from_dict(cls, data: dict) -> "ExecutionRequest":
        return cls(
            execution_id=str(data.get("execution_id", "")),
            workflow_id=str(data.get("workflow_id", "")),
            plan_id=str(data.get("plan_id", "")),
            candidate_id=str(data.get("candidate_id", "")),
            candidate_digest=str(data.get("candidate_digest", "")),
            approval_id=str(data.get("approval_id", "")),
            version=str(data.get("version", "")),
            repository=str(data.get("repository", "")),
            mode=ExecutionMode(str(data.get("mode", "SIMULATED"))),
            requested_at=str(data.get("requested_at", "")),
            schema_version=int(data.get("execution_schema_version", 1)),
        )


class ExecutionError(RuntimeError):
    """Raised when an execution cannot proceed."""

    def __init__(self, message: str, issues: list[str] | None = None):
        super().__init__(message)
        self.issues = list(issues or [])


@dataclass
class PreflightResult:
    ok: bool
    issues: list[str] = field(default_factory=list)
    candidate_digest: str = ""
    approval_id: str = ""

    def to_dict(self) -> dict:
        return {"ok": self.ok, "issues": list(self.issues),
                "candidate_digest": self.candidate_digest,
                "approval_id": self.approval_id}


class PublicationAdapter(Protocol):
    """Narrow write-capable adapter interface. Implementations: simulation
    (R4) and a future capability-gated live adapter. No arbitrary HTTP."""

    mode: ExecutionMode

    def create_draft_release(self, request: dict) -> dict: ...
    def upload_asset(self, release_id: str, asset: dict) -> dict: ...
    def list_assets(self, release_id: str) -> list[dict]: ...
    def download_asset(self, asset: dict) -> bytes: ...
    def publish_release(self, release_id: str) -> dict: ...
    def publish_manifest(self, manifest: dict) -> dict: ...
    def get_release(self, release_id: str) -> dict: ...
    def get_manifest(self) -> dict | None: ...


class ExecutionStore:
    """Append-only execution journal at ``<ws>/execution/executions.jsonl``."""

    def __init__(self, workspace_path: str | Path):
        self._dir = Path(workspace_path) / EXECUTION_DIRNAME
        self._file = self._dir / EXECUTION_FILENAME

    @property
    def path(self) -> Path:
        return self._file

    def append(self, record: dict) -> None:
        self._dir.mkdir(parents=True, exist_ok=True)
        line = __import__("json").dumps(record, sort_keys=True) + "\n"
        with self._file.open("a", encoding="utf-8", newline="\n") as handle:
            handle.write(line)
            handle.flush()

    def records(self, *, execution_id: str | None = None,
                approval_id: str | None = None) -> list[dict]:
        if not self._file.is_file():
            return []
        import json
        out = []
        for line in self._file.read_text(encoding="utf-8").splitlines():
            if not line.strip():
                continue
            try:
                rec = json.loads(line)
            except Exception:
                continue
            if execution_id and rec.get("execution_id") != execution_id:
                continue
            if approval_id and rec.get("approval_id") != approval_id:
                continue
            out.append(rec)
        return out

    def latest_state(self, execution_id: str) -> str:
        recs = self.records(execution_id=execution_id)
        return str(recs[-1].get("state", "")) if recs else ""


# Per-workflow execution lock (in-process; persistence guards cross-process)
_exec_locks: dict[str, threading.Lock] = {}
_exec_locks_guard = threading.Lock()


def acquire_execution_lock(workflow_id: str) -> threading.Lock:
    with _exec_locks_guard:
        lock = _exec_locks.setdefault(workflow_id, threading.Lock())
    if not lock.acquire(blocking=False):
        raise ExecutionError(f"Execution already in progress for workflow {workflow_id}")
    return lock


def release_execution_lock(workflow_id: str, lock: threading.Lock) -> None:
    lock.release()


def run_preflight(
    record: WorkflowRecord,
    plan: PublicationPlan,
    approval_record: ApprovalRecord,
    *,
    workspace_path: str | Path,
    bus: EventBus | None = None,
) -> PreflightResult:
    """Mandatory fresh revalidation before any execution.

    Rebuilds the candidate with FRESH hashes, re-runs all gates, and
    re-evaluates the approval — nothing stored is trusted.
    """
    issues: list[str] = []
    ws = Path(workspace_path)
    if bus:
        bus.emit("r4", EventType.EXECUTION_PREFLIGHT_STARTED, "preflight",
                 "revalidating candidate, gates and approval")

    if plan.readiness.value != "APPROVED_FOR_FUTURE_REVIEW":
        issues.append(f"plan readiness is {plan.readiness.value}, not APPROVED_FOR_FUTURE_REVIEW")
    if plan.candidate_digest != approval_record.candidate_digest:
        issues.append("plan candidate digest != approval candidate digest")
    if plan.approval is None or plan.approval.get("approval_id") != approval_record.approval_id:
        issues.append("plan is not bound to this approval record")

    from core.release_candidate import load_config_snapshot
    config = load_config_snapshot(ws)
    try:
        candidate = build_candidate(record, config=config, workspace_path=ws,
                                    fresh_hashes=True)
    except Exception as exc:
        issues.append(f"candidate rebuild failed: {exc}")
        candidate = None

    digest_now = candidate.digest if candidate else ""
    if candidate is None or digest_now != plan.candidate_digest:
        issues.append(
            f"fresh candidate digest {digest_now[:16] or 'n/a'}… "
            f"!= plan digest {plan.candidate_digest[:16]}…")
    if candidate is not None and candidate.version != plan.version:
        issues.append(f"candidate version {candidate.version} != plan {plan.version}")
    if candidate is not None and str(candidate.payload.get("repository", "")) != plan.repository:
        issues.append("repository mismatch between candidate and plan")

    if candidate is not None:
        approval_status = evaluate_approval_status(
            ApprovalStore(ws), candidate, record_invalidation=True)
        if approval_status.status is not ApprovalStatus.VALID:
            issues.append(f"approval status is {approval_status.status.value}, not VALID")
        elif approval_status.approval_id != approval_record.approval_id:
            issues.append("latest valid approval is a different record")

        gates = evaluate_gates(
            record, candidate, config=config, workspace_path=ws,
            approval_status=approval_status.status.value.lower(),
            approval_details={"approval_id": approval_status.approval_id})
        if not gates.approval_permitted:
            issues.append("integrity gates no longer permit approval")

    result = PreflightResult(
        ok=not issues,
        issues=issues,
        candidate_digest=digest_now,
        approval_id=approval_record.approval_id,
    )
    if bus:
        bus.emit("r4", EventType.EXECUTION_PREFLIGHT_COMPLETED if result.ok
                 else EventType.EXECUTION_BLOCKED, "preflight",
                 f"preflight {'passed' if result.ok else 'BLOCKED'}",
                 {"issues": issues[:5]})
    return result


def new_execution_request(
    plan: PublicationPlan,
    approval_record: ApprovalRecord,
    *,
    mode: ExecutionMode = ExecutionMode.SIMULATED,
    live_capability: "LiveCapability | None" = None,
    live_token: str | None = None,
) -> ExecutionRequest:
    """Construct a typed request. Only fields bound by the plan/approval.

    LIVE mode is only expressible when the caller supplies a fresh
    ``LiveCapability`` AND its matching token — the capability proves a
    separately authorized code path granted live execution. There is no
    config/env/CLI route to LIVE.
    """
    if mode is ExecutionMode.LIVE:
        if live_capability is None or live_token is None \
                or not live_capability.verify(live_token):
            raise ExecutionError(
                "LIVE execution requires a valid LiveCapability grant.")
    return ExecutionRequest(
        execution_id=f"exec-{datetime.now(timezone.utc).strftime('%Y%m%d%H%M%S')}-{uuid.uuid4().hex[:6]}",
        workflow_id=plan.workflow_id,
        plan_id=plan.plan_id,
        candidate_id=plan.candidate_id,
        candidate_digest=plan.candidate_digest,
        approval_id=approval_record.approval_id,
        version=plan.version,
        repository=plan.repository,
        mode=mode,
        requested_at=datetime.now(timezone.utc).isoformat(timespec="seconds"),
    )
