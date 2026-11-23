"""Staging and installation plan only; never invoked from the running GUI."""

from dataclasses import dataclass
from pathlib import Path
import tempfile

from .integrity import verify_sha256


class InstallationError(RuntimeError):
    pass


@dataclass(frozen=True)
class InstallationPlan:
    staged_package: Path
    installation: Path
    backup_root: Path


def stage_verified_package(package: Path, expected_sha256: str) -> Path:
    package = Path(package)
    if not package.is_file() or not verify_sha256(package, expected_sha256):
        raise InstallationError("Staged package failed SHA-256 verification.")
    staging = Path(tempfile.mkdtemp(prefix="marwanaos-update-"))
    staged = staging / package.name
    staged.write_bytes(package.read_bytes())
    return staged


def create_installation_plan(staged_package: Path, installation: Path, backup_root: Path) -> InstallationPlan:
    """Validate paths for a later, separate updater process without touching installs."""
    staged_package, installation = Path(staged_package), Path(installation)
    if not staged_package.is_file():
        raise InstallationError("Verified update package is not staged.")
    if not installation.is_dir():
        raise InstallationError("Installation directory does not exist.")
    return InstallationPlan(staged_package, installation, Path(backup_root))
