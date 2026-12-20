"""MS-06b: MSIX package layout assembly and static validation.

Assembles an unpacked MSIX layout (the directory contents that
``makeappx pack`` would consume) from a built application bundle, the
generated ``AppxManifest.xml`` and the Store logo assets.

Identity policy: the official publisher CN is NOT available yet. Assembly
is split so identity-independent work (copying the bundle, checksums,
manifest rendering validation, asset checks) always runs, while manifest
generation and final manifest validation require a complete identity.
A missing publisher produces a structured ``identity_blocked`` result —
never a placeholder identity.
"""

from __future__ import annotations

import hashlib
import json
import shutil
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path

from core.msix_manifest import (
    ManifestSpec,
    check_package_assets,
    render_manifest,
    spec_from_config,
    validate_manifest_file,
)

STATUS_READY = "ready"               # identity present, package assembled
STATUS_IDENTITY_BLOCKED = "identity_blocked"  # publisher missing
STATUS_FAILED = "failed"

# Canonical logo assets live in assets/msix (copied from the MS-04
# prototype which used generated MarwanaOS artwork).
DEFAULT_ASSET_DIR = Path(__file__).resolve().parent.parent / "assets" / "msix"


@dataclass
class PackageResult:
    status: str
    package_dir: Path | None = None
    manifest_xml: str | None = None
    checksums: dict[str, str] = field(default_factory=dict)
    blockers: list[str] = field(default_factory=list)
    static_results: list[dict] = field(default_factory=list)
    missing_assets: list[str] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)

    def to_dict(self) -> dict:
        return {
            "status": self.status,
            "package_dir": str(self.package_dir) if self.package_dir else None,
            "blockers": self.blockers,
            "missing_assets": self.missing_assets,
            "static_results": self.static_results,
            "checksum_count": len(self.checksums),
            "notes": self.notes,
        }


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def assemble_package(
    bundle_dir: Path,
    out_dir: Path,
    spec: ManifestSpec,
    asset_dir: Path = DEFAULT_ASSET_DIR,
    *,
    app_exe: str = "MarwanaOS.exe",
) -> PackageResult:
    """Assemble the unpacked MSIX layout under ``out_dir``.

    ``bundle_dir`` is the application payload root (contains MarwanaOS.exe
    and its bundled resources — i.e. the PyInstaller ``--onedir`` output or
    equivalent). The manifest is only written when the identity is
    complete; otherwise the payload is still staged for inspection and the
    result reports ``identity_blocked``.
    """
    result = PackageResult(status=STATUS_FAILED)
    bundle_dir = Path(bundle_dir)
    out_dir = Path(out_dir)

    if not bundle_dir.is_dir():
        result.blockers.append(f"BUNDLE-MISSING: {bundle_dir}")
        return result
    exe = bundle_dir / app_exe
    if not exe.is_file():
        result.blockers.append(f"BUNDLE-EXE-MISSING: {app_exe}")
        return result

    # Stage payload (identity-independent).
    if out_dir.exists():
        shutil.rmtree(out_dir)
    out_dir.mkdir(parents=True)
    payload_count = 0
    for item in bundle_dir.iterdir():
        dest = out_dir / item.name
        if item.is_dir():
            shutil.copytree(item, dest)
        else:
            shutil.copy2(item, dest)
        payload_count += 1

    # Copy required Store assets.
    asset_dir = Path(asset_dir)
    assets_out = out_dir / "Assets"
    assets_out.mkdir(exist_ok=True)
    copied_assets = []
    for png in ("StoreLogo.png", "Square150x150Logo.png", "Square44x44Logo.png"):
        src = asset_dir / png
        if src.is_file():
            shutil.copy2(src, assets_out / png)
            copied_assets.append(png)
    result.missing_assets = check_package_assets(out_dir)

    # Checksums over the full staged payload (integrity evidence).
    for p in sorted(out_dir.rglob("*")):
        if p.is_file():
            result.checksums[str(p.relative_to(out_dir)).replace("\\", "/")] = sha256_file(p)

    # Manifest: requires complete identity.
    if spec.identity_blockers:
        result.status = STATUS_IDENTITY_BLOCKED
        result.blockers.extend(spec.identity_blockers)
        result.notes.append(
            "Payload staged but AppxManifest.xml not written: publisher "
            "identity is not registered (Partner Center pending).")
        result.package_dir = out_dir
        return result

    xml = render_manifest(spec)
    (out_dir / "AppxManifest.xml").write_text(xml, encoding="utf-8")
    result.checksums["AppxManifest.xml"] = sha256_file(out_dir / "AppxManifest.xml")
    result.manifest_xml = xml

    # Static validation of the written package.
    result.static_results = validate_manifest_file(out_dir / "AppxManifest.xml")
    failed = [r for r in result.static_results if r.get("severity") == "error"]
    if failed or result.missing_assets:
        result.status = STATUS_FAILED
        result.blockers.extend(
            f"STATIC-FAIL: {r['check']}: {r['message']}" for r in failed)
        result.blockers.extend(
            f"ASSET-MISSING: {a}" for a in result.missing_assets)
        return result

    result.status = STATUS_READY
    result.package_dir = out_dir
    result.notes.append(
        f"Unpacked MSIX layout assembled: {payload_count} payload items, "
        f"{len(copied_assets)} assets, {len(result.checksums)} checksums. "
        "Not signed, not packed, not installable — identity pending.")
    return result


def build_metadata(result: PackageResult, spec: ManifestSpec,
                   source_ref: str = "") -> dict:
    """Deterministic build-metadata record for the release record."""
    return {
        "kind": "msix-unpacked-layout",
        "created_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "status": result.status,
        "blockers": result.blockers,
        "missing_assets": result.missing_assets,
        "spec": {
            "name": spec.name,
            "publisher": spec.publisher or None,
            "version": spec.version,
            "arch": spec.arch,
            "identity_blockers": list(spec.identity_blockers),
        },
        "checksum_count": len(result.checksums),
        "static_failures": [
            r["check"] for r in result.static_results
            if r.get("severity") == "error"],
        "source_ref": source_ref,
        "signed": False,
        "packed": False,
        "installed": False,
    }


def write_build_metadata(result: PackageResult, spec: ManifestSpec,
                         out_dir: Path, source_ref: str = "") -> Path:
    meta = build_metadata(result, spec, source_ref)
    path = Path(out_dir) / "msix-build-metadata.json"
    path.write_text(json.dumps(meta, indent=2), encoding="utf-8")
    return path
