"""Comprehensive tests for Ed25519 release signing, SemVer ordering, and manifest verification."""

import hashlib
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path

# Ensure project root is on sys.path
PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

from core.version import SemVer, parse_semver, get_version
from core.updater import compare_versions
from updater.integrity import (
    sha256_file,
    verify_sha256,
    verify_ed25519_signature,
    canonicalize_manifest_payload,
    verify_manifest_authenticity,
    SignatureVerificationError,
)
from updater.manifest import ReleaseManifest, ManifestError
from updater.update_checker import newer_than


# ============================================================
# SemVer Parsing and Ordering
# ============================================================

class TestSemVerParsing(unittest.TestCase):

    def test_parse_stable(self):
        v = parse_semver("1.0.0")
        self.assertEqual(v, SemVer(1, 0, 0))

    def test_parse_prerelease(self):
        v = parse_semver("1.0.0-beta.1")
        self.assertEqual(v.major, 1)
        self.assertEqual(v.minor, 0)
        self.assertEqual(v.patch, 0)
        self.assertEqual(v.prerelease, ("beta", 1))

    def test_parse_with_v_prefix(self):
        v = parse_semver("v2.1.3-rc.2")
        self.assertEqual(v, SemVer(2, 1, 3, ("rc", 2)))

    def test_parse_legacy_two_part(self):
        v = parse_semver("0.4")
        self.assertEqual(v, SemVer(0, 4, 0))

    def test_str_roundtrip(self):
        self.assertEqual(str(parse_semver("1.0.0-beta.1")), "1.0.0-beta.1")
        self.assertEqual(str(parse_semver("2.3.4")), "2.3.4")


class TestSemVerOrdering(unittest.TestCase):

    def test_beta_less_than_stable(self):
        """SemVer Rule 9: 1.0.0-beta.1 < 1.0.0"""
        self.assertTrue(parse_semver("1.0.0-beta.1") < parse_semver("1.0.0"))

    def test_stable_not_less_than_beta(self):
        self.assertFalse(parse_semver("1.0.0") < parse_semver("1.0.0-beta.1"))

    def test_beta1_less_than_beta2(self):
        self.assertTrue(parse_semver("1.0.0-beta.1") < parse_semver("1.0.0-beta.2"))

    def test_beta_less_than_rc(self):
        self.assertTrue(parse_semver("1.0.0-beta.2") < parse_semver("1.0.0-rc.1"))

    def test_alpha_less_than_beta(self):
        self.assertTrue(parse_semver("1.0.0-alpha.1") < parse_semver("1.0.0-beta.1"))

    def test_patch_ordering(self):
        self.assertTrue(parse_semver("1.0.0") < parse_semver("1.0.1"))

    def test_minor_ordering(self):
        self.assertTrue(parse_semver("1.0.1") < parse_semver("1.1.0"))

    def test_major_ordering(self):
        self.assertTrue(parse_semver("1.9.9") < parse_semver("2.0.0"))

    def test_equal(self):
        self.assertEqual(parse_semver("1.0.0"), parse_semver("1.0.0"))
        self.assertEqual(parse_semver("1.0.0-beta.1"), parse_semver("1.0.0-beta.1"))

    def test_not_newer_same_version(self):
        self.assertFalse(parse_semver("1.0.0") > parse_semver("1.0.0"))

    def test_full_chain(self):
        """Verify complete prerelease ordering chain."""
        versions = [
            "1.0.0-alpha.1",
            "1.0.0-beta.1",
            "1.0.0-beta.2",
            "1.0.0-rc.1",
            "1.0.0",
            "1.0.1",
            "1.1.0",
            "2.0.0",
        ]
        parsed = [parse_semver(v) for v in versions]
        for i in range(len(parsed) - 1):
            self.assertTrue(
                parsed[i] < parsed[i + 1],
                f"{versions[i]} should be < {versions[i + 1]}"
            )


class TestCompareVersions(unittest.TestCase):

    def test_newer_stable(self):
        self.assertTrue(compare_versions("1.1.0", "1.0.0"))

    def test_not_newer_same(self):
        self.assertFalse(compare_versions("1.0.0", "1.0.0"))

    def test_stable_newer_than_beta(self):
        """1.0.0 is newer than 1.0.0-beta.1 (prerelease < stable)."""
        self.assertTrue(compare_versions("1.0.0", "1.0.0-beta.1"))

    def test_beta_not_newer_than_stable(self):
        """1.0.0-beta.1 is NOT newer than 1.0.0."""
        self.assertFalse(compare_versions("1.0.0-beta.1", "1.0.0"))

    def test_none_latest(self):
        self.assertFalse(compare_versions(None))


