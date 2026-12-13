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
class InstallerAsset:
    """Optional downloadable setup installer (R5 schema extension).

    NEVER an updater-installable package — kept strictly separate from
    ``assets`` so update selection logic cannot pick it up.
    """
    filename: str
    url: str
    sha256: str
    size_bytes: int = 0
    architecture: str | None = None
    version: str | None = None


@dataclass(frozen=True)
class ReleaseManifest:
    version: str
    channel: str
    assets: tuple[ReleaseAsset, ...]
    release_notes: str = ""
    minimum_version: str | None = None
    signature: str | None = None
    installer_assets: tuple[InstallerAsset, ...] = ()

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

        # R5 optional extension: installer_assets — downloadable setup
        # installers, strictly separate from updater packages. Old
        # manifests simply lack the field; malformed entries are rejected.
        installer_assets = tuple(
            cls._installer_asset(item)
            for item in (data.get("installer_assets") or []))

        return cls(
            version=version.strip(),
            channel=channel,
            assets=assets,
            release_notes=notes,
            minimum_version=minimum,
            signature=signature,
            installer_assets=installer_assets,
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

    @staticmethod
    def _installer_asset(item: Any) -> InstallerAsset:
        if not isinstance(item, dict):
            raise ManifestError("Installer asset must be an object.")
        url, digest, filename = item.get("url"), item.get("sha256"), item.get("filename")
        if not isinstance(url, str) or not url.startswith("https://"):
            raise ManifestError("Installer asset URL must use HTTPS.")
        if not isinstance(digest, str) or len(digest) != 64 or any(
                char not in "0123456789abcdefABCDEF" for char in digest):
            raise ManifestError("Installer asset SHA-256 is invalid.")
        if not isinstance(filename, str) or not filename or "/" in filename or "\\" in filename:
            raise ManifestError("Installer asset filename is unsafe.")
        arch = item.get("architecture")
        if arch is not None and arch not in {"x64", "arm64"}:
            raise ManifestError("Unsupported installer architecture.")
        size = item.get("size_bytes", 0)
        if not isinstance(size, int) or size < 0:
            raise ManifestError("Installer asset size_bytes must be a non-negative int.")
        ver = item.get("version")
        if ver is not None and not isinstance(ver, str):
            raise ManifestError("Installer asset version must be a string.")
        return InstallerAsset(filename, url, digest.lower(), size, arch, ver)

    def asset_for(self, architecture: str) -> ReleaseAsset | None:
        return next((asset for asset in self.assets if asset.architecture == architecture), None)
