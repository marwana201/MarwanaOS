"""Approval model for MarwanaOS Release Management (R3A).

An approval binds a human decision to ONE exact candidate digest. It is
append-only audit history: decisions are never edited or deleted. A stored
APPROVED record is *not* proof the files are unchanged — validity is always
recomputed against a freshly built candidate (TOCTOU-safe consumption).

The approver identifier is an explicit, caller-supplied local identity —
MarwanaOS has no authenticated user identity in this layer, and this
module does not pretend otherwise (``approver_kind="local-unverified"``).
"""

from __future__ import annotations

import json
import uuid
from dataclasses import dataclass, field
from datetime import datetime, timezone
from enum import Enum
from pathlib import Path
from typing import Any

from core.release_candidate import ReleaseCandidate, diff_payloads
from core.release_state import atomic_write_json

APPROVAL_SCHEMA_VERSION = 1
APPROVAL_POLICY_VERSION = "r3-approval-v1"
APPROVALS_DIRNAME = "approval"
APPROVALS_FILENAME = "decisions.jsonl"
CANDIDATE_FILENAME = "candidate.json"


class ApprovalDecision(str, Enum):
    APPROVED = "APPROVED"
    REJECTED = "REJECTED"
    REVOKED = "REVOKED"
    INVALIDATED = "INVALIDATED"  # system-derived audit marker only


class ApprovalStatus(str, Enum):
    VALID = "VALID"                    # latest decision APPROVED & digest still matches
    INVALIDATED = "INVALIDATED"        # approval exists but candidate changed
    REJECTED = "REJECTED"
    REVOKED = "REVOKED"
    NONE = "NONE"


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


class ApprovalError(RuntimeError):
    """Raised when an approval operation is not permitted."""

    def __init__(self, message: str, issues: list[str] | None = None):
        super().__init__(message)
        self.issues = list(issues or [])


@dataclass(frozen=True)
class ApprovalRecord:
    """One immutable approval decision (one JSONL line)."""

    approval_id: str
    decision: ApprovalDecision
    candidate_id: str
    candidate_digest: str
    workflow_id: str
    preview_sha256: str
    approver: str
    decided_at: str
    policy_version: str = APPROVAL_POLICY_VERSION
    schema_version: int = APPROVAL_SCHEMA_VERSION
    approver_kind: str = "local-unverified"
    validation_digest: str = ""
    artifact_inventory_digest: str = ""
    note: str = ""
    revokes_approval_id: str = ""
    candidate_payload: dict = field(default_factory=dict)
    approver_identity: dict = field(default_factory=dict)  # R5: typed identity binding
    authorization: dict = field(default_factory=dict)      # R6: policy binding

    def to_dict(self) -> dict:
        return {
            "approval_schema_version": self.schema_version,
            "approval_id": self.approval_id,
            "decision": self.decision.value,
            "candidate_id": self.candidate_id,
            "candidate_digest": self.candidate_digest,
            "workflow_id": self.workflow_id,
            "preview_sha256": self.preview_sha256,
            "approver": self.approver,
            "approver_kind": self.approver_kind,
            "decided_at": self.decided_at,
            "policy_version": self.policy_version,
            "validation_digest": self.validation_digest,
            "artifact_inventory_digest": self.artifact_inventory_digest,
            "note": self.note,
            "revokes_approval_id": self.revokes_approval_id,
            "candidate_payload": self.candidate_payload,
            "approver_identity": dict(self.approver_identity),
            "authorization": dict(self.authorization),
        }

    @classmethod
    def from_dict(cls, data: dict) -> "ApprovalRecord":
        if not isinstance(data, dict):
            raise ValueError("approval record must be an object")
        if int(data.get("approval_schema_version", 0)) != APPROVAL_SCHEMA_VERSION:
            raise ValueError("unsupported approval schema version")
        try:
            decision = ApprovalDecision(str(data.get("decision", "")))
        except ValueError as exc:
            raise ValueError(f"unknown approval decision {data.get('decision')!r}") from exc
        return cls(
            approval_id=str(data.get("approval_id", "")),
            decision=decision,
            candidate_id=str(data.get("candidate_id", "")),
            candidate_digest=str(data.get("candidate_digest", "")),
            workflow_id=str(data.get("workflow_id", "")),
            preview_sha256=str(data.get("preview_sha256", "")),
            approver=str(data.get("approver", "")),
            approver_kind=str(data.get("approver_kind", "local-unverified")),
            decided_at=str(data.get("decided_at", "")),
            policy_version=str(data.get("policy_version", APPROVAL_POLICY_VERSION)),
            schema_version=APPROVAL_SCHEMA_VERSION,
            validation_digest=str(data.get("validation_digest", "")),
            artifact_inventory_digest=str(data.get("artifact_inventory_digest", "")),
            note=str(data.get("note", "")),
            revokes_approval_id=str(data.get("revokes_approval_id", "")),
            candidate_payload=dict(data.get("candidate_payload", {})),
            approver_identity=dict(data.get("approver_identity", {})),
            authorization=dict(data.get("authorization", {})),
        )


