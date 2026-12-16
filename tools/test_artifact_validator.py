"""Tests for core.artifact_validator — release artifact validation."""

import json
import struct
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

from core.artifact_validator import (
    ArtifactValidator,
    STATUS_FAIL,
    STATUS_PASS,
    STATUS_SKIPPED,
    STATUS_WARNING,
    ValidationReport,
)

MACHINE_X64 = 0x8664
MACHINE_ARM64 = 0xAA64


def write_fake_pe(path: Path, machine: int = MACHINE_X64) -> None:
    """Write a minimal file with a valid PE header for binary_architecture()."""
    data = bytearray(0x100)
    data[0:2] = b"MZ"
    struct.pack_into("<I", data, 0x3C, 0x40)  # e_lfanew
    data[0x40:0x44] = b"PE\0\0"
    struct.pack_into("<H", data, 0x44, machine)
    path.write_bytes(bytes(data))


def make_build_dir(root: Path, arch: int = MACHINE_X64, with_internal: bool = True,
                   with_geogebra: bool = True) -> Path:
    build = root / "dist" / "MarwanaOS"
    build.mkdir(parents=True)
    write_fake_pe(build / "MarwanaOS.exe", arch)
    write_fake_pe(build / "MarwanaOS-Updater.exe", arch)
    if with_geogebra:
        write_fake_pe(build / "MarwanaOS-Geogebra.exe", arch)
    if with_internal:
        internal = build / "_internal"
        internal.mkdir()
        (internal / "version.json").write_text(json.dumps({"version": "1.0.0-beta.6"}), encoding="utf-8")
        if with_geogebra:
            geo = internal / "geogebra"
            geo.mkdir()
            (geo / "index.html").write_text("<html></html>", encoding="utf-8")
    return build


def make_zip(path: Path, version: str = "1.0.0-beta.6", arch: int = MACHINE_X64,
             include_updater: bool = True, include_geogebra: bool = True,
             wrapper: str | None = None) -> Path:
    """Create a minimal valid release ZIP fixture."""
    prefix = f"{wrapper}/" if wrapper else ""
    with zipfile.ZipFile(path, "w") as zf:
        data = bytearray(0x100)
        data[0:2] = b"MZ"
        struct.pack_into("<I", data, 0x3C, 0x40)
        data[0x40:0x44] = b"PE\0\0"
        struct.pack_into("<H", data, 0x44, arch)
        zf.writestr(f"{prefix}MarwanaOS.exe", bytes(data))
        if include_updater:
            zf.writestr(f"{prefix}MarwanaOS-Updater.exe", bytes(data))
        if include_geogebra:
            zf.writestr(f"{prefix}MarwanaOS-Geogebra.exe", bytes(data))
            zf.writestr(f"{prefix}_internal/geogebra/index.html", "<html></html>")
        zf.writestr(f"{prefix}_internal/version.json", json.dumps({"version": version}))
        zf.writestr(f"{prefix}RELEASE_NOTES.md", f"# MarwanaOS {version} Release Notes\n\nNotes.")
    return path


