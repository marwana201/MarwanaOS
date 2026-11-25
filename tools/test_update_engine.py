"""Isolated end-to-end tests for the signed update engine.

Uses an EPHEMERAL Ed25519 test keypair (never the official key), temporary
install/work/backup directories and local package files.  No network access,
no real installation is touched.
"""

import hashlib
import io
import json
import shutil
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import ed25519

from updater.integrity import canonicalize_manifest_payload
from updater.manifest import ManifestError, ReleaseManifest
from updater.orchestrator import UpdateEngine, UpdateEngineError
from updater.package import PackageError, extract_package, validate_archive


def make_keypair():
    priv = ed25519.Ed25519PrivateKey.generate()
    pub_hex = priv.public_key().public_bytes(
        serialization.Encoding.Raw, serialization.PublicFormat.Raw
    ).hex()
    return priv, pub_hex


def sign_manifest(priv, manifest: dict) -> dict:
    payload = canonicalize_manifest_payload(manifest)
    manifest["ed25519_signature"] = priv.sign(payload).hex()
    return manifest


def make_release_zip(path: Path, version: str, exe_content: bytes = b"MZ-fake") -> str:
    """Create a minimal release zip; returns its SHA-256."""
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("MarwanaOS.exe", exe_content)
        z.writestr("_internal/version.json", json.dumps({"version": version}))
        z.writestr("LICENSE", "test")
        z.writestr("INSTALL.md", "test")
    return hashlib.sha256(path.read_bytes()).hexdigest()


def make_install(root: Path, version: str = "1.0.0-beta.1") -> Path:
    install = root / "install"
    (install / "_internal").mkdir(parents=True)
    (install / "MarwanaOS.exe").write_bytes(b"MZ-old")
    (install / "_internal" / "version.json").write_text(json.dumps({"version": version}))
    return install


class FakeProcess:
    def __init__(self, exit_code=None, pid=43210):
        self._exit_code = exit_code
        self.pid = pid

    def poll(self):
        return self._exit_code


