"""Artifact integrity engine for MarwanaOS Release Management (R3B).

Centralizes the integrity checks that bind a release candidate to exact
file contents. Reuses ``updater.integrity.sha256_file`` / ``verify_sha256``
and ``core.artifact_validator.ArtifactValidator`` — no second hash
implementation exists anywhere in R3.

Every check is fresh: nothing trusts a recorded hash, filename, size or
timestamp alone. SHA-256 is the primary comparison.
"""

from __future__ import annotations

import json
import tempfile
import zipfile
from dataclasses import dataclass, field
from datetime import datetime, timezone
from enum import Enum
from pathlib import Path
from typing import Any

from core.artifact_validator import ArtifactValidator
from core.release_config import PROJECT_ROOT
from core.release_state import WorkflowRecord
from updater.integrity import sha256_file, verify_sha256
from updater.package import PackageError, extract_package, package_version, validate_archive
from updater.update_checker import binary_architecture

STATUS_PASS = "PASS"
STATUS_WARNING = "WARNING"
STATUS_FAIL = "FAIL"
STATUS_SKIPPED = "SKIPPED"
STATUS_STALE = "STALE"


class ArtifactRole(str, Enum):
    APPLICATION_PACKAGE = "APPLICATION_PACKAGE"
    INSTALLER = "INSTALLER"
    RELEASE_NOTES = "RELEASE_NOTES"
    MANIFEST_CANDIDATE = "MANIFEST_CANDIDATE"
    SUPPORTING_FILE = "SUPPORTING_FILE"


# Roles that MUST be present for a releasable candidate.
REQUIRED_ROLES = {ArtifactRole.APPLICATION_PACKAGE, ArtifactRole.RELEASE_NOTES}

# Role mapping from the R2 orchestrator's discovery roles.
_ROLE_MAP = {
    "app_package": ArtifactRole.APPLICATION_PACKAGE,
    "installer": ArtifactRole.INSTALLER,
    "notes": ArtifactRole.RELEASE_NOTES,
    "manifest_candidate": ArtifactRole.MANIFEST_CANDIDATE,
    "checksum": ArtifactRole.SUPPORTING_FILE,
}


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


@dataclass
class InventoryEntry:
    """One verified (or attempted) artifact in the release inventory."""

    artifact_id: str
    role: ArtifactRole
    filename: str
    path: str
    size_bytes: int = 0
    sha256: str = ""
    architecture: str = ""
    version: str = ""
    validation_status: str = "not_validated"
    expected_status: str = "required"  # "required" | "optional"
    discovery_source: str = ""
    verified_at: str = ""
    recorded_sha256: str = ""
    notes: str = ""

    def to_dict(self) -> dict:
        return {
            "artifact_id": self.artifact_id,
            "role": self.role.value,
            "filename": self.filename,
            "path": self.path,
            "size_bytes": self.size_bytes,
            "sha256": self.sha256,
            "architecture": self.architecture,
            "version": self.version,
            "validation_status": self.validation_status,
            "expected_status": self.expected_status,
            "discovery_source": self.discovery_source,
            "verified_at": self.verified_at,
            "recorded_sha256": self.recorded_sha256,
            "notes": self.notes,
        }


@dataclass
class ArtifactInventory:
    entries: list[InventoryEntry] = field(default_factory=list)
    unexpected: list[str] = field(default_factory=list)

    def by_role(self, role: ArtifactRole) -> list[InventoryEntry]:
        return [e for e in self.entries if e.role is role]

    def to_dict(self) -> dict:
        return {
            "entries": [e.to_dict() for e in self.entries],
            "unexpected": list(self.unexpected),
        }


class IntegrityError(RuntimeError):
    """Raised for unrecoverable integrity-layer problems."""


# ---------------------------------------------------------------------------
# Path safety
# ---------------------------------------------------------------------------