class TestBuildDirValidation(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name)

    def tearDown(self):
        self._tmp.cleanup()

    def test_valid_build_dir(self):
        build = make_build_dir(self.root)
        report = ArtifactValidator(expected_version="1.0.0-beta.6").validate_build_dir(build)
        self.assertTrue(report.ok, [r.to_dict() for r in report.failures])
        self.assertEqual(report.failures, [])

    def test_missing_dir_fails(self):
        report = ArtifactValidator().validate_build_dir(self.root / "nope")
        self.assertFalse(report.ok)

    def test_missing_exe_fails(self):
        build = make_build_dir(self.root)
        (build / "MarwanaOS-Updater.exe").unlink()
        report = ArtifactValidator().validate_build_dir(build)
        self.assertFalse(report.ok)
        self.assertTrue(any("MarwanaOS-Updater.exe" in r.message for r in report.failures))

    def test_wrong_arch_fails(self):
        build = make_build_dir(self.root, arch=MACHINE_ARM64)
        report = ArtifactValidator(expected_architecture="x64").validate_build_dir(build)
        self.assertFalse(report.ok)
        self.assertTrue(any("Architecture mismatch" in r.message for r in report.failures))

    def test_non_pe_exe_fails_arch(self):
        build = make_build_dir(self.root)
        (build / "MarwanaOS.exe").write_bytes(b"just text, not a PE")
        report = ArtifactValidator().validate_build_dir(build)
        self.assertFalse(report.ok)

    def test_version_json_mismatch_fails(self):
        build = make_build_dir(self.root)
        (build / "_internal" / "version.json").write_text(json.dumps({"version": "9.9.9"}))
        report = ArtifactValidator(expected_version="1.0.0-beta.6").validate_build_dir(build)
        self.assertFalse(report.ok)
        self.assertTrue(any(r.check_id == "build.version_json" for r in report.failures))

    def test_missing_internal_fails(self):
        build = make_build_dir(self.root, with_internal=False)
        report = ArtifactValidator().validate_build_dir(build)
        self.assertFalse(report.ok)
        self.assertTrue(any(r.check_id == "build._internal" for r in report.failures))

    def test_missing_geogebra_exe_fails(self):
        build = make_build_dir(self.root, with_geogebra=False)
        report = ArtifactValidator().validate_build_dir(build)
        self.assertFalse(report.ok)
        self.assertTrue(any("MarwanaOS-Geogebra.exe" in r.message for r in report.failures))

    def test_missing_geogebra_webapp_payload_fails(self):
        # exe aanwezig maar _internal/geogebra ontbreekt — de Studio-host
        # zou zonder webapp-datas starten.
        build = make_build_dir(self.root, with_geogebra=False)
        write_fake_pe(build / "MarwanaOS-Geogebra.exe")
        report = ArtifactValidator().validate_build_dir(build)
        self.assertFalse(report.ok)
        self.assertTrue(any(r.check_id == "build._internal_geogebra"
                            for r in report.failures))


