"""Canonical release record for MarwanaOS Release Management (MS-06a).

A ``ReleaseRecord`` is the durable, inspectable evidence object for ONE
release candidate across all distribution channels (GitHub stable/beta,
Microsoft Store). It complements — never replaces — the per-workflow
``WorkflowRecord`` and the approval/publication machinery.

Invariants:

* A record NEVER implies publication. ``publication`` state lives in the
  release lifecycle (``core.release_state.ReleaseLifecycle``) and only
  advances through gate-checked, owner-approved transitions.
* Once ``finalize()`` is called the evidence payload is digested; any
  later mutation of evidence fields is rejected (fail-closed).
* No credentials, private keys or secrets may be stored — field names
  matching secret patterns are rejected at validation time.
* Serialization is deterministic (sorted keys) and schema-versioned.
"""

from __future__ import annotations

import hashlib
import json
import re
from dataclasses import dataclass, field
from enum import Enum
from pathlib import Path
from typing import Any

from core.release_state import atomic_write_json, utc_now

SCHEMA_VERSION = 1
RECORDS_DIRNAME = "_releases"
RECORD_FILENAME_SUFFIX = ".json"

DISTRIBUTION_GITHUB = "github"
DISTRIBUTION_STORE = "store"
SUPPORTED_DISTRIBUTIONS = (DISTRIBUTION_GITHUB, DISTRIBUTION_STORE)

BUILD_PENDING = "pending"
BUILD_RUNNING = "running"
BUILD_SUCCEEDED = "succeeded"
BUILD_FAILED = "failed"
SUPPORTED_BUILD_STATES = (BUILD_PENDING, BUILD_RUNNING, BUILD_SUCCEEDED, BUILD_FAILED)

TEST_PENDING = "pending"
TEST_RUNNING = "running"
TEST_PASSED = "passed"
TEST_FAILED = "failed"
TEST_BLOCKED = "blocked"
SUPPORTED_TEST_STATES = (TEST_PENDING, TEST_RUNNING, TEST_PASSED, TEST_FAILED, TEST_BLOCKED)

APPROVAL_NONE = "none"
APPROVAL_REQUESTED = "requested"
APPROVAL_GRANTED = "granted"
APPROVAL_REJECTED = "rejected"
APPROVAL_REVOKED = "revoked"
SUPPORTED_APPROVAL_STATES = (
    APPROVAL_NONE, APPROVAL_REQUESTED, APPROVAL_GRANTED,
    APPROVAL_REJECTED, APPROVAL_REVOKED,
)

_SECRET_KEY_RE = re.compile(r"(secret|private[_-]?key|password|passwd|credential|token|api[_-]?key)", re.IGNORECASE)
_SAFE_ID_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,127}$")


class ReleaseRecordError(ValueError):
    """Raised when a release record is invalid or mutated after finalize."""


class RecordFinalizedError(ReleaseRecordError):
    """Raised when evidence fields are mutated after finalize()."""


class DistributionChannel(str, Enum):
    GITHUB = DISTRIBUTION_GITHUB
    STORE = DISTRIBUTION_STORE


@dataclass(frozen=True)
class ArtifactMetadata:
    """Integrity metadata for one produced artifact."""

    filename: str
    sha256: str = ""
    size_bytes: int = 0
    architecture: str = "x64"
    role: str = "app"  # app | installer | checksum | msix

    def to_dict(self) -> dict:
        return {
            "filename": self.filename,
            "sha256": self.sha256,
            "size_bytes": self.size_bytes,
            "architecture": self.architecture,
            "role": self.role,
        }

    @classmethod
    def from_dict(cls, data: dict) -> "ArtifactMetadata":
        if not isinstance(data, dict):
            raise ReleaseRecordError("Artifact metadata must be an object.")
        filename = str(data.get("filename", ""))
        if not filename or "/" in filename or "\\" in filename:
            raise ReleaseRecordError(f"Unsafe artifact filename: {filename!r}")
        size = data.get("size_bytes", 0)
        if not isinstance(size, int) or size < 0:
            raise ReleaseRecordError("Artifact size_bytes must be a non-negative int.")
        return cls(
            filename=filename,
            sha256=str(data.get("sha256", "")),
            size_bytes=size,
            architecture=str(data.get("architecture", "x64")),
            role=str(data.get("role", "app")),
        )