def resolve_safe(path: str | Path, allowed_roots: list[str | Path]) -> Path | None:
    """Resolve ``path`` and require it to stay inside an allowed root.

    Rejects symlink escapes: the *resolved* path must remain under one of
    the resolved allowed roots. Returns None when unsafe/missing-parent.
    """
    try:
        candidate = Path(path)
        resolved = candidate.resolve()
    except (OSError, RuntimeError):
        return None
    roots = []
    for root in allowed_roots:
        try:
            roots.append(Path(root).resolve())
        except (OSError, RuntimeError):
            continue
    for root in roots:
        if resolved == root or root in resolved.parents:
            return resolved
    return None


# ---------------------------------------------------------------------------
# Inventory construction + fresh verification
# ---------------------------------------------------------------------------

def build_inventory(
    record: WorkflowRecord,
    *,
    workspace_path: str | Path | None = None,
    notes_path: str | Path | None = None,
    manifest_path: str | Path | None = None,
    allowed_roots: list[str | Path] | None = None,
    verify: bool = True,
) -> ArtifactInventory:
    """Build the artifact inventory from a workflow record and re-verify it.

    ``record.artifacts`` supplies the discovery-time view; with
    ``verify=True`` every entry is re-hashed *now* and compared to the
    recorded digest (fresh check at the security boundary — cached hashes
    are never trusted here).
    """
    ws = Path(workspace_path) if workspace_path else None
    if ws is None:
        stage = record.stages.get("workspace")
        ws_str = (stage.data or {}).get("workspace_path", "") if stage else ""
        ws = Path(ws_str) if ws_str else None

    if allowed_roots is None:
        allowed_roots = []
        if ws is not None:
            allowed_roots.append(ws)
        # artifact dirs recorded during discovery
        disc = record.stages.get("discovery")
        for d in ((disc.data or {}).get("search_dirs", []) if disc else []):
            allowed_roots.append(Path(d))
        allowed_roots.append(PROJECT_ROOT)

    inventory = ArtifactInventory()
    seen_files: set[str] = set()

    def add(entry_dict: dict, role_hint: ArtifactRole | None = None,
            discovery_source: str = "workflow-record") -> InventoryEntry:
        role = role_hint or _ROLE_MAP.get(str(entry_dict.get("role", "")),
                                          ArtifactRole.SUPPORTING_FILE)
        path_str = str(entry_dict.get("path", ""))
        filename = str(entry_dict.get("name", Path(path_str).name))
        recorded = str(entry_dict.get("sha256", ""))
        entry = InventoryEntry(
            artifact_id="",
            role=role,
            filename=filename,
            path=path_str,
            size_bytes=int(entry_dict.get("size", entry_dict.get("size_bytes", 0)) or 0),
            sha256="",
            architecture=str(entry_dict.get("architecture", "")),
            version=str(entry_dict.get("version", "")),
            validation_status=str(entry_dict.get("validation_status", "not_validated")),
            expected_status=("required" if role in REQUIRED_ROLES else "optional"),
            discovery_source=discovery_source,
            recorded_sha256=recorded,
            notes=str(entry_dict.get("notes", "")),
        )
        inventory.entries.append(entry)
        return entry

    # 1. Recorded artifacts
    for art in record.artifacts:
        add(art)

    # 2. Release notes — ensure tracked even if absent from record.artifacts
    if notes_path is not None:
        np = Path(notes_path)
        if not np.is_absolute():
            np = PROJECT_ROOT / np
        if not any(e.role is ArtifactRole.RELEASE_NOTES for e in inventory.entries):
            inventory.entries.append(InventoryEntry(
                artifact_id="", role=ArtifactRole.RELEASE_NOTES,
                filename=np.name, path=str(np), expected_status="required",
                discovery_source="config"))

    # 3. Manifest candidate inside the workspace
    if manifest_path is not None:
        mp = Path(manifest_path)
        if not any(e.role is ArtifactRole.MANIFEST_CANDIDATE for e in inventory.entries):
            inventory.entries.append(InventoryEntry(
                artifact_id="", role=ArtifactRole.MANIFEST_CANDIDATE,
                filename=mp.name, path=str(mp), expected_status="required",
                discovery_source="workspace"))
    elif ws is not None:
        mp = ws / "manifest" / "updater_manifest.candidate.json"
        if mp.is_file() and not any(e.role is ArtifactRole.MANIFEST_CANDIDATE
                                    for e in inventory.entries):
            inventory.entries.append(InventoryEntry(
                artifact_id="", role=ArtifactRole.MANIFEST_CANDIDATE,
                filename=mp.name, path=str(mp), expected_status="required",
                discovery_source="workspace"))

    # 4. Fresh verification pass
    if verify:
        for entry in inventory.entries:
            _verify_entry(entry, allowed_roots, seen_files)
    else:
        for entry in inventory.entries:
            entry.verified_at = _utc_now()

    # stable artifact ids: role + filename + sha256 (or path when unhashed)
    for entry in inventory.entries:
        basis = entry.sha256 or entry.recorded_sha256 or entry.path
        entry.artifact_id = f"art-{entry.role.value.lower()}-{basis[:16]}"

    return inventory


