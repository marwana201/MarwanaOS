"""Reusable manifest generation and signing for MarwanaOS releases.

Single source of truth for the cryptographic invariant: signing uses
``updater.integrity.canonicalize_manifest_payload`` — the exact same
canonicalization the client verifier applies. Never implement a second
canonicalizer.

The existing CLIs ``tools/release_manifest.py`` and ``tools/sign_manifest.py``
are thin wrappers over these functions.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from updater.integrity import (
    OFFICIAL_RELEASE_PUBLIC_KEY,
    canonicalize_manifest_payload,
    sha256_file,
    verify_manifest_authenticity,
)


class ManifestPipelineError(RuntimeError):
    """Raised when manifest generation or signing cannot proceed safely."""


@dataclass(frozen=True)
class AssetInput:
    """One asset to embed in a manifest: local file + target architecture."""

    path: Path
    architecture: str


def build_unsigned_manifest(
    *,
    version: str,
    channel: str,
    assets: list[dict[str, str]],
    release_notes: str = "",
    minimum_version: str | None = None,
    installer_assets: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Assemble an unsigned manifest dict.

    ``assets`` items must already contain ``architecture``, ``url``,
    ``sha256`` and ``filename`` — callers use :func:`manifest_for_files`
    to build them from local files.

    ``installer_assets`` (R5, optional): downloadable setup installers —
    NEVER updater-installable packages. Old clients ignore the unknown
    top-level field; the signature covers it symmetrically, so signed
    manifests remain verifiable.
    """
    manifest: dict[str, Any] = {
        "version": version.strip(),
        "channel": channel,
        "release_notes": release_notes,
        "assets": [dict(asset) for asset in assets],
    }
    if minimum_version:
        manifest["minimum_version"] = minimum_version.strip()
    if installer_assets:
        manifest["installer_assets"] = [dict(a) for a in installer_assets]
    return manifest


def installer_asset_for_file(
    path: str | Path,
    *,
    download_base_url: str,
    architecture: str | None = None,
    version: str | None = None,
) -> dict[str, Any]:
    """Build one ``installer_assets[]`` entry from a local installer file.

    Installers are NOT architecture-unique updater packages; ``architecture``
    is informational only. Schema: filename, url, sha256, size_bytes,
    optional architecture/version.
    """
    import os
    p = Path(path)
    if not p.is_file():
        raise ManifestPipelineError(f"Installer asset not found: {p}")
    base = download_base_url if download_base_url.endswith("/") else download_base_url + "/"
    if not base.startswith("https://"):
        raise ManifestPipelineError("download_base_url must use HTTPS.")
    entry: dict[str, Any] = {
        "filename": p.name,
        "url": base + p.name,
        "sha256": sha256_file(p),
        "size_bytes": p.stat().st_size,
    }
    if architecture:
        entry["architecture"] = architecture
    if version:
        entry["version"] = version
    return entry


