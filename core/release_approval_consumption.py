"""One-time approval consumption lifecycle (R4A).

Extends — never replaces — the R3 append-only approval history. A
consumption record binds ONE approval to ONE execution. States:

    AVAILABLE -> RESERVED -> CONSUMED
                     |-> RELEASED (reserved but execution never started)
    RESERVED/AVAILABLE approvals can become INVALIDATED or REVOKED.

CONSUMED is terminal and permanent: an approval can never fund a second
execution. A crash after remote side effects may have occurred does NOT
release the approval — recovery must reconcile first.
"""

from __future__ import annotations

import json
import os
import time
import uuid
from contextlib import contextmanager
from dataclasses import dataclass, field
from datetime import datetime, timezone
from enum import Enum
from pathlib import Path

from core.release_state import atomic_write_json

CONSUMPTION_SCHEMA_VERSION = 1
CONSUMPTION_FILENAME = "consumptions.json"


class ConsumptionState(str, Enum):
    AVAILABLE = "AVAILABLE"      # approval exists, never reserved
    RESERVED = "RESERVED"        # bound to an execution, not yet consumed
    CONSUMED = "CONSUMED"        # permanently spent — terminal
    RELEASED = "RELEASED"        # reservation cancelled before execution start
    INVALIDATED = "INVALIDATED"
    REVOKED = "REVOKED"
    EXPIRED = "EXPIRED"


class ConsumptionError(RuntimeError):
    pass


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


@dataclass
class ConsumptionRecord:
    consumption_id: str
    approval_id: str
    candidate_digest: str
    plan_id: str
    execution_id: str
    workflow_id: str
    state: ConsumptionState
    created_at: str
    updated_at: str
    schema_version: int = CONSUMPTION_SCHEMA_VERSION
    history: list[dict] = field(default_factory=list)

    def to_dict(self) -> dict:
        return {
            "consumption_schema_version": self.schema_version,
            "consumption_id": self.consumption_id,
            "approval_id": self.approval_id,
            "candidate_digest": self.candidate_digest,
            "plan_id": self.plan_id,
            "execution_id": self.execution_id,
            "workflow_id": self.workflow_id,
            "state": self.state.value,
            "created_at": self.created_at,
            "updated_at": self.updated_at,
            "history": list(self.history),
        }

    @classmethod
    def from_dict(cls, data: dict) -> "ConsumptionRecord":
        if not isinstance(data, dict):
            raise ValueError("consumption record must be an object")
        if int(data.get("consumption_schema_version", 0)) != CONSUMPTION_SCHEMA_VERSION:
            raise ValueError("unsupported consumption schema version")
        try:
            state = ConsumptionState(str(data.get("state", "")))
        except ValueError as exc:
            raise ValueError(f"unknown consumption state {data.get('state')!r}") from exc
        return cls(
            consumption_id=str(data.get("consumption_id", "")),
            approval_id=str(data.get("approval_id", "")),
            candidate_digest=str(data.get("candidate_digest", "")),
            plan_id=str(data.get("plan_id", "")),
            execution_id=str(data.get("execution_id", "")),
            workflow_id=str(data.get("workflow_id", "")),
            state=state,
            created_at=str(data.get("created_at", "")),
            updated_at=str(data.get("updated_at", "")),
            schema_version=CONSUMPTION_SCHEMA_VERSION,
            history=list(data.get("history", [])),
        )


