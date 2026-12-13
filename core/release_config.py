"""Release configuration model and validation for MarwanaOS Release Management.

Phase R1 foundation: a typed, JSON-serializable description of a single
release. Validation is pure (no builds, no network) so a configuration can
be checked long before any publication step exists.

Canonical repository identity is ``marwana201/MarwanaOS`` — the repository
was renamed from ``marwana20``; old URLs still redirect, but all NEW release
URLs must use the canonical owner.
"""

from __future__ import annotations

import json
import os
import re
from dataclasses import dataclass, field
from pathlib import Path
from urllib.parse import urlparse

from core.version import is_strict_semver, parse_semver

PROJECT_ROOT = Path(__file__).resolve().parent.parent

CANONICAL_OWNER = "marwana201"
CANONICAL_REPO = "MarwanaOS"
SUPPORTED_CHANNELS = ("beta", "stable")
SUPPORTED_ARCHITECTURES = ("x64", "arm64")

_GITHUB_NAME_RE = re.compile(r"^[A-Za-z0-9](?:[A-Za-z0-9_.-]{0,99})$")
_COMMIT_RE = re.compile(r"^[0-9a-fA-F]{7,40}$")


def _default_local_appdata() -> Path:
    base = os.environ.get("LOCALAPPDATA")
    if base:
        return Path(base)
    return Path.home() / "AppData" / "Local"


def default_workspace_root() -> Path:
    """Recommended release workspace root, outside the repository."""
    return _default_local_appdata() / "MarwanaOS" / "release-work"


def default_signing_key_path() -> Path:
    """Path of the production signing key — resolved but NEVER read here."""
    return _default_local_appdata() / "MarwanaOS-Keys" / "marwanaos_release_private.pem"


def default_manifest_url(owner: str = CANONICAL_OWNER, repo: str = CANONICAL_REPO) -> str:
    """Canonical location of the live updater manifest on ``main``."""
    return f"https://raw.githubusercontent.com/{owner}/{repo}/main/updater_manifest.json"


@dataclass(frozen=True)
class ConfigIssue:
    """A single configuration finding. ``severity='error'`` blocks release."""

    check: str
    severity: str  # "error" | "warning"
    message: str

    def __str__(self) -> str:
        return f"[{self.severity.upper()}] {self.check}: {self.message}"


@dataclass(frozen=True)
class ReleaseAssetSpec:
    """One artifact planned for a release (ZIP package or installer)."""

    path: str
    architecture: str = "x64"
    role: str = "app"  # "app" (updater-installable ZIP) | "installer" | "checksum"

    def to_dict(self) -> dict:
        return {"path": self.path, "architecture": self.architecture, "role": self.role}

    @classmethod
    def from_dict(cls, data: dict) -> "ReleaseAssetSpec":
        return cls(
            path=str(data.get("path", "")),
            architecture=str(data.get("architecture", "x64")),
            role=str(data.get("role", "app")),
        )


