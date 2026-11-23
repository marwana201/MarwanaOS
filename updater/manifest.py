"""Strict schema validation for cryptographically signed release manifests."""

from dataclasses import dataclass
from typing import Any




class ManifestError(ValueError):
    """Raised when untrusted release metadata is incomplete, forged or unsafe."""


@dataclass(frozen=True)
class ReleaseAsset:
    architecture: str
    url: str
    sha256: str
    filename: str


@dataclass(frozen=True)
class ReleaseManifest:
    version: str
    channel: str
    assets: tuple[ReleaseAsset, ...]
    release_notes: str = ""
    minimum_version: str | None = None
    signature: str | None = None

    @classmethod
    def from_dict(
        cls,
        data: Any,
        require_signature: bool = True,
        public_key_hex: str | None = None,
    ) -> "ReleaseManifest":
        if not isinstance(data, dict):
            raise ManifestError("Manifest must be a JSON object.")

        if require_signature:
            from .integrity import verify_manifest_authenticity, OFFICIAL_RELEASE_PUBLIC_KEY
            key = public_key_hex or OFFICIAL_RELEASE_PUBLIC_KEY
            if not verify_manifest_authenticity(data, public_key_hex=key):
                raise ManifestError("Manifest digital signature is invalid or missing.")

        version = data.get("version")
        channel = data.get("channel", "stable")
        assets_data = data.get("assets")
        signature = data.get("ed25519_signature") or data.get("signature")

        if not isinstance(version, str) or not version.strip():
            raise ManifestError("Manifest version is missing.")
        if channel not in {"stable", "beta"}:
            raise ManifestError("Unsupported release channel.")
        if not isinstance(assets_data, list) or not assets_data:
            raise ManifestError("Manifest contains no release assets.")

        assets = tuple(cls._asset(item) for item in assets_data)
        architectures = [asset.architecture for asset in assets]
        if len(architectures) != len(set(architectures)):
            raise ManifestError("Manifest contains duplicate architectures.")

        minimum = data.get("minimum_version")
        if minimum is not None and not isinstance(minimum, str):
            raise ManifestError("minimum_version must be a string.")

        notes = data.get("release_notes", "")
        if not isinstance(notes, str):
            raise ManifestError("release_notes must be a string.")

        return cls(
            version=version.strip(),
            channel=channel,
            assets=assets,
            release_notes=notes,
            minimum_version=minimum,
            signature=signature,
        )

    @staticmethod
    def _asset(item: Any) -> ReleaseAsset:
        if not isinstance(item, dict):
            raise ManifestError("Asset must be an object.")
        architecture, url = item.get("architecture"), item.get("url")
        digest, filename = item.get("sha256"), item.get("filename")
        if architecture not in {"x64", "arm64"}:
            raise ManifestError("Unsupported asset architecture.")
        if not isinstance(url, str) or not url.startswith("https://"):
            raise ManifestError("Asset URL must use HTTPS.")
        if not isinstance(digest, str) or len(digest) != 64 or any(char not in "0123456789abcdefABCDEF" for char in digest):
            raise ManifestError("Asset SHA-256 is invalid.")
        if not isinstance(filename, str) or not filename or "/" in filename or "\\" in filename:
            raise ManifestError("Asset filename is unsafe.")
        return ReleaseAsset(architecture, url, digest.lower(), filename)

    def asset_for(self, architecture: str) -> ReleaseAsset | None:
        return next((asset for asset in self.assets if asset.architecture == architecture), None)
