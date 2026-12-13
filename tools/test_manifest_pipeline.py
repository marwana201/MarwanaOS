"""Tests for core.release_manifesting + core.installer_script (Phase R1).

Covers: manifest build/sign/verify round-trips with a TEMPORARY Ed25519 key,
canonicalization consistency with updater.integrity, CLI compatibility,
installer .iss version injection, and the D3 backward-compatibility
investigation (unknown manifest fields vs. older parsers).
"""

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import ed25519

from core.installer_script import (
    InstallerScriptError,
    extract_installer_version,
    installer_numeric_version,
    render_installer_script,
    validate_rendered_script,
)
from core.release_manifesting import (
    AssetInput,
    ManifestPipelineError,
    build_unsigned_manifest,
    deserialize_manifest,
    load_signing_key,
    manifest_for_files,
    parse_manifest_file,
    public_key_hex,
    serialize_manifest,
    sign_manifest_dict,
    sign_manifest_file,
    verify_manifest_dict,
)
from updater.integrity import (
    OFFICIAL_RELEASE_PUBLIC_KEY,
    canonicalize_manifest_payload,
    verify_manifest_authenticity,
)
from updater.manifest import ReleaseManifest, ManifestError


def generate_test_keypair(tmp: Path):
    """Create a throwaway Ed25519 keypair — NEVER the production key."""
    private = ed25519.Ed25519PrivateKey.generate()
    key_path = tmp / "test_private.pem"
    key_path.write_bytes(private.private_bytes(
        serialization.Encoding.PEM,
        serialization.PrivateFormat.PKCS8,
        serialization.NoEncryption()))
    pub_hex = private.public_key().public_bytes(
        serialization.Encoding.Raw, serialization.PublicFormat.Raw).hex()
    return private, key_path, pub_hex


def sample_manifest() -> dict:
    return {
        "version": "1.0.0-beta.6",
        "channel": "beta",
        "release_notes": "Test notes",
        "minimum_version": "1.0.0-beta.5",
        "assets": [{
            "architecture": "x64",
            "url": "https://github.com/marwana201/MarwanaOS/releases/download/v1.0.0-beta.6/pkg.zip",
            "sha256": "a" * 64,
            "filename": "pkg.zip",
        }],
    }


class TestManifestBuild(unittest.TestCase):
    def test_build_unsigned_manifest_shape(self):
        manifest = build_unsigned_manifest(
            version="1.0.0-beta.6", channel="beta",
            assets=[{"architecture": "x64", "url": "https://x/y.zip", "sha256": "b" * 64, "filename": "y.zip"}],
            release_notes="notes", minimum_version="1.0.0-beta.5",
        )
        self.assertEqual(manifest["version"], "1.0.0-beta.6")
        self.assertEqual(manifest["minimum_version"], "1.0.0-beta.5")
        self.assertNotIn("ed25519_signature", manifest)

    def test_manifest_for_files_hashes_assets(self):
        with tempfile.TemporaryDirectory() as tmp:
            asset = Path(tmp) / "MarwanaOS-1.0.0-beta.6-win-x64.zip"
            asset.write_bytes(b"fake zip bytes")
            manifest = manifest_for_files(
                version="1.0.0-beta.6", channel="beta",
                asset_files=[AssetInput(asset, "x64")],
                download_base_url="https://github.com/marwana201/MarwanaOS/releases/download/v1.0.0-beta.6/",
                release_notes="n", minimum_version="1.0.0-beta.5",
            )
            entry = manifest["assets"][0]
            self.assertEqual(entry["filename"], asset.name)
            self.assertEqual(len(entry["sha256"]), 64)
            self.assertTrue(entry["url"].endswith(asset.name))
            self.assertIn("marwana201", entry["url"])

    def test_manifest_for_files_rejects_http(self):
        with tempfile.TemporaryDirectory() as tmp:
            asset = Path(tmp) / "a.zip"
            asset.write_bytes(b"x")
            with self.assertRaises(ManifestPipelineError):
                manifest_for_files(
                    version="1.0.0", channel="beta",
                    asset_files=[(asset, "x64")],
                    download_base_url="http://insecure.example.com/",
                )

    def test_manifest_for_files_missing_asset(self):
        with self.assertRaises(ManifestPipelineError):
            manifest_for_files(
                version="1.0.0", channel="beta",
                asset_files=[("/nonexistent/a.zip", "x64")],
                download_base_url="https://example.com/",
            )

    def test_serialize_round_trip(self):
        manifest = sample_manifest()
        text = serialize_manifest(manifest)
        self.assertTrue(text.endswith("\n"))
        self.assertEqual(deserialize_manifest(text), manifest)


