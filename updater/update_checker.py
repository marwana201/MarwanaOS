"""Architecture-aware update selection, without any installation side effect."""

from dataclasses import dataclass
import platform
import re

from core.version import parse_semver
from .manifest import ReleaseAsset


def normalized_architecture(machine: str | None = None) -> str | None:
    value = (machine or platform.machine()).lower()
    if value in {"amd64", "x86_64", "x64"}:
        return "x64"
    if value in {"arm64", "aarch64"}:
        return "arm64"
    return None


def newer_than(candidate: str, current: str) -> bool:
    """Return True if candidate version is strictly newer than current under SemVer 2.0.0."""
    try:
        cand_sem = parse_semver(candidate)
        curr_sem = parse_semver(current)
        return cand_sem > curr_sem
    except Exception:
        return False


@dataclass(frozen=True)
class UpdateResult:
    available: bool
    reason: str
    asset: ReleaseAsset | None = None
    version: str | None = None
    release_notes: str = ""


class UpdateChecker:
    def __init__(self, provider, current_version: str, architecture: str | None = None, channel: str = "stable"):
        self.provider = provider
        self.current_version = current_version
        self.architecture = architecture or normalized_architecture()
        self.channel = channel

    def check(self) -> UpdateResult:
        manifest = self.provider.get_manifest()
        if manifest.channel != self.channel:
            return UpdateResult(False, "Release channel does not match this installation.")
        if self.architecture is None:
            return UpdateResult(False, "Unsupported processor architecture.")
        if manifest.minimum_version and newer_than(manifest.minimum_version, self.current_version):
            return UpdateResult(False, "Current installation is too old for this update path.")
        notes = manifest.release_notes
        if not newer_than(manifest.version, self.current_version):
            return UpdateResult(False, "MarwanaOS is up to date.", version=manifest.version, release_notes=notes)
        asset = manifest.asset_for(self.architecture)
        if asset is None:
            return UpdateResult(False, "No update asset exists for this architecture.", version=manifest.version, release_notes=notes)
        return UpdateResult(True, "Verified update metadata is available.", asset, manifest.version, notes)
