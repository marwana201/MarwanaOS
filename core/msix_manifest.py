"""MS-06b: MSIX manifest generation and identity-blocker handling.

Generates ``AppxManifest.xml`` from a validated ``ManifestSpec``. The
publisher identity (``CN=...``) is REQUIRED and has no default: without
the official Partner Center publisher registration the manifest cannot be
produced, and the missing value is reported as an explicit configuration
blocker rather than a placeholder.

Version mapping: Appx versions are strictly ``Major.Minor.Build.Revision``
numeric. Semver prereleases map deterministically — ``1.0.0-beta.5`` ->
``1.0.0.5``, ``1.0.0`` -> ``1.0.0.0``. A prerelease tag without a numeric
suffix maps to revision ``1`` (documented in MS06B docs).
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path

from core.release_static_checks import check_msix_manifest

# Assets the manifest references and a valid package must contain.
MANIFEST_REQUIRED_ASSETS = (
    "Assets/StoreLogo.png",
    "Assets/Square150x150Logo.png",
    "Assets/Square44x44Logo.png",
)

MANIFEST_TEMPLATE = """<?xml version="1.0" encoding="utf-8"?>
<Package xmlns="http://schemas.microsoft.com/appx/manifest/foundation/windows10"
         xmlns:uap="http://schemas.microsoft.com/appx/manifest/uap/windows10"
         xmlns:desktop="http://schemas.microsoft.com/appx/manifest/desktop/windows10"
         xmlns:uap10="http://schemas.microsoft.com/appx/manifest/uap/windows10/10"
         xmlns:rescap="http://schemas.microsoft.com/appx/manifest/foundation/windows10/restrictedcapabilities"
         IgnorableNamespaces="uap uap10 desktop rescap">
  <Identity Name="{name}"
            Publisher="{publisher}"
            Version="{version}"
            ProcessorArchitecture="{arch}" />
  <Properties>
    <DisplayName>{display_name}</DisplayName>
    <PublisherDisplayName>{publisher_display_name}</PublisherDisplayName>
    <Logo>Assets\\StoreLogo.png</Logo>
  </Properties>
  <Dependencies>
    <TargetDeviceFamily Name="Windows.Desktop" MinVersion="{min_version}" MaxVersionTested="{max_version_tested}" />
  </Dependencies>
  <Resources>
    <!-- MS-06ab: concrete BCP-47 tags — the VS source-manifest token is
         never expanded in a direct makeappx build (rejected at
         registration, MS-06z run 50653135133). First entry = package
         default; app default is Dutch (nl). -->
    <Resource Language="nl-NL" />
    <Resource Language="en-US" />
  </Resources>
  <Applications>
    <Application Id="{app_id}" Executable="{executable}" EntryPoint="Windows.FullTrustApplication">
      <uap:VisualElements DisplayName="{display_name}"
                          Description="{description}"
                          Square150x150Logo="Assets\\Square150x150Logo.png"
                          Square44x44Logo="Assets\\Square44x44Logo.png"
                          BackgroundColor="transparent" />
      <Extensions>
        <desktop:Extension Category="windows.startupTask" Executable="{executable}" EntryPoint="Windows.FullTrustApplication">
          <desktop:StartupTask TaskId="{startup_task_id}" Enabled="false" DisplayName="{display_name}" />
        </desktop:Extension>
      </Extensions>
    </Application>
  </Applications>
  <Capabilities>
    <rescap:Capability Name="runFullTrust" />
    <Capability Name="internetClient" />
    <Capability Name="internetClientServer" />
    <Capability Name="privateNetworkClientServer" />
  </Capabilities>