def manifest_for_files(
    *,
    version: str,
    channel: str,
    asset_files: list[AssetInput] | list[tuple[str | Path, str]],
    download_base_url: str,
    release_notes: str = "",
    minimum_version: str | None = None,
    installer_assets: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Build an unsigned manifest, hashing each local asset file.

    Asset URL is ``download_base_url`` (normalized to end with ``/``) plus
    the file's basename. ``download_base_url`` must be HTTPS.

    ``installer_assets`` (R6B): pre-built installer entries (see
    :func:`installer_asset_for_file`) emitted under the optional
    ``installer_assets`` top-level key — never inside ``assets``.
    """
    base = download_base_url if download_base_url.endswith("/") else download_base_url + "/"
    if not base.startswith("https://"):
        raise ManifestPipelineError("download_base_url must use HTTPS.")

    normalized: list[AssetInput] = []
    for item in asset_files:
        if isinstance(item, AssetInput):
            normalized.append(item)
        else:
            path, arch = item
            normalized.append(AssetInput(Path(path), arch))

    assets = []
    for asset in normalized:
        path = Path(asset.path)
        if not path.is_file():
            raise ManifestPipelineError(f"Asset not found: {path}")
        filename = path.name
        assets.append({
            "architecture": asset.architecture,
            "url": base + filename,
            "sha256": sha256_file(path),
            "filename": filename,
        })

    return build_unsigned_manifest(
        version=version,
        channel=channel,
        assets=assets,
        release_notes=release_notes,
        minimum_version=minimum_version,
        installer_assets=installer_assets,
    )


def serialize_manifest(manifest: dict[str, Any]) -> str:
    """Serialize a manifest exactly like the historical CLI did."""
    return json.dumps(manifest, indent=2) + "\n"


def deserialize_manifest(text: str) -> dict[str, Any]:
    data = json.loads(text)
    if not isinstance(data, dict):
        raise ManifestPipelineError("Manifest must be a JSON object.")
    return data


# -- signing -----------------------------------------------------------------

def load_signing_key(key_path: str | Path):
    """Load a PEM-encoded Ed25519 private key. Raises on wrong type/missing."""
    try:
        from cryptography.hazmat.primitives import serialization
        from cryptography.hazmat.primitives.asymmetric import ed25519
    except ImportError as exc:
        raise ManifestPipelineError(
            "'cryptography' package is required for manifest signing."
        ) from exc

    path = Path(key_path)
    if not path.is_file():
        raise ManifestPipelineError(f"Private key not found: {path}")
    try:
        key = serialization.load_pem_private_key(path.read_bytes(), password=None)
    except Exception as exc:
        raise ManifestPipelineError(f"Could not load private key: {exc.__class__.__name__}") from exc
    if not isinstance(key, ed25519.Ed25519PrivateKey):
        raise ManifestPipelineError("Key is not an Ed25519 private key.")
    return key


def public_key_hex(private_key) -> str:
    """Return the hex public key matching ``private_key``."""
    from cryptography.hazmat.primitives import serialization

    return private_key.public_key().public_bytes(
        serialization.Encoding.Raw, serialization.PublicFormat.Raw
    ).hex()


def sign_manifest_dict(manifest: dict[str, Any], private_key) -> dict[str, Any]:
    """Return a NEW manifest dict with ``ed25519_signature`` added.

    Uses ``canonicalize_manifest_payload`` — identical bytes to what
    ``verify_manifest_authenticity`` checks. Verifies the signature before
    returning so a broken signer can never emit an unverifiable manifest.
    """
    signed = {k: v for k, v in manifest.items() if k not in {"signature", "ed25519_signature"}}
    payload = canonicalize_manifest_payload(signed)
    signature = private_key.sign(payload)
    signed["ed25519_signature"] = signature.hex()

    # Round-trip proof: the signature must verify under its own public key.
    if not verify_manifest_authenticity(signed, public_key_hex=public_key_hex(private_key)):
        raise ManifestPipelineError("Self-verification failed after signing; refusing to emit manifest.")
    return signed


def sign_manifest_file(
    manifest_path: str | Path,
    key_path: str | Path,
    output_path: str | Path | None = None,
) -> Path:
    """Sign a manifest JSON file in place or to ``output_path``."""
    mpath = Path(manifest_path)
    if not mpath.is_file():
        raise ManifestPipelineError(f"Manifest not found: {mpath}")

    manifest = deserialize_manifest(mpath.read_text(encoding="utf-8"))
    key = load_signing_key(key_path)
    signed = sign_manifest_dict(manifest, key)

    out = Path(output_path) if output_path else mpath
    out.write_text(json.dumps(signed, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return out


def verify_manifest_dict(
    manifest: dict[str, Any],
    public_key_hex: str = OFFICIAL_RELEASE_PUBLIC_KEY,
) -> bool:
    """Verify a manifest dict's Ed25519 signature (delegates to updater)."""
    return verify_manifest_authenticity(manifest, public_key_hex=public_key_hex)


def parse_manifest_file(path: str | Path, *, require_signature: bool = True) -> Any:
    """Parse + validate a manifest file through the strict updater schema."""
    from updater.manifest import ReleaseManifest

    data = deserialize_manifest(Path(path).read_text(encoding="utf-8"))
    return ReleaseManifest.from_dict(
        data,
        require_signature=require_signature,
        public_key_hex=OFFICIAL_RELEASE_PUBLIC_KEY,
    )