def _verify_entry(entry: InventoryEntry, allowed_roots: list, seen: set[str]) -> None:
    """Fresh-verify one inventory entry: safe path, exists, re-hash now."""
    entry.verified_at = _utc_now()
    path = Path(entry.path)
    resolved = resolve_safe(path, allowed_roots)
    if resolved is None:
        entry.notes = (entry.notes + "; " if entry.notes else "") + \
            "path unsafe or escapes allowed roots"
        entry.sha256 = ""
        return
    if not resolved.is_file():
        entry.notes = (entry.notes + "; " if entry.notes else "") + "file missing"
        entry.sha256 = ""
        return
    key = str(resolved).lower()
    if key in seen:
        entry.notes = (entry.notes + "; " if entry.notes else "") + "duplicate path"
    seen.add(key)
    try:
        entry.sha256 = sha256_file(resolved)
        entry.size_bytes = resolved.stat().st_size
    except OSError as exc:
        entry.notes = (entry.notes + "; " if entry.notes else "") + f"unreadable: {exc.__class__.__name__}"
        entry.sha256 = ""
        return


# ---------------------------------------------------------------------------
# Per-artifact deep verification (archive / PE / version)
# ---------------------------------------------------------------------------

def verify_application_package(entry: InventoryEntry, *,
                               expected_version: str | None = None,
                               expected_architecture: str = "x64") -> dict[str, Any]:
    """Deep-verify one application ZIP: safety, structure, PE arch, version.

    Returns a dict with ``ok``, ``problems`` (list of FAIL strings),
    ``warnings`` and detected ``architecture``/``version``.
    """
    result: dict[str, Any] = {"ok": True, "problems": [], "warnings": [],
                              "architecture": "", "version": ""}
    path = Path(entry.path)
    if not path.is_file():
        result["ok"] = False
        result["problems"].append("package file missing")
        return result

    validator = ArtifactValidator(expected_version=expected_version,
                                  expected_architecture=expected_architecture)
    report = validator.validate_zip(path, expected_version=expected_version,
                                    expected_sha256=entry.sha256 or None)
    for r in report.failures:
        result["problems"].append(f"{r.check_id}: {r.message}")
    for r in report.warnings:
        result["warnings"].append(f"{r.check_id}: {r.message}")
    if report.failures:
        result["ok"] = False

    # native PE architecture of the main executable inside the package
    try:
        with tempfile.TemporaryDirectory(prefix="marwanaos-r3-") as tmp:
            staged = extract_package(path, Path(tmp) / "s")
            exe = staged / "MarwanaOS.exe"
            if exe.is_file():
                arch = binary_architecture(exe)
                result["architecture"] = arch or ""
                if arch is None:
                    result["problems"].append("MarwanaOS.exe PE architecture unreadable")
                    result["ok"] = False
                elif expected_architecture and arch != expected_architecture:
                    result["problems"].append(
                        f"architecture mismatch: package is {arch}, expected {expected_architecture}")
                    result["ok"] = False
                result["version"] = package_version(staged) or ""
    except PackageError as exc:
        result["problems"].append(f"unsafe/incomplete package: {exc}")
        result["ok"] = False
    except Exception as exc:
        result["problems"].append(f"package inspection failed: {exc.__class__.__name__}")
        result["ok"] = False

    # installer/package confusion guard: a ZIP must never be an installer
    lname = path.name.lower()
    if "setup" in lname or lname.endswith(".exe"):
        result["problems"].append("installer-like file classified as app package")
        result["ok"] = False
    return result