@dataclass
class ReleaseRecord:
    """Serializable canonical record for one release candidate."""

    release_id: str
    version: str
    channel: str  # stable | beta (release channel, mirrors updater manifest)
    distribution: str  # github | store
    target_architecture: str = "x64"
    schema_version: int = SCHEMA_VERSION
    source_ref: str = ""
    source_commit: str = ""
    app_inventory: tuple[str, ...] = ()          # proposed package inventory snapshot
    canonical_inventory_digest: str = ""          # digest of canonical stable set at creation
    build_status: str = BUILD_PENDING
    test_status: str = TEST_PENDING
    gate_results: dict[str, str] = field(default_factory=dict)   # gate_name -> PASS|FAIL|SKIPPED|BLOCKED
    artifacts: tuple[ArtifactMetadata, ...] = ()
    integrity: dict[str, Any] = field(default_factory=dict)      # checksums, manifest refs — NO secrets
    approval_state: str = APPROVAL_NONE
    audit_refs: tuple[str, ...] = ()              # workflow ids, gate reports, event ids
    evidence_digest: str = ""
    created_at: str = field(default_factory=utc_now)
    updated_at: str = field(default_factory=utc_now)
    # NOTE: ``finalized`` is declared last on purpose — during __init__ all
    # evidence fields must be assigned while the finalized flag is still
    # absent/False, otherwise __setattr__ would reject them.
    finalized: bool = False

    # -- validation ---------------------------------------------------------

    def validate(self) -> list[str]:
        """Return a list of problems; empty means valid."""
        problems: list[str] = []
        if self.schema_version != SCHEMA_VERSION:
            problems.append(f"unsupported schema_version {self.schema_version}")
        if not _SAFE_ID_RE.match(self.release_id or ""):
            problems.append(f"unsafe or missing release_id: {self.release_id!r}")
        if not self.version or not self.version.strip():
            problems.append("version is required")
        if self.channel not in ("stable", "beta"):
            problems.append(f"invalid channel {self.channel!r} (expected stable|beta)")
        if self.distribution not in SUPPORTED_DISTRIBUTIONS:
            problems.append(
                f"invalid distribution {self.distribution!r} "
                f"(expected {'|'.join(SUPPORTED_DISTRIBUTIONS)})")
        if self.target_architecture not in ("x64", "arm64"):
            problems.append(f"invalid target_architecture {self.target_architecture!r}")
        if self.build_status not in SUPPORTED_BUILD_STATES:
            problems.append(f"invalid build_status {self.build_status!r}")
        if self.test_status not in SUPPORTED_TEST_STATES:
            problems.append(f"invalid test_status {self.test_status!r}")
        if self.approval_state not in SUPPORTED_APPROVAL_STATES:
            problems.append(f"invalid approval_state {self.approval_state!r}")
        names = [a.filename for a in self.artifacts]
        if len(names) != len(set(names)):
            problems.append("duplicate artifact filenames")
        for gate, verdict in self.gate_results.items():
            if verdict not in {"PASS", "WARNING", "FAIL", "SKIPPED", "STALE", "BLOCKED"}:
                problems.append(f"invalid gate verdict {verdict!r} for {gate}")
        self._check_no_secrets(self.to_dict(), "record", problems)
        return problems

    @staticmethod
    def _check_no_secrets(node: Any, path: str, problems: list[str]) -> None:
        if isinstance(node, dict):
            for key, value in node.items():
                if _SECRET_KEY_RE.search(str(key)):
                    problems.append(f"secret-like field rejected at {path}.{key}")
                ReleaseRecord._check_no_secrets(value, f"{path}.{key}", problems)
        elif isinstance(node, (list, tuple)):
            for index, value in enumerate(node):
                ReleaseRecord._check_no_secrets(value, f"{path}[{index}]", problems)

    # -- evidence immutability ----------------------------------------------

    def _evidence_payload(self) -> dict:
        """Canonical payload covered by the evidence digest."""
        return {
            "release_id": self.release_id,
            "version": self.version,
            "channel": self.channel,
            "distribution": self.distribution,
            "target_architecture": self.target_architecture,
            "source_ref": self.source_ref,
            "source_commit": self.source_commit,
            "app_inventory": sorted(self.app_inventory),
            "canonical_inventory_digest": self.canonical_inventory_digest,
            "gate_results": dict(sorted(self.gate_results.items())),
            "artifacts": [a.to_dict() for a in self.artifacts],
            "integrity": self.integrity,
            "audit_refs": list(self.audit_refs),
        }

    def compute_evidence_digest(self) -> str:
        payload = json.dumps(self._evidence_payload(), sort_keys=True,
                             separators=(",", ":")).encode("utf-8")
        return hashlib.sha256(payload).hexdigest()

    def finalize(self) -> None:
        """Seal the record: compute the evidence digest, forbid evidence edits."""
        problems = self.validate()
        if problems:
            raise ReleaseRecordError("Cannot finalize invalid record: " + "; ".join(problems))
        self.evidence_digest = self.compute_evidence_digest()
        self.finalized = True
        self.updated_at = utc_now()

    # Fields that constitute sealed evidence. Lifecycle fields
    # (build_status, test_status, approval_state, updated_at) may still
    # advance after finalize; evidence may not.
    _EVIDENCE_FIELDS = frozenset({
        "release_id", "version", "channel", "distribution",
        "target_architecture", "schema_version", "source_ref",
        "source_commit", "app_inventory", "canonical_inventory_digest",
        "gate_results", "artifacts", "integrity", "audit_refs",
        "evidence_digest", "created_at",
    })

    def __setattr__(self, name: str, value: Any) -> None:
        if (name in self._EVIDENCE_FIELDS
                and self.__dict__.get("finalized")
                and self.__dict__.get(name) != value):
            raise RecordFinalizedError(
                f"Release record field '{name}' is finalized evidence and cannot be mutated.")
        object.__setattr__(self, name, value)

    def _guard_evidence_mutation(self) -> None:
        if self.finalized:
            raise RecordFinalizedError(
                "Release record evidence is finalized; create a new record version instead.")

    # -- status mutators (allowed after finalize ONLY for lifecycle fields)
    # Build/test/approval status MAY advance after finalize because they
    # describe process state, not evidence. Evidence fields may not.

    def set_build_status(self, status: str) -> None:
        if status not in SUPPORTED_BUILD_STATES:
            raise ReleaseRecordError(f"invalid build_status {status!r}")
        self.build_status = status
        self.updated_at = utc_now()

    def set_test_status(self, status: str) -> None:
        if status not in SUPPORTED_TEST_STATES:
            raise ReleaseRecordError(f"invalid test_status {status!r}")
        self.test_status = status
        self.updated_at = utc_now()

    def set_approval_state(self, state: str) -> None:
        if state not in SUPPORTED_APPROVAL_STATES:
            raise ReleaseRecordError(f"invalid approval_state {state!r}")
        self.approval_state = state
        self.updated_at = utc_now()

    def record_gate_result(self, gate: str, verdict: str) -> None:
        if self.finalized:
            raise RecordFinalizedError(
                "Cannot add gate results to a finalized record; create a new record version.")
        if verdict not in {"PASS", "WARNING", "FAIL", "SKIPPED", "STALE", "BLOCKED"}:
            raise ReleaseRecordError(f"invalid gate verdict {verdict!r}")
        self.gate_results[gate] = verdict
        self.updated_at = utc_now()

    def verify_evidence(self) -> bool:
        """True when the stored digest still matches the evidence payload."""
        if not self.finalized or not self.evidence_digest:
            return False
        return self.compute_evidence_digest() == self.evidence_digest

    # -- serialization -------------------------------------------------------

    def to_dict(self) -> dict:
        return {
            "schema_version": self.schema_version,
            "release_id": self.release_id,
            "version": self.version,
            "channel": self.channel,
            "distribution": self.distribution,
            "target_architecture": self.target_architecture,
            "source_ref": self.source_ref,
            "source_commit": self.source_commit,
            "app_inventory": list(self.app_inventory),
            "canonical_inventory_digest": self.canonical_inventory_digest,
            "build_status": self.build_status,
            "test_status": self.test_status,
            "gate_results": dict(self.gate_results),
            "artifacts": [a.to_dict() for a in self.artifacts],
            "integrity": self.integrity,
            "approval_state": self.approval_state,
            "audit_refs": list(self.audit_refs),
            "evidence_digest": self.evidence_digest,
            "finalized": self.finalized,
            "created_at": self.created_at,
            "updated_at": self.updated_at,
        }

    @classmethod
    def from_dict(cls, data: dict) -> "ReleaseRecord":
        if not isinstance(data, dict):
            raise ReleaseRecordError("Release record must be a JSON object.")
        schema = int(data.get("schema_version", 0))
        if schema != SCHEMA_VERSION:
            raise ReleaseRecordError(
                f"Unsupported release record schema_version {schema} (expected {SCHEMA_VERSION}).")
        record = cls(
            release_id=str(data.get("release_id", "")),
            version=str(data.get("version", "")),
            channel=str(data.get("channel", "")),
            distribution=str(data.get("distribution", "")),
            target_architecture=str(data.get("target_architecture", "x64")),
            schema_version=schema,
            source_ref=str(data.get("source_ref", "")),
            source_commit=str(data.get("source_commit", "")),
            app_inventory=tuple(str(a) for a in data.get("app_inventory", [])),
            canonical_inventory_digest=str(data.get("canonical_inventory_digest", "")),
            build_status=str(data.get("build_status", BUILD_PENDING)),
            test_status=str(data.get("test_status", TEST_PENDING)),
            gate_results={str(k): str(v) for k, v in dict(data.get("gate_results", {})).items()},
            artifacts=tuple(ArtifactMetadata.from_dict(a) for a in data.get("artifacts", [])),
            integrity=dict(data.get("integrity", {})),
            approval_state=str(data.get("approval_state", APPROVAL_NONE)),
            audit_refs=tuple(str(a) for a in data.get("audit_refs", [])),
            evidence_digest=str(data.get("evidence_digest", "")),
            finalized=bool(data.get("finalized", False)),
            created_at=str(data.get("created_at", "")),
            updated_at=str(data.get("updated_at", "")),
        )
        problems = record.validate()
        if problems:
            raise ReleaseRecordError("Invalid release record: " + "; ".join(problems))
        return record