class TestZipValidation(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name)

    def tearDown(self):
        self._tmp.cleanup()

    def test_valid_zip(self):
        package = make_zip(self.root / "MarwanaOS-1.0.0-beta.6-win-x64.zip")
        report = ArtifactValidator(expected_version="1.0.0-beta.6").validate_zip(package)
        self.assertTrue(report.ok, [r.to_dict() for r in report.failures])
        self.assertTrue(any(r.check_id == "zip.sha256" and r.status == STATUS_PASS for r in report.results))

    def test_missing_zip_fails(self):
        report = ArtifactValidator().validate_zip(self.root / "nope.zip")
        self.assertFalse(report.ok)

    def test_invalid_zip_fails(self):
        bad = self.root / "bad.zip"
        bad.write_bytes(b"this is not a zip")
        report = ArtifactValidator().validate_zip(bad)
        self.assertFalse(report.ok)
        self.assertTrue(any(r.check_id == "zip.safe" for r in report.failures))

    def test_zip_without_root_exe_fails(self):
        package = self.root / "empty.zip"
        with zipfile.ZipFile(package, "w") as zf:
            zf.writestr("readme.txt", "hi")
        report = ArtifactValidator().validate_zip(package)
        self.assertFalse(report.ok)

    def test_zip_missing_updater_warns_or_fails(self):
        package = make_zip(self.root / "no-updater.zip", include_updater=False)
        report = ArtifactValidator().validate_zip(package)
        self.assertFalse(report.ok)  # required executable missing = FAIL
        self.assertTrue(any("MarwanaOS-Updater.exe" in r.message for r in report.failures))

    def test_zip_missing_geogebra_exe_fails(self):
        package = make_zip(self.root / "no-geo.zip", include_geogebra=False)
        report = ArtifactValidator().validate_zip(package)
        self.assertFalse(report.ok)
        self.assertTrue(any("MarwanaOS-Geogebra.exe" in r.message for r in report.failures))

    def test_zip_missing_geogebra_payload_fails(self):
        # exe in de ZIP maar zonder _internal/geogebra/-assets.
        package = self.root / "geo-no-payload.zip"
        with zipfile.ZipFile(package, "w") as zf:
            data = bytearray(0x100)
            data[0:2] = b"MZ"
            struct.pack_into("<I", data, 0x3C, 0x40)
            data[0x40:0x44] = b"PE\0\0"
            struct.pack_into("<H", data, 0x44, MACHINE_X64)
            zf.writestr("MarwanaOS.exe", bytes(data))
            zf.writestr("MarwanaOS-Updater.exe", bytes(data))
            zf.writestr("MarwanaOS-Geogebra.exe", bytes(data))
            zf.writestr("_internal/version.json", json.dumps({"version": "1.0.0-beta.6"}))
        report = ArtifactValidator().validate_zip(package)
        self.assertFalse(report.ok)
        self.assertTrue(any(r.check_id == "zip._internal_geogebra"
                            for r in report.failures))

    def test_zip_version_mismatch_fails(self):
        package = make_zip(self.root / "wrongver.zip", version="1.0.0-beta.5")
        report = ArtifactValidator(expected_version="1.0.0-beta.6").validate_zip(package)
        self.assertFalse(report.ok)
        self.assertTrue(any(r.check_id == "zip.version" for r in report.failures))

    def test_zip_sha256_mismatch_fails(self):
        package = make_zip(self.root / "pkg.zip")
        report = ArtifactValidator().validate_zip(package, expected_sha256="0" * 64)
        self.assertFalse(report.ok)
        self.assertTrue(any(r.check_id == "zip.sha256" and r.status == STATUS_FAIL for r in report.results))

    def test_zip_sha256_match_passes(self):
        from updater.integrity import sha256_file
        package = make_zip(self.root / "pkg.zip")
        digest = sha256_file(package)
        report = ArtifactValidator().validate_zip(package, expected_sha256=digest)
        self.assertTrue(report.ok)

    def test_zip_unsafe_member_rejected(self):
        package = self.root / "evil.zip"
        with zipfile.ZipFile(package, "w") as zf:
            zf.writestr("MarwanaOS.exe", b"MZ")
            zf.writestr("../escape.txt", "pwned")
        report = ArtifactValidator().validate_zip(package)
        self.assertFalse(report.ok)
        self.assertTrue(any(r.check_id == "zip.safe" for r in report.failures))

    def test_zip_wrapper_dir_warns_flat_root(self):
        package = make_zip(self.root / "wrapped.zip", wrapper="MarwanaOS-1.0.0-beta.6")
        report = ArtifactValidator().validate_zip(package)
        # wrapper means MarwanaOS.exe is NOT at root -> validate_archive fails
        self.assertFalse(report.ok)


class TestInstallerValidation(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name)

    def tearDown(self):
        self._tmp.cleanup()

    def _installer(self, name="MarwanaOS-Setup-1.0.0-beta.6-win-x64.exe", arch=MACHINE_X64):
        path = self.root / name
        write_fake_pe(path, arch)
        # append some payload so it isn't just the tiny PE stub
        with path.open("ab") as handle:
            handle.write(b"\0" * 4096)
        return path

    def test_valid_installer(self):
        installer = self._installer()
        report = ArtifactValidator(expected_version="1.0.0-beta.6").validate_installer(installer)
        self.assertTrue(report.ok, [r.to_dict() for r in report.failures])

    def test_missing_installer_fails(self):
        report = ArtifactValidator().validate_installer(self.root / "none.exe")
        self.assertFalse(report.ok)

    def test_wrong_version_in_name_fails(self):
        installer = self._installer(name="MarwanaOS-Setup-1.0.0-beta.5-win-x64.exe")
        report = ArtifactValidator(expected_version="1.0.0-beta.6").validate_installer(installer)
        self.assertFalse(report.ok)
        self.assertTrue(any(r.check_id == "installer.version_in_name" for r in report.failures))

    def test_zip_named_installer_fails(self):
        installer = self.root / "MarwanaOS-Setup-1.0.0-beta.6-win-x64.zip"
        installer.write_bytes(b"PK\x03\x04fake")
        report = ArtifactValidator().validate_installer(installer)
        self.assertFalse(report.ok)
        self.assertTrue(any(r.check_id == "installer.not_package" for r in report.failures))

    def test_installer_never_treated_as_app_package(self):
        # An installer must not pass ZIP-package validation as an app asset.
        installer = self._installer()
        zip_report = ArtifactValidator().validate_zip(installer)
        self.assertFalse(zip_report.ok)


