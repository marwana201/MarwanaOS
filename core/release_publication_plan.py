"""Publication plan for MarwanaOS Release Management (R3).

The central *passive* output of R3: a complete description of what a
future, separately-approved publishing phase would do — bound to one exact
candidate digest and one exact approval record. It contains NO executable
operations, NO callbacks, NO command strings, and NO "execute" method.
Its best possible readiness is ``APPROVED_FOR_FUTURE_REVIEW``, which means
only: "a human approved this exact local plan." Nothing has been
published, uploaded, tagged or deployed.
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass, field
from datetime import datetime, timezone
from enum import Enum
from pathlib import Path
from typing import Any

from core.release_candidate import ReleaseCandidate
from core.release_gates import GateReport
from core.release_state import atomic_write_json

PLAN_SCHEMA_VERSION = 1
PLAN_DIRNAME = "publication-plan"
PLAN_DISCLAIMER = "APPROVED LOCAL PLAN — NO PUBLICATION HAS OCCURRED."


class PlanReadiness(str, Enum):
    BLOCKED = "BLOCKED"
    NEEDS_APPROVAL = "NEEDS_APPROVAL"
    APPROVED_FOR_FUTURE_REVIEW = "APPROVED_FOR_FUTURE_REVIEW"


# Descriptive future operations ONLY — strings, never callables/commands.
FUTURE_OPERATIONS = [
    "Create a draft GitHub release for the target tag (requires separate approval).",
    "Upload application package assets listed in the manifest candidate.",
    "Upload installer asset(s) listed in installer_assets[] through the same verified asset-upload stage (implemented in R6B; live publication itself remains disabled).",
    "Verify remote asset hashes match the approved inventory.",
    "Publish the release (flip draft to published).",
    "Publish the Ed25519-signed updater manifest to the canonical URL.",
    "Perform live verification that clients can see and apply the update.",
]


@dataclass
class PublicationPlan:
    """Passive, JSON-serializable publication plan."""

    plan_id: str
    schema_version: int
    candidate_id: str
    candidate_digest: str
    workflow_id: str
    version: str
    channel: str
    repository: str
    source_ref: str
    source_commit: str
    architectures: list[str]
    minimum_version: str | None
    app_packages: list[dict]
    installer: dict | None
    release_notes_sha256: str
    manifest_candidate_sha256: str
    preview_sha256: str
    gate_summary: dict[str, str]
    approval: dict | None
    readiness: PlanReadiness
    binding_errors: list[str]
    future_operations: list[str]
    disclaimer: str
    created_at: str
    installers: list[dict] = field(default_factory=list)  # R6B: all installers

    def to_dict(self) -> dict:
        return {
            "plan_schema_version": self.schema_version,
            "plan_id": self.plan_id,
            "candidate_id": self.candidate_id,
            "candidate_digest": self.candidate_digest,
            "workflow_id": self.workflow_id,
            "version": self.version,
            "channel": self.channel,
            "repository": self.repository,
            "source_ref": self.source_ref,
            "source_commit": self.source_commit,
            "architectures": list(self.architectures),
            "minimum_version": self.minimum_version,
            "app_packages": list(self.app_packages),
            "installer": self.installer,
            "installers": list(self.installers),
            "release_notes_sha256": self.release_notes_sha256,
            "manifest_candidate_sha256": self.manifest_candidate_sha256,
            "preview_sha256": self.preview_sha256,
            "gate_summary": dict(self.gate_summary),
            "approval": self.approval,
            "readiness": self.readiness.value,
            "binding_errors": list(self.binding_errors),
            "future_operations": list(self.future_operations),
            "disclaimer": self.disclaimer,
            "created_at": self.created_at,
        }


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def build_publication_plan(
    candidate: ReleaseCandidate,
    gate_report: GateReport,
    *,
    approval_record: dict | None = None,
    approval_status: str = "none",
) -> PublicationPlan:
    """Build the passive plan, enforcing digest binding.

    ``approval_record`` is the *validated* approval dict (from
    ``ApprovalRecord.to_dict()``) — the caller must only pass it when the
    approval status is VALID for this exact candidate digest. Any digest
    mismatch is recorded as a binding error and forces BLOCKED.
    """
    payload = candidate.payload or {}
    binding_errors: list[str] = []

    # 1. candidate self-consistency: report must be about THIS candidate
    if gate_report.candidate_digest != candidate.digest:
        binding_errors.append(
            f"gate report digest {gate_report.candidate_digest[:16]}… "
            f"!= candidate {candidate.digest[:16]}…")
    if gate_report.candidate_id != candidate.candidate_id:
        binding_errors.append("gate report candidate_id mismatch")

    # 2. approval binding
    approval_dict = None
    approval_valid = False
    if approval_record:
        approval_dict = dict(approval_record)
        if approval_dict.get("candidate_digest") != candidate.digest:
            binding_errors.append(
                f"approval digest {str(approval_dict.get('candidate_digest'))[:16]}… "
                f"!= candidate {candidate.digest[:16]}…")
        elif approval_dict.get("candidate_id") != candidate.candidate_id:
            binding_errors.append("approval candidate_id mismatch")
        elif str(approval_status).lower() != "valid":
            binding_errors.append(
                f"approval status is {approval_status!r}, not valid")
        else:
            approval_valid = True
    elif str(approval_status).lower() == "valid":
        binding_errors.append("approval status valid but no approval record supplied")

    # 3. readiness
    if binding_errors or not gate_report.approval_permitted:
        readiness = PlanReadiness.BLOCKED
    elif approval_valid:
        readiness = PlanReadiness.APPROVED_FOR_FUTURE_REVIEW
    else:
        readiness = PlanReadiness.NEEDS_APPROVAL

    gate_summary = {r.gate.value: r.status for r in gate_report.results}

    return PublicationPlan(
        plan_id=f"plan-{uuid.uuid4().hex[:12]}",
        schema_version=PLAN_SCHEMA_VERSION,
        candidate_id=candidate.candidate_id,
        candidate_digest=candidate.digest,
        workflow_id=candidate.workflow_id,
        version=candidate.version,
        channel=str(payload.get("channel", "")),
        repository=str(payload.get("repository", "")),
        source_ref=str(payload.get("source_ref", "")),
        source_commit=str(payload.get("source_commit", "")),
        architectures=list(payload.get("architectures", [])),
        minimum_version=payload.get("minimum_version"),
        app_packages=list(payload.get("app_packages", [])),
        installer=payload.get("installer"),
        installers=list(payload.get("installers")
                        or ([payload["installer"]] if payload.get("installer") else [])),
        release_notes_sha256=str(payload.get("release_notes_sha256", "")),
        manifest_candidate_sha256=str(payload.get("manifest_candidate_sha256", "")),
        preview_sha256=str(payload.get("preview_sha256", "")),
        gate_summary=gate_summary,
        approval=approval_dict,
        readiness=readiness,
        binding_errors=binding_errors,
        future_operations=list(FUTURE_OPERATIONS),
        disclaimer=PLAN_DISCLAIMER if readiness is PlanReadiness.APPROVED_FOR_FUTURE_REVIEW
        else "LOCAL PUBLICATION PLAN — NOTHING HAS BEEN PUBLISHED.",
        created_at=_utc_now(),
    )


def save_plan(workspace_path: str | Path, plan: PublicationPlan) -> Path:
    """Persist a plan under ``<ws>/publication-plan/plan-<id>.json`` (unique, never overwritten)."""
    directory = Path(workspace_path) / PLAN_DIRNAME
    directory.mkdir(parents=True, exist_ok=True)
    target = directory / f"{plan.plan_id}.json"
    if target.exists():
        raise FileExistsError(f"Publication plan already exists: {target}")
    atomic_write_json(target, plan.to_dict())
    return target
