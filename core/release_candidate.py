"""Immutable release-candidate identity for MarwanaOS Release Management (R3A).

A *release candidate* is the exact, complete set of inputs a human reviews
and approves. Its identity is a SHA-256 digest over a canonical JSON
payload — deterministic, secret-free, and sensitive to every relevant
input: version, channel, repository, source ref/commit, architectures,
minimum version, config digest, release-notes hash, every artifact hash,
the manifest-candidate hash, the validation-result digest, the artifact
inventory digest and the preview hash.

Canonicalization contract (the ONLY one used for R3 digests):

- ``canonical_json_bytes(obj)`` → ``json.dumps(obj, sort_keys=True,
  separators=(",", ":"), ensure_ascii=True)`` encoded UTF-8.
- Dict keys sorted recursively; lists keep their given order — callers
  MUST pre-sort lists whose order is not semantically meaningful.
- ``None`` serializes as ``null``; absent optional fields are always
  present as explicit ``null`` in payloads (no key elision).
- No timestamps, absolute machine paths, tokens or env values may enter
  a payload. Hash inputs are content hashes, not paths.

``candidate_digest`` = ``sha256(canonical_json_bytes(payload))``;
``candidate_id`` = ``"cand-" + digest[:24]``. Rebuilding the candidate from
unchanged inputs reproduces the identical id and digest.
"""

from __future__ import annotations

import hashlib
import json
import re
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from core.release_config import PROJECT_ROOT, ReleaseConfig
from core.release_state import WorkflowRecord, WorkflowState
from updater.integrity import sha256_file

CANDIDATE_SCHEMA_VERSION = 1

# Matches the version token inside MarwanaOS-Setup-<version>-win-*.exe
# (Inno output naming). Group 1 = full semver incl. prerelease.
_INSTALLER_VERSION_RE = re.compile(
    r"MarwanaOS-Setup-([0-9]+\.[0-9]+\.[0-9]+(?:-[0-9A-Za-z.]+?)?)-win-")


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


# ---------------------------------------------------------------------------
# Canonicalization — single implementation for all R3 digests
# ---------------------------------------------------------------------------

def canonical_json_bytes(obj: Any) -> bytes:
    """Deterministic canonical JSON bytes (see module docstring contract)."""
    return json.dumps(
        obj, sort_keys=True, separators=(",", ":"), ensure_ascii=True
    ).encode("utf-8")


def digest_obj(obj: Any) -> str:
    """SHA-256 hex digest of the canonical form of ``obj``."""
    return hashlib.sha256(canonical_json_bytes(obj)).hexdigest()


def digest_file(path: str | Path) -> str:
    """SHA-256 of a file's bytes via the shared ``updater.integrity`` helper."""
    return sha256_file(Path(path))


def _sha256_or_empty(path: Path | None) -> str:
    if path is None:
        return ""
    try:
        return sha256_file(path) if Path(path).is_file() else ""
    except OSError:
        return ""


# ---------------------------------------------------------------------------
# Candidate record
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class ArtifactIdentity:
    """Identity of one artifact inside the candidate payload.

    Paths are deliberately excluded — identity binds to *content*, not to
    where the file happens to live on this machine.
    """

    role: str
    filename: str
    sha256: str
    size_bytes: int
    architecture: str = ""
    version: str = ""

    def to_dict(self) -> dict:
        return {
            "role": self.role,
            "filename": self.filename,
            "sha256": self.sha256,
            "size_bytes": self.size_bytes,
            "architecture": self.architecture,
            "version": self.version,
        }


@dataclass
class ReleaseCandidate:
    """A computed, immutable release-candidate identity."""

    candidate_id: str
    digest: str
    schema_version: int
    created_at: str
    workflow_id: str
    version: str
    payload: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict:
        return {
            "candidate_schema_version": self.schema_version,
            "candidate_id": self.candidate_id,
            "digest_algorithm": "sha256",
            "digest": self.digest,
            "created_at": self.created_at,
            "workflow_id": self.workflow_id,
            "version": self.version,
            "payload": self.payload,
        }


# ---------------------------------------------------------------------------
# Payload construction
# ---------------------------------------------------------------------------

# Config fields that form the semantic digest. ``workspace_root`` and any
# other machine-local path are intentionally excluded.
_CONFIG_DIGEST_FIELDS = (
    "version", "channel", "source_ref", "source_commit",
    "release_notes_path", "minimum_version", "architectures",
    "repository_owner", "repository_name", "manifest_url", "assets",
)


