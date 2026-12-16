"""Artifact validation engine for MarwanaOS Release Management (Phase R1).

Validates release inputs *before* anything can be published: required
files, PE architecture, ZIP package safety (reusing ``updater.package``),
installer sanity, hashes, version consistency and release notes.

Everything returns structured :class:`CheckResult` objects so a future UI
or orchestrator can render PASS/WARNING/FAIL/SKIPPED without parsing text.
"""

from __future__ import annotations

import tempfile
import zipfile
from dataclasses import dataclass, field
from pathlib import Path, PurePosixPath
from typing import Any

from core.release_config import PROJECT_ROOT
from updater.integrity import sha256_file, verify_sha256
from updater.package import PackageError, extract_package, package_version, validate_archive
from updater.update_checker import binary_architecture

STATUS_PASS = "PASS"
STATUS_WARNING = "WARNING"
STATUS_FAIL = "FAIL"
STATUS_SKIPPED = "SKIPPED"

SEVERITY_INFO = "info"
SEVERITY_WARNING = "warning"
SEVERITY_ERROR = "error"

# Top-level entries legitimately present in a release ZIP root.
EXPECTED_ZIP_TOP_LEVEL = {
    "MarwanaOS.exe",
    "MarwanaOS-Updater.exe",
    "MarwanaOS-Whiteboard.exe",
    "MarwanaOS-Geogebra.exe",
    "_internal",
    "docs",
    "LICENSE",
    "INSTALL",
    "INSTALL.md",
    "RELEASE_NOTES.md",
    "version.json",
    "SHA256SUMS.txt",
}

DEFAULT_REQUIRED_EXES = (
    "MarwanaOS.exe",
    "MarwanaOS-Updater.exe",
    # GeoGebra Studio-host (WP-REL-07): zonder deze exe valt de frozen
    # build terug op de browser-fallback en is de Studio-integratie dood.
    "MarwanaOS-Geogebra.exe",
)


@dataclass
class CheckResult:
    """One validation outcome."""

    check_id: str
    name: str
    status: str
    severity: str
    message: str
    path: str | None = None
    expected: Any = None
    actual: Any = None
    resolution: str | None = None

    @property
    def blocking(self) -> bool:
        return self.status == STATUS_FAIL

    def to_dict(self) -> dict:
        return {
            "check_id": self.check_id,
            "name": self.name,
            "status": self.status,
            "severity": self.severity,
            "message": self.message,
            "path": self.path,
            "expected": self.expected,
            "actual": self.actual,
            "resolution": self.resolution,
        }


@dataclass
class ValidationReport:
    """Collection of check results for one artifact or stage."""

    subject: str
    results: list[CheckResult] = field(default_factory=list)

    def add(self, result: CheckResult) -> CheckResult:
        self.results.append(result)
        return result

    @property
    def ok(self) -> bool:
        """True when nothing failed (warnings do not block)."""
        return not any(r.blocking for r in self.results)

    @property
    def failures(self) -> list[CheckResult]:
        return [r for r in self.results if r.status == STATUS_FAIL]

    @property
    def warnings(self) -> list[CheckResult]:
        return [r for r in self.results if r.status == STATUS_WARNING]

    def summary(self) -> dict[str, int]:
        counts = {STATUS_PASS: 0, STATUS_WARNING: 0, STATUS_FAIL: 0, STATUS_SKIPPED: 0}
        for result in self.results:
            counts[result.status] = counts.get(result.status, 0) + 1
        return counts

    def to_dict(self) -> dict:
        return {
            "subject": self.subject,
            "ok": self.ok,
            "summary": self.summary(),
            "results": [r.to_dict() for r in self.results],
        }


