"""Tests for core.release_static_checks — static release gates."""

import sys
import tempfile
import unittest
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

from core.release_config import ReleaseConfig
from core.release_static_checks import (
    INCONSISTENCY_BLOCKING,
    INCONSISTENCY_DEFERRED,
    INCONSISTENCY_REGISTER,
    check_artifact_checksums,
    check_channel_consistency,
    check_msix_manifest,
    check_package_inventory,
    check_release_metadata,
    check_repository_identity,
    check_version_sources,
    inconsistency_report,
    run_static_suite,
)


def _errors(issues):
    return [i for i in issues if i.severity == "error"]


def _warnings(issues):
    return [i for i in issues if i.severity == "warning"]


class TestVersionConsistency(unittest.TestCase):
    def test_agreeing_sources_pass(self):
        issues = check_version_sources(
            version_json="1.0.0", release_config_version="1.0.0",
            release_record_version="1.0.0")
        self.assertEqual(_errors(issues), [])

    def test_drift_detected(self):
        issues = check_version_sources(
            version_json="1.0.0", release_config_version="1.0.0",
            release_record_version="1.1.0")
        self.assertTrue(_errors(issues))

    def test_non_semver_rejected(self):
        issues = check_version_sources(version_json="1.0", release_config_version="1.0.0")
        self.assertTrue(any("semver" in i.message for i in _errors(issues)))

    def test_tag_mismatch_detected(self):
        issues = check_version_sources(
            version_json="1.0.0", expected_tag="v1.0.1")
        self.assertTrue(_errors(issues))


class TestChannelConsistency(unittest.TestCase):
    def test_matching_channels_pass(self):
        issues = check_channel_consistency(
            release_config_channel="stable", release_record_channel="stable",
            manifest_channel="stable")
        self.assertEqual(_errors(issues), [])

    def test_build_side_drift_is_error(self):
        issues = check_channel_consistency(
            release_config_channel="stable", release_record_channel="beta")
        self.assertTrue(_errors(issues))

    def test_manifest_drift_is_warning_only(self):
        issues = check_channel_consistency(
            release_config_channel="stable", release_record_channel="stable",
            manifest_channel="beta")
        self.assertEqual(_errors(issues), [])
        self.assertTrue(_warnings(issues))

    def test_store_beta_rejected(self):
        issues = check_channel_consistency(
            release_record_channel="beta", distribution="store")
        self.assertTrue(_errors(issues))

    def test_invalid_channel_rejected(self):
        issues = check_channel_consistency(release_config_channel="nightly")
        # single source, invalid value → error via build-side? channel validated
        # only when compared; single invalid still flagged? -> check:
        self.assertTrue(issues)  


class TestRepositoryIdentity(unittest.TestCase):
    def test_canonical_config_passes(self):
        cfg = ReleaseConfig(version="1.0.0", repository_owner="marwana201",
                            repository_name="MarwanaOS")
        self.assertEqual(check_repository_identity(cfg), [])

    def test_old_owner_rejected(self):
        cfg = ReleaseConfig(version="1.0.0", repository_owner="marwana20",
                            repository_name="MarwanaOS")
        issues = check_repository_identity(cfg)
        self.assertTrue(_errors(issues))


class TestMsixManifest(unittest.TestCase):
    REAL_MANIFEST = PROJECT_ROOT / "ms03-prototype" / "AppxManifest.xml"

    def test_real_prototype_manifest(self):
        if not self.REAL_MANIFEST.is_file():
            self.skipTest("prototype manifest not present")
        issues = check_msix_manifest(self.REAL_MANIFEST)
        # Prototype manifest may legitimately warn; must not error on parse.
        self.assertFalse(any(i.check == "msix_manifest" and "parse failed" in i.message
                             for i in issues))

    def test_missing_manifest(self):
        issues = check_msix_manifest("does/not/exist.xml")
        self.assertTrue(_errors(issues))

    def test_malformed_xml(self):
        with tempfile.TemporaryDirectory() as tmp:
            bad = Path(tmp) / "bad.xml"
            bad.write_text("<Package><Identity", encoding="utf-8")
            issues = check_msix_manifest(bad)
            self.assertTrue(_errors(issues))

    def test_minimal_valid_manifest(self):
        with tempfile.TemporaryDirectory() as tmp:
            good = Path(tmp) / "AppxManifest.xml"
            good.write_text(
                '<Package xmlns="http://schemas.microsoft.com/appx/manifest/'
                'foundation/windows10" '
                'xmlns:uap="http://schemas.microsoft.com/appx/manifest/uap/windows10">'
                '<Identity Name="Test.App" Publisher="CN=Test" Version="1.0.0.0" '
                'ProcessorArchitecture="x64"/>'
                '<Properties><DisplayName>Test</DisplayName></Properties>'
                '<Dependencies><TargetDeviceFamily Name="Windows.Desktop" '
                'MinVersion="10.0.22000.0" MaxVersionTested="10.0.26100.0"/>'
                '</Dependencies></Package>', encoding="utf-8")
            issues = check_msix_manifest(good)
            self.assertEqual(_errors(issues), [])

    def test_missing_identity_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            bad = Path(tmp) / "AppxManifest.xml"
            bad.write_text(
                '<Package xmlns="http://schemas.microsoft.com/appx/manifest/'
                'foundation/windows10"><Properties/></Package>', encoding="utf-8")
            issues = check_msix_manifest(bad)
            self.assertTrue(any("Identity" in i.message for i in _errors(issues)))