@dataclass
class ApprovalStatusReport:
    """Computed validity of approvals for one workflow/candidate."""

    status: ApprovalStatus
    candidate_id: str
    candidate_digest: str
    approval_id: str = ""
    approver: str = ""
    decided_at: str = ""
    changed_inputs: list[str] = field(default_factory=list)
    original_digest: str = ""
    original_candidate_id: str = ""
    detail: str = ""

    def to_dict(self) -> dict:
        return {
            "status": self.status.value,
            "candidate_id": self.candidate_id,
            "candidate_digest": self.candidate_digest,
            "approval_id": self.approval_id,
            "approver": self.approver,
            "decided_at": self.decided_at,
            "changed_inputs": list(self.changed_inputs),
            "original_digest": self.original_digest,
            "original_candidate_id": self.original_candidate_id,
            "detail": self.detail,
        }


class ApprovalStore:
    """Append-only approval audit log at ``<workspace>/approval/decisions.jsonl``."""

    def __init__(self, workspace_path: str | Path):
        self._dir = Path(workspace_path) / APPROVALS_DIRNAME
        self._file = self._dir / APPROVALS_FILENAME

    @property
    def path(self) -> Path:
        return self._file

    def _ensure_dir(self) -> None:
        self._dir.mkdir(parents=True, exist_ok=True)

    def append(self, record: ApprovalRecord) -> Path:
        self._ensure_dir()
        line = json.dumps(record.to_dict(), sort_keys=True) + "\n"
        # append-only: open in append mode, single write
        with self._file.open("a", encoding="utf-8", newline="\n") as handle:
            handle.write(line)
            handle.flush()
        return self._file

    def history(self, *, workflow_id: str | None = None,
                candidate_id: str | None = None) -> list[ApprovalRecord]:
        """Load + validate every decision. Corrupt lines raise ApprovalError."""
        if not self._file.is_file():
            return []
        records: list[ApprovalRecord] = []
        for lineno, line in enumerate(
                self._file.read_text(encoding="utf-8").splitlines(), start=1):
            if not line.strip():
                continue
            try:
                record = ApprovalRecord.from_dict(json.loads(line))
            except Exception as exc:
                raise ApprovalError(
                    f"Corrupt approval record at {self._file}:{lineno}: {exc}") from exc
            if workflow_id and record.workflow_id != workflow_id:
                continue
            if candidate_id and record.candidate_id != candidate_id:
                continue
            records.append(record)
        return records

    def latest_for_candidate(self, candidate_id: str) -> ApprovalRecord | None:
        records = [r for r in self.history(candidate_id=candidate_id)
                   if r.decision is not ApprovalDecision.INVALIDATED]
        return records[-1] if records else None

    def latest_for_workflow(self, workflow_id: str) -> ApprovalRecord | None:
        records = self.history(workflow_id=workflow_id)
        return records[-1] if records else None


def _new_approval_id() -> str:
    stamp = datetime.now(timezone.utc).strftime("%Y%m%d%H%M%S")
    return f"appr-{stamp}-{uuid.uuid4().hex[:6]}"


def create_decision(
    store: ApprovalStore,
    candidate: ReleaseCandidate,
    decision: ApprovalDecision,
    *,
    approver: str,
    confirm_digest: str,
    note: str = "",
    revokes_approval_id: str = "",
    approval_permitted: bool = False,
    identity: Any = None,
    authorization: dict | None = None,
) -> ApprovalRecord:
    """Append one approval decision. Enforces the approval preconditions."""
    approver = (approver or "").strip()
    if not approver:
        raise ApprovalError("An explicit approver identifier is required.")
    if decision is ApprovalDecision.APPROVED:
        if not approval_permitted:
            raise ApprovalError(
                "Approval refused: integrity gates do not permit approval "
                "for this candidate.")
        latest = store.latest_for_candidate(candidate.candidate_id)
        if latest is not None and latest.decision is ApprovalDecision.APPROVED:
            raise ApprovalError(
                f"Duplicate approval: candidate {candidate.candidate_id} already "
                f"has approval {latest.approval_id}.")
    if decision is ApprovalDecision.REVOKED and not revokes_approval_id:
        raise ApprovalError("Revocation requires --revokes <approval_id>.")

    # TOCTOU guard: caller must echo the digest it displayed for review.
    if confirm_digest.strip().lower() != candidate.digest.lower():
        raise ApprovalError(
            "Confirmation digest does not match the freshly computed candidate "
            "digest — inputs changed since review. Re-run review and try again.")

    payload = candidate.payload or {}
    record = ApprovalRecord(
        approval_id=_new_approval_id(),
        decision=decision,
        candidate_id=candidate.candidate_id,
        candidate_digest=candidate.digest,
        workflow_id=candidate.workflow_id,
        preview_sha256=str(payload.get("preview_sha256", "")),
        approver=approver,
        decided_at=_utc_now(),
        validation_digest=str(payload.get("validation_digest", "")),
        artifact_inventory_digest=str(payload.get("artifact_inventory_digest", "")),
        note=note,
        revokes_approval_id=revokes_approval_id,
        candidate_payload=dict(payload),
        approver_identity=(
            identity.approval_binding() if hasattr(identity, "approval_binding")
            else dict(identity) if isinstance(identity, dict) else {}),
        authorization=dict(authorization or {}),
    )
    store.append(record)
    return record


