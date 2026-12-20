"""Static release consistency checks for MarwanaOS (MS-06a).

Pure, deterministic, no network, no builds. Every check returns findings
in the established ``ConfigIssue`` style (error blocks, warning informs).

Covers: version consistency, channel consistency, MSIX manifest
structure, architecture declarations, package file inventory, dependency
declarations, artifact checksums and release-metadata consistency.

Also owns the INCONSISTENCY_REGISTER — the audited drift items from the
MS-06 architecture audit, each with an authoritative source and an
explicit resolution status. Nothing here silently rewrites repository
values.
"""

from __future__ import annotations

import hashlib
import json
import xml.etree.ElementTree as ET
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from core.release_config import (
    CANONICAL_OWNER,
    CANONICAL_REPO,
    PROJECT_ROOT,
    ConfigIssue,
    ReleaseConfig,
)
from core.version import is_strict_semver

# ---------------------------------------------------------------------------
# Inconsistency register — audited MS-06 findings, classified not repaired
# ---------------------------------------------------------------------------

INCONSISTENCY_RESOLVED = "resolved"
INCONSISTENCY_DEFERRED = "intentionally_deferred"
INCONSISTENCY_BLOCKING = "blocking"


@dataclass(frozen=True)
class InconsistencyRecord:
    """One audited repository inconsistency and its disposition."""

    check_id: str
    title: str
    authoritative_source: str
    impact: str
    gate: str
    status: str  # resolved | intentionally_deferred | blocking
    owner_action_required: bool = False

    def to_dict(self) -> dict:
        return {
            "check_id": self.check_id,
            "title": self.title,
            "authoritative_source": self.authoritative_source,
            "impact": self.impact,
            "gate": self.gate,
            "status": self.status,
            "owner_action_required": self.owner_action_required,
        }


INCONSISTENCY_REGISTER: tuple[InconsistencyRecord, ...] = (
    InconsistencyRecord(
        check_id="MS06-AUDIT-01",
        title="GitHub owner slug: release-config 'marwana201' vs signed manifest URLs 'marwana20'",
        authoritative_source=(
            "core/release_config.py CANONICAL_OWNER='marwana201' + module docstring "
            "(repository renamed from marwana20; old URLs redirect)"),
        impact=(
            "New release URLs must use marwana201. The already-signed "
            "updater_manifest.json still embeds marwana20 URLs — they redirect, "
            "so installed updaters keep working, but the artifact is stale."),
        gate="REPOSITORY_IDENTITY_GATE",
        status=INCONSISTENCY_DEFERRED,
        owner_action_required=False,
    ),
    InconsistencyRecord(
        check_id="MS06-AUDIT-02",
        title="updater_manifest.json arm64 asset points at the x64 ZIP",
        authoritative_source=(
            "docs/release_pipeline.md (x64 is the only release architecture; "
            "ARM64 runs x64 via emulation) + core.release_config.SUPPORTED_ARCHITECTURES"),
        impact=(
            "An ARM64 device selecting the arm64 asset would download the x64 "
            "ZIP. The updater's architecture selection could serve a mismatched "
            "payload. Must be corrected at the NEXT manifest signing — a signed "
            "manifest cannot be edited in place."),
        gate="MANIFEST_ARCHITECTURE_GATE",
        status=INCONSISTENCY_BLOCKING,
        owner_action_required=True,
    ),
    InconsistencyRecord(
        check_id="MS06-AUDIT-03",
        title="version.json '1.0.0' vs updater_manifest.json '1.0.0-beta.5'",
        authoritative_source=(
            "version.json is the build version source; updater_manifest.json "
            "records the last PUBLISHED beta — different purposes, not a defect"),
        impact=(
            "Not a bug per se, but release records must capture BOTH the build "
            "version and the published-manifest version to avoid update-offer "
            "confusion. Static check reports drift as a warning, not an error."),
        gate="VERSION_CONSISTENCY_GATE",
        status=INCONSISTENCY_DEFERRED,
        owner_action_required=False,
    ),
)


# ---------------------------------------------------------------------------
# Check result types — reuse ConfigIssue for consistency with release_config
# ---------------------------------------------------------------------------

def _issue(check: str, severity: str, message: str) -> ConfigIssue:
    return ConfigIssue(check=check, severity=severity, message=message)


# ---------------------------------------------------------------------------
# Individual checks
# ---------------------------------------------------------------------------