class UpdateEngineTests(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="mos-update-test-"))
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.priv, self.pub_hex = make_keypair()
        self.install = make_install(self.tmp)
        self.data_dir = self.tmp / "userdata"
        self.data_dir.mkdir()
        (self.data_dir / "settings.json").write_text('{"keep": true}')
        self.work = self.tmp / "work"
        self.backups = self.tmp / "backups"
        self.marker_dir = self.tmp / "boot-markers"
        self._next_pid = 40000
        self.pkg = self.tmp / "pkg.zip"
        self.launches = []

    def _engine(self, **overrides):
        kwargs = dict(
            install_dir=self.install,
            backup_root=self.backups,
            work_root=self.work,
            startup_timeout=0.2,
            marker_dir=self.marker_dir,
            download_fn=lambda url, dest: shutil.copyfile(url, dest),
            launch_fn=self._launch_with_marker,
            sleep_fn=lambda s: None,
        )
        kwargs.update(overrides)
        return UpdateEngine(**kwargs)

    def _launch_with_marker(self, exe):
        """Simulate a healthy launch: process stays alive AND writes its marker."""
        self.launches.append(exe)
        self._next_pid += 1
        proc = FakeProcess(pid=self._next_pid)
        self._write_marker(proc.pid, exe)
        return proc

    def _write_marker(self, pid, exe, version="1.0.0-beta.2"):
        self.marker_dir.mkdir(parents=True, exist_ok=True)
        (self.marker_dir / f"boot-ok-{pid}.json").write_text(
            json.dumps({"pid": pid, "exe": str(Path(exe)), "version": version}),
            encoding="utf-8",
        )

    def _manifest_dict(self, version="1.0.0-beta.2", sha="0" * 64):
        return {
            "version": version,
            "channel": "beta",
            "release_notes": "test release",
            "assets": [{
                "architecture": "x64",
                "url": "https://example.com/MarwanaOS.zip",
                "sha256": sha,
                "filename": "MarwanaOS.zip",
            }],
        }

    def _signed_manifest(self, version="1.0.0-beta.2", sha="0" * 64):
        return ReleaseManifest.from_dict(
            sign_manifest(self.priv, self._manifest_dict(version, sha)),
            public_key_hex=self.pub_hex,
        )

    # --------------------------------------------------------------
    def test_successful_update_beta1_to_beta2(self):
        sha = make_release_zip(self.pkg, "1.0.0-beta.2")
        manifest = self._signed_manifest("1.0.0-beta.2", sha)
        result = self._engine().run(manifest, str(self.pkg), sha, "1.0.0-beta.1")
        self.assertTrue(result.success, result.message)
        self.assertEqual(result.version, "1.0.0-beta.2")
        # New version installed.
        self.assertEqual(
            json.loads((self.install / "_internal" / "version.json").read_text())["version"],
            "1.0.0-beta.2",
        )
        # Relaunch happened.
        self.assertEqual(len(self.launches), 1)
        # Backup was created.
        self.assertTrue(any(self.backups.iterdir()))
        # User data untouched.
        self.assertEqual((self.data_dir / "settings.json").read_text(), '{"keep": true}')

    def test_wrong_sha256_rejected_and_install_untouched(self):
        make_release_zip(self.pkg, "1.0.0-beta.2")
        manifest = self._signed_manifest("1.0.0-beta.2", "f" * 64)
        result = self._engine().run(manifest, str(self.pkg), "f" * 64, "1.0.0-beta.1")
        self.assertFalse(result.success)
        self.assertIn("SHA-256", result.message)
        # Original install intact, no relaunch (parent never released).
        self.assertEqual(len(self.launches), 0)
        self.assertEqual(
            json.loads((self.install / "_internal" / "version.json").read_text())["version"],
            "1.0.0-beta.1",
        )

    def test_unsigned_manifest_rejected(self):
        with self.assertRaises(ManifestError):
            ReleaseManifest.from_dict(self._manifest_dict(), public_key_hex=self.pub_hex)

    def test_invalid_signature_rejected(self):
        data = self._manifest_dict()
        data["ed25519_signature"] = "00" * 64
        with self.assertRaises(ManifestError):
            ReleaseManifest.from_dict(data, public_key_hex=self.pub_hex)

    def test_tampered_manifest_rejected(self):
        manifest = sign_manifest(self.priv, self._manifest_dict())
        manifest["version"] = "9.9.9"
        with self.assertRaises(ManifestError):
            ReleaseManifest.from_dict(manifest, public_key_hex=self.pub_hex)

    def test_downgrade_refused(self):
        sha = make_release_zip(self.pkg, "1.0.0-beta.1")
        manifest = self._signed_manifest("1.0.0-beta.1", sha)
        result = self._engine().run(manifest, str(self.pkg), sha, "1.0.0-beta.1")
        self.assertFalse(result.success)
        self.assertIn("downgrade", result.message.lower())

    def test_prerelease_ordering_beta2_newer_than_beta1(self):
        from updater.update_checker import newer_than
        self.assertTrue(newer_than("1.0.0-beta.2", "1.0.0-beta.1"))
        self.assertFalse(newer_than("1.0.0-beta.1", "1.0.0"))
        self.assertTrue(newer_than("1.0.0", "1.0.0-beta.1"))

    def test_path_traversal_zip_rejected(self):
        evil = self.tmp / "evil.zip"
        with zipfile.ZipFile(evil, "w") as z:
            z.writestr("MarwanaOS.exe", b"MZ")
            z.writestr("../escape.txt", b"pwned")
        with self.assertRaises(PackageError):
            validate_archive(evil)
        dest = self.tmp / "extract"
        with self.assertRaises(PackageError):
            extract_package(evil, dest)
        self.assertFalse((self.tmp / "escape.txt").exists())

    def test_absolute_path_zip_rejected(self):
        evil = self.tmp / "evil2.zip"
        with zipfile.ZipFile(evil, "w") as z:
            z.writestr("MarwanaOS.exe", b"MZ")
            z.writestr("/abs/path.txt", b"x")
        with self.assertRaises(PackageError):
            validate_archive(evil)

    def test_corrupt_zip_rejected(self):
        bad = self.tmp / "bad.zip"
        bad.write_bytes(b"not a zip at all")
        with self.assertRaises(PackageError):
            validate_archive(bad)

    def test_missing_exe_rejected(self):
        noexe = self.tmp / "noexe.zip"
        with zipfile.ZipFile(noexe, "w") as z:
            z.writestr("readme.txt", b"hi")
        with self.assertRaises(PackageError):
            validate_archive(noexe)

    def test_package_content_version_mismatch_rejected_before_swap(self):
        # Package claims beta.2 in the manifest but its embedded
        # version.json says beta.3 — rejected before anything is touched.
        mismatch = self.tmp / "mismatch.zip"
        with zipfile.ZipFile(mismatch, "w", zipfile.ZIP_DEFLATED) as z:
            z.writestr("MarwanaOS.exe", b"MZ-new")
            z.writestr("_internal/version.json", json.dumps({"version": "1.0.0-beta.3"}))
        sha = hashlib.sha256(mismatch.read_bytes()).hexdigest()
        manifest = self._signed_manifest("1.0.0-beta.2", sha)
        result = self._engine().run(manifest, str(mismatch), sha, "1.0.0-beta.1")
        self.assertFalse(result.success)
        self.assertIn("version mismatch", result.message.lower())
        # Install never swapped, no relaunch.
        self.assertEqual(len(self.launches), 0)
        self.assertEqual(
            json.loads((self.install / "_internal" / "version.json").read_text())["version"],
            "1.0.0-beta.1",
        )

    def test_network_failure_is_safe(self):
        def _boom(url, dest):
            raise OSError("no network")
        sha = "0" * 64
        manifest = self._signed_manifest("1.0.0-beta.2", sha)
        result = self._engine(download_fn=_boom).run(manifest, "https://x/y.zip", sha, "1.0.0-beta.1")
        self.assertFalse(result.success)
        self.assertEqual(len(self.launches), 0)

    def test_crash_after_install_triggers_rollback(self):
        sha = make_release_zip(self.pkg, "1.0.0-beta.2")
        manifest = self._signed_manifest("1.0.0-beta.2", sha)
        engine = self._engine(
            launch_fn=lambda exe: self.launches.append(exe) or FakeProcess(exit_code=1)
        )
        result = engine.run(manifest, str(self.pkg), sha, "1.0.0-beta.1")
        self.assertFalse(result.success)
        self.assertIn("exited during startup", result.message)
        self.assertEqual(
            json.loads((self.install / "_internal" / "version.json").read_text())["version"],
            "1.0.0-beta.1",
        )
        # Failed launch + rollback relaunch of the restored version.
        self.assertEqual(len(self.launches), 2)

    def test_backup_preserves_previous_files(self):
        sha = make_release_zip(self.pkg, "1.0.0-beta.2")
        manifest = self._signed_manifest("1.0.0-beta.2", sha)
        self._engine().run(manifest, str(self.pkg), sha, "1.0.0-beta.1")
        # Backup dir contains the old exe.
        found = any(
            (b / "MarwanaOS.exe").is_file() for b in self.backups.iterdir() if b.is_dir()
        )
        self.assertTrue(found)

    # --------------------------------------------------------------
    # Boot-marker startup verification
    # --------------------------------------------------------------
    def test_modal_dialog_alive_process_rolls_back(self):
        """Process stays alive on an error dialog but never writes a marker:
        this is the beta.2.1 failure mode — must NOT count as success."""
        sha = make_release_zip(self.pkg, "1.0.0-beta.2")
        manifest = self._signed_manifest("1.0.0-beta.2", sha)

        def _stuck_launch(exe):
            self.launches.append(exe)
            return FakeProcess(exit_code=None, pid=55555)  # alive forever, no marker

        engine = self._engine(
            launch_fn=_stuck_launch,
            startup_timeout=0.1,
        )
        result = engine.run(manifest, str(self.pkg), sha, "1.0.0-beta.1")
        self.assertFalse(result.success)
        self.assertIn("Startup verification failed", result.message)
        self.assertIn("No boot marker", result.message)
        # Rolled back to the previous working version.
        self.assertEqual(
            json.loads((self.install / "_internal" / "version.json").read_text())["version"],
            "1.0.0-beta.1",
        )
        # Stuck launch + rollback relaunch of restored version.
        self.assertEqual(len(self.launches), 2)

    def test_stale_marker_is_cleared_before_launch(self):
        """A marker left by an earlier run (recycled pid) must not pass."""
        sha = make_release_zip(self.pkg, "1.0.0-beta.2")
        manifest = self._signed_manifest("1.0.0-beta.2", sha)
        self.marker_dir.mkdir(parents=True, exist_ok=True)
        (self.marker_dir / "boot-ok-40001.json").write_text(
            json.dumps({"pid": 40001, "exe": "stale", "version": "old"}),
            encoding="utf-8",
        )

        def _no_marker_launch(exe):
            self.launches.append(exe)
            return FakeProcess(exit_code=None, pid=40001)  # same pid, no fresh marker

        engine = self._engine(launch_fn=_no_marker_launch, startup_timeout=0.1)
        result = engine.run(manifest, str(self.pkg), sha, "1.0.0-beta.1")
        self.assertFalse(result.success)
        self.assertIn("No boot marker", result.message)

    def test_success_reports_boot_marker_detail(self):
        sha = make_release_zip(self.pkg, "1.0.0-beta.2")
        manifest = self._signed_manifest("1.0.0-beta.2", sha)
        result = self._engine().run(manifest, str(self.pkg), sha, "1.0.0-beta.1")
        self.assertTrue(result.success, result.message)
        self.assertIn("Boot marker received", result.message)


class SingleInstanceTests(unittest.TestCase):
    def test_mutex_blocks_second_instance(self):
        import updater_app
        first = updater_app._single_instance()
        second = updater_app._single_instance()
        self.assertFalse(first)
        self.assertTrue(second)


if __name__ == "__main__":
    unittest.main(verbosity=2)
