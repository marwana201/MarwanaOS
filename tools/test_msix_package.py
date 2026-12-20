"""Tests for core.msix_package and tools.msix_build validate-only (MS-06b)."""
import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from core.msix_manifest import ManifestSpec  # noqa: E402
from core.msix_package import (  # noqa: E402
    STATUS_FAILED,
    STATUS_IDENTITY_BLOCKED,
    STATUS_READY,
    assemble_package,
)
import msix_build  # noqa: E402

GOOD_SPEC_KW = dict(
    publisher="CN=MarwanaOS Test Publisher",
    publisher_display_name="MarwanaOS Test",
    version="1.0.0.0",
)


def _fake_bundle(td: Path) -> Path:
    bundle = Path(td) / "bundle"
    (bundle / "_internal").mkdir(parents=True)
    (bundle / "MarwanaOS.exe").write_bytes(b"MZ-fake")
    (bundle / "_internal" / "core.py").write_text("x=1", encoding="utf-8")
    return bundle


class TestAssemblePackage(unittest.TestCase):
    def test_identity_blocked_still_stages_payload(self):
        with tempfile.TemporaryDirectory() as td:
            bundle = _fake_bundle(Path(td))
            out = Path(td) / "pkg"
            spec = ManifestSpec(version="1.0.0.0")  # no publisher
            result = assemble_package(bundle, out, spec)
            self.assertEqual(result.status, STATUS_IDENTITY_BLOCKED)
            self.assertIn("MSIX-PUBLISHER-MISSING", result.blockers)
            # Payload staged for inspection; manifest NOT written.
            self.assertTrue((out / "MarwanaOS.exe").is_file())
            self.assertTrue((out / "Assets" / "StoreLogo.png").is_file())
            self.assertFalse((out / "AppxManifest.xml").exists())
            # Checksums recorded for staged payload.
            self.assertTrue(any(k.endswith("MarwanaOS.exe")
                                for k in result.checksums))

    def test_full_identity_produces_ready_package(self):
        with tempfile.TemporaryDirectory() as td:
            bundle = _fake_bundle(Path(td))
            out = Path(td) / "pkg"
            result = assemble_package(bundle, out, ManifestSpec(**GOOD_SPEC_KW))
            self.assertEqual(result.status, STATUS_READY, result.blockers)
            self.assertTrue((out / "AppxManifest.xml").is_file())
            self.assertIn("AppxManifest.xml", result.checksums)
            xml = (out / "AppxManifest.xml").read_text(encoding="utf-8")
            self.assertIn('Publisher="CN=MarwanaOS Test Publisher"', xml)
            # No error-severity static findings.
            errors = [r for r in result.static_results
                      if r.get("severity") == "error"]
            self.assertEqual(errors, [])

    def test_missing_bundle_fails(self):
        with tempfile.TemporaryDirectory() as td:
            result = assemble_package(
                Path(td) / "nope", Path(td) / "out",
                ManifestSpec(**GOOD_SPEC_KW))
            self.assertEqual(result.status, STATUS_FAILED)
            self.assertTrue(any("BUNDLE-MISSING" in b for b in result.blockers))

    def test_missing_exe_fails(self):
        with tempfile.TemporaryDirectory() as td:
            bundle = Path(td) / "bundle"
            bundle.mkdir()
            (bundle / "other.txt").write_text("x")
            result = assemble_package(
                bundle, Path(td) / "out", ManifestSpec(**GOOD_SPEC_KW))
            self.assertEqual(result.status, STATUS_FAILED)
            self.assertTrue(any("BUNDLE-EXE-MISSING" in b
                                for b in result.blockers))


class TestValidateOnly(unittest.TestCase):
    def test_current_repo_reports_identity_blocked(self):
        report = msix_build.validate_only("x64")
        self.assertEqual(report["status"], STATUS_IDENTITY_BLOCKED)
        self.assertIn("MSIX-PUBLISHER-MISSING",
                      report["identity_blockers"])
        # Inventory gate passes with the canonical 16 stable apps.
        inv = report["inventory_gate"]
        self.assertEqual(inv["verdict"], "PASS")
        self.assertEqual(inv["canonical_count"], 16)
        self.assertEqual(inv["proposed_count"], 16)

    def test_arm64_variant_also_blocked_on_identity(self):
        report = msix_build.validate_only("arm64")
        self.assertEqual(report["status"], STATUS_IDENTITY_BLOCKED)
        self.assertEqual(report["spec"]["arch"], "arm64")


if __name__ == "__main__":
    unittest.main()