class ReleaseRecordStore:
    """Persists ReleaseRecords under ``<workspace_root>/_releases/``."""

    def __init__(self, root: str | Path):
        self._root = Path(root)

    @property
    def records_dir(self) -> Path:
        return self._root / RECORDS_DIRNAME

    def path_for(self, release_id: str) -> Path:
        safe = "".join(c for c in release_id if c.isalnum() or c in "-_.")
        if not safe or safe != release_id or not _SAFE_ID_RE.match(release_id):
            raise ReleaseRecordError(f"Unsafe release id: {release_id!r}")
        return self.records_dir / f"{safe}{RECORD_FILENAME_SUFFIX}"

    def save(self, record: ReleaseRecord) -> Path:
        path = self.path_for(record.release_id)
        atomic_write_json(path, record.to_dict())
        return path

    def load(self, release_id: str) -> ReleaseRecord:
        path = self.path_for(release_id)
        if not path.is_file():
            raise FileNotFoundError(f"No persisted release record '{release_id}' at {path}")
        return ReleaseRecord.from_dict(json.loads(path.read_text(encoding="utf-8")))

    def exists(self, release_id: str) -> bool:
        try:
            return self.path_for(release_id).is_file()
        except ReleaseRecordError:
            return False

    def list_ids(self) -> list[str]:
        if not self.records_dir.is_dir():
            return []
        return sorted(p.stem for p in self.records_dir.glob(f"*{RECORD_FILENAME_SUFFIX}"))


def canonical_inventory_digest(app_names) -> str:
    """Deterministic digest of a canonical/proposed app inventory."""
    payload = json.dumps(sorted(str(a) for a in app_names),
                         separators=(",", ":")).encode("utf-8")
    return hashlib.sha256(payload).hexdigest()