</Package>
"""

ARCH_MAP = {"x64": "x64", "arm64": "arm64", "x86": "x86"}
SUPPORTED_ARCHS = frozenset(ARCH_MAP)


class ManifestConfigError(ValueError):
    """Raised when required manifest configuration is missing or invalid."""


@dataclass(frozen=True)
class ManifestSpec:
    """Validated inputs for AppxManifest generation."""

    name: str = "MarwanaOS"
    publisher: str = ""  # REQUIRED — official CN=... from Partner Center
    version: str = ""  # Appx 4-part, e.g. "1.0.0.0"
    arch: str = "x64"
    display_name: str = "MarwanaOS"
    publisher_display_name: str = ""
    description: str = "MarwanaOS desktop environment."
    app_id: str = "MarwanaOS"
    executable: str = "MarwanaOS.exe"
    startup_task_id: str = "MarwanaOSStartup"
    min_version: str = "10.0.17763.0"
    max_version_tested: str = "10.0.26300.0"
    asset_dir: str = "Assets"
    identity_blockers: tuple[str, ...] = field(default_factory=tuple)

    def __post_init__(self) -> None:
        if self.arch not in SUPPORTED_ARCHS:
            raise ManifestConfigError(f"unsupported arch: {self.arch}")
        if not re.fullmatch(r"\d+\.\d+\.\d+\.\d+", self.version or ""):
            raise ManifestConfigError(
                f"Appx version must be 4-part numeric, got {self.version!r}")
        if not self.publisher.strip():
            object.__setattr__(
                self, "identity_blockers",
                self.identity_blockers + ("MSIX-PUBLISHER-MISSING",))
        if not self.publisher_display_name.strip():
            object.__setattr__(
                self, "identity_blockers",
                self.identity_blockers + ("MSIX-PUBLISHER-DISPLAY-NAME-MISSING",))


def msix_version(semver: str) -> str:
    """Map a semver string to an Appx 4-part version.

    ``1.0.0-beta.5`` -> ``1.0.0.5``; ``1.0.0`` -> ``1.0.0.0``;
    ``1.2.3-rc.2`` -> ``1.2.3.2``. Non-numeric prerelease suffix -> 1.
    """
    core, _, pre = semver.partition("-")
    parts = core.split(".")
    parts = (parts + ["0", "0", "0"])[:3]
    rev = 0
    if pre:
        m = re.search(r"(\d+)", pre)
        rev = int(m.group(1)) if m else 1
    return f"{parts[0]}.{parts[1]}.{parts[2]}.{rev}"


def render_manifest(spec: ManifestSpec) -> str:
    """Render AppxManifest.xml. Raises ManifestConfigError if identity is
    incomplete (caller may check spec.identity_blockers first)."""
    if spec.identity_blockers:
        raise ManifestConfigError(
            "identity incomplete: " + ", ".join(spec.identity_blockers))
    return MANIFEST_TEMPLATE.format(
        name=spec.name,
        publisher=spec.publisher,
        version=spec.version,
        arch=ARCH_MAP[spec.arch],
        display_name=spec.display_name,
        publisher_display_name=spec.publisher_display_name,
        description=spec.description,
        app_id=spec.app_id,
        executable=spec.executable,
        startup_task_id=spec.startup_task_id,
        min_version=spec.min_version,
        max_version_tested=spec.max_version_tested,
    )


def spec_from_config(config: dict, version: str, arch: str = "x64") -> ManifestSpec:
    """Build a ManifestSpec from release-config ``store`` section + semver.

    Publisher and publisher display name come from
    ``store.publisher_cn`` / ``store.publisher_display_name`` (env
    ``MARWANAOS_MSIX_PUBLISHER`` overrides the CN). Missing values produce
    identity blockers, never placeholders.
    """
    import os

    store = (config or {}).get("store") or {}
    publisher = os.environ.get("MARWANAOS_MSIX_PUBLISHER",
                               str(store.get("publisher_cn", "") or ""))
    publisher_display_name = os.environ.get(
        "MARWANAOS_MSIX_PUBLISHER_DISPLAY_NAME",
        str(store.get("publisher_display_name", "") or ""))
    return ManifestSpec(
        name=str(store.get("package_name", "MarwanaOS") or "MarwanaOS"),
        publisher=publisher.strip(),
        version=msix_version(version),
        arch=arch,
        display_name=str(store.get("display_name", "MarwanaOS") or "MarwanaOS"),
        publisher_display_name=publisher_display_name,
        description=str(store.get("description",
                                  "MarwanaOS desktop environment.") or ""),
        min_version=str(store.get("min_os_version", "10.0.17763.0") or "10.0.17763.0"),
        max_version_tested=str(store.get("max_os_tested", "10.0.26300.0") or "10.0.26300.0"),
    )


def validate_manifest_file(manifest_path: str | Path) -> list[dict]:
    """Run the static manifest gate against a written AppxManifest.xml."""
    return [
        {"check": i.check, "severity": i.severity, "message": i.message}
        for i in check_msix_manifest(manifest_path)
    ]


def check_package_assets(package_dir: Path) -> list[str]:
    """Return names of required manifest assets missing under package_dir."""
    missing = []
    for rel in MANIFEST_REQUIRED_ASSETS:
        if not (package_dir / rel).is_file():
            missing.append(rel)
    return missing
