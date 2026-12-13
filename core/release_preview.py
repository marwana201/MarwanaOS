"""Publication preview model for Release Management (R2).

A ``ReleasePreview`` is a JSON-serializable, secret-free description of what
a *future* publication would contain. It is informational only — it can
never initiate a remote operation, and its best possible readiness is
``READY_FOR_REVIEW`` (human review), never "published".
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from enum import Enum
from pathlib import Path
from typing import Any

DRY_RUN_DISCLAIMER = "DRY-RUN ONLY — NOTHING HAS BEEN PUBLISHED."


class PreviewReadiness(str, Enum):
    NOT_READY = "NOT_READY"
    READY_FOR_REVIEW = "READY_FOR_REVIEW"
    BLOCKED = "BLOCKED"


@dataclass
class PreviewArtifact:
    """One artifact entry inside the preview."""

    role: str
    filename: str
    path: str
    size_bytes: int = 0
    sha256: str = ""
    architecture: str = ""
    validation_status: str = "not_validated"  # pass|warning|fail|not_validated|skipped
    notes: str = ""

    def to_dict(self) -> dict:
        return {
            "role": self.role,
            "filename": self.filename,
            "path": self.path,
            "size_bytes": self.size_bytes,
            "sha256": self.sha256,
            "architecture": self.architecture,
            "validation_status": self.validation_status,
            "notes": self.notes,
        }


@dataclass
class ReleasePreview:
    """Complete local publication preview for one dry-run."""

    workflow_id: str
    version: str
    channel: str
    repository: str
    source_ref: str
    source_commit: str
    architectures: list[str]
    release_notes_summary: str
    minimum_version: str | None
    download_base_url: str
    manifest_url: str
    artifacts: list[PreviewArtifact] = field(default_factory=list)
    installer: PreviewArtifact | None = None
    installers: list["PreviewArtifact"] = field(default_factory=list)  # R6B: all installers
    manifest_candidate: dict[str, Any] | None = None
    validation_summary: dict[str, int] = field(default_factory=dict)
    blocking_issues: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    operations_not_performed: list[str] = field(default_factory=list)
    readiness: PreviewReadiness = PreviewReadiness.NOT_READY
    generated_at: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "disclaimer": DRY_RUN_DISCLAIMER,
            "workflow_id": self.workflow_id,
            "version": self.version,
            "channel": self.channel,
            "repository": self.repository,
            "source_ref": self.source_ref,
            "source_commit": self.source_commit,
            "architectures": list(self.architectures),
            "release_notes_summary": self.release_notes_summary,
            "minimum_version": self.minimum_version,
            "download_base_url": self.download_base_url,
            "manifest_url": self.manifest_url,
            "artifacts": [a.to_dict() for a in self.artifacts],
            "installer": self.installer.to_dict() if self.installer else None,
            "installers": [i.to_dict() for i in self.installers],
            "manifest_candidate": self.manifest_candidate,
            "validation_summary": dict(self.validation_summary),
            "blocking_issues": list(self.blocking_issues),
            "warnings": list(self.warnings),
            "operations_not_performed": list(self.operations_not_performed),
            "readiness": self.readiness.value,
            "generated_at": self.generated_at,
        }

    def to_json(self) -> str:
        return json.dumps(self.to_dict(), indent=2) + "\n"

    def write(self, path: str | Path) -> Path:
        target = Path(path)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(self.to_json(), encoding="utf-8")
        return target


OPERATIONS_NEVER_PERFORMED = [
    "No GitHub release was created, edited, published or deleted.",
    "No assets were uploaded anywhere.",
    "No tags, branches or commits were created or modified.",
    "The live updater_manifest.json was not read from or written to the repository.",
    "No manifest was signed with the production key (or any key).",
    "No application or installer build was executed.",
    "Nothing was installed and no update was applied.",
]