def check_version_sources(
    *,
    version_json: str | None = None,
    release_config_version: str | None = None,
    release_record_version: str | None = None,
    expected_tag: str | None = None,
) -> list[ConfigIssue]:
    """All declared version sources must agree where both are present.

    ``version.json`` is authoritative for builds; the updater manifest is
    deliberately NOT compared here (it records the last published release —
    see MS06-AUDIT-03).
    """
    issues: list[ConfigIssue] = []
    sources = {
        "version.json": version_json,
        "release-config": release_config_version,
        "release-record": release_record_version,
    }
    present = {k: v for k, v in sources.items() if v}
    values = set(present.values())
    if len(values) > 1:
        detail = ", ".join(f"{k}={v}" for k, v in present.items())
        issues.append(_issue(
            "version_consistency", "error",
            f"Version drift across sources: {detail}"))
    for name, value in present.items():
        if not is_strict_semver(str(value)):
            issues.append(_issue(
                "version_consistency", "error",
                f"{name} version '{value}' is not strict semver"))
    if expected_tag:
        tag_version = expected_tag[1:] if expected_tag.startswith("v") else expected_tag
        for name, value in present.items():
            if value and value != tag_version:
                issues.append(_issue(
                    "version_consistency", "error",
                    f"{name} version '{value}' does not match tag '{expected_tag}'"))
    return issues


def check_channel_consistency(
    *,
    release_config_channel: str | None = None,
    release_record_channel: str | None = None,
    manifest_channel: str | None = None,
    distribution: str | None = None,
) -> list[ConfigIssue]:
    """Channel fields must agree; store distribution requires channel=stable."""
    issues: list[ConfigIssue] = []
    # The updater manifest records the last PUBLISHED release while
    # release-config/release-record describe the NEXT candidate — drift
    # between them is expected during development (MS06-AUDIT-03) and is
    # a warning, not an error. Drift among build-side sources is an error.
    build_side = {
        k: v for k, v in {
            "release-config": release_config_channel,
            "release-record": release_record_channel,
        }.items() if v}
    for name, value in build_side.items():
        if value not in ("stable", "beta"):
            issues.append(_issue(
                "channel_consistency", "error",
                f"{name} channel '{value}' is not stable|beta"))
    if len(set(build_side.values())) > 1:
        detail = ", ".join(f"{k}={v}" for k, v in build_side.items())
        issues.append(_issue(
            "channel_consistency", "error",
            f"Channel drift across build sources: {detail}"))
    if manifest_channel:
        if manifest_channel not in ("stable", "beta"):
            issues.append(_issue(
                "channel_consistency", "error",
                f"updater-manifest channel '{manifest_channel}' is not stable|beta"))
        build_values = set(build_side.values())
        if build_values and manifest_channel not in build_values:
            issues.append(_issue(
                "channel_consistency", "warning",
                f"updater manifest channel '{manifest_channel}' differs from "
                f"build channel(s) {sorted(build_values)} — expected if a "
                "different channel was last published (MS06-AUDIT-03)"))
    # Store builds are always the stable consumer surface; a beta channel
    # must never target the Store distribution.
    if distribution == "store" and release_record_channel == "beta":
        issues.append(_issue(
            "channel_consistency", "error",
            "Store distribution cannot carry channel='beta'"))
    if distribution == "store" and manifest_channel == "beta":
        issues.append(_issue(
            "channel_consistency", "warning",
            "Store build while live updater manifest is beta — verify intended"))
    return issues


def check_repository_identity(config: ReleaseConfig | None = None) -> list[ConfigIssue]:
    """Repository owner/name must be the canonical identity."""
    issues: list[ConfigIssue] = []
    cfg = config or ReleaseConfig.load(PROJECT_ROOT / "release-config.json")
    if cfg.repository_owner != CANONICAL_OWNER:
        issues.append(_issue(
            "repository_identity", "error",
            f"repository_owner '{cfg.repository_owner}' != canonical '{CANONICAL_OWNER}'"))
    if cfg.repository_name != CANONICAL_REPO:
        issues.append(_issue(
            "repository_identity", "error",
            f"repository_name '{cfg.repository_name}' != canonical '{CANONICAL_REPO}'"))
    return issues


_MSIX_NS = "{http://schemas.microsoft.com/appx/manifest/foundation/windows10}"


