"""Recovery inspection for persisted release workflows (R2).

Read-only assessment of saved workflow state: schema validity, workspace
presence, artifact existence and hash freshness. Recovery is deliberately
conservative — it NEVER resumes a workflow automatically; it reports a
recommendation for a human (or a later approved phase) to act on.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from enum import Enum
from pathlib import Path
from typing import Any

from core.release_state import (
    SCHEMA_VERSION,
    TERMINAL_STATES,
    WorkflowRecord,
    WorkflowState,
    WorkflowStore,
    atomic_write_json,
)
from updater.integrity import sha256_file


class AssessmentVerdict(str, Enum):
    COMPLETED = "COMPLETED"                # DRY_RUN_COMPLETED — nothing to do
    INCOMPLETE = "INCOMPLETE"              # stopped mid-flight; safe to re-run fresh
    BLOCKED = "BLOCKED"                    # validation gate; fix inputs, re-run
    FAILED = "FAILED"                      # unexpected error; inspect diagnostics
    CANCELLED = "CANCELLED"                # user-cancelled; may re-run
    CORRUPT = "CORRUPT"                    # state file unreadable/schema mismatch
    MISSING = "MISSING"                    # referenced workspace/artifacts gone
    STALE = "STALE"                        # artifacts changed since validation


@dataclass
class ArtifactCheck:
    name: str
    path: str
    exists: bool
    hash_state: str = "unknown"  # "match" | "stale" | "unhashed" | "missing"
    expected_sha256: str = ""
    actual_sha256: str = ""

    def to_dict(self) -> dict:
        return {
            "name": self.name, "path": self.path, "exists": self.exists,
            "hash_state": self.hash_state,
            "expected_sha256": self.expected_sha256,
            "actual_sha256": self.actual_sha256,
        }


@dataclass
class RecoveryAssessment:
    """Read-only verdict for one persisted workflow."""

    workflow_id: str
    state_file: str
    verdict: AssessmentVerdict
    state: str = ""
    version: str = ""
    recommendation: str = ""
    issues: list[str] = field(default_factory=list)
    artifact_checks: list[ArtifactCheck] = field(default_factory=list)
    record: WorkflowRecord | None = None

    def to_dict(self) -> dict:
        return {
            "workflow_id": self.workflow_id,
            "state_file": self.state_file,
            "verdict": self.verdict.value,
            "state": self.state,
            "version": self.version,
            "recommendation": self.recommendation,
            "issues": list(self.issues),
            "artifact_checks": [a.to_dict() for a in self.artifact_checks],
        }


def assess_state_file(state_path: str | Path, *, verify_hashes: bool = True) -> RecoveryAssessment:
    """Assess one ``release_state.json`` file. Never mutates anything."""
    path = Path(state_path)
    assessment = RecoveryAssessment(workflow_id=path.stem, state_file=str(path),
                                    verdict=AssessmentVerdict.CORRUPT)

    if not path.is_file():
        assessment.issues.append("state file does not exist")
        assessment.recommendation = "No persisted workflow at this path."
        return assessment

    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        assessment.issues.append(f"unreadable/corrupt JSON: {exc.__class__.__name__}")
        assessment.recommendation = "State file is corrupt; archive it manually if needed. No auto-repair."
        return assessment

    schema = data.get("schema_version") if isinstance(data, dict) else None
    if schema != SCHEMA_VERSION:
        assessment.issues.append(f"unsupported schema_version {schema!r} (expected {SCHEMA_VERSION})")
        assessment.recommendation = "State written by a different R2 schema; do not reuse — run a fresh dry-run."
        return assessment

    try:
        record = WorkflowRecord.from_dict(data)
    except Exception as exc:
        assessment.issues.append(f"schema validation failed: {exc}")
        assessment.recommendation = "State file does not match the workflow schema; treat as corrupt."
        return assessment

    assessment.record = record
    assessment.state = record.state.value
    assessment.version = record.version
    assessment.workflow_id = record.workflow_id or path.stem

    # terminal-state verdict
    if record.state is WorkflowState.DRY_RUN_COMPLETED:
        assessment.verdict = AssessmentVerdict.COMPLETED
        assessment.recommendation = "Dry-run completed successfully; preview is authoritative. No action needed."
        return assessment
    if record.state is WorkflowState.BLOCKED:
        assessment.verdict = AssessmentVerdict.BLOCKED
        assessment.recommendation = "Workflow was blocked by validation. Fix the reported issues and run a fresh dry-run."
    elif record.state is WorkflowState.FAILED:
        assessment.verdict = AssessmentVerdict.FAILED
        assessment.recommendation = "Workflow failed unexpectedly. Inspect stage errors, then re-run."
    elif record.state is WorkflowState.CANCELLED:
        assessment.verdict = AssessmentVerdict.CANCELLED
        assessment.recommendation = "Workflow was cancelled. Completed stages are preserved; re-run for a fresh attempt."
    else:
        assessment.verdict = AssessmentVerdict.INCOMPLETE
        assessment.recommendation = ("Workflow did not reach a terminal state (interrupted?). "
                                     "Do NOT auto-resume; inspect artifacts, then run a fresh dry-run.")

    # workspace existence — find from stage data if present
    workspace_path = ""
    stage = record.stages.get("workspace")
    if stage and isinstance(stage.data, dict):
        workspace_path = str(stage.data.get("workspace_path", ""))
    if workspace_path and not Path(workspace_path).is_dir():
        assessment.verdict = AssessmentVerdict.MISSING
        assessment.issues.append(f"workspace directory missing: {workspace_path}")
        assessment.recommendation = "Workspace was removed or moved; run a fresh dry-run."

    # artifact freshness — recheck recorded hashes
    stale = False
    for artifact in record.artifacts:
        name = str(artifact.get("name", artifact.get("path", "?")))
        apath = artifact.get("path", "")
        expected = str(artifact.get("sha256", ""))
        check = ArtifactCheck(name=name, path=str(apath), exists=False,
                              expected_sha256=expected)
        p = Path(apath) if apath else None
        if p is None or not p.is_file():
            check.hash_state = "missing"
            assessment.issues.append(f"artifact missing: {name}")
            if assessment.verdict not in {AssessmentVerdict.COMPLETED, AssessmentVerdict.MISSING}:
                pass
        else:
            check.exists = True
            if verify_hashes and expected:
                try:
                    actual = sha256_file(p)
                    check.actual_sha256 = actual
                    check.hash_state = "match" if actual == expected else "stale"
                    if actual != expected:
                        stale = True
                        assessment.issues.append(f"artifact changed since validation: {name}")
                except OSError:
                    check.hash_state = "unhashed"
            else:
                check.hash_state = "unhashed"
        assessment.artifact_checks.append(check)

    if stale and assessment.verdict in {AssessmentVerdict.INCOMPLETE, AssessmentVerdict.COMPLETED}:
        assessment.verdict = AssessmentVerdict.STALE
        assessment.recommendation = ("Artifacts changed after validation — previous results are stale. "
                                     "Run a fresh dry-run; do not trust the old preview.")
    elif stale:
        assessment.issues.append("note: artifacts changed since they were recorded")

    return assessment


def inspect_workflows(store_root: str | Path | None = None) -> list[RecoveryAssessment]:
    """Assess every persisted workflow under the store root."""
    store = WorkflowStore(store_root)
    results = []
    for state_file in sorted(store.workflows_dir.glob("*.json")) if store.workflows_dir.is_dir() else []:
        results.append(assess_state_file(state_file))
    return results


def find_state_file(workflow_id: str, store_root: str | Path | None = None) -> Path | None:
    store = WorkflowStore(store_root)
    try:
        path = store.path_for(workflow_id)
    except ValueError:
        return None
    return path if path.is_file() else None


# ---------------------------------------------------------------------------
# R4 — publication execution recovery (additive; never mutates remote state)
# ---------------------------------------------------------------------------

class PublicationVerdict(str, Enum):
    NOT_STARTED = "NOT_STARTED"
    PREFLIGHT_FAILED = "PREFLIGHT_FAILED"
    DRAFT_CREATED = "DRAFT_CREATED"
    ASSET_UPLOAD_IN_PROGRESS = "ASSET_UPLOAD_IN_PROGRESS"
    ASSET_UPLOAD_PARTIAL = "ASSET_UPLOAD_PARTIAL"
    DRAFT_VERIFICATION_FAILED = "DRAFT_VERIFICATION_FAILED"
    RELEASE_PUBLISHED = "RELEASE_PUBLISHED"
    MANIFEST_PENDING = "MANIFEST_PENDING"
    MANIFEST_PUBLISHED = "MANIFEST_PUBLISHED"
    FINAL_VERIFICATION_PENDING = "FINAL_VERIFICATION_PENDING"
    COMPLETED = "COMPLETED"
    REMOTE_RESULT_UNKNOWN = "REMOTE_RESULT_UNKNOWN"
    RECOVERY_REQUIRED = "RECOVERY_REQUIRED"
    FAILED = "FAILED"
    CORRUPT = "CORRUPT"
    MISSING = "MISSING"


@dataclass
class PublicationAssessment:
    """Read-only verdict for one persisted publication transaction."""

    execution_id: str
    verdict: PublicationVerdict
    state: str = ""
    issues: list[str] = field(default_factory=list)
    recommendation: str = ""
    remote_side_effects_possible: bool = False
    approval_consumed: bool = False
    duplicate_risk: list[str] = field(default_factory=list)

    def to_dict(self) -> dict:
        return {
            "execution_id": self.execution_id,
            "verdict": self.verdict.value,
            "state": self.state,
            "issues": list(self.issues),
            "recommendation": self.recommendation,
            "remote_side_effects_possible": self.remote_side_effects_possible,
            "approval_consumed": self.approval_consumed,
            "duplicate_risk": list(self.duplicate_risk),
        }


def assess_publication(workspace_path: str | Path,
                       execution_id: str,
                       *,
                       adapter: Any = None) -> PublicationAssessment:
    """Assess a persisted publication transaction. Read-only.

    Never resumes, never publishes, never deletes, never releases an
    approval. When ``adapter`` is supplied (simulation only in R4), remote
    state is inspected read-only to classify unknown outcomes.
    """
    from core.release_publication_transaction import (
        PublicationTransaction,
        TransactionState,
    )
    from core.release_approval_consumption import ConsumptionStore, ConsumptionState

    ws = Path(workspace_path)
    assessment = PublicationAssessment(execution_id=execution_id,
                                       verdict=PublicationVerdict.MISSING)

    tx_path = ws / "publication-execution" / f"{execution_id}.json"
    if not tx_path.is_file():
        assessment.issues.append("no transaction file for this execution")
        assessment.recommendation = "Execution was never started or journal lost."
        return assessment

    try:
        tx = PublicationTransaction.load(ws, execution_id)
    except Exception as exc:
        assessment.verdict = PublicationVerdict.CORRUPT
        assessment.issues.append(f"transaction unreadable: {exc}")
        assessment.recommendation = "Transaction journal corrupt; manual review required."
        return assessment

    assessment.state = tx.state.value
    assessment.verdict = PublicationVerdict(tx.state.value)
    assessment.remote_side_effects_possible = tx.may_have_remote_side_effects()

    # approval consumption state
    approval_id = str(tx.request.get("approval_id", ""))
    if approval_id:
        try:
            cons = ConsumptionStore(ws).get(approval_id)
            assessment.approval_consumed = bool(
                cons and cons.state is ConsumptionState.CONSUMED)
            if cons and cons.state is ConsumptionState.RESERVED:
                assessment.issues.append(
                    f"approval {approval_id} still RESERVED by {cons.execution_id}")
        except Exception as exc:
            assessment.issues.append(f"consumption state unreadable: {exc}")

    # duplicate risk: completed ops whose remote ids exist
    for op in tx.operations:
        if op.state.value == "COMPLETED" and op.result.get("release_id"):
            assessment.duplicate_risk.append(
                f"op {op.op_id} created remote release {op.result['release_id']}")
        if op.state.value == "REMOTE_RESULT_UNKNOWN":
            assessment.duplicate_risk.append(
                f"op {op.op_id} ({op.kind}/{op.target}) outcome UNKNOWN — reconcile before retry")

    # remote reconciliation when an adapter is available (read-only)
    if adapter is not None and tx.remote.get("release_id"):
        try:
            remote = adapter.get_release(tx.remote["release_id"])
            assessment.issues.append(
                f"remote release {remote.get('release_id')} "
                f"draft={remote.get('draft')} published={remote.get('published')}")
        except Exception as exc:
            assessment.issues.append(f"remote release unreadable: {exc}")

    # recommendations — conservative, human-in-the-loop
    if tx.state is TransactionState.COMPLETED:
        assessment.recommendation = "Publication fully verified. No action needed."
    elif tx.state is TransactionState.REMOTE_RESULT_UNKNOWN:
        assessment.recommendation = (
            "Remote outcome unknown — reconcile remote state manually. "
            "Do NOT retry blindly; the remote resource may already exist.")
    elif tx.state in (TransactionState.DRAFT_CREATED,
                      TransactionState.ASSET_UPLOAD_IN_PROGRESS,
                      TransactionState.ASSET_UPLOAD_PARTIAL,
                      TransactionState.RELEASE_PUBLISHED,
                      TransactionState.MANIFEST_PENDING,
                      TransactionState.MANIFEST_PUBLISHED,
                      TransactionState.FINAL_VERIFICATION_PENDING):
        assessment.recommendation = (
            "Partial publication — remote resources may exist. Inspect remote "
            "state, then decide: resume via idempotent retry or clean up manually. "
            "Nothing is deleted or published automatically.")
    elif tx.state is TransactionState.FAILED:
        assessment.recommendation = (
            "Execution failed. If no remote side effects occurred the approval "
            "may be re-reserved; otherwise reconcile first.")
    else:
        assessment.recommendation = "Inspect transaction journal and remote state."

    return assessment