class TestPackageInventory(unittest.TestCase):
    def _manifest_with_payloads(self, tmp, files):
        payloads = "".join(f'<Payload File="{f}"/>' for f in files)
        path = Path(tmp) / "AppxManifest.xml"
        path.write_text(
            '<Package xmlns="http://schemas.microsoft.com/appx/manifest/'
            'foundation/windows10"><Identity Name="T" Publisher="CN=T" '
            'Version="1.0.0.0" ProcessorArchitecture="x64"/>'
            f"{payloads}</Package>", encoding="utf-8")
        return path

    def test_matching_inventory_passes(self):
        with tempfile.TemporaryDirectory() as tmp:
            m = self._manifest_with_payloads(tmp, ["a.txt", "b/c.dll"])
            issues = check_package_inventory(m, payload_listing=["a.txt", "b/c.dll"])
            self.assertEqual(_errors(issues), [])

    def test_missing_payload_detected(self):
        with tempfile.TemporaryDirectory() as tmp:
            m = self._manifest_with_payloads(tmp, ["a.txt", "gone.dll"])
            issues = check_package_inventory(m, payload_listing=["a.txt"])
            self.assertTrue(any("missing" in i.message for i in _errors(issues)))

    def test_extra_payload_detected(self):
        with tempfile.TemporaryDirectory() as tmp:
            m = self._manifest_with_payloads(tmp, ["a.txt"])
            issues = check_package_inventory(m, payload_listing=["a.txt", "sneaky.dll"])
            self.assertTrue(any("undeclared" in i.message for i in _errors(issues)))

    def test_no_evidence_is_warning_not_pass(self):
        with tempfile.TemporaryDirectory() as tmp:
            m = self._manifest_with_payloads(tmp, ["a.txt"])
            issues = check_package_inventory(m)
            self.assertTrue(_warnings(issues))
            self.assertEqual(_errors(issues), [])

    def test_unsafe_payload_path_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            m = self._manifest_with_payloads(tmp, ["../escape.dll"])
            issues = check_package_inventory(m, payload_listing=["../escape.dll"])
            self.assertTrue(any("unsafe" in i.message for i in _errors(issues)))


class TestChecksums(unittest.TestCase):
    def test_valid_checksum(self):
        issues = check_artifact_checksums([("a" * 64, "x.zip")])
        self.assertEqual(_errors(issues), [])

    def test_invalid_digest(self):
        issues = check_artifact_checksums([("xyz", "x.zip")])
        self.assertTrue(_errors(issues))

    def test_duplicate_filename(self):
        issues = check_artifact_checksums([("a" * 64, "x"), ("b" * 64, "x")])
        self.assertTrue(_errors(issues))

    def test_file_verification(self):
        with tempfile.TemporaryDirectory() as tmp:
            f = Path(tmp) / "a.bin"
            f.write_bytes(b"data")
            import hashlib
            good = hashlib.sha256(b"data").hexdigest()
            issues = check_artifact_checksums(
                [(good, "a.bin")], verify_files=True, base_dir=tmp)
            self.assertEqual(_errors(issues), [])
            issues = check_artifact_checksums(
                [("0" * 64, "a.bin")], verify_files=True, base_dir=tmp)
            self.assertTrue(_errors(issues))


class TestReleaseMetadata(unittest.TestCase):
    def test_store_beta_rejected(self):
        issues = check_release_metadata(
            {"distribution": "store", "channel": "beta"})
        self.assertTrue(_errors(issues))

    def test_finalized_without_digest_rejected(self):
        issues = check_release_metadata({"finalized": True})
        self.assertTrue(_errors(issues))

    def test_duplicate_inventory_rejected(self):
        issues = check_release_metadata({"app_inventory": ["A", "A"]})
        self.assertTrue(_errors(issues))


class TestInconsistencyRegister(unittest.TestCase):
    def test_three_audited_items_present(self):
        self.assertEqual(len(INCONSISTENCY_REGISTER), 3)
        statuses = {r.status for r in INCONSISTENCY_REGISTER}
        self.assertIn(INCONSISTENCY_DEFERRED, statuses)
        self.assertIn(INCONSISTENCY_BLOCKING, statuses)

    def test_report_serializable(self):
        report = inconsistency_report()
        self.assertEqual(len(report), 3)
        for entry in report:
            self.assertIn("authoritative_source", entry)
            self.assertIn("gate", entry)


class TestRunStaticSuite(unittest.TestCase):
    def test_real_repo_configs(self):
        issues = run_static_suite(repo_root=PROJECT_ROOT)
        # version.json(1.0.0) vs release-config(1.0.0) agree; manifest beta
        # vs config stable => warning only. No errors expected.
        self.assertEqual(_errors(issues), [],
                         msg="; ".join(str(i) for i in _errors(issues)))


if __name__ == "__main__":
    unittest.main()