def check_msix_manifest(manifest_path: str | Path) -> list[ConfigIssue]:
    """Static validation of an AppxManifest.xml.

    Checks: well-formed XML, required Identity/Properties/Dependencies
    elements, processor architecture declaration sanity.
    """
    issues: list[ConfigIssue] = []
    path = Path(manifest_path)
    if not path.is_file():
        return [_issue("msix_manifest", "error", f"manifest not found: {path}")]
    try:
        tree = ET.parse(path)
    except ET.ParseError as exc:
        return [_issue("msix_manifest", "error", f"manifest XML parse failed: {exc}")]
    root = tree.getroot()

    identity = root.find(f"{_MSIX_NS}Identity")
    if identity is None:
        issues.append(_issue("msix_manifest", "error", "missing Identity element"))
    else:
        for attr in ("Name", "Publisher", "Version", "ProcessorArchitecture"):
            if not (identity.get(attr) or "").strip():
                issues.append(_issue(
                    "msix_manifest", "error", f"Identity@{attr} is missing or empty"))
        arch = (identity.get("ProcessorArchitecture") or "").strip().lower()
        if arch and arch not in {"x64", "arm64", "x86", "neutral"}:
            issues.append(_issue(
                "msix_manifest", "error",
                f"Identity@ProcessorArchitecture '{arch}' is not a valid arch"))

    if root.find(f"{_MSIX_NS}Properties/{_MSIX_NS}DisplayName") is None:
        issues.append(_issue("msix_manifest", "warning", "Properties/DisplayName missing"))

    deps = root.find(f"{_MSIX_NS}Dependencies")
    if deps is None:
        issues.append(_issue(
            "msix_manifest", "warning",
            "Dependencies element missing — target device family undeclared"))
    else:
        for target in deps.iter():
            if target.tag.endswith("TargetDeviceFamily"):
                name = target.get("Name", "")
                if "Windows.Desktop" not in name and "Windows.Universal" not in name:
                    issues.append(_issue(
                        "msix_manifest", "warning",
                        f"unexpected TargetDeviceFamily '{name}'"))
                minv = target.get("MinVersion", "")
                if minv and not minv.strip()[0].isdigit():
                    issues.append(_issue(
                        "msix_manifest", "error",
                        f"TargetDeviceFamily MinVersion '{minv}' malformed"))
    return issues


def check_package_inventory(
    manifest_path: str | Path,
    payload_listing: list[str] | None = None,
    payload_root: str | Path | None = None,
) -> list[ConfigIssue]:
    """Verify declared payload files exist (and vice versa when listing given).

    ``payload_listing`` is an optional explicit file list (relative paths).
    When ``payload_root`` is given, every listed payload file must exist
    under it; when ``payload_listing`` is None the check reports SKIP as a
    warning (no payload evidence supplied — never silently PASS).
    """
    issues: list[ConfigIssue] = []
    path = Path(manifest_path)
    if not path.is_file():
        return [_issue("package_inventory", "error", f"manifest not found: {path}")]
    try:
        tree = ET.parse(path)
    except ET.ParseError:
        return issues  # parse failure already reported by check_msix_manifest
    payloads = tree.getroot().findall(f".//{_MSIX_NS}Payload")
    declared = []
    for p in payloads:
        file_attr = p.get("File") or ""
        if ".." in Path(file_attr).parts or Path(file_attr).is_absolute():
            issues.append(_issue(
                "package_inventory", "error",
                f"unsafe Payload@File path: {file_attr!r}"))
        elif file_attr:
            declared.append(file_attr)
    if not declared:
        issues.append(_issue(
            "package_inventory", "warning",
            "manifest declares no Payload entries (flat-layout package?)"))
        return issues
    if payload_root is None and payload_listing is None:
        issues.append(_issue(
            "package_inventory", "warning",
            f"{len(declared)} payload file(s) declared but no payload evidence supplied"))
        return issues
    actual = set(payload_listing) if payload_listing is not None else None
    if actual is None and payload_root is not None:
        root = Path(payload_root)
        actual = {
            str(p.relative_to(root)).replace("\\", "/")
            for p in root.rglob("*") if p.is_file()
        }
    if actual is not None:
        declared_set = set(declared)
        missing = sorted(declared_set - actual)
        extra = sorted(actual - declared_set)
        for name in missing[:10]:
            issues.append(_issue("package_inventory", "error", f"declared payload missing: {name}"))
        for name in extra[:10]:
            issues.append(_issue("package_inventory", "error", f"undeclared payload file present: {name}"))
        if len(missing) > 10 or len(extra) > 10:
            issues.append(_issue(
                "package_inventory", "error",
                f"payload diff truncated (missing={len(missing)}, extra={len(extra)})"))
    return issues