@dataclass
class ReleaseConfig:
    """Serializable configuration for one MarwanaOS release."""

    version: str
    channel: str = "beta"
    source_ref: str = "main"
    source_commit: str = ""
    release_notes_path: str = "RELEASE_NOTES.md"
    minimum_version: str | None = None
    architectures: tuple[str, ...] = ("x64",)
    repository_owner: str = CANONICAL_OWNER
    repository_name: str = CANONICAL_REPO
    download_base_url: str = ""
    manifest_url: str = ""
    workspace_root: str = ""
    signing_key_path: str = ""
    assets: tuple[ReleaseAssetSpec, ...] = ()

    # -- derived values -------------------------------------------------

    @property
    def tag_name(self) -> str:
        return f"v{self.version.strip()}"

    @property
    def release_download_url(self) -> str:
        base = self.download_base_url or (
            f"https://github.com/{self.repository_owner}/{self.repository_name}"
            f"/releases/download/{self.tag_name}/"
        )
        return base if base.endswith("/") else base + "/"

    @property
    def resolved_manifest_url(self) -> str:
        return self.manifest_url or default_manifest_url(self.repository_owner, self.repository_name)

    @property
    def resolved_workspace_root(self) -> Path:
        if self.workspace_root:
            return Path(os.path.expandvars(os.path.expanduser(self.workspace_root)))
        return default_workspace_root()

    @property
    def resolved_signing_key_path(self) -> Path:
        if self.signing_key_path:
            return Path(os.path.expandvars(os.path.expanduser(self.signing_key_path)))
        return default_signing_key_path()

    # -- serialization ---------------------------------------------------

    def to_dict(self) -> dict:
        data = {
            "version": self.version,
            "channel": self.channel,
            "source_ref": self.source_ref,
            "source_commit": self.source_commit,
            "release_notes_path": self.release_notes_path,
            "minimum_version": self.minimum_version,
            "architectures": list(self.architectures),
            "repository_owner": self.repository_owner,
            "repository_name": self.repository_name,
            "download_base_url": self.download_base_url,
            "manifest_url": self.manifest_url,
            "workspace_root": self.workspace_root,
            "signing_key_path": self.signing_key_path,
            "assets": [asset.to_dict() for asset in self.assets],
        }
        return data

    @classmethod
    def from_dict(cls, data: dict) -> "ReleaseConfig":
        if not isinstance(data, dict):
            raise ValueError("Release configuration must be a JSON object.")
        return cls(
            version=str(data.get("version", "")),
            channel=str(data.get("channel", "beta")),
            source_ref=str(data.get("source_ref", "main")),
            source_commit=str(data.get("source_commit", "")),
            release_notes_path=str(data.get("release_notes_path", "RELEASE_NOTES.md")),
            minimum_version=data.get("minimum_version"),
            architectures=tuple(data.get("architectures") or ("x64",)),
            repository_owner=str(data.get("repository_owner", CANONICAL_OWNER)),
            repository_name=str(data.get("repository_name", CANONICAL_REPO)),
            download_base_url=str(data.get("download_base_url", "")),
            manifest_url=str(data.get("manifest_url", "")),
            workspace_root=str(data.get("workspace_root", "")),
            signing_key_path=str(data.get("signing_key_path", "")),
            assets=tuple(ReleaseAssetSpec.from_dict(item) for item in data.get("assets", [])),
        )

    @classmethod
    def load(cls, path: str | Path) -> "ReleaseConfig":
        path = Path(path)
        data = json.loads(path.read_text(encoding="utf-8"))
        return cls.from_dict(data)

    def save(self, path: str | Path) -> Path:
        path = Path(path)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(self.to_dict(), indent=2) + "\n", encoding="utf-8")
        return path

    # -- validation -------------------------------------------------------

    def validate(self) -> list[ConfigIssue]:
        """Return all configuration issues. Errors block; warnings inform."""
        issues: list[ConfigIssue] = []

        def error(check: str, message: str) -> None:
            issues.append(ConfigIssue(check, "error", message))

        def warning(check: str, message: str) -> None:
            issues.append(ConfigIssue(check, "warning", message))

        # version
        version = (self.version or "").strip()
        if not version:
            error("version", "Version is required.")
        elif not is_strict_semver(version):
            error("version", f"'{version}' is not a valid semantic version (expected X.Y.Z[-prerelease]).")
        else:
            try:
                parse_semver(version)
            except Exception as exc:  # defensive: regex passed but parser failed
                error("version", f"Version '{version}' could not be parsed: {exc}")

        # channel
        if self.channel not in SUPPORTED_CHANNELS:
            error("channel", f"Channel must be one of {SUPPORTED_CHANNELS}, got '{self.channel}'.")

        # source reference
        if not (self.source_ref or "").strip():
            error("source_ref", "Source ref (branch/tag/commit) is required.")
        elif re.search(r"[\s~^:?*\[\\]", self.source_ref):
            error("source_ref", f"Source ref '{self.source_ref}' contains unsafe characters.")

        if self.source_commit:
            if not _COMMIT_RE.match(self.source_commit.strip()):
                error("source_commit", "Source commit must be a 7-40 character hex SHA.")
        else:
            warning("source_commit", "No source commit pinned; release is not reproducible from config alone.")

        # release notes
        notes = (self.release_notes_path or "").strip()
        if not notes:
            error("release_notes_path", "Release notes path is required.")
        elif Path(notes).is_absolute() or ".." in Path(notes).parts:
            error("release_notes_path", "Release notes path must be a safe relative path.")
        notes_path = PROJECT_ROOT / notes if notes and not Path(notes).is_absolute() else Path(notes) if notes else None
        if notes_path is not None and not notes_path.is_file():
            error("release_notes_path", f"Release notes file not found: {notes_path}")

        # minimum version relationship
        if self.minimum_version:
            min_ver = (self.minimum_version or "").strip()
            if not is_strict_semver(min_ver):
                error("minimum_version", f"'{min_ver}' is not a valid semantic version.")
            elif version and is_strict_semver(version):
                try:
                    if parse_semver(min_ver) >= parse_semver(version):
                        error(
                            "minimum_version",
                            f"minimum_version '{min_ver}' must be older than release version '{version}'.",
                        )
                except Exception:
                    pass  # already reported via version/minimum_version checks

        # architectures
        archs = list(self.architectures or ())
        if not archs:
            error("architectures", "At least one architecture is required.")
        else:
            for arch in archs:
                if arch not in SUPPORTED_ARCHITECTURES:
                    error("architectures", f"Unsupported architecture '{arch}' (expected one of {SUPPORTED_ARCHITECTURES}).")
            if len(archs) != len(set(archs)):
                error("architectures", "Duplicate architectures are not allowed.")

        # repository identity
        for field_name, value in (("repository_owner", self.repository_owner), ("repository_name", self.repository_name)):
            if not _GITHUB_NAME_RE.match(value or ""):
                error(field_name, f"Invalid GitHub {field_name}: '{value}'.")
        if self.repository_owner == "marwana20":
            warning(
                "repository_owner",
                "Owner 'marwana20' is the pre-rename account; canonical owner is 'marwana201'. "
                "Old URLs redirect, but new release URLs should use 'marwana201'.",
            )

        # URLs
        for url_field, url_value in (
            ("download_base_url", self.download_base_url),
            ("manifest_url", self.manifest_url),
        ):
            if url_value and not self._is_https_url(url_value):
                error(url_field, f"{url_field} must be an absolute HTTPS URL, got '{url_value}'.")
        if self.download_base_url and "github.com" not in urlparse(self.download_base_url).netloc:
            warning("download_base_url", "download_base_url does not point at github.com; verify this is intentional.")

        # workspace root
        try:
            ws = self.resolved_workspace_root.resolve()
            if ws.parent == ws or ws == ws.anchor:
                error("workspace_root", "workspace_root resolves to a filesystem root; choose a dedicated directory.")
            elif Path(ws).is_relative_to(PROJECT_ROOT.resolve()):
                warning(
                    "workspace_root",
                    "workspace_root is inside the repository; release artifacts should live outside it "
                    "(default: %LOCALAPPDATA%\\MarwanaOS\\release-work).",
                )
        except OSError as exc:
            error("workspace_root", f"workspace_root cannot be resolved: {exc}")

        # signing key path — never read, only location-checked
        try:
            key_path = self.resolved_signing_key_path
            if Path(key_path).is_relative_to(PROJECT_ROOT.resolve()):
                error("signing_key_path", "Signing key path must never be inside the repository.")
            if self.signing_key_path and not key_path.exists():
                warning("signing_key_path", f"Configured signing key not found at {key_path} (needed only at signing time).")
        except OSError as exc:
            error("signing_key_path", f"signing_key_path cannot be resolved: {exc}")

        # asset specs
        for index, asset in enumerate(self.assets):
            if asset.architecture not in SUPPORTED_ARCHITECTURES:
                error(f"assets[{index}]", f"Unsupported architecture '{asset.architecture}'.")
            if asset.role not in {"app", "installer", "checksum"}:
                error(f"assets[{index}]", f"Unsupported asset role '{asset.role}' (expected app|installer|checksum).")
            if not asset.path.strip():
                error(f"assets[{index}]", "Asset path is empty.")

        return issues

    @property
    def is_valid(self) -> bool:
        return not any(issue.severity == "error" for issue in self.validate())

    @staticmethod
    def _is_https_url(value: str) -> bool:
        try:
            parsed = urlparse(value)
        except ValueError:
            return False
        return parsed.scheme == "https" and bool(parsed.netloc)


def config_from_version_json(repo_root: str | Path = PROJECT_ROOT) -> ReleaseConfig:
    """Build a minimal ReleaseConfig seeded from the repository's version.json."""
    version_file = Path(repo_root) / "version.json"
    version = ""
    if version_file.is_file():
        try:
            version = str(json.loads(version_file.read_text(encoding="utf-8")).get("version", ""))
        except Exception:
            version = ""
    return ReleaseConfig(version=version, release_notes_path="RELEASE_NOTES.md")
