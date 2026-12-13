"""Typed, validated release plan for Release Management (R2).

A ``ReleasePlan`` is derived from a ``ReleaseConfig`` plus verified local
inputs. It describes *what* the dry-run will do — never *that* anything will
be published. A plan with blocking configuration problems cannot be built.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from core.release_config import PROJECT_ROOT, ReleaseAssetSpec, ReleaseConfig


class PlanError(RuntimeError):
    """Raised when a release plan cannot be constructed safely."""

    def __init__(self, message: str, issues: list[str] | None = None):
        super().__init__(message)
        self.issues = list(issues or [])


@dataclass(frozen=True)
class ExpectedArtifact:
    """One artifact the workflow expects to discover/validate."""

    role: str  # "app_package" | "installer" | "checksum" | "notes" | "manifest_candidate"
    match: str  # filename substring/pattern used during discovery
    required: bool = True
    architecture: str = ""


@dataclass(frozen=True)
class ReleasePlan:
    """Immutable description of one local release dry-run."""

    release_id: str
    version: str
    channel: str
    source_ref: str
    source_commit: str
    architectures: tuple[str, ...]
    release_notes_path: str
    workspace_root: str
    workspace_path: str
    expected_artifacts: tuple[ExpectedArtifact, ...]
    asset_specs: tuple[ReleaseAssetSpec, ...]
    download_base_url: str
    manifest_url: str
    minimum_version: str | None
    remote_inspection: bool = False
    build_dir: str = ""
    artifact_search_dirs: tuple[str, ...] = ()

    def to_dict(self) -> dict[str, Any]:
        return {
            "release_id": self.release_id,
            "version": self.version,
            "channel": self.channel,
            "source_ref": self.source_ref,
            "source_commit": self.source_commit,
            "architectures": list(self.architectures),
            "release_notes_path": self.release_notes_path,
            "workspace_root": self.workspace_root,
            "workspace_path": self.workspace_path,
            "expected_artifacts": [
                {"role": a.role, "match": a.match, "required": a.required, "architecture": a.architecture}
                for a in self.expected_artifacts
            ],
            "asset_specs": [a.to_dict() for a in self.asset_specs],
            "download_base_url": self.download_base_url,
            "manifest_url": self.manifest_url,
            "minimum_version": self.minimum_version,
            "remote_inspection": self.remote_inspection,
            "build_dir": self.build_dir,
            "artifact_search_dirs": list(self.artifact_search_dirs),
        }


def _expected_artifacts(version: str, architectures: tuple[str, ...]) -> tuple[ExpectedArtifact, ...]:
    return (
        ExpectedArtifact("app_package", f"MarwanaOS-{version}-win-", required=True),
        ExpectedArtifact("installer", "MarwanaOS-Setup-", required=False),
        ExpectedArtifact("checksum", "SHA256SUMS", required=False),
        ExpectedArtifact("notes", "RELEASE_NOTES", required=True),
        ExpectedArtifact("manifest_candidate", "updater_manifest", required=False),
    )


def build_plan(
    config: ReleaseConfig,
    *,
    build_dir: str | Path | None = None,
    artifact_search_dirs: list[str | Path] | tuple[str | Path, ...] = (),
    remote_inspection: bool = False,
) -> ReleasePlan:
    """Derive a ReleasePlan from a config. Raises PlanError on blocking issues."""
    issues = config.validate()
    errors = [str(i) for i in issues if i.severity == "error"]
    if errors:
        raise PlanError("Release configuration has blocking errors.", issues=errors)

    version = config.version.strip()
    if not version:
        raise PlanError("Release version is empty.")

    search_dirs = tuple(str(Path(d).resolve()) for d in artifact_search_dirs)
    for directory in search_dirs:
        if not Path(directory).is_dir():
            raise PlanError(f"Artifact search directory does not exist: {directory}")

    build = ""
    if build_dir is not None:
        build = str(Path(build_dir).resolve())
        if not Path(build).is_dir():
            raise PlanError(f"Build directory does not exist: {build}")

    workspace_root = str(config.resolved_workspace_root)
    workspace_path = str((config.resolved_workspace_root / version).resolve())

    return ReleasePlan(
        release_id=f"rel-{version}",
        version=version,
        channel=config.channel,
        source_ref=config.source_ref.strip() or "main",
        source_commit=config.source_commit.strip(),
        architectures=tuple(config.architectures),
        release_notes_path=config.release_notes_path,
        workspace_root=workspace_root,
        workspace_path=workspace_path,
        expected_artifacts=_expected_artifacts(version, tuple(config.architectures)),
        asset_specs=tuple(config.assets),
        download_base_url=config.release_download_url,
        manifest_url=config.resolved_manifest_url,
        minimum_version=config.minimum_version,
        remote_inspection=remote_inspection,
        build_dir=build,
        artifact_search_dirs=search_dirs,
    )
