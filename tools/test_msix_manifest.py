"""Tests for core.msix_manifest (MS-06b)."""
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from core.msix_manifest import (  # noqa: E402
    ManifestConfigError,
    ManifestSpec,
    check_package_assets,
    msix_version,
    render_manifest,
    spec_from_config,
    validate_manifest_file,
)

GOOD_SPEC_KW = dict(
    publisher="CN=MarwanaOS Test Publisher",
    publisher_display_name="MarwanaOS Test",
    version="1.0.0.0",
)


class TestMsixVersion(unittest.TestCase):
    def test_stable_maps_to_zero_revision(self):
        self.assertEqual(msix_version("1.0.0"), "1.0.0.0")

    def test_prerelease_numeric_suffix(self):
        self.assertEqual(msix_version("1.0.0-beta.5"), "1.0.0.5")
        self.assertEqual(msix_version("1.2.3-rc.2"), "1.2.3.2")

    def test_prerelease_non_numeric_maps_to_1(self):
        self.assertEqual(msix_version("2.0.0-preview"), "2.0.0.1")

    def test_partial_semver_padded(self):
        self.assertEqual(msix_version("1.2"), "1.2.0.0")


class TestManifestSpec(unittest.TestCase):
    def test_missing_publisher_is_identity_blocker_not_placeholder(self):
        spec = ManifestSpec(version="1.0.0.0")
        self.assertIn("MSIX-PUBLISHER-MISSING", spec.identity_blockers)
        self.assertIn("MSIX-PUBLISHER-DISPLAY-NAME-MISSING",
                      spec.identity_blockers)

    def test_render_blocked_without_identity(self):
        spec = ManifestSpec(version="1.0.0.0")
        with self.assertRaises(ManifestConfigError):
            render_manifest(spec)

    def test_bad_version_rejected(self):
        kw = {**GOOD_SPEC_KW, "version": "1.0.0"}
        with self.assertRaises(ManifestConfigError):
            ManifestSpec(**kw)

    def test_bad_arch_rejected(self):
        kw = {**GOOD_SPEC_KW, "arch": "mips"}
        with self.assertRaises(ManifestConfigError):
            ManifestSpec(**kw)


class TestRenderAndValidate(unittest.TestCase):
    def _spec(self):
        return ManifestSpec(**GOOD_SPEC_KW)

    def test_render_produces_valid_manifest(self):
        xml = render_manifest(self._spec())
        self.assertIn('Publisher="CN=MarwanaOS Test Publisher"', xml)
        self.assertIn('ProcessorArchitecture="x64"', xml)
        self.assertIn("windows.startupTask", xml)
        self.assertIn("runFullTrust", xml)
        with tempfile.TemporaryDirectory() as td:
            p = Path(td) / "AppxManifest.xml"
            p.write_text(xml, encoding="utf-8")
            issues = validate_manifest_file(p)
            errors = [i for i in issues if i["severity"] == "error"]
            self.assertEqual(errors, [])

    def test_arm64_arch_rendered(self):
        xml = render_manifest(ManifestSpec(arch="arm64", **GOOD_SPEC_KW))
        self.assertIn('ProcessorArchitecture="arm64"', xml)

    def test_no_external_content_declaration(self):
        # MS-06y: package is fully self-contained; AllowExternalContent
        # marks it as a sparse/external-location package that standard
        # Add-AppxPackage refuses (0x80073CF9, MS-06x run 50651912611).
        xml = render_manifest(self._spec())
        self.assertNotIn("AllowExternalContent", xml)
        self.assertNotIn("ExternalLocation", xml)

    def test_resource_languages_dutch_first(self):
        # MS-06ab: 'x-generate' is a VS-only token, invalid in a direct
        # makeappx build (0x80070057, MS-06z run 50653135133).
        import re
        xml = render_manifest(self._spec())
        langs = re.findall(r'<Resource\s+Language="([^"]+)"', xml)
        self.assertEqual(langs, ["nl-NL", "en-US"])
        self.assertNotIn("x-generate", xml)
        for tag in langs:
            self.assertRegex(tag, r"^[a-zA-Z]{2,3}(-[a-zA-Z]{2,8})*$")

    def test_resource_languages_cover_app_locales(self):
        import re
        from core.i18n import SUPPORTED_LANGUAGES
        xml = render_manifest(self._spec())
        for loc in SUPPORTED_LANGUAGES:
            prefix = {"nl": "nl", "en": "en"}[loc]
            self.assertTrue(
                any(tag == prefix or tag.startswith(prefix + "-")
                    for tag in re.findall(
                        r'<Resource\s+Language="([^"]+)"', xml)),
                f"package resources missing locale {loc}")


class TestSpecFromConfig(unittest.TestCase):
    def test_missing_store_section_yields_blockers(self):
        spec = spec_from_config({}, "1.0.0")
        self.assertTrue(spec.identity_blockers)
        self.assertEqual(spec.version, "1.0.0.0")

    def test_config_values_used(self):
        cfg = {"store": {
            "publisher_cn": "CN=Configured Publisher",
            "publisher_display_name": "Configured",
            "package_name": "MarwanaOS",
            "display_name": "MarwanaOS",
            "min_os_version": "10.0.17763.0",
            "max_os_tested": "10.0.26300.0",
        }}
        spec = spec_from_config(cfg, "1.0.0-beta.5", arch="x64")
        self.assertEqual(spec.publisher, "CN=Configured Publisher")
        self.assertEqual(spec.version, "1.0.0.5")
        self.assertEqual(spec.identity_blockers, ())


class TestPackageAssets(unittest.TestCase):
    def test_canonical_assets_exist(self):
        root = Path(__file__).resolve().parent.parent
        asset_dir = root / "assets" / "msix"
        missing = [a for a in (
            "Assets/StoreLogo.png",
            "Assets/Square150x150Logo.png",
            "Assets/Square44x44Logo.png",
        ) if not (asset_dir / Path(a).name).is_file()]
        self.assertEqual(missing, [])

    def test_check_package_assets_detects_missing(self):
        with tempfile.TemporaryDirectory() as td:
            self.assertEqual(
                sorted(check_package_assets(Path(td))),
                sorted([
                    "Assets/StoreLogo.png",
                    "Assets/Square150x150Logo.png",
                    "Assets/Square44x44Logo.png",
                ]))


if __name__ == "__main__":
    unittest.main()