class ConsumptionStore:
    """Single-writer consumption state at ``<ws>/approval/consumptions.json``.

    One record per approval_id (latest wins; history preserved inside the
    record). All transitions are explicit and audited in ``history``.
    """

    _ALLOWED = {
        ConsumptionState.AVAILABLE: {ConsumptionState.RESERVED, ConsumptionState.INVALIDATED,
                                    ConsumptionState.REVOKED, ConsumptionState.EXPIRED},
        ConsumptionState.RESERVED: {ConsumptionState.CONSUMED, ConsumptionState.RELEASED,
                                    ConsumptionState.INVALIDATED, ConsumptionState.REVOKED},
        ConsumptionState.RELEASED: {ConsumptionState.RESERVED, ConsumptionState.INVALIDATED,
                                   ConsumptionState.REVOKED},
        ConsumptionState.CONSUMED: set(),
        ConsumptionState.INVALIDATED: set(),
        ConsumptionState.REVOKED: set(),
        ConsumptionState.EXPIRED: set(),
    }

    def __init__(self, workspace_path: str | Path):
        self._dir = Path(workspace_path) / "approval"
        self._file = self._dir / CONSUMPTION_FILENAME
        self._records: dict[str, ConsumptionRecord] | None = None

    @property
    def path(self) -> Path:
        return self._file

    @contextmanager
    def _locked(self, timeout: float = 30.0):
        """Cross-process mutex around load→transition→save (audit F-03).

        An OS-level byte-range lock on ``consumptions.json.lock`` makes the
        read-modify-write atomic across processes: a second process blocks
        until the first commits, then re-reads the fresh state and fails
        closed (e.g. "already RESERVED/CONSUMED"). The lock file is never
        deleted, so a crashed holder cannot leave a stale lockfile behind.
        """
        self._dir.mkdir(parents=True, exist_ok=True)
        lock_path = self._file.with_name(self._file.name + ".lock")
        fd = os.open(str(lock_path), os.O_RDWR | os.O_CREAT)
        deadline = time.monotonic() + timeout
        try:
            while True:
                try:
                    if os.name == "nt":
                        import msvcrt
                        os.lseek(fd, 0, os.SEEK_SET)
                        msvcrt.locking(fd, msvcrt.LK_NBLCK, 1)
                    else:
                        import fcntl
                        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
                    break
                except OSError:
                    if time.monotonic() >= deadline:
                        raise ConsumptionError(
                            "Timed out acquiring consumption lock — another "
                            "process may be mid-transition; retry after it finishes.")
                    time.sleep(0.05)
            # fresh read under the lock — never trust a pre-lock cache
            self._records = None
            yield
        finally:
            try:
                if os.name == "nt":
                    import msvcrt
                    os.lseek(fd, 0, os.SEEK_SET)
                    msvcrt.locking(fd, msvcrt.LK_UNLCK, 1)
                else:
                    import fcntl
                    fcntl.flock(fd, fcntl.LOCK_UN)
            except OSError:
                pass
            os.close(fd)

    def _load(self) -> dict[str, ConsumptionRecord]:
        if self._records is not None:
            return self._records
        records: dict[str, ConsumptionRecord] = {}
        if self._file.is_file():
            try:
                data = json.loads(self._file.read_text(encoding="utf-8"))
            except Exception as exc:
                raise ConsumptionError(f"Corrupt consumption file {self._file}: {exc}") from exc
            for item in data.get("records", []):
                rec = ConsumptionRecord.from_dict(item)
                records[rec.approval_id] = rec
        self._records = records
        return records

    def _save(self) -> None:
        self._dir.mkdir(parents=True, exist_ok=True)
        payload = {"schema_version": CONSUMPTION_SCHEMA_VERSION,
                   "records": [r.to_dict() for r in self._load().values()]}
        atomic_write_json(self._file, payload)
        self._records = None  # force reload — never trust stale cache

    def get(self, approval_id: str) -> ConsumptionRecord | None:
        return self._load().get(approval_id)

    def state_of(self, approval_id: str) -> ConsumptionState:
        rec = self.get(approval_id)
        return rec.state if rec else ConsumptionState.AVAILABLE

    def _transition(self, rec: ConsumptionRecord, target: ConsumptionState,
                    *, reason: str = "") -> ConsumptionRecord:
        allowed = self._ALLOWED.get(rec.state, set())
        if target not in allowed:
            raise ConsumptionError(
                f"Illegal consumption transition {rec.state.value} -> {target.value} "
                f"for approval {rec.approval_id}")
        now = _utc_now()
        rec.history.append({"at": now, "from": rec.state.value,
                            "to": target.value, "reason": reason})
        rec.state = target
        rec.updated_at = now
        return rec

    def reserve(self, *, approval_id: str, candidate_digest: str, plan_id: str,
                execution_id: str, workflow_id: str) -> ConsumptionRecord:
        """Atomically reserve an approval for one execution.

        Fails if the approval is already RESERVED/CONSUMED by another
        execution, or if a stale RESERVED record exists (recovery must
        release or reconcile it first — reservations are never silently
        stolen).
        """
        with self._locked():
            records = self._load()
            rec = records.get(approval_id)
            if rec is None:
                rec = ConsumptionRecord(
                    consumption_id=f"cons-{uuid.uuid4().hex[:12]}",
                    approval_id=approval_id,
                    candidate_digest=candidate_digest,
                    plan_id=plan_id,
                    execution_id=execution_id,
                    workflow_id=workflow_id,
                    state=ConsumptionState.AVAILABLE,
                    created_at=_utc_now(), updated_at=_utc_now(),
                    history=[{"at": _utc_now(), "from": "NONE", "to": "AVAILABLE",
                              "reason": "approval recorded"}])
                records[approval_id] = rec
            if rec.state is ConsumptionState.CONSUMED:
                raise ConsumptionError(
                    f"Approval {approval_id} already CONSUMED by execution "
                    f"{rec.execution_id} — approvals are single-use.")
            if rec.state is ConsumptionState.RESERVED:
                raise ConsumptionError(
                    f"Approval {approval_id} already RESERVED by execution "
                    f"{rec.execution_id} — reconcile before retrying.")
            if rec.state in (ConsumptionState.INVALIDATED, ConsumptionState.REVOKED,
                             ConsumptionState.EXPIRED):
                raise ConsumptionError(
                    f"Approval {approval_id} is {rec.state.value} and cannot be reserved.")
            # AVAILABLE or RELEASED -> RESERVED; rebind to THIS execution
            rec.candidate_digest = candidate_digest
            rec.plan_id = plan_id
            rec.execution_id = execution_id
            rec.workflow_id = workflow_id
            self._transition(rec, ConsumptionState.RESERVED,
                             reason=f"reserved for execution {execution_id}")
            self._save()
            return rec

    def consume(self, approval_id: str, *, execution_id: str) -> ConsumptionRecord:
        with self._locked():
            rec = self._load().get(approval_id)
            if rec is None or rec.state is not ConsumptionState.RESERVED:
                raise ConsumptionError(
                    f"Approval {approval_id} is not RESERVED — cannot consume.")
            if rec.execution_id != execution_id:
                raise ConsumptionError(
                    f"Approval {approval_id} reserved by {rec.execution_id}, "
                    f"not {execution_id}.")
            self._transition(rec, ConsumptionState.CONSUMED,
                             reason="execution reached remote side effects")
            self._save()
            return rec

    def release(self, approval_id: str, *, execution_id: str,
                reason: str = "execution aborted before remote side effects") -> ConsumptionRecord:
        """Release a reservation ONLY when provably no remote side effects."""
        with self._locked():
            rec = self._load().get(approval_id)
            if rec is None or rec.state is not ConsumptionState.RESERVED:
                raise ConsumptionError(f"Approval {approval_id} is not RESERVED.")
            if rec.execution_id != execution_id:
                raise ConsumptionError("execution_id mismatch")
            self._transition(rec, ConsumptionState.RELEASED, reason=reason)
            self._save()
            return rec

    def mark(self, approval_id: str, target: ConsumptionState, *, reason: str) -> ConsumptionRecord:
        with self._locked():
            rec = self._load().get(approval_id)
            if rec is None:
                raise ConsumptionError(f"No consumption record for {approval_id}")
            self._transition(rec, target, reason=reason)
            self._save()
            return rec