class ArtifactValidator:
    """Reusable, side-effect-light validator for release artifacts."""

    def __init__(
        self,
        *,
        expected_version: str | None = None,
        expected_architecture: str = "x64",
        required_executables: tuple[str, ...] = DEFAULT_REQUIRED_EXES,
    ):
        self.expected_version = expected_version
        self.expected_architecture = expected_architecture
        self.required_executables = tuple(required_executables)

    # -- helpers -----------------------------------------------------------

    @staticmethod
    def _result(
        check_id: str,
        name: str,
        status: str,
        message: str,
        *,
        severity: str | None = None,
        path: str | None = None,
        expected: Any = None,
        actual: Any = None,
        resolution: str | None = None,
    ) -> CheckResult:
        if severity is None:
            severity = {
                STATUS_PASS: SEVERITY_INFO,
                STATUS_SKIPPED: SEVERITY_INFO,
                STATUS_WARNING: SEVERITY_WARNING,
                STATUS_FAIL: SEVERITY_ERROR,
            }[status]
        return CheckResult(check_id, name, status, severity, message, path, expected, actual, resolution)

    # -- build directory -----------------------------------------------------

    def validate_build_dir(self, build_dir: str | Path, report: ValidationReport | None = None) -> ValidationReport:
        """Validate a PyInstaller output directory (e.g. ``dist\\MarwanaOS``)."""
        report = report or ValidationReport(subject=f"build:{build_dir}")
        root = Path(build_dir)

        if not root.is_dir():
            report.add(self._result(
                "build.dir_exists", "Build directory exists", STATUS_FAIL,
                f"Build directory not found: {root}", path=str(root),
                resolution="Run tools/build_release.ps1 first.",
            ))
            return report
        report.add(self._result("build.dir_exists", "Build directory exists", STATUS_PASS, str(root), path=str(root)))

        for exe_name in self.required_executables:
            self._check_executable(root / exe_name, exe_name, report)

        internal = root / "_internal"
        if internal.is_dir():
            report.add(self._result("build._internal", "_internal payload present", STATUS_PASS, str(internal), path=str(internal)))
        else:
            report.add(self._result(
                "build._internal", "_internal payload present", STATUS_FAIL,
                "Missing _internal directory — PyInstaller payload incomplete.", path=str(internal),
            ))

        # GeoGebra Studio webapp moet in de gedeelde _internal belanden —
        # apps/geogebra_window.py serve't die via GEOGEBRA_DIR.
        geo_index = internal / "geogebra" / "index.html"
        if geo_index.is_file():
            report.add(self._result(
                "build._internal_geogebra", "GeoGebra webapp payload", STATUS_PASS,
                str(geo_index), path=str(geo_index),
            ))
        else:
            report.add(self._result(
                "build._internal_geogebra", "GeoGebra webapp payload", STATUS_FAIL,
                "Missing _internal/geogebra/index.html — MarwanaOS-Geogebra.exe "
                "zou zonder webapp-datas starten.", path=str(geo_index),
                resolution="Merge dist/MarwanaOS-Geogebra/_internal into the "
                           "release bundle (tools/build_release.ps1).",
            ))

        version_json = internal / "version.json"
        if version_json.is_file():
            try:
                import json
                packaged_version = str(json.loads(version_json.read_text(encoding="utf-8")).get("version", ""))
                if self.expected_version and packaged_version != self.expected_version:
                    report.add(self._result(
                        "build.version_json", "Packaged version.json matches", STATUS_FAIL,
                        f"Packaged version '{packaged_version}' != expected '{self.expected_version}'.",
                        path=str(version_json), expected=self.expected_version, actual=packaged_version,
                        resolution="Rebuild after correcting version.json.",
                    ))
                else:
                    report.add(self._result("build.version_json", "Packaged version.json", STATUS_PASS, packaged_version, path=str(version_json)))
            except Exception as exc:
                report.add(self._result(
                    "build.version_json", "Packaged version.json readable", STATUS_FAIL,
                    f"version.json unreadable: {exc}", path=str(version_json),
                ))
        else:
            report.add(self._result(
                "build.version_json", "Packaged version.json present", STATUS_WARNING,
                "version.json not found inside _internal.", path=str(version_json),
            ))

        return report

    def _check_executable(self, exe_path: Path, display_name: str, report: ValidationReport) -> None:
        check_id = f"exe.{exe_path.name}"
        if not exe_path.is_file():
            report.add(self._result(
                check_id, f"{display_name} present", STATUS_FAIL,
                f"Required executable missing: {exe_path}", path=str(exe_path),
                resolution="Rebuild the release or restore the file.",
            ))
            return
        try:
            with exe_path.open("rb") as handle:
                handle.read(2)
        except OSError as exc:
            report.add(self._result(
                check_id, f"{display_name} readable", STATUS_FAIL,
                f"Cannot read executable: {exc}", path=str(exe_path),
            ))
            return

        arch = binary_architecture(exe_path)
        if arch is None:
            report.add(self._result(
                check_id, f"{display_name} PE architecture", STATUS_FAIL,
                "Could not determine PE architecture (missing file, non-PE content, or unsupported machine type).",
                path=str(exe_path), expected=self.expected_architecture, actual=None,
                resolution="Verify the file is a genuine built executable.",
            ))
            return
        if arch != self.expected_architecture:
            report.add(self._result(
                check_id, f"{display_name} PE architecture", STATUS_FAIL,
                f"Architecture mismatch: expected {self.expected_architecture}, got {arch}.",
                path=str(exe_path), expected=self.expected_architecture, actual=arch,
                resolution="Build for the correct architecture or fix expected_architecture.",
            ))
            return
        report.add(self._result(
            check_id, f"{display_name} PE architecture", STATUS_PASS,
            f"{exe_path.name}: {arch} executable.", path=str(exe_path),
            expected=self.expected_architecture, actual=arch,
        ))

    # -- ZIP package -----------------------------------------------------------

    def validate_zip(
        self,
        package_path: str | Path,
        *,
        expected_version: str | None = None,
        expected_sha256: str | None = None,
        report: ValidationReport | None = None,
    ) -> ValidationReport:
        """Validate a release ZIP without extracting into the repository.

        Uses ``updater.package`` security checks plus flat-root inspection,
        required-member checks and (via a temp dir) packaged version + hash.
        """
        package = Path(package_path)
        report = report or ValidationReport(subject=f"zip:{package.name}")
        expected_version = expected_version or self.expected_version

        if not package.is_file():
            report.add(self._result(
                "zip.exists", "Package file exists", STATUS_FAIL,
                f"Package not found: {package}", path=str(package),
            ))
            return report
        report.add(self._result("zip.exists", "Package file exists", STATUS_PASS, str(package), path=str(package)))

        # 1. SHA-256 (always computed; verified when expected given)
        try:
            digest = sha256_file(package)
        except OSError as exc:
            report.add(self._result("zip.sha256", "SHA-256 computable", STATUS_FAIL, f"Cannot hash package: {exc}", path=str(package)))
            digest = None
        if digest:
            if expected_sha256:
                ok = verify_sha256(package, expected_sha256)
                report.add(self._result(
                    "zip.sha256", "SHA-256 matches expected", STATUS_PASS if ok else STATUS_FAIL,
                    f"sha256={digest[:16]}…", path=str(package),
                    expected=expected_sha256, actual=digest,
                    resolution=None if ok else "Re-download or rebuild the package; hash mismatch means corruption or tampering.",
                ))
            else:
                report.add(self._result("zip.sha256", "SHA-256 computed", STATUS_PASS, f"sha256={digest[:16]}…", path=str(package), actual=digest))

        # 2. Archive safety + required root executable (updater.package)
        try:
            members = validate_archive(package)
        except PackageError as exc:
            report.add(self._result(
                "zip.safe", "Archive safety validation", STATUS_FAIL,
                str(exc), path=str(package),
                resolution="Do not publish this package; rebuild the ZIP.",
            ))
            return report
        report.add(self._result("zip.safe", "Archive safety validation", STATUS_PASS, f"{len(members)} members validated.", path=str(package)))

        # 3. Flat-root / unexpected top-level entries
        top_levels = sorted({PurePosixPath(name).parts[0] for name in members if PurePosixPath(name).parts})
        unexpected = [name for name in top_levels if name not in EXPECTED_ZIP_TOP_LEVEL]
        if unexpected:
            report.add(self._result(
                "zip.top_level", "Flat-root structure", STATUS_WARNING,
                f"Unexpected top-level archive entries: {', '.join(unexpected)}.",
                path=str(package), actual=unexpected,
                resolution="Confirm these files belong at the package root.",
            ))
        else:
            report.add(self._result("zip.top_level", "Flat-root structure", STATUS_PASS, f"Top-level: {', '.join(top_levels)}.", path=str(package)))

        # 4. Required members beyond MarwanaOS.exe
        member_set = set(members)
        for required in self.required_executables:
            if required == "MarwanaOS.exe":
                continue  # already guaranteed by validate_archive
            if required in member_set:
                report.add(self._result(f"zip.member.{required}", f"{required} in package", STATUS_PASS, required, path=str(package)))
            else:
                report.add(self._result(
                    f"zip.member.{required}", f"{required} in package", STATUS_FAIL,
                    f"Required member '{required}' missing from package root.", path=str(package),
                    resolution="Rebuild the ZIP including all release executables.",
                ))
        if not any(name.startswith("_internal/") for name in member_set):
            report.add(self._result(
                "zip._internal", "_internal payload in package", STATUS_FAIL,
                "Package contains no _internal/ payload.", path=str(package),
            ))
        else:
            report.add(self._result("zip._internal", "_internal payload in package", STATUS_PASS, "_internal/ present.", path=str(package)))
        if any(name.startswith("_internal/geogebra/") for name in member_set):
            report.add(self._result(
                "zip._internal_geogebra", "GeoGebra webapp payload in package",
                STATUS_PASS, "_internal/geogebra/ present.", path=str(package),
            ))
        else:
            report.add(self._result(
                "zip._internal_geogebra", "GeoGebra webapp payload in package",
                STATUS_FAIL,
                "Package lacks _internal/geogebra/ — GeoGebra Studio would "
                "have no webapp assets in the frozen build.", path=str(package),
                resolution="Rebuild the ZIP after merging the GeoGebra "
                           "_internal payload (tools/build_release.ps1).",
            ))

        # 5. Packaged version via safe temp extraction
        if expected_version:
            try:
                with tempfile.TemporaryDirectory(prefix="marwanaos-zipcheck-") as tmp:
                    staged = extract_package(package, Path(tmp) / "staged")
                    packaged = package_version(staged)
                if packaged is None:
                    report.add(self._result(
                        "zip.version", "Packaged version", STATUS_WARNING,
                        "No version.json found inside package.", path=str(package),
                    ))
                elif packaged != expected_version:
                    report.add(self._result(
                        "zip.version", "Packaged version matches", STATUS_FAIL,
                        f"Package version '{packaged}' != expected '{expected_version}'.",
                        path=str(package), expected=expected_version, actual=packaged,
                        resolution="Rebuild the ZIP from the correct source version.",
                    ))
                else:
                    report.add(self._result("zip.version", "Packaged version matches", STATUS_PASS, packaged, path=str(package)))
            except (PackageError, OSError) as exc:
                report.add(self._result(
                    "zip.version", "Packaged version inspectable", STATUS_WARNING,
                    f"Could not inspect packaged version: {exc}", path=str(package),
                ))

        return report

    # -- installer ---------------------------------------------------------------

    def validate_installer(
        self,
        installer_path: str | Path,
        *,
        expected_version: str | None = None,
        report: ValidationReport | None = None,
    ) -> ValidationReport:
        """Validate the Inno Setup executable independently of the app ZIP.

        The installer is NEVER treated as an updater-installable package.
        """
        installer = Path(installer_path)
        expected_version = expected_version or self.expected_version
        report = report or ValidationReport(subject=f"installer:{installer.name}")

        if not installer.is_file():
            report.add(self._result(
                "installer.exists", "Installer file exists", STATUS_FAIL,
                f"Installer not found: {installer}", path=str(installer),
                resolution="Run tools/build_installer.ps1 or restore the artifact.",
            ))
            return report
        report.add(self._result("installer.exists", "Installer file exists", STATUS_PASS, str(installer), path=str(installer)))

        if installer.suffix.lower() in {".zip", ".7z", ".tar", ".gz"}:
            report.add(self._result(
                "installer.not_package", "Installer is not an archive", STATUS_FAIL,
                f"'{installer.name}' looks like an archive, not an installer executable.",
                path=str(installer),
            ))

        name_ok = installer.name.startswith("MarwanaOS-Setup-") and installer.name.endswith(".exe")
        if name_ok:
            report.add(self._result("installer.filename", "Installer filename convention", STATUS_PASS, installer.name, path=str(installer)))
        else:
            report.add(self._result(
                "installer.filename", "Installer filename convention", STATUS_WARNING,
                f"'{installer.name}' does not match 'MarwanaOS-Setup-<version>-win-x64.exe'.",
                path=str(installer), actual=installer.name,
            ))

        if expected_version:
            if expected_version in installer.name:
                report.add(self._result("installer.version_in_name", "Version in installer filename", STATUS_PASS, expected_version, path=str(installer)))
            else:
                report.add(self._result(
                    "installer.version_in_name", "Version in installer filename", STATUS_FAIL,
                    f"Expected version '{expected_version}' not present in '{installer.name}'.",
                    path=str(installer), expected=expected_version, actual=installer.name,
                    resolution="Regenerate the installer for the correct version.",
                ))

        arch = binary_architecture(installer)
        if arch is None:
            report.add(self._result(
                "installer.arch", "Installer PE architecture", STATUS_WARNING,
                "Could not determine installer PE architecture.", path=str(installer),
            ))
        elif arch != self.expected_architecture:
            report.add(self._result(
                "installer.arch", "Installer PE architecture", STATUS_FAIL,
                f"Installer architecture {arch} != expected {self.expected_architecture}.",
                path=str(installer), expected=self.expected_architecture, actual=arch,
            ))
        else:
            report.add(self._result("installer.arch", "Installer PE architecture", STATUS_PASS, arch, path=str(installer)))

        try:
            digest = sha256_file(installer)
            report.add(self._result("installer.sha256", "Installer SHA-256", STATUS_PASS, f"sha256={digest[:16]}…", path=str(installer), actual=digest))
        except OSError as exc:
            report.add(self._result("installer.sha256", "Installer SHA-256", STATUS_FAIL, f"Cannot hash installer: {exc}", path=str(installer)))

        return report

    # -- release notes -----------------------------------------------------------

    def validate_release_notes(
        self,
        notes_path: str | Path,
        *,
        expected_version: str | None = None,
        report: ValidationReport | None = None,
    ) -> ValidationReport:
        """Validate release notes exist, are readable, non-empty, on-version."""
        notes = Path(notes_path)
        expected_version = expected_version or self.expected_version
        report = report or ValidationReport(subject=f"notes:{notes.name}")

        resolved = notes if notes.is_absolute() else PROJECT_ROOT / notes
        if not resolved.is_file():
            report.add(self._result(
                "notes.exists", "Release notes file exists", STATUS_FAIL,
                f"Release notes not found: {resolved}", path=str(resolved),
                resolution="Create or fix release_notes_path in the release configuration.",
            ))
            return report

        try:
            text = resolved.read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError) as exc:
            report.add(self._result(
                "notes.readable", "Release notes readable", STATUS_FAIL,
                f"Cannot read release notes: {exc}", path=str(resolved),
            ))
            return report
        report.add(self._result("notes.readable", "Release notes readable", STATUS_PASS, str(resolved), path=str(resolved)))

        if not text.strip():
            report.add(self._result(
                "notes.non_empty", "Release notes non-empty", STATUS_FAIL,
                "Release notes file is empty.", path=str(resolved),
            ))
        else:
            report.add(self._result("notes.non_empty", "Release notes non-empty", STATUS_PASS, f"{len(text)} chars.", path=str(resolved)))

        if expected_version:
            if expected_version in text:
                report.add(self._result("notes.version", "Version mentioned in notes", STATUS_PASS, expected_version, path=str(resolved)))
            else:
                report.add(self._result(
                    "notes.version", "Version mentioned in notes", STATUS_WARNING,
                    f"Version '{expected_version}' does not appear in release notes.",
                    path=str(resolved), expected=expected_version,
                    resolution="Confirm the notes describe this release; users see this text in the updater.",
                ))

        return report

    # -- version consistency -----------------------------------------------------

    def validate_version_consistency(
        self,
        sources: dict[str, str | None],
        *,
        report: ValidationReport | None = None,
    ) -> ValidationReport:
        """Compare version strings from independent sources.

        ``sources`` maps a human label (e.g. ``version.json``, ``release_config``,
        ``zip_package``, ``manifest``, ``git_tag``) to a version string or None.
        Git-tag values may carry a leading ``v`` — it is normalized away.
        """
        report = report or ValidationReport(subject="version-consistency")
        normalized: dict[str, str] = {}
        seen: set[str] = set()

        for label, raw in sources.items():
            if raw is None or not str(raw).strip():
                report.add(self._result(
                    f"version.{label}", f"{label} version", STATUS_SKIPPED,
                    "Source unavailable.", expected=None, actual=None,
                ))
                continue
            value = str(raw).strip()
            if value.lower().startswith("v") and len(value) > 1:
                value = value[1:]
            normalized[label] = value
            seen.add(value)

        reference = self.expected_version or (sorted(seen)[0] if seen else None)
        for label, value in normalized.items():
            if reference and value != reference:
                report.add(self._result(
                    f"version.{label}", f"{label} matches reference", STATUS_FAIL,
                    f"{label} reports '{value}' but reference is '{reference}'.",
                    expected=reference, actual=value,
                    resolution="Align all version sources before publishing.",
                ))
            else:
                report.add(self._result(
                    f"version.{label}", f"{label} version", STATUS_PASS, value,
                    expected=reference, actual=value,
                ))

        if len(seen) > 1:
            report.add(self._result(
                "version.consistent", "All versions identical", STATUS_FAIL,
                f"Version sources disagree: {sorted(seen)}.",
                resolution="Fix version drift (version.json, .iss, manifest, tag) before release.",
            ))
        elif seen:
            report.add(self._result("version.consistent", "All versions identical", STATUS_PASS, sorted(seen)[0]))

        return report

    # -- manifest ----------------------------------------------------------------

    def validate_manifest_dict(
        self,
        manifest: dict[str, Any],
        *,
        require_signature: bool = False,
        public_key_hex: str | None = None,
        report: ValidationReport | None = None,
    ) -> ValidationReport:
        """Validate a manifest dict through the strict updater schema.

        ``require_signature=False`` is for pre-sign validation; post-sign
        checks should pass True (or rely on the default official key when
        ``public_key_hex`` is omitted and signature required).
        """
        from updater.manifest import ReleaseManifest, ManifestError
        from updater.integrity import OFFICIAL_RELEASE_PUBLIC_KEY

        report = report or ValidationReport(subject="manifest")
        try:
            parsed = ReleaseManifest.from_dict(
                manifest,
                require_signature=require_signature,
                public_key_hex=public_key_hex or OFFICIAL_RELEASE_PUBLIC_KEY,
            )
        except ManifestError as exc:
            report.add(self._result(
                "manifest.schema", "Manifest schema + signature", STATUS_FAIL,
                str(exc), expected="valid signed manifest",
                resolution="Fix the manifest or re-sign it; do not publish invalid metadata.",
            ))
            return report

        report.add(self._result("manifest.schema", "Manifest schema + signature", STATUS_PASS, f"version={parsed.version} channel={parsed.channel}", actual=parsed.version))

        if self.expected_version and parsed.version != self.expected_version:
            report.add(self._result(
                "manifest.version", "Manifest version matches", STATUS_FAIL,
                f"Manifest version '{parsed.version}' != expected '{self.expected_version}'.",
                expected=self.expected_version, actual=parsed.version,
            ))

        return report