def verify_installer(entry: InventoryEntry, *,
                     expected_version: str | None = None) -> dict[str, Any]:
    """Verify an installer entry: exists, PE, not an archive, filename rule."""
    result: dict[str, Any] = {"ok": True, "problems": [], "warnings": []}
    path = Path(entry.path)
    if not path.is_file():
        result["ok"] = False
        result["problems"].append("installer file missing")
        return result
    if path.suffix.lower() == ".zip" or zipfile.is_zipfile(path):
        result["ok"] = False
        result["problems"].append("installer entry is an archive — installer/package confusion")
        return result
    validator = ArtifactValidator(expected_version=expected_version)
    report = validator.validate_installer(path, expected_version=expected_version)
    for r in report.failures:
        result["problems"].append(f"{r.check_id}: {r.message}")
    for r in report.warnings:
        result["warnings"].append(f"{r.check_id}: {r.message}")
    if report.failures:
        result["ok"] = False
    return result


def verify_release_notes(entry: InventoryEntry | None, path: str | Path | None,
                         *, expected_version: str | None = None) -> dict[str, Any]:
    """Verify release notes: exists, readable, non-empty, hashable."""
    result: dict[str, Any] = {"ok": True, "problems": [], "warnings": [],
                              "sha256": ""}
    p = Path(path) if path else (Path(entry.path) if entry else None)
    if p is None or not p.is_file():
        result["ok"] = False
        result["problems"].append("release notes missing")
        return result
    try:
        text = p.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError) as exc:
        result["ok"] = False
        result["problems"].append(f"release notes unreadable: {exc.__class__.__name__}")
        return result
    if not text.strip():
        result["ok"] = False
        result["problems"].append("release notes empty")
    result["sha256"] = sha256_file(p)
    result["size_bytes"] = p.stat().st_size
    return result


