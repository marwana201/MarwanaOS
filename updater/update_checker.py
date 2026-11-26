"""Architecture-aware update selection, without any installation side effect."""

from dataclasses import dataclass
from pathlib import Path
import platform
import re
import struct
import sys

from core.version import parse_semver
from .manifest import ReleaseAsset

# PE machine types we can map to a release asset architecture.
_PE_MACHINE_ARCH = {
    0x8664: "x64",    # IMAGE_FILE_MACHINE_AMD64
    0xAA64: "arm64",  # IMAGE_FILE_MACHINE_ARM64
}


def normalized_architecture(machine: str | None = None) -> str | None:
    value = (machine or platform.machine()).lower()
    if value in {"amd64", "x86_64", "x64"}:
        return "x64"
    if value in {"arm64", "aarch64"}:
        return "arm64"
    return None


def binary_architecture(exe_path: str | Path | None = None) -> str | None:
    """Return 'x64' or 'arm64' from the PE header of the executable.

    Defaults to ``sys.executable`` — for a frozen app that is the running
    MarwanaOS.exe (or MarwanaOS-Updater.exe inside the updater process),
    i.e. exactly the binary whose release asset must match.  This is the
    correct source under Windows ARM64 emulation, where
    ``platform.machine()`` reports the host architecture instead.

    Returns ``None`` for unreadable files, non-PE content, or machine
    types without a release asset (i386, ARM64EC, ...).  Never raises.
    """
    try:
        path = Path(exe_path) if exe_path is not None else Path(sys.executable)
        with path.open("rb") as handle:
            handle.seek(0x3C)  # e_lfanew in the DOS header
            e_lfanew = struct.unpack("<I", handle.read(4))[0]
            handle.seek(e_lfanew)
            if handle.read(4) != b"PE\0\0":
                return None
            machine = struct.unpack("<H", handle.read(2))[0]
    except (OSError, struct.error, TypeError, ValueError):
        return None
    return _PE_MACHINE_ARCH.get(machine)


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
        self.architecture = (
            architecture
            or binary_architecture()
            or normalized_architecture()
        )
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