def config_digest(config: ReleaseConfig | None, config_dict: dict | None = None) -> str:
    """Digest of the semantic (non-machine-local) release configuration."""
    if config_dict is None and config is not None:
        config_dict = config.to_dict()
    if not config_dict:
        return ""
    semantic = {k: config_dict.get(k) for k in _CONFIG_DIGEST_FIELDS}
    return digest_obj(semantic)


def _artifact_identity(entry: dict) -> ArtifactIdentity:
    return ArtifactIdentity(
        role=str(entry.get("role", "")),
        filename=str(entry.get("name", "")),
        sha256=str(entry.get("sha256", "")),
        size_bytes=int(entry.get("size", entry.get("size_bytes", 0)) or 0),
        architecture=str(entry.get("architecture", "")),
        version=str(entry.get("version", "")),
    )


def _sorted_identities(entries: list[ArtifactIdentity]) -> list[dict]:
    return [e.to_dict() for e in sorted(
        entries, key=lambda e: (e.role, e.filename, e.sha256))]


def _validation_digest(record: WorkflowRecord) -> str:
    """Digest over validation *outcomes* — statuses, not messages/paths.

    Strips machine-specific ``path`` fields and free-text messages so the
    digest changes only when a check result actually differs.
    """
    stage = record.stages.get("validation")
    reports = (stage.data or {}).get("reports", {}) if stage else {}
    slim: dict[str, Any] = {}
    for subject in sorted(reports):
        rep = reports[subject] or {}
        results = []
        for r in rep.get("results", []):
            results.append({
                "check_id": r.get("check_id"),
                "status": r.get("status"),
                "expected": r.get("expected"),
                "actual": r.get("actual"),
            })
        slim[subject] = {"ok": rep.get("ok"), "results": results}
    return digest_obj(slim) if slim else ""


def _stage_data(record: WorkflowRecord, name: str) -> dict:
    stage = record.stages.get(name)
    return dict(stage.data) if stage and isinstance(stage.data, dict) else {}


def load_config_snapshot(workspace_path: str | Path) -> ReleaseConfig | None:
    """Load the config snapshot the orchestrator wrote into the workspace."""
    path = Path(workspace_path) / "config" / "release-config.snapshot.json"
    if not path.is_file():
        return None
    try:
        import json as _json
        return ReleaseConfig.from_dict(_json.loads(path.read_text(encoding="utf-8")))
    except Exception:
        return None