def evaluate_approval_status(
    store: ApprovalStore,
    candidate: ReleaseCandidate,
    *,
    record_invalidation: bool = True,
) -> ApprovalStatusReport:
    """Recompute whether the stored approval still binds to THIS candidate.

    The candidate is always freshly built by the caller — a stored
    ``approved`` flag is never trusted.
    """
    report = ApprovalStatusReport(
        status=ApprovalStatus.NONE,
        candidate_id=candidate.candidate_id,
        candidate_digest=candidate.digest,
    )

    # approvals recorded for OTHER digests of the same workflow = stale approvals
    workflow_records = [r for r in store.history(workflow_id=candidate.workflow_id)
                        if r.candidate_id != candidate.candidate_id]
    stale_approvals = [r for r in workflow_records
                       if r.decision is ApprovalDecision.APPROVED]

    latest = store.latest_for_candidate(candidate.candidate_id)
    if latest is None:
        if stale_approvals:
            report.status = ApprovalStatus.INVALIDATED
            orig = stale_approvals[-1]
            report.original_digest = orig.candidate_digest
            report.original_candidate_id = orig.candidate_id
            report.approval_id = orig.approval_id
            report.approver = orig.approver
            report.decided_at = orig.decided_at
            report.changed_inputs = diff_payloads(
                orig.candidate_payload or {}, candidate.payload or {})
            report.detail = (
                f"approval {orig.approval_id} was for candidate "
                f"{orig.candidate_digest[:16]}…; current candidate is "
                f"{candidate.digest[:16]}… ({len(report.changed_inputs)} input(s) changed)")
            if record_invalidation:
                _append_invalidation(store, candidate, orig, report.changed_inputs)
        else:
            latest_wf = store.latest_for_workflow(candidate.workflow_id)
            if latest_wf is not None:
                report.status = (
                    ApprovalStatus.REJECTED if latest_wf.decision is ApprovalDecision.REJECTED
                    else ApprovalStatus.REVOKED if latest_wf.decision is ApprovalDecision.REVOKED
                    else ApprovalStatus.NONE)
                report.detail = f"latest decision for workflow: {latest_wf.decision.value}"
        return report

    report.approval_id = latest.approval_id
    report.approver = latest.approver
    report.decided_at = latest.decided_at

    if latest.decision is ApprovalDecision.REJECTED:
        report.status = ApprovalStatus.REJECTED
        report.detail = "candidate was rejected"
        return report
    if latest.decision is ApprovalDecision.REVOKED:
        report.status = ApprovalStatus.REVOKED
        report.detail = "approval was revoked"
        return report
    if latest.decision is not ApprovalDecision.APPROVED:
        report.status = ApprovalStatus.NONE
        return report

    # APPROVED — verify the digest still matches the fresh candidate
    if latest.candidate_digest != candidate.digest:
        report.status = ApprovalStatus.INVALIDATED
        report.original_digest = latest.candidate_digest
        report.original_candidate_id = latest.candidate_id
        report.changed_inputs = diff_payloads(
            latest.candidate_payload or {}, candidate.payload or {})
        report.detail = (
            f"approval {latest.approval_id} digest {latest.candidate_digest[:16]}… "
            f"!= current {candidate.digest[:16]}… "
            f"({len(report.changed_inputs)} input(s) changed)")
        if record_invalidation:
            _append_invalidation(store, candidate, latest, report.changed_inputs)
        return report

    report.status = ApprovalStatus.VALID
    report.detail = f"approval {latest.approval_id} valid for this exact candidate"
    return report


def _append_invalidation(store: ApprovalStore, candidate: ReleaseCandidate,
                         original: ApprovalRecord, changed: list[str]) -> None:
    """Append an INVALIDATED audit marker (history is preserved, never edited)."""
    record = ApprovalRecord(
        approval_id=_new_approval_id(),
        decision=ApprovalDecision.INVALIDATED,
        candidate_id=candidate.candidate_id,
        candidate_digest=candidate.digest,
        workflow_id=candidate.workflow_id,
        preview_sha256=str(candidate.payload.get("preview_sha256", "")),
        approver="system",
        approver_kind="system-audit",
        decided_at=_utc_now(),
        note=(f"invalidated approval {original.approval_id} "
              f"({original.candidate_digest[:16]}…); changed: "
              + ", ".join(changed[:10])),
        candidate_payload=dict(candidate.payload or {}),
    )
    try:
        store.append(record)
    except OSError:
        pass  # audit marker is best-effort; status is computed regardless


def save_candidate(workspace_path: str | Path, candidate: ReleaseCandidate) -> Path:
    """Persist the latest computed candidate under ``<ws>/approval/candidate.json``."""
    target = Path(workspace_path) / APPROVALS_DIRNAME / CANDIDATE_FILENAME
    atomic_write_json(target, candidate.to_dict())
    return target