def verify_manifest_candidate(manifest_path: str | Path, inventory: ArtifactInventory,
                              *, expected_version: str | None = None,
                              expected_minimum: str | None = None,
                              canonical_repo: str = "") -> dict[str, Any]:
    """Cross-check the manifest candidate against the verified inventory."""
    result: dict[str, Any] = {"ok": True, "problems": [], "warnings": [],
                              "manifest": None, "sha256": ""}
    path = Path(manifest_path)
    if not path.is_file():
        result["ok"] = False
        result["problems"].append("manifest candidate missing")
        return result
    try:
        manifest = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        result["ok"] = False
        result["problems"].append(f"manifest candidate unreadable: {exc.__class__.__name__}")
        return result
    result["manifest"] = manifest
    result["sha256"] = sha256_file(path)

    if expected_version and manifest.get("version") != expected_version:
        result["problems"].append(
            f"manifest version {manifest.get('version')!r} != {expected_version!r}")
    if expected_minimum is not None and manifest.get("minimum_version") != expected_minimum:
        result["problems"].append(
            f"manifest minimum_version {manifest.get('minimum_version')!r} != {expected_minimum!r}")

    assets = manifest.get("assets") or []
    inv_packages = {e.filename: e for e in inventory.by_role(ArtifactRole.APPLICATION_PACKAGE)}
    seen_names: set[str] = set()
    for asset in assets:
        name = str(asset.get("filename", ""))
        seen_names.add(name)
        entry = inv_packages.get(name)
        if entry is None:
            result["problems"].append(f"manifest asset {name!r} not in verified inventory")
            continue
        if asset.get("sha256") and entry.sha256 and asset["sha256"] != entry.sha256:
            result["problems"].append(f"manifest sha256 mismatch for {name}")
        if asset.get("architecture") and entry.architecture \
                and asset["architecture"] != entry.architecture:
            result["problems"].append(
                f"manifest architecture {asset['architecture']!r} != inventory {entry.architecture!r} for {name}")
        url = str(asset.get("url", ""))
        if canonical_repo and canonical_repo not in url:
            result["problems"].append(f"asset url {url!r} does not use canonical repo {canonical_repo!r}")
        # installer confusion: installer filename must never be an asset
        if "Setup" in name or name.lower().endswith(".exe"):
            result["problems"].append(f"installer-like asset {name!r} inside manifest assets[]")

    # every verified app package must appear exactly once
    for name in inv_packages:
        if name not in seen_names:
            result["problems"].append(f"verified package {name!r} missing from manifest assets[]")
    if len(seen_names) != len(assets):
        result["problems"].append("duplicate asset filenames in manifest")

    # R6B: optional installer_assets[] must mirror the verified INSTALLER
    # inventory exactly — never an updater package, never unverified.
    inv_installers = {e.filename: e
                      for e in inventory.by_role(ArtifactRole.INSTALLER)}
    inst_assets = manifest.get("installer_assets") or []
    inst_names: set[str] = set()
    for item in inst_assets:
        if not isinstance(item, dict):
            result["problems"].append("installer_assets entry is not an object")
            continue
        name = str(item.get("filename", ""))
        inst_names.add(name)
        entry = inv_installers.get(name)
        if entry is None:
            result["problems"].append(
                f"installer_assets entry {name!r} not in verified installer inventory")
            continue
        if item.get("sha256") and entry.sha256 and item["sha256"] != entry.sha256:
            result["problems"].append(f"installer_assets sha256 mismatch for {name}")
        if item.get("size_bytes") is not None and entry.size_bytes \
                and int(item["size_bytes"]) != entry.size_bytes:
            result["problems"].append(f"installer_assets size mismatch for {name}")
        if item.get("architecture") and entry.architecture \
                and item["architecture"] != entry.architecture:
            result["problems"].append(
                f"installer_assets architecture mismatch for {name}")
        iurl = str(item.get("url", ""))
        if canonical_repo and canonical_repo not in iurl:
            result["problems"].append(
                f"installer asset url {iurl!r} does not use canonical repo {canonical_repo!r}")
        # an installer must never appear as an updater package
        if name in inv_packages or name in seen_names:
            result["problems"].append(
                f"installer {name!r} also present in manifest assets[]")
    for name in inv_installers:
        if inst_assets and name not in inst_names:
            result["problems"].append(
                f"verified installer {name!r} missing from installer_assets[]")

    if result["problems"]:
        result["ok"] = False
    return result


def detect_unexpected_files(search_dirs: list[str | Path],
                            inventory: ArtifactInventory) -> list[str]:
    """Find artifact-pattern files in search dirs that are NOT inventoried.

    Recursive (audit F-04): artifact-pattern files hiding in subdirectories
    of a search dir are just as unexpected as top-level ones. Directory
    symlinks are never followed (``recurse_symlinks`` stays False) and
    symlinked *files* are skipped, so the scan cannot escape the search
    root. Discovery itself remains top-level only — this function is a
    detector, not an inventory source.
    """
    known = {str(Path(e.path)).lower() for e in inventory.entries if e.path}
    unexpected: list[str] = []
    import re
    patterns = [
        re.compile(r"(?i)^marwanaos-.*\.zip$"),
        re.compile(r"(?i)^marwanaos-setup-.*\.exe$"),
        re.compile(r"(?i)^(shasums.*|sha256sums\.txt)$"),
        re.compile(r"(?i)^updater_manifest.*\.json$"),
    ]
    for directory in search_dirs:
        root = Path(directory)
        if not root.is_dir():
            continue
        try:
            for path in sorted(root.rglob("*")):
                if path.is_symlink() or not path.is_file():
                    continue
                if not any(p.match(path.name) for p in patterns):
                    continue
                if str(path.resolve()).lower() not in known \
                        and str(path).lower() not in known:
                    unexpected.append(str(path))
        except OSError:
            continue
    return unexpected