def build_candidate(
    record: WorkflowRecord,
    *,
    config: ReleaseConfig | None = None,
    workspace_path: str | Path | None = None,
    config_dict: dict | None = None,
    fresh_hashes: bool = True,
) -> ReleaseCandidate:
    """Compute the immutable candidate identity for a dry-run workflow.

    ``fresh_hashes=True`` (the default, and mandatory at approval/security
    boundaries) re-hashes every artifact *now* — a cached hash is never
    trusted at the boundary. The record's persisted hashes are used only
    for entries whose file cannot be re-hashed (reported, not hidden).
    """
    if record.state is not WorkflowState.DRY_RUN_COMPLETED:
        raise ValueError(
            f"Candidate identity requires a completed dry-run; "
            f"workflow '{record.workflow_id}' is {record.state.value}.")

    ws = Path(workspace_path) if workspace_path else None
    if ws is None:
        ws_str = _stage_data(record, "workspace").get("workspace_path", "")
        ws = Path(ws_str) if ws_str else None

    # --- gather artifact identities -------------------------------------
    app_packages: list[ArtifactIdentity] = []
    installers: list[ArtifactIdentity] = []
    supporting: list[ArtifactIdentity] = []
    unhashed: list[str] = []

    for entry in record.artifacts:
        role = str(entry.get("role", ""))
        path = Path(str(entry.get("path", "")))
        ident = _artifact_identity(entry)
        if fresh_hashes:
            digest = _sha256_or_empty(path)
            if digest:
                ident = ArtifactIdentity(
                    role=ident.role, filename=ident.filename, sha256=digest,
                    size_bytes=path.stat().st_size if path.is_file() else ident.size_bytes,
                    architecture=ident.architecture, version=ident.version)
            elif ident.sha256:
                unhashed.append(ident.filename)
        if role == "app_package":
            app_packages.append(ident)
        elif role == "installer":
            # Installers never hard-fail validation (PE-arch check is a
            # warning), so a stale installer left in a discovery dir would
            # otherwise bind into the candidate and be published. Only the
            # exact release version may bind; foreign versions are skipped.
            m = _INSTALLER_VERSION_RE.search(ident.filename)
            expected_version = (config.version if config is not None
                                else record.version)
            if m and m.group(1) != expected_version:
                record.warnings.append(
                    f"installer skipped (version mismatch): {ident.filename} "
                    f"is '{m.group(1)}', release is '{expected_version}'")
                continue
            installers.append(ident)
        elif role in {"checksum", "notes", "manifest_candidate"}:
            supporting.append(ident)

    # --- auxiliary digests ------------------------------------------------
    notes_path = None
    notes_sha = ""
    if config is not None:
        np = Path(config.release_notes_path)
        if not np.is_absolute():
            np = PROJECT_ROOT / np
        notes_path = np
    elif ws is not None:
        notes_path = ws / "RELEASE_NOTES.md"  # unlikely; snapshot preferred
    if notes_path is not None and Path(notes_path).is_file():
        notes_sha = _sha256_or_empty(notes_path)

    manifest_sha = ""
    if ws is not None:
        manifest_sha = _sha256_or_empty(ws / "manifest" / "updater_manifest.candidate.json")

    preview_sha = ""
    if record.preview_path and Path(record.preview_path).is_file():
        preview_sha = _sha256_or_empty(record.preview_path)

    source_info = _stage_data(record, "source")

    cfg_dict = config_dict
    if cfg_dict is None and config is not None:
        cfg_dict = config.to_dict()
    elif cfg_dict is None and ws is not None:
        snap = load_config_snapshot(ws)
        if snap is not None:
            cfg_dict = snap.to_dict()
            if config is None:
                config = snap

    payload: dict[str, Any] = {
        "schema_version": CANDIDATE_SCHEMA_VERSION,
        "workflow_id": record.workflow_id,
        "version": record.version,
        "channel": record.channel,
        "repository": (
            f"{config.repository_owner}/{config.repository_name}" if config
            else _stage_data(record, "workspace").get("repository", "")
        ),
        "source_ref": source_info.get("source_ref") or (config.source_ref if config else ""),
        "source_commit": (
            source_info.get("resolved_commit")
            or (config.source_commit if config else "")
        ),
        "architectures": sorted(config.architectures) if config else [],
        "minimum_version": config.minimum_version if config else None,
        "config_digest": config_digest(config, cfg_dict),
        "release_notes_sha256": notes_sha,
        "app_packages": _sorted_identities(app_packages),
        "installer": (
            sorted(installers, key=lambda e: e.filename)[0].to_dict()
            if installers else None
        ),
        # R6B: ALL installers bind the candidate — changing any installer
        # artifact or its metadata changes the digest. ``installer`` is
        # kept as the first entry for backward compatibility.
        "installers": _sorted_identities(installers),
        "supporting": _sorted_identities(supporting),
        "manifest_candidate_sha256": manifest_sha,
        "validation_digest": _validation_digest(record),
        "artifact_inventory_digest": digest_obj(
            _sorted_identities(app_packages + installers + supporting)),
        "preview_sha256": preview_sha,
        "unhashed_artifacts": sorted(unhashed),
    }

    digest = digest_obj(payload)
    return ReleaseCandidate(
        candidate_id=f"cand-{digest[:24]}",
        digest=digest,
        schema_version=CANDIDATE_SCHEMA_VERSION,
        created_at=utc_now(),
        workflow_id=record.workflow_id,
        version=record.version,
        payload=payload,
    )


def diff_payloads(before: dict, after: dict, prefix: str = "") -> list[str]:
    """Return human-readable dotted paths where two payloads differ."""
    changes: list[str] = []
    keys = sorted(set(before) | set(after))
    for key in keys:
        path = f"{prefix}{key}"
        bv, av = before.get(key), after.get(key)
        if isinstance(bv, dict) and isinstance(av, dict):
            changes.extend(diff_payloads(bv, av, path + "."))
        elif isinstance(bv, list) and isinstance(av, list):
            if bv != av:
                changes.append(path)
        elif bv != av:
            changes.append(path)
    return changes