class TestNewerThan(unittest.TestCase):

    def test_basic(self):
        self.assertTrue(newer_than("2.0.0", "1.0.0"))

    def test_prerelease_vs_stable(self):
        self.assertFalse(newer_than("1.0.0-beta.1", "1.0.0"))

    def test_stable_vs_prerelease(self):
        self.assertTrue(newer_than("1.0.0", "1.0.0-beta.1"))


# ============================================================
# SHA-256 Integrity
# ============================================================

class TestSHA256(unittest.TestCase):

    def test_sha256_file(self):
        with tempfile.NamedTemporaryFile(delete=False, suffix=".bin") as f:
            f.write(b"MarwanaOS release content")
            f.flush()
            path = Path(f.name)
        try:
            expected = hashlib.sha256(b"MarwanaOS release content").hexdigest()
            self.assertEqual(sha256_file(path), expected)
        finally:
            path.unlink()

    def test_verify_sha256_valid(self):
        with tempfile.NamedTemporaryFile(delete=False, suffix=".bin") as f:
            f.write(b"test data")
            f.flush()
            path = Path(f.name)
        try:
            digest = hashlib.sha256(b"test data").hexdigest()
            self.assertTrue(verify_sha256(path, digest))
        finally:
            path.unlink()

    def test_verify_sha256_mismatch(self):
        with tempfile.NamedTemporaryFile(delete=False, suffix=".bin") as f:
            f.write(b"test data")
            f.flush()
            path = Path(f.name)
        try:
            self.assertFalse(verify_sha256(path, "0" * 64))
        finally:
            path.unlink()


# ============================================================
# Ed25519 Signature Verification
# ============================================================

def _generate_test_keypair():
    """Generate ephemeral Ed25519 keypair for testing (NOT production)."""
    from cryptography.hazmat.primitives.asymmetric import ed25519
    from cryptography.hazmat.primitives import serialization
    priv = ed25519.Ed25519PrivateKey.generate()
    pub = priv.public_key()
    pub_hex = pub.public_bytes(serialization.Encoding.Raw, serialization.PublicFormat.Raw).hex()
    return priv, pub_hex


class TestEd25519Verification(unittest.TestCase):

    def test_valid_signature(self):
        priv, pub_hex = _generate_test_keypair()
        message = b'{"version": "1.0.0-beta.1"}'
        sig = priv.sign(message)
        self.assertTrue(verify_ed25519_signature(pub_hex, message, sig.hex()))

    def test_invalid_signature_rejected(self):
        priv, pub_hex = _generate_test_keypair()
        message = b'{"version": "1.0.0-beta.1"}'
        bad_sig = "00" * 64
        self.assertFalse(verify_ed25519_signature(pub_hex, message, bad_sig))

    def test_tampered_message_rejected(self):
        priv, pub_hex = _generate_test_keypair()
        message = b'{"version": "1.0.0-beta.1"}'
        sig = priv.sign(message)
        tampered = b'{"version": "9.9.9"}'
        self.assertFalse(verify_ed25519_signature(pub_hex, tampered, sig.hex()))

    def test_wrong_key_rejected(self):
        priv1, pub1_hex = _generate_test_keypair()
        _priv2, pub2_hex = _generate_test_keypair()
        message = b"test"
        sig = priv1.sign(message)
        self.assertFalse(verify_ed25519_signature(pub2_hex, message, sig.hex()))

    def test_short_signature_rejected(self):
        _, pub_hex = _generate_test_keypair()
        self.assertFalse(verify_ed25519_signature(pub_hex, b"test", "abcd"))

    def test_short_key_rejected(self):
        self.assertFalse(verify_ed25519_signature("abcd", b"test", "00" * 64))


# ============================================================
# Manifest Signing and Verification
# ============================================================

