"""Isolated release workspaces for MarwanaOS Release Management.

Each release gets its own directory outside the repository (default:
``%LOCALAPPDATA%\\MarwanaOS\\release-work\\<version>``) so builds, artifacts,
logs and state never touch the working tree or OneDrive-synced folders.

Workspaces are NEVER silently overwritten: creating a workspace for a
version that already exists raises :class:`WorkspaceConflictError`.
R1 provides no deletion API — existing release data is preserved.
"""

from __future__ import annotations

import json
import os
import re
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path

from core.release_config import default_workspace_root

WORKSPACE_VERSION_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,63}$")

# Fixed sub-layout inside every release workspace.
SUBDIRECTORIES = ("config", "source", "build", "artifacts", "manifest", "logs", "reports", "state")

METADATA_FILE = "workspace.json"


class WorkspaceError(RuntimeError):
    """Base error for release-workspace operations."""


class WorkspaceConflictError(WorkspaceError):
    """Raised when a workspace for the requested version already exists."""


class UnsafeWorkspacePathError(WorkspaceError):
    """Raised when a version string or relative path could escape the workspace."""


def _safe_version_dirname(version: str) -> str:
    """Return a filesystem-safe directory name for a release version."""
    candidate = (version or "").strip()
    if not WORKSPACE_VERSION_RE.match(candidate):
        raise UnsafeWorkspacePathError(f"Unsafe release version for workspace: {version!r}")
    if candidate in {".", ".."} or "/" in candidate or "\\" in candidate:
        raise UnsafeWorkspacePathError(f"Unsafe release version for workspace: {version!r}")
    return candidate


@dataclass
class WorkspaceMetadata:
    """Recorded facts about a workspace, written to ``workspace.json``."""

    version: str
    created_at: str
    root: str
    extra: dict = field(default_factory=dict)

    def to_dict(self) -> dict:
        return {
            "version": self.version,
            "created_at": self.created_at,
            "root": self.root,
            **self.extra,
        }

    @classmethod
    def from_dict(cls, data: dict) -> "WorkspaceMetadata":
        return cls(
            version=str(data.get("version", "")),
            created_at=str(data.get("created_at", "")),
            root=str(data.get("root", "")),
            extra={k: v for k, v in data.items() if k not in {"version", "created_at", "root"}},
        )


class ReleaseWorkspace:
    """Handle for one isolated release workspace."""

    def __init__(self, root: Path, version: str, *, metadata: WorkspaceMetadata | None = None):
        self._root = Path(root)
        self.version = version
        self._metadata = metadata

    # -- construction -----------------------------------------------------

    @classmethod
    def workspace_path(cls, version: str, root: str | Path | None = None) -> Path:
        """Compute (without creating) the workspace directory for ``version``."""
        base = Path(root) if root is not None else default_workspace_root()
        return base / _safe_version_dirname(version)

    @classmethod
    def create(
        cls,
        version: str,
        root: str | Path | None = None,
        *,
        metadata: dict | None = None,
    ) -> "ReleaseWorkspace":
        """Create a fresh workspace. Raises WorkspaceConflictError if it exists."""
        dirname = _safe_version_dirname(version)
        base = Path(root) if root is not None else default_workspace_root()
        workspace_root = base / dirname

        if workspace_root.exists():
            raise WorkspaceConflictError(
                f"Release workspace already exists for version '{version}': {workspace_root}. "
                "Existing release data is never overwritten; choose a new version or inspect it read-only."
            )

        workspace_root.mkdir(parents=True, exist_ok=False)
        for subdir in SUBDIRECTORIES:
            (workspace_root / subdir).mkdir(parents=True, exist_ok=True)

        created = datetime.now(timezone.utc).isoformat(timespec="seconds")
        meta = WorkspaceMetadata(
            version=version,
            created_at=created,
            root=str(workspace_root),
            extra=dict(metadata or {}),
        )
        meta_path = workspace_root / METADATA_FILE
        meta_path.write_text(json.dumps(meta.to_dict(), indent=2) + "\n", encoding="utf-8")

        return cls(workspace_root, version, metadata=meta)

    @classmethod
    def open(cls, version: str, root: str | Path | None = None) -> "ReleaseWorkspace":
        """Open an existing workspace read-only style (no creation, no writes)."""
        workspace_root = cls.workspace_path(version, root)
        if not workspace_root.is_dir():
            raise WorkspaceError(f"No release workspace found for version '{version}': {workspace_root}")
        meta = None
        meta_path = workspace_root / METADATA_FILE
        if meta_path.is_file():
            try:
                meta = WorkspaceMetadata.from_dict(json.loads(meta_path.read_text(encoding="utf-8")))
            except Exception:
                meta = None
        return cls(workspace_root, version, metadata=meta)

    @classmethod
    def exists(cls, version: str, root: str | Path | None = None) -> bool:
        try:
            return cls.workspace_path(version, root).is_dir()
        except UnsafeWorkspacePathError:
            return False

    # -- access -------------------------------------------------------------

    @property
    def path(self) -> Path:
        return self._root

    @property
    def metadata(self) -> WorkspaceMetadata | None:
        return self._metadata

    def subdir(self, name: str) -> Path:
        """Return a fixed-layout subdirectory, rejecting traversal."""
        if name not in SUBDIRECTORIES:
            raise UnsafeWorkspacePathError(
                f"Unknown workspace subdirectory '{name}'. Expected one of {SUBDIRECTORIES}."
            )
        return self._root / name

    def resolve_inside(self, relative: str | Path) -> Path:
        """Resolve ``relative`` inside the workspace; reject escapes."""
        candidate = Path(relative)
        if candidate.is_absolute():
            raise UnsafeWorkspacePathError(f"Absolute paths are not allowed inside a workspace: {relative}")
        target = (self._root / candidate).resolve()
        root_resolved = self._root.resolve()
        if target != root_resolved and root_resolved not in target.parents:
            raise UnsafeWorkspacePathError(f"Path escapes the release workspace: {relative}")
        return target

    def write_json(self, relative: str, data: dict) -> Path:
        target = self.resolve_inside(relative)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
        return target

    def read_json(self, relative: str) -> dict | None:
        target = self.resolve_inside(relative)
        if not target.is_file():
            return None
        try:
            return json.loads(target.read_text(encoding="utf-8"))
        except Exception:
            return None

    @staticmethod
    def list_versions(root: str | Path | None = None) -> list[str]:
        """Return versions with existing workspaces, sorted."""
        base = Path(root) if root is not None else default_workspace_root()
        if not base.is_dir():
            return []
        return sorted(
            child.name for child in base.iterdir()
            if child.is_dir() and WORKSPACE_VERSION_RE.match(child.name)
        )
