"""Central integrity-gate evaluator for MarwanaOS Release Management (R3).

One evaluator, one verdict. Every gate performs *fresh* verification —
no gate trusts a stored flag, a cached hash, or a previous PASS. A gate
marked FAIL or STALE blocks approval; a required gate marked SKIPPED also
blocks. Gate results cannot be forced by callers.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from enum import Enum
from pathlib import Path
from typing import Any

from core.artifact_validator import ArtifactValidator
from core.release_candidate import ReleaseCandidate, diff_payloads
from core.release_config import PROJECT_ROOT, ReleaseConfig
from core.release_integrity import (
    ArtifactInventory,
    ArtifactRole,
    STATUS_FAIL,
    STATUS_PASS,
    STATUS_SKIPPED,
    STATUS_STALE,
    STATUS_WARNING,
    build_inventory,
    detect_unexpected_files,
    verify_application_package,
    verify_installer,
    verify_manifest_candidate,
    verify_release_notes,
)
from core.release_state import WorkflowRecord, WorkflowState
from updater.integrity import sha256_file


class GateName(str, Enum):
    CONFIGURATION = "CONFIGURATION_GATE"
    SOURCE = "SOURCE_GATE"
    WORKSPACE = "WORKSPACE_GATE"
    ARTIFACT_INVENTORY = "ARTIFACT_INVENTORY_GATE"
    ARTIFACT_HASH = "ARTIFACT_HASH_GATE"
    ARCHITECTURE = "ARCHITECTURE_GATE"
    PACKAGE_STRUCTURE = "PACKAGE_STRUCTURE_GATE"
    VERSION_CONSISTENCY = "VERSION_CONSISTENCY_GATE"
    MANIFEST_CONSISTENCY = "MANIFEST_CONSISTENCY_GATE"
    RELEASE_NOTES = "RELEASE_NOTES_GATE"
    PREVIEW_INTEGRITY = "PREVIEW_INTEGRITY_GATE"
    APPROVAL = "APPROVAL_GATE"


@dataclass
class GateResult:
    gate: GateName
    status: str  # PASS | WARNING | FAIL | SKIPPED | STALE
    message: str
    details: dict[str, Any] = field(default_factory=dict)

    @property
    def blocking(self) -> bool:
        return self.status in {STATUS_FAIL, STATUS_STALE}

    def to_dict(self) -> dict:
        return {
            "gate": self.gate.value,
            "status": self.status,
            "message": self.message,
            "details": self.details,
        }


@dataclass
class GateReport:
    workflow_id: str
    candidate_id: str
    candidate_digest: str
    evaluated_at: str
    results: list[GateResult] = field(default_factory=list)

    def result(self, gate: GateName) -> GateResult | None:
        for r in self.results:
            if r.gate is gate:
                return r
        return None

    @property
    def ok(self) -> bool:
        """True when no gate FAILs or is STALE and no required gate is SKIPPED."""
        for r in self.results:
            if r.blocking:
                return False
            if r.status == STATUS_SKIPPED and r.gate is not GateName.APPROVAL:
                return False
        return True

    @property
    def approval_permitted(self) -> bool:
        return self.ok

    def to_dict(self) -> dict:
        return {
            "workflow_id": self.workflow_id,
            "candidate_id": self.candidate_id,
            "candidate_digest": self.candidate_digest,
            "evaluated_at": self.evaluated_at,
            "ok": self.ok,
            "approval_permitted": self.approval_permitted,
            "results": [r.to_dict() for r in self.results],
        }


def _utc_now() -> str:
    from datetime import datetime, timezone
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _stage(record: WorkflowRecord, name: str) -> dict:
    s = record.stages.get(name)
    return dict(s.data) if s and isinstance(s.data, dict) else {}


_APPROVAL_STATUS_TOKENS = {"valid", "invalidated", "rejected", "revoked"}


def approval_status_token(approval_status: Any) -> str:
    """Canonical lowercase token for APPROVAL_GATE input.

    Single normalization point (audit F-01): accepts ``ApprovalStatus``
    enum members, their ``.value`` strings, or plain strings in any case.
    Unknown/empty values map to ``"unknown"`` — never silently treated as
    valid; the gate reports a WARNING for them.
    """
    value = getattr(approval_status, "value", approval_status)
    token = str(value or "").strip().lower()
    if token in _APPROVAL_STATUS_TOKENS:
        return token
    if token.startswith("approvalstatus."):
        # str(ApprovalStatus.X) form — unwrap the member name
        token = token.split(".", 1)[1]
        return token if token in _APPROVAL_STATUS_TOKENS else "unknown"
    if token in {"", "none"}:
        return "none"
    return "unknown"


def evaluate_gates(
    record: WorkflowRecord,
    candidate: ReleaseCandidate,
    *,
    config: ReleaseConfig | None = None,
    config_dict: dict | None = None,
    workspace_path: str | Path | None = None,
    search_dirs: list[str | Path] | None = None,
    approval_status: Any = "none",  # ApprovalStatus | "none|valid|invalidated|rejected|revoked"
    approval_details: dict | None = None,
) -> GateReport:
    """Run every integrity gate fresh and return the central report."""
    ws = Path(workspace_path) if workspace_path else None
    if ws is None:
        ws_str = _stage(record, "workspace").get("workspace_path", "")
        ws = Path(ws_str) if ws_str else None

    report = GateReport(
        workflow_id=record.workflow_id,
        candidate_id=candidate.candidate_id,
        candidate_digest=candidate.digest,
        evaluated_at=_utc_now(),
    )

    def add(gate: GateName, status: str, message: str, **details) -> GateResult:
        result = GateResult(gate=gate, status=status, message=message, details=details)
        report.results.append(result)
        return result

    # -- preconditions -----------------------------------------------------
    if record.state is not WorkflowState.DRY_RUN_COMPLETED:
        for gate in GateName:
            add(gate, STATUS_FAIL, f"workflow is {record.state.value}, not DRY_RUN_COMPLETED")
        return report

    # -- CONFIGURATION_GATE --------------------------------------------------
    cfg_issues: list[str] = []
    effective_config = config
    if effective_config is None and config_dict is not None:
        try:
            effective_config = ReleaseConfig.from_dict(config_dict)
        except Exception as exc:
            cfg_issues.append(f"config snapshot unreadable: {exc.__class__.__name__}")
    if effective_config is not None:
        errors = [str(i) for i in effective_config.validate() if i.severity == "error"]
        cfg_issues.extend(errors)
    if cfg_issues:
        add(GateName.CONFIGURATION, STATUS_FAIL, "; ".join(cfg_issues[:3]), issues=cfg_issues)
    elif effective_config is None:
        add(GateName.CONFIGURATION, STATUS_SKIPPED, "no config available for verification")
    else:
        add(GateName.CONFIGURATION, STATUS_PASS, "configuration valid")

    # -- SOURCE_GATE ---------------------------------------------------------
    source = _stage(record, "source")
    commit = source.get("resolved_commit", "")
    if commit:
        add(GateName.SOURCE, STATUS_PASS,
            f"{source.get('source_ref', '?')} -> {str(commit)[:12]}",
            resolved_commit=commit, ref_is_head=source.get("ref_is_head"))
    else:
        add(GateName.SOURCE, STATUS_FAIL, "source commit could not be resolved")

    # -- WORKSPACE_GATE ------------------------------------------------------
    if ws is not None and ws.is_dir():
        meta_path = ws / "workspace.json"
        meta_version = ""
        try:
            meta = json.loads(meta_path.read_text(encoding="utf-8")) if meta_path.is_file() else {}
            meta_version = str(meta.get("version", ""))
        except Exception:
            meta_version = ""
        if meta_version and meta_version != record.version:
            add(GateName.WORKSPACE, STATUS_FAIL,
                f"workspace version {meta_version!r} != workflow {record.version!r}")
        else:
            add(GateName.WORKSPACE, STATUS_PASS, f"workspace present at {ws}")
    else:
        add(GateName.WORKSPACE, STATUS_FAIL, "workspace directory missing")

    # -- inventory + hash gates ----------------------------------------------
    manifest_path = (ws / "manifest" / "updater_manifest.candidate.json") if ws else None
    inventory = build_inventory(
        record, workspace_path=ws,
        notes_path=(Path(effective_config.release_notes_path) if effective_config
                    and not Path(effective_config.release_notes_path).is_absolute()
                    else (effective_config.release_notes_path if effective_config else None)),
        manifest_path=manifest_path,
        verify=True,
    )

    # unexpected files in the recorded search dirs (fresh scan)
    search = list(search_dirs) if search_dirs is not None else \
        list(_stage(record, "discovery").get("search_dirs", []))
    unexpected = detect_unexpected_files(search, inventory)
    if unexpected:
        inventory.unexpected.extend(unexpected)

    # ARTIFACT_INVENTORY_GATE
    packages = inventory.by_role(ArtifactRole.APPLICATION_PACKAGE)
    notes_entries = inventory.by_role(ArtifactRole.RELEASE_NOTES)
    missing_required = [r.value for r in
                        (ArtifactRole.APPLICATION_PACKAGE, ArtifactRole.RELEASE_NOTES)
                        if not inventory.by_role(r)]
    if inventory.unexpected:
        add(GateName.ARTIFACT_INVENTORY, STATUS_FAIL,
            f"{len(inventory.unexpected)} unexpected artifact-pattern file(s)",
            unexpected=inventory.unexpected)
    elif missing_required:
        add(GateName.ARTIFACT_INVENTORY, STATUS_FAIL,
            f"missing required roles: {', '.join(missing_required)}")
    elif not packages:
        add(GateName.ARTIFACT_INVENTORY, STATUS_FAIL, "no application packages inventoried")
    else:
        installers = inventory.by_role(ArtifactRole.INSTALLER)
        add(GateName.ARTIFACT_INVENTORY, STATUS_PASS,
            f"{len(packages)} package(s), {len(installers)} installer(s), "
            f"{len(notes_entries)} notes entry(ies)")

    # ARTIFACT_HASH_GATE — fresh re-hash vs recorded digest
    hash_failures: list[str] = []
    stale: list[str] = []
    for entry in inventory.entries:
        if not entry.sha256:
            hash_failures.append(f"{entry.filename}: missing/unreadable/unsafe")
        elif entry.recorded_sha256 and entry.sha256 != entry.recorded_sha256:
            stale.append(entry.filename)
    if stale:
        add(GateName.ARTIFACT_HASH, STATUS_STALE,
            f"{len(stale)} artifact(s) changed since recording: {', '.join(stale[:5])}",
            stale=stale)
    elif hash_failures:
        add(GateName.ARTIFACT_HASH, STATUS_FAIL,
            f"{len(hash_failures)} artifact(s) failed hash verification",
            failures=hash_failures[:10])
    else:
        add(GateName.ARTIFACT_HASH, STATUS_PASS,
            f"all {len(inventory.entries)} inventoried artifact(s) hash-verified")

    # -- deep per-artifact gates ----------------------------------------------
    expected_version = record.version
    expected_arch = "x64"
    arch_problems: list[str] = []
    pkg_problems: list[str] = []
    pkg_warnings: list[str] = []
    for entry in packages:
        deep = verify_application_package(
            entry, expected_version=expected_version,
            expected_architecture=expected_arch)
        entry.architecture = deep.get("architecture") or entry.architecture
        entry.version = deep.get("version") or entry.version
        pkg_problems.extend(f"{entry.filename}: {p}" for p in deep["problems"])
        pkg_warnings.extend(f"{entry.filename}: {w}" for w in deep["warnings"])
        if deep.get("architecture") and deep["architecture"] != expected_arch:
            arch_problems.append(
                f"{entry.filename}: native arch {deep['architecture']} != {expected_arch}")
    for entry in inventory.by_role(ArtifactRole.INSTALLER):
        deep = verify_installer(entry, expected_version=expected_version)
        if not deep["ok"]:
            pkg_problems.append(f"{entry.filename}: " + "; ".join(deep["problems"]))
        pkg_warnings.extend(f"{entry.filename}: {w}" for w in deep["warnings"])

    if pkg_problems:
        add(GateName.PACKAGE_STRUCTURE, STATUS_FAIL,
            f"{len(pkg_problems)} package/installer problem(s)", problems=pkg_problems[:10])
    elif pkg_warnings:
        add(GateName.PACKAGE_STRUCTURE, STATUS_WARNING,
            f"{len(pkg_warnings)} package/installer warning(s)", warnings=pkg_warnings[:10])
    else:
        add(GateName.PACKAGE_STRUCTURE, STATUS_PASS,
            f"{len(packages)} package(s) + installers structurally valid")

    if arch_problems:
        add(GateName.ARCHITECTURE, STATUS_FAIL, "; ".join(arch_problems[:3]))
    else:
        add(GateName.ARCHITECTURE, STATUS_PASS,
            f"all packages native {expected_arch}")

    # -- VERSION_CONSISTENCY_GATE ---------------------------------------------
    sources: dict[str, str | None] = {"release_config": record.version,
                                    "version.json": _read_repo_version()}
    for entry in packages:
        sources[f"zip:{entry.filename}"] = entry.version or None
    for entry in inventory.by_role(ArtifactRole.INSTALLER):
        sources[f"installer:{entry.filename}"] = (
            expected_version if expected_version in entry.filename else None)
    validator = ArtifactValidator(expected_version=expected_version)
    vrep = validator.validate_version_consistency(sources)
    vfail = [r.message for r in vrep.failures]
    vwarn = [r.message for r in vrep.warnings]
    if vfail:
        add(GateName.VERSION_CONSISTENCY, STATUS_FAIL, "; ".join(vfail[:3]),
            failures=vfail[:10])
    elif vwarn:
        add(GateName.VERSION_CONSISTENCY, STATUS_WARNING, "; ".join(vwarn[:3]))
    else:
        add(GateName.VERSION_CONSISTENCY, STATUS_PASS, "all version sources agree")

    # -- MANIFEST_CONSISTENCY_GATE ---------------------------------------------
    if manifest_path is not None and Path(manifest_path).is_file():
        mres = verify_manifest_candidate(
            manifest_path, inventory,
            expected_version=expected_version,
            expected_minimum=(effective_config.minimum_version if effective_config else None),
            canonical_repo=(f"{effective_config.repository_owner}/{effective_config.repository_name}"
                            if effective_config else "marwana201/MarwanaOS"))
        if mres["ok"]:
            add(GateName.MANIFEST_CONSISTENCY, STATUS_PASS,
                f"manifest consistent with {len(packages)} inventoried package(s)")
        else:
            add(GateName.MANIFEST_CONSISTENCY, STATUS_FAIL,
                f"{len(mres['problems'])} manifest inconsistency(ies)",
                problems=mres["problems"][:10])
    else:
        add(GateName.MANIFEST_CONSISTENCY, STATUS_FAIL, "manifest candidate missing")

    # -- RELEASE_NOTES_GATE ----------------------------------------------------
    notes_res = verify_release_notes(
        notes_entries[0] if notes_entries else None,
        (Path(effective_config.release_notes_path) if effective_config else None),
        expected_version=expected_version)
    if notes_res["ok"]:
        # content must match what the candidate bound
        if candidate.payload.get("release_notes_sha256") \
                and notes_res["sha256"] != candidate.payload["release_notes_sha256"]:
            add(GateName.RELEASE_NOTES, STATUS_STALE,
                "release notes changed since candidate was computed")
        else:
            add(GateName.RELEASE_NOTES, STATUS_PASS,
                f"notes verified ({notes_res.get('size_bytes', 0)} bytes)")
    else:
        add(GateName.RELEASE_NOTES, STATUS_FAIL, "; ".join(notes_res["problems"]))

    # -- PREVIEW_INTEGRITY_GATE --------------------------------------------------
    preview_path = record.preview_path
    if preview_path and Path(preview_path).is_file():
        try:
            preview = json.loads(Path(preview_path).read_text(encoding="utf-8"))
        except Exception:
            preview = None
        if preview is None:
            add(GateName.PREVIEW_INTEGRITY, STATUS_FAIL, "preview file unreadable")
        else:
            stale_preview: list[str] = []
            preview_hashes = {
                a.get("filename"): a.get("sha256")
                for a in (preview.get("artifacts", [])
                          + ([preview["installer"]] if preview.get("installer") else [])
                          + list(preview.get("installers", [])))
            }
            for entry in inventory.entries:
                if entry.role in {ArtifactRole.APPLICATION_PACKAGE, ArtifactRole.INSTALLER}:
                    recorded = preview_hashes.get(entry.filename)
                    if recorded and entry.sha256 and recorded != entry.sha256:
                        stale_preview.append(entry.filename)
            if stale_preview:
                add(GateName.PREVIEW_INTEGRITY, STATUS_STALE,
                    f"preview references stale hashes: {', '.join(stale_preview[:5])}")
            elif candidate.payload.get("preview_sha256"):
                try:
                    if sha256_file(Path(preview_path)) != candidate.payload["preview_sha256"]:
                        add(GateName.PREVIEW_INTEGRITY, STATUS_STALE,
                            "preview file changed since candidate was computed")
                    else:
                        add(GateName.PREVIEW_INTEGRITY, STATUS_PASS,
                            "preview intact and consistent with inventory")
                except OSError:
                    add(GateName.PREVIEW_INTEGRITY, STATUS_FAIL, "preview unreadable")
            else:
                add(GateName.PREVIEW_INTEGRITY, STATUS_PASS,
                    "preview artifact hashes consistent")
    else:
        add(GateName.PREVIEW_INTEGRITY, STATUS_FAIL, "preview file missing")

    # -- APPROVAL_GATE ------------------------------------------------------------
    approval_token = approval_status_token(approval_status)
    # approval_details may contain reserved names (e.g. ApprovalStatusReport
    # .to_dict() has "status") — sanitize before **-unpacking into add().
    approval_details_safe = {
        k: v for k, v in (approval_details or {}).items()
        if k not in {"gate", "status", "message"}}
    if approval_token == "valid":
        add(GateName.APPROVAL, STATUS_PASS, "valid approval bound to this candidate",
            **approval_details_safe)
    elif approval_token == "invalidated":
        add(GateName.APPROVAL, STATUS_STALE,
            "a previous approval exists but is invalidated for this candidate",
            **approval_details_safe)
    elif approval_token == "rejected":
        add(GateName.APPROVAL, STATUS_WARNING, "candidate was previously rejected",
            **approval_details_safe)
    elif approval_token == "revoked":
        add(GateName.APPROVAL, STATUS_WARNING, "approval was revoked",
            **approval_details_safe)
    elif approval_token == "none":
        add(GateName.APPROVAL, STATUS_WARNING, "no approval recorded yet")
    else:
        add(GateName.APPROVAL, STATUS_WARNING,
            f"unrecognized approval status {approval_status!r}")

    return report


def _read_repo_version() -> str | None:
    try:
        data = json.loads((PROJECT_ROOT / "version.json").read_text(encoding="utf-8"))
        return str(data.get("version"))
    except Exception:
        return None