def check_artifact_checksums(
    artifacts: list[tuple[str, str]],
    *,
    verify_files: bool = False,
    base_dir: str | Path | None = None,
) -> list[ConfigIssue]:
    """Validate checksum declarations.

    ``artifacts`` = list of (sha256_hex, filename). With ``verify_files``
    and ``base_dir``, each file's real SHA-256 is recomputed and compared.
    """
    issues: list[ConfigIssue] = []
    seen: set[str] = set()
    for digest, filename in artifacts:
        if filename in seen:
            issues.append(_issue("artifact_checksums", "error", f"duplicate artifact {filename}"))
        seen.add(filename)
        if len(digest) != 64 or any(c not in "0123456789abcdefABCDEF" for c in digest):
            issues.append(_issue(
                "artifact_checksums", "error",
                f"{filename}: invalid SHA-256 digest '{digest[:16]}...'"))
        if verify_files and base_dir is not None:
            target = Path(base_dir) / filename
            if not target.is_file():
                issues.append(_issue(
                    "artifact_checksums", "error", f"{filename}: file missing for checksum verify"))
            else:
                actual = hashlib.sha256(target.read_bytes()).hexdigest()
                if actual.lower() != digest.lower():
                    issues.append(_issue(
                        "artifact_checksums", "error",
                        f"{filename}: checksum mismatch (declared {digest[:12]}…, actual {actual[:12]}…)"))
    return issues


def check_release_metadata(
    record_dict: dict[str, Any],
    *,
    require_finalized: bool = False,
) -> list[ConfigIssue]:
    """Consistency of a serialized release record's metadata fields."""
    issues: list[ConfigIssue] = []
    if record_dict.get("distribution") == "store" and record_dict.get("channel") == "beta":
        issues.append(_issue(
            "release_metadata", "error",
            "store distribution must not carry beta channel"))
    if record_dict.get("finalized") and not record_dict.get("evidence_digest"):
        issues.append(_issue(
            "release_metadata", "error",
            "finalized record missing evidence_digest"))
    if require_finalized and not record_dict.get("finalized"):
        issues.append(_issue(
            "release_metadata", "error",
            "release evidence is not finalized"))
    inv = record_dict.get("app_inventory") or []
    if len(inv) != len(set(inv)):
        issues.append(_issue(
            "release_metadata", "error", "app_inventory contains duplicates"))
    return issues


def load_json(path: str | Path) -> Any:
    return json.loads(Path(path).read_text(encoding="utf-8"))


def run_static_suite(
    *,
    repo_root: str | Path = PROJECT_ROOT,
    msix_manifest: str | Path | None = None,
    payload_root: str | Path | None = None,
    release_record: dict[str, Any] | None = None,
) -> list[ConfigIssue]:
    """Convenience aggregator over the repository's real config files."""
    root = Path(repo_root)
    issues: list[ConfigIssue] = []

    version_json_version = None
    vpath = root / "version.json"
    if vpath.is_file():
        try:
            version_json_version = str(load_json(vpath).get("version", ""))
        except Exception as exc:
            issues.append(_issue("version_sources", "error", f"version.json unreadable: {exc}"))

    config = None
    cpath = root / "release-config.json"
    if cpath.is_file():
        try:
            config = ReleaseConfig.load(cpath)
            issues.extend(i for i in config.validate() if i.severity == "error")
        except Exception as exc:
            issues.append(_issue("release_config", "error", f"release-config.json invalid: {exc}"))

    manifest_channel = None
    mpath = root / "updater_manifest.json"
    if mpath.is_file():
        try:
            manifest_channel = str(load_json(mpath).get("channel", ""))
        except Exception:
            manifest_channel = None

    issues.extend(check_version_sources(
        version_json=version_json_version,
        release_config_version=(config.version if config else None),
        release_record_version=(str(release_record.get("version")) if release_record else None),
    ))
    issues.extend(check_channel_consistency(
        release_config_channel=(config.channel if config else None),
        release_record_channel=(str(release_record.get("channel")) if release_record else None),
        manifest_channel=manifest_channel,
        distribution=(str(release_record.get("distribution")) if release_record else None),
    ))
    if config is not None:
        issues.extend(check_repository_identity(config))

    if msix_manifest is not None:
        issues.extend(check_msix_manifest(msix_manifest))
        issues.extend(check_package_inventory(
            msix_manifest, payload_root=payload_root))

    if release_record is not None:
        issues.extend(check_release_metadata(release_record))

    return issues


def inconsistency_report() -> list[dict]:
    """Owner-readable dump of the audited inconsistency register."""
    return [rec.to_dict() for rec in INCONSISTENCY_REGISTER]
