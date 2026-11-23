"""Safe release-package extraction and validation.

Guards against path traversal, absolute paths, drive-letter paths and
unexpected archive content before anything touches the install directory.
"""

from __future__ import annotations

import zipfile
from pathlib import Path, PurePosixPath, PureWindowsPath


class PackageError(RuntimeError):
    """Raised when a release package is unsafe or incomplete."""


def _is_safe_member_name(name: str) -> bool:
    """Return True only for plain relative POSIX-style member names."""
    if not name or name.endswith("/"):
        return True  # directory entries are fine
    # Reject anything that is not a relative path inside the archive root.
    if name.startswith(("/", "\\")) or "\\" in name:
        return False
    if len(name) >= 2 and name[1] == ":":  # C:, \\?\, UNC-ish
        return False
    parts = PurePosixPath(name).parts
    if any(part in {"..", "."} for part in parts):
        return False
    # Reject Windows device names and alternate-data-stream syntax.
    for part in parts:
        stem = part.split(".")[0].upper()
        if stem in {"CON", "PRN", "AUX", "NUL", "COM1", "COM2", "COM3", "COM4",
                    "COM5", "COM6", "COM7", "COM8", "COM9", "LPT1", "LPT2",
                    "LPT3", "LPT4", "LPT5", "LPT6", "LPT7", "LPT8", "LPT9"}:
            return False
        if ":" in part:
            return False
    return True


def validate_archive(package: Path) -> list[str]:
    """Return member names after verifying the archive is safe to extract."""
    package = Path(package)
    if not package.is_file():
        raise PackageError(f"Release package not found: {package}")
    try:
        with zipfile.ZipFile(package) as archive:
            names = archive.namelist()
            for info in archive.infolist():
                if info.is_dir():
                    continue
                # Reject symlinks / unusual unix modes defensively.
                mode = (info.external_attr >> 16) & 0xFFFF
                if mode and (mode & 0o170000) == 0o120000:
                    raise PackageError(f"Archive contains a link entry: {info.filename}")
                if not _is_safe_member_name(info.filename):
                    raise PackageError(f"Unsafe path in archive: {info.filename}")
            if "MarwanaOS.exe" not in names:
                raise PackageError("Archive does not contain MarwanaOS.exe at its root.")
            return names
    except zipfile.BadZipFile as error:
        raise PackageError(f"Release package is not a valid ZIP: {error}") from error


def extract_package(package: Path, destination: Path) -> Path:
    """Safely extract a validated release package into ``destination``."""
    destination = Path(destination)
    validate_archive(package)
    destination.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(package) as archive:
        for info in archive.infolist():
            target = destination.joinpath(*PurePosixPath(info.filename).parts)
            # Final belt-and-braces check on the resolved target.
            resolved = target.resolve()
            if destination.resolve() not in resolved.parents and resolved != destination.resolve():
                raise PackageError(f"Archive member escapes destination: {info.filename}")
            if info.is_dir():
                target.mkdir(parents=True, exist_ok=True)
                continue
            target.parent.mkdir(parents=True, exist_ok=True)
            with archive.open(info) as src, target.open("wb") as dst:
                while chunk := src.read(1024 * 1024):
                    dst.write(chunk)
    return destination


def package_version(staged_dir: Path) -> str | None:
    """Read the version a staged package claims, if present."""
    import json

    for candidate in (
        Path(staged_dir) / "_internal" / "version.json",
        Path(staged_dir) / "version.json",
    ):
        try:
            return json.loads(candidate.read_text(encoding="utf-8")).get("version")
        except Exception:
            continue
    return None