class TestManifestAuthenticity(unittest.TestCase):

    def _make_signed_manifest(self, version="1.0.0-beta.1"):
        """Create a test manifest dict with a valid Ed25519 signature."""
        priv, pub_hex = _generate_test_keypair()
        manifest = {
            "version": version,
            "channel": "beta",
            "assets": [{
                "architecture": "x64",
                "url": "https://github.com/marwana20/MarwanaOS/releases/download/v1.0.0-beta.1/MarwanaOS-1.0.0-beta.1-win-x64.zip",
                "sha256": "a" * 64,
                "filename": "MarwanaOS-1.0.0-beta.1-win-x64.zip",
            }],
            "release_notes": "First beta.",
        }
        payload = canonicalize_manifest_payload(manifest)
        sig = priv.sign(payload)
        manifest["ed25519_signature"] = sig.hex()
        return manifest, pub_hex

    def test_valid_signed_manifest(self):
        manifest, pub_hex = self._make_signed_manifest()
        self.assertTrue(verify_manifest_authenticity(manifest, public_key_hex=pub_hex))

    def test_unsigned_manifest_rejected(self):
        manifest = {"version": "1.0.0", "channel": "stable", "assets": []}
        _, pub_hex = _generate_test_keypair()
        self.assertFalse(verify_manifest_authenticity(manifest, public_key_hex=pub_hex))

    def test_tampered_version_rejected(self):
        manifest, pub_hex = self._make_signed_manifest()
        manifest["version"] = "9.9.9"  # tamper
        self.assertFalse(verify_manifest_authenticity(manifest, public_key_hex=pub_hex))

    def test_tampered_url_rejected(self):
        manifest, pub_hex = self._make_signed_manifest()
        manifest["assets"][0]["url"] = "https://evil.example.com/malware.zip"
        self.assertFalse(verify_manifest_authenticity(manifest, public_key_hex=pub_hex))

    def test_tampered_sha256_rejected(self):
        manifest, pub_hex = self._make_signed_manifest()
        manifest["assets"][0]["sha256"] = "b" * 64
        self.assertFalse(verify_manifest_authenticity(manifest, public_key_hex=pub_hex))

    def test_manifest_from_dict_requires_signature(self):
        """ReleaseManifest.from_dict should reject an unsigned manifest when require_signature=True."""
        manifest_dict = {
            "version": "1.0.0-beta.1",
            "channel": "beta",
            "assets": [{
                "architecture": "x64",
                "url": "https://github.com/example/test.zip",
                "sha256": "a" * 64,
                "filename": "test.zip",
            }],
        }
        with self.assertRaises(ManifestError):
            ReleaseManifest.from_dict(manifest_dict, require_signature=True)

    def test_manifest_from_dict_signed(self):
        manifest_dict, pub_hex = self._make_signed_manifest()
        result = ReleaseManifest.from_dict(manifest_dict, require_signature=True, public_key_hex=pub_hex)
        self.assertEqual(result.version, "1.0.0-beta.1")
        self.assertEqual(result.channel, "beta")

    def test_manifest_from_dict_no_signature_allowed(self):
        """When signature is not required, unsigned manifests should parse."""
        manifest_dict = {
            "version": "1.0.0-beta.1",
            "channel": "beta",
            "assets": [{
                "architecture": "x64",
                "url": "https://github.com/example/test.zip",
                "sha256": "a" * 64,
                "filename": "test.zip",
            }],
        }
        result = ReleaseManifest.from_dict(manifest_dict, require_signature=False)
        self.assertEqual(result.version, "1.0.0-beta.1")


# ============================================================
# Manifest Schema Validation
# ============================================================

class TestManifestValidation(unittest.TestCase):

    def test_http_url_rejected(self):
        data = {
            "version": "1.0.0",
            "channel": "stable",
            "assets": [{
                "architecture": "x64",
                "url": "http://insecure.example.com/file.zip",
                "sha256": "a" * 64,
                "filename": "file.zip",
            }],
        }
        with self.assertRaises(ManifestError):
            ReleaseManifest.from_dict(data, require_signature=False)

    def test_path_traversal_filename_rejected(self):
        data = {
            "version": "1.0.0",
            "channel": "stable",
            "assets": [{
                "architecture": "x64",
                "url": "https://example.com/file.zip",
                "sha256": "a" * 64,
                "filename": "../../../etc/passwd",
            }],
        }
        with self.assertRaises(ManifestError):
            ReleaseManifest.from_dict(data, require_signature=False)

    def test_invalid_sha256_rejected(self):
        data = {
            "version": "1.0.0",
            "channel": "stable",
            "assets": [{
                "architecture": "x64",
                "url": "https://example.com/file.zip",
                "sha256": "not-a-valid-hash",
                "filename": "file.zip",
            }],
        }
        with self.assertRaises(ManifestError):
            ReleaseManifest.from_dict(data, require_signature=False)

    def test_missing_version_rejected(self):
        data = {
            "channel": "stable",
            "assets": [{
                "architecture": "x64",
                "url": "https://example.com/file.zip",
                "sha256": "a" * 64,
                "filename": "file.zip",
            }],
        }
        with self.assertRaises(ManifestError):
            ReleaseManifest.from_dict(data, require_signature=False)


# ============================================================
# Version Configuration
# ============================================================

class TestVersionConfiguration(unittest.TestCase):

    def test_configured_version(self):
        v = get_version()
        vj = PROJECT_ROOT / "version.json"
        expected = json.loads(vj.read_text(encoding="utf-8"))["version"]
        self.assertEqual(v, expected)

    def test_version_json_matches(self):
        vj = PROJECT_ROOT / "version.json"
        data = json.loads(vj.read_text(encoding="utf-8"))
        self.assertEqual(data["version"], get_version())


if __name__ == "__main__":
    unittest.main()