class TestNotesAndConsistency(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name)

    def tearDown(self):
        self._tmp.cleanup()

    def test_valid_notes(self):
        notes = self.root / "RELEASE_NOTES.md"
        notes.write_text("# MarwanaOS 1.0.0-beta.6 Release Notes\n\n- fix\n", encoding="utf-8")
        report = ArtifactValidator(expected_version="1.0.0-beta.6").validate_release_notes(notes)
        self.assertTrue(report.ok)

    def test_missing_notes_fails(self):
        report = ArtifactValidator().validate_release_notes(self.root / "none.md")
        self.assertFalse(report.ok)

    def test_empty_notes_fails(self):
        notes = self.root / "empty.md"
        notes.write_text("   \n", encoding="utf-8")
        report = ArtifactValidator().validate_release_notes(notes)
        self.assertFalse(report.ok)

    def test_version_absent_warns(self):
        notes = self.root / "notes.md"
        notes.write_text("Some notes without a version.\n", encoding="utf-8")
        report = ArtifactValidator(expected_version="1.0.0-beta.6").validate_release_notes(notes)
        self.assertTrue(report.ok)  # warning, not failure
        self.assertTrue(any(r.status == STATUS_WARNING for r in report.results))

    def test_version_consistency_match(self):
        report = ArtifactValidator(expected_version="1.0.0-beta.6").validate_version_consistency({
            "version.json": "1.0.0-beta.6",
            "git_tag": "v1.0.0-beta.6",
            "manifest": "1.0.0-beta.6",
        })
        self.assertTrue(report.ok)

    def test_version_consistency_mismatch(self):
        report = ArtifactValidator(expected_version="1.0.0-beta.6").validate_version_consistency({
            "version.json": "1.0.0-beta.6",
            "manifest": "1.0.0-beta.5",
        })
        self.assertFalse(report.ok)
        self.assertTrue(any(r.check_id == "version.consistent" for r in report.failures))

    def test_version_consistency_missing_source_skipped(self):
        report = ArtifactValidator(expected_version="1.0.0-beta.6").validate_version_consistency({
            "version.json": "1.0.0-beta.6",
            "installer": None,
        })
        self.assertTrue(report.ok)
        self.assertTrue(any(r.status == STATUS_SKIPPED for r in report.results))


class TestReportModel(unittest.TestCase):
    def test_report_ok_and_summary(self):
        report = ValidationReport(subject="x")
        report.add(ArtifactValidator._result("a", "A", STATUS_PASS, "ok"))
        report.add(ArtifactValidator._result("b", "B", STATUS_WARNING, "careful"))
        self.assertTrue(report.ok)
        self.assertEqual(report.summary()[STATUS_WARNING], 1)
        report.add(ArtifactValidator._result("c", "C", STATUS_FAIL, "bad"))
        self.assertFalse(report.ok)
        self.assertEqual(len(report.failures), 1)

    def test_to_dict_serializable(self):
        report = ValidationReport(subject="x")
        report.add(ArtifactValidator._result("a", "A", STATUS_PASS, "ok", actual=123))
        data = report.to_dict()
        self.assertTrue(data["ok"])
        json.dumps(data)  # must be JSON-serializable


if __name__ == "__main__":
    unittest.main()