class TestManifestSigning(unittest.TestCase):
    def test_sign_verify_round_trip_test_key(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            private, key_path, pub_hex = generate_test_keypair(tmp)
            manifest = sample_manifest()
            signed = sign_manifest_dict(manifest, private)
            self.assertIn("ed25519_signature", signed)
            self.assertTrue(verify_manifest_authenticity(signed, public_key_hex=pub_hex))
            self.assertTrue(verify_manifest_dict(signed, public_key_hex=pub_hex))

    def test_tampered_manifest_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            private, _, pub_hex = generate_test_keypair(tmp)
            signed = sign_manifest_dict(sample_manifest(), private)
            signed["version"] = "9.9.9"
            self.assertFalse(verify_manifest_authenticity(signed, public_key_hex=pub_hex))

    def test_wrong_public_key_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            private, _, _ = generate_test_keypair(tmp)
            other_private = ed25519.Ed25519PrivateKey.generate()
            other_pub = other_private.public_key().public_bytes(
                serialization.Encoding.Raw, serialization.PublicFormat.Raw).hex()
            signed = sign_manifest_dict(sample_manifest(), private)
            self.assertFalse(verify_manifest_authenticity(signed, public_key_hex=other_pub))

    def test_malformed_signature_rejected(self):
        manifest = sample_manifest()
        manifest["ed25519_signature"] = "zz" * 64
        self.assertFalse(verify_manifest_authenticity(manifest, public_key_hex=OFFICIAL_RELEASE_PUBLIC_KEY))
        manifest["ed25519_signature"] = "ab" * 10  # too short
        self.assertFalse(verify_manifest_authenticity(manifest, public_key_hex=OFFICIAL_RELEASE_PUBLIC_KEY))

    def test_canonicalization_matches_updater(self):
        """Signer payload must equal updater.integrity canonical bytes."""
        manifest = sample_manifest()
        manifest["ed25519_signature"] = "deadbeef"
        expected = canonicalize_manifest_payload(manifest)
        # sign_manifest_dict signs canonicalize_manifest_payload(signed-without-sig)
        with tempfile.TemporaryDirectory() as tmp:
            private, _, _ = generate_test_keypair(Path(tmp))
            signed = sign_manifest_dict({k: v for k, v in manifest.items() if k != "ed25519_signature"}, private)
        # Recompute what the verifier sees:
        verifier_payload = canonicalize_manifest_payload(signed)
        self.assertEqual(expected, verifier_payload)

    def test_sign_manifest_file_cli_compatible(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            _, key_path, pub_hex = generate_test_keypair(tmp)
            mpath = tmp / "manifest.json"
            mpath.write_text(serialize_manifest(sample_manifest()), encoding="utf-8")
            out = sign_manifest_file(mpath, key_path, output_path=tmp / "signed.json")
            signed = json.loads(out.read_text(encoding="utf-8"))
            self.assertTrue(verify_manifest_dict(signed, public_key_hex=pub_hex))
            # input untouched
            self.assertNotIn("ed25519_signature", json.loads(mpath.read_text(encoding="utf-8")))

    def test_load_signing_key_rejects_non_ed25519(self):
        with tempfile.TemporaryDirectory() as tmp:
            bad = Path(tmp) / "rsa.pem"
            from cryptography.hazmat.primitives.asymmetric import rsa
            from cryptography.hazmat.primitives import serialization as ser
            key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
            bad.write_bytes(key.private_bytes(ser.Encoding.PEM, ser.PrivateFormat.PKCS8, ser.NoEncryption()))
            with self.assertRaises(ManifestPipelineError):
                load_signing_key(bad)

    def test_parse_manifest_file_unsigned_ok_signed_fails_official_key(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            private, key_path, pub_hex = generate_test_keypair(tmp)
            mpath = tmp / "m.json"
            signed = sign_manifest_dict(sample_manifest(), private)
            mpath.write_text(json.dumps(signed), encoding="utf-8")
            # unsigned-schema parse works without signature requirement
            parsed = parse_manifest_file(mpath, require_signature=False)
            self.assertEqual(parsed.version, "1.0.0-beta.6")
            # official pinned key must NOT validate a test-key signature
            with self.assertRaises(ManifestError):
                parse_manifest_file(mpath, require_signature=True)

    def test_existing_live_manifest_still_valid(self):
        """The published beta.5 manifest must keep parsing + verifying."""
        manifest_path = PROJECT_ROOT / "updater_manifest.json"
        if not manifest_path.is_file():
            self.skipTest("updater_manifest.json not present")
        parsed = parse_manifest_file(manifest_path, require_signature=True)
        self.assertEqual(parsed.version, "1.0.0-beta.5")
        self.assertEqual(len(parsed.assets), 2)  # x64 + arm64 alias


class TestInstallerScript(unittest.TestCase):
    def test_numeric_version_mapping(self):
        self.assertEqual(installer_numeric_version("1.0.0-beta.5"), "1.0.0.5")
        self.assertEqual(installer_numeric_version("1.0.0"), "1.0.0.0")
        self.assertEqual(installer_numeric_version("2.1.0"), "2.1.0.0")

    def test_extract_version_from_canonical_iss(self):
        text = (PROJECT_ROOT / "installer" / "MarwanaOS.iss").read_text(encoding="utf-8")
        version, numeric = extract_installer_version(text)
        self.assertEqual(version, "1.0.0-beta.5")
        self.assertEqual(numeric, "1.0.0.5")

    def test_render_injects_version(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "generated.iss"
            render_installer_script("1.0.0-beta.6", output_path=out)
            text = out.read_text(encoding="utf-8")
            self.assertIn('#define AppVersion "1.0.0-beta.6"', text)
            self.assertIn('#define AppVersionNumeric "1.0.0.6"', text)
            self.assertEqual(validate_rendered_script(out, "1.0.0-beta.6"), [])

    def test_canonical_template_unchanged(self):
        before = (PROJECT_ROOT / "installer" / "MarwanaOS.iss").read_bytes()
        with tempfile.TemporaryDirectory() as tmp:
            render_installer_script("9.9.9-test", output_path=Path(tmp) / "x.iss")
        after = (PROJECT_ROOT / "installer" / "MarwanaOS.iss").read_bytes()
        self.assertEqual(before, after)
        self.assertIn(b'AppVersion "1.0.0-beta.5"', after)

    def test_invalid_version_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaises(InstallerScriptError):
                render_installer_script("not-a-version", output_path=Path(tmp) / "x.iss")
            with self.assertRaises(InstallerScriptError):
                render_installer_script("", output_path=Path(tmp) / "x.iss")

    def test_output_isolated_from_template_dir(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "nested" / "gen.iss"
            render_installer_script("1.0.0-beta.6", output_path=out)
            self.assertTrue(out.is_file())
            self.assertNotEqual(out.parent, PROJECT_ROOT / "installer")


class TestD3BackwardCompatibility(unittest.TestCase):
    """Evidence for the installer-asset schema decision (audit risk R8/D3).

    Question: do CURRENT parsers tolerate unknown top-level manifest fields
    (e.g. a future ``installer_assets`` list), and unknown asset fields?
    """

    def test_unknown_top_level_field_ignored(self):
        manifest = sample_manifest()
        # R5 note: ``installer_assets`` is now a KNOWN optional field
        # (strictly validated) — use a genuinely unknown field here.
        manifest["future_metadata"] = {"anything": "goes"}
        manifest["published_at"] = "2026-12-03T00:00:00Z"
        parsed = ReleaseManifest.from_dict(manifest, require_signature=False)
        self.assertEqual(parsed.version, "1.0.0-beta.6")
        self.assertEqual(len(parsed.assets), 1)

    def test_installer_assets_field_is_known_and_validated(self):
        """R5: installer_assets is a real optional field — well-formed
        entries parse into InstallerAsset, malformed ones are rejected."""
        manifest = sample_manifest()
        manifest["installer_assets"] = [{
            "filename": "MarwanaOS-Setup-1.0.0.exe",
            "url": "https://example.com/MarwanaOS-Setup-1.0.0.exe",
            "sha256": "b" * 64, "size_bytes": 10}]
        parsed = ReleaseManifest.from_dict(manifest, require_signature=False)
        self.assertEqual(len(parsed.installer_assets), 1)
        self.assertEqual(len(parsed.assets), 1)
        bad = sample_manifest()
        bad["installer_assets"] = [{"filename": "x.exe"}]  # missing url/sha
        with self.assertRaises(Exception):
            ReleaseManifest.from_dict(bad, require_signature=False)

    def test_unknown_asset_field_ignored(self):
        manifest = sample_manifest()
        manifest["assets"][0]["role"] = "installer"
        manifest["assets"][0]["size_bytes"] = 12345
        parsed = ReleaseManifest.from_dict(manifest, require_signature=False)
        self.assertEqual(parsed.assets[0].filename, "pkg.zip")

    def test_signature_covers_unknown_fields(self):
        """Unknown fields ARE covered by the signature — tampering is detected."""
        with tempfile.TemporaryDirectory() as tmp:
            private, _, pub_hex = generate_test_keypair(Path(tmp))
            manifest = sample_manifest()
            manifest["installer_assets"] = [{"filename": "x.exe"}]
            signed = sign_manifest_dict(manifest, private)
            self.assertTrue(verify_manifest_authenticity(signed, public_key_hex=pub_hex))
            signed["installer_assets"] = []  # tamper
            self.assertFalse(verify_manifest_authenticity(signed, public_key_hex=pub_hex))

    def test_installer_asset_in_assets_would_be_selected(self):
        """D3 evidence: an .exe inside assets[] IS treated as app package today."""
        manifest = sample_manifest()
        manifest["assets"][0]["filename"] = "MarwanaOS-Setup-1.0.0-beta.6-win-x64.exe"
        manifest["assets"][0]["url"] = "https://github.com/marwana201/MarwanaOS/releases/download/v1.0.0-beta.6/MarwanaOS-Setup-1.0.0-beta.6-win-x64.exe"
        parsed = ReleaseManifest.from_dict(manifest, require_signature=False)
        asset = parsed.asset_for("x64")
        self.assertIsNotNone(asset)
        self.assertTrue(asset.filename.endswith(".exe"))  # updater would try to install it


class TestCLICompatibility(unittest.TestCase):
    """tools/release_manifest.py + tools/sign_manifest.py must still work."""

    def test_release_manifest_cli(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            asset = tmp / "pkg.zip"
            asset.write_bytes(b"data")
            out = tmp / "updater_manifest.json"
            result = subprocess.run(
                [sys.executable, str(PROJECT_ROOT / "tools" / "release_manifest.py"),
                 "--version", "1.0.0-beta.6", "--channel", "beta",
                 "--asset", str(asset), "--architecture", "x64",
                 "--download-base-url", "https://github.com/marwana201/MarwanaOS/releases/download/v1.0.0-beta.6/",
                 "--release-notes", "cli notes", "--minimum-version", "1.0.0-beta.5",
                 "--output", str(out)],
                capture_output=True, text=True, cwd=str(PROJECT_ROOT), timeout=60,
            )
            self.assertEqual(result.returncode, 0, result.stderr)
            manifest = json.loads(out.read_text(encoding="utf-8"))
            self.assertEqual(manifest["version"], "1.0.0-beta.6")
            self.assertEqual(manifest["assets"][0]["architecture"], "x64")
            self.assertNotIn("installer_assets", manifest)

    def test_release_manifest_cli_with_installer(self):
        # audit F-06: --installer emits installer_assets[] via the same
        # central builder; installers never enter assets[].
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            asset = tmp / "pkg.zip"
            asset.write_bytes(b"data")
            inst = tmp / "MarwanaOS-Setup-1.0.0.exe"
            inst.write_bytes(b"MZ" + b"\x00" * 64)
            out = tmp / "updater_manifest.json"
            result = subprocess.run(
                [sys.executable, str(PROJECT_ROOT / "tools" / "release_manifest.py"),
                 "--version", "1.0.0-beta.6", "--channel", "beta",
                 "--asset", str(asset), "--architecture", "x64",
                 "--installer", str(inst), "--installer-architecture", "x64",
                 "--download-base-url", "https://example.com/releases/",
                 "--output", str(out)],
                capture_output=True, text=True, cwd=str(PROJECT_ROOT), timeout=60,
            )
            self.assertEqual(result.returncode, 0, result.stderr)
            manifest = json.loads(out.read_text(encoding="utf-8"))
            self.assertEqual(len(manifest["assets"]), 1)
            self.assertEqual(manifest["assets"][0]["filename"], "pkg.zip")
            inst_assets = manifest.get("installer_assets") or []
            self.assertEqual(len(inst_assets), 1)
            self.assertEqual(inst_assets[0]["filename"], inst.name)
            self.assertEqual(inst_assets[0]["architecture"], "x64")
            self.assertEqual(inst_assets[0]["version"], "1.0.0-beta.6")
            self.assertEqual(len(inst_assets[0]["sha256"]), 64)
            # strict updater schema accepts the emitted manifest shape
            parsed = ReleaseManifest.from_dict(manifest, require_signature=False)
            self.assertEqual(len(parsed.installer_assets), 1)
            self.assertIsNone(parsed.asset_for("arm64"))

    def test_release_manifest_cli_installer_count_mismatch(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            asset = tmp / "pkg.zip"
            asset.write_bytes(b"data")
            inst = tmp / "setup.exe"
            inst.write_bytes(b"MZ")
            result = subprocess.run(
                [sys.executable, str(PROJECT_ROOT / "tools" / "release_manifest.py"),
                 "--version", "1.0.0-beta.6", "--channel", "beta",
                 "--asset", str(asset), "--architecture", "x64",
                 "--installer", str(inst), "--installer", str(inst),
                 "--installer-architecture", "x64",
                 "--download-base-url", "https://example.com/releases/",
                 "--output", str(tmp / "m.json")],
                capture_output=True, text=True, cwd=str(PROJECT_ROOT), timeout=60,
            )
            self.assertEqual(result.returncode, 1)
            self.assertIn("installer-architecture", result.stderr)

    def test_sign_manifest_cli_with_test_key(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            private, key_path, pub_hex = generate_test_keypair(tmp)
            mpath = tmp / "m.json"
            mpath.write_text(serialize_manifest(sample_manifest()), encoding="utf-8")
            result = subprocess.run(
                [sys.executable, str(PROJECT_ROOT / "tools" / "sign_manifest.py"),
                 "--key", str(key_path), "--manifest", str(mpath)],
                capture_output=True, text=True, cwd=str(PROJECT_ROOT), timeout=60,
            )
            self.assertEqual(result.returncode, 0, result.stderr)
            signed = json.loads(mpath.read_text(encoding="utf-8"))
            self.assertTrue(verify_manifest_authenticity(signed, public_key_hex=pub_hex))

    def test_sign_manifest_cli_rejects_missing_key(self):
        with tempfile.TemporaryDirectory() as tmp:
            mpath = Path(tmp) / "m.json"
            mpath.write_text("{}", encoding="utf-8")
            result = subprocess.run(
                [sys.executable, str(PROJECT_ROOT / "tools" / "sign_manifest.py"),
                 "--key", str(Path(tmp) / "nope.pem"), "--manifest", str(mpath)],
                capture_output=True, text=True, cwd=str(PROJECT_ROOT), timeout=60,
            )
            self.assertEqual(result.returncode, 1)


if __name__ == "__main__":
    unittest.main()
