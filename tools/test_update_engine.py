"""Isolated end-to-end tests for the signed update engine.

Uses an EPHEMERAL Ed25519 test keypair (never the official key), temporary
install/work/backup directories and local package files.  No network access,
no real installation is touched.
"""

import hashlib
import io
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
import unittest
import zipfile
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import ed25519

from updater.integrity import canonicalize_manifest_payload
from updater.manifest import ManifestError, ReleaseManifest
from updater.orchestrator import (
    EngineResult,
    UpdateEngine,
    UpdateEngineError,
    _retry_fs,
    _terminate_process,
    _wait_for_pid_exit,
)
from updater.rollback import RollbackError, create_backup, restore_backup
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
    def __init__(self, exit_code=None, pid=43210,
                 ignore_terminate=False, ignore_kill=False):
        self._exit_code = exit_code
        self.pid = pid
        self.ignore_terminate = ignore_terminate
        self.ignore_kill = ignore_kill
        self.terminate_calls = 0
        self.kill_calls = 0

    def poll(self):
        return self._exit_code

    def terminate(self):
        self.terminate_calls += 1
        if not self.ignore_terminate and self._exit_code is None:
            self._exit_code = -15

    def kill(self):
        self.kill_calls += 1
        if not self.ignore_kill and self._exit_code is None:
            self._exit_code = -9

    def wait(self, timeout=None):
        if self._exit_code is None:
            raise subprocess.TimeoutExpired(cmd="fake", timeout=timeout)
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

    def _write_marker(self, pid, exe, version="1.0.0-beta.2", **extra):
        self.marker_dir.mkdir(parents=True, exist_ok=True)
        data = {"pid": pid, "exe": str(Path(exe)), "version": version,
                "timestamp": time.time()}
        data.update(extra)
        (self.marker_dir / f"boot-ok-{pid}.json").write_text(
            json.dumps(data), encoding="utf-8",
        )

    def _launch_with_marker_overrides(self, exe, raw=None, **overrides):
        """Fake launch whose marker content is fully controlled by the test."""
        self.launches.append(exe)
        self._next_pid += 1
        proc = FakeProcess(pid=self._next_pid)
        self.marker_dir.mkdir(parents=True, exist_ok=True)
        path = self.marker_dir / f"boot-ok-{proc.pid}.json"
        if raw is not None:
            path.write_text(raw, encoding="utf-8")
        else:
            data = {"pid": proc.pid, "exe": str(Path(exe)),
                    "version": "1.0.0-beta.2", "timestamp": time.time()}
            data.update(overrides)
            path.write_text(json.dumps(data), encoding="utf-8")
        return proc

    def _expect_startup_rollback(self, launch_fn):
        """Run an update whose launch must fail startup verification."""
        sha = make_release_zip(self.pkg, "1.0.0-beta.2")
        manifest = self._signed_manifest("1.0.0-beta.2", sha)
        engine = self._engine(launch_fn=launch_fn, startup_timeout=0.1)
        result = engine.run(manifest, str(self.pkg), sha, "1.0.0-beta.1")
        self.assertFalse(result.success)
        self.assertIn("Startup verification failed", result.message)
        self.assertIn("No boot marker", result.message)
        self.assertEqual(
            json.loads((self.install / "_internal" / "version.json").read_text())["version"],
            "1.0.0-beta.1",
        )
        return result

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

    # --------------------------------------------------------------
    # Marker validation (B7) — invalid markers must never succeed
    # --------------------------------------------------------------
    def test_marker_wrong_pid_rejected(self):
        self._expect_startup_rollback(
            lambda exe: self._launch_with_marker_overrides(exe, pid=1))

    def test_marker_wrong_version_rejected(self):
        self._expect_startup_rollback(
            lambda exe: self._launch_with_marker_overrides(exe, version="9.9.9"))

    def test_marker_missing_timestamp_rejected(self):
        self._expect_startup_rollback(
            lambda exe: self._launch_with_marker_overrides(exe, timestamp=None))

    def test_marker_bool_timestamp_rejected(self):
        self._expect_startup_rollback(
            lambda exe: self._launch_with_marker_overrides(exe, timestamp=True))

    def test_marker_future_timestamp_rejected(self):
        self._expect_startup_rollback(
            lambda exe: self._launch_with_marker_overrides(
                exe, timestamp=time.time() + 3600))

    def test_marker_stale_timestamp_rejected(self):
        self._expect_startup_rollback(
            lambda exe: self._launch_with_marker_overrides(
                exe, timestamp=time.time() - 400))

    def test_marker_nonfinite_timestamp_rejected(self):
        self._expect_startup_rollback(
            lambda exe: self._launch_with_marker_overrides(
                exe, timestamp=float("inf")))

    def test_marker_invalid_json_rejected(self):
        self._expect_startup_rollback(
            lambda exe: self._launch_with_marker_overrides(exe, raw="{not json"))

    def test_marker_non_dict_json_rejected(self):
        self._expect_startup_rollback(
            lambda exe: self._launch_with_marker_overrides(exe, raw="[1, 2, 3]"))

    def test_marker_missing_version_field_rejected(self):
        def _launch(exe):
            self.launches.append(exe)
            self._next_pid += 1
            proc = FakeProcess(pid=self._next_pid)
            self.marker_dir.mkdir(parents=True, exist_ok=True)
            (self.marker_dir / f"boot-ok-{proc.pid}.json").write_text(
                json.dumps({"pid": proc.pid, "timestamp": time.time()}),
                encoding="utf-8")
            return proc
        self._expect_startup_rollback(_launch)

    # --------------------------------------------------------------
    # Rollback preservation
    # --------------------------------------------------------------
    def test_failed_rollback_preserves_backup(self):
        """If restore itself fails, the backup must remain for recovery."""
        sha = make_release_zip(self.pkg, "1.0.0-beta.2")
        manifest = self._signed_manifest("1.0.0-beta.2", sha)

        def _stuck_launch(exe):
            self.launches.append(exe)
            return FakeProcess(exit_code=None, pid=55555)

        engine = self._engine(launch_fn=_stuck_launch, startup_timeout=0.1)
        with mock.patch("updater.orchestrator.restore_backup",
                        side_effect=OSError("restore failed")):
            result = engine.run(manifest, str(self.pkg), sha, "1.0.0-beta.1")
        self.assertFalse(result.success)
        self.assertIn("rollback", result.message.lower())
        backups = [b for b in self.backups.iterdir() if b.is_dir()]
        self.assertTrue(backups, "backup must be preserved when rollback fails")

    # --------------------------------------------------------------
    # Child termination before rollback (Fase 3H.1R)
    # --------------------------------------------------------------
    def _stuck_launch_with_proc(self, **proc_kwargs):
        procs = []

        def _launch(exe):
            self.launches.append(exe)
            proc = FakeProcess(exit_code=None, pid=55555, **proc_kwargs)
            procs.append(proc)
            return proc

        return _launch, procs

    def test_alive_child_terminated_before_rollback(self):
        """A still-running child must be terminated so rollback can delete
        locked files — terminate() once, no kill needed."""
        launch, procs = self._stuck_launch_with_proc()
        result = self._expect_startup_rollback(launch)
        child = procs[0]  # first launch = the new app; second = rollback relaunch
        self.assertEqual(child.terminate_calls, 1)
        self.assertEqual(child.kill_calls, 0)
        # Rollback actually ran: old version restored + old app relaunched.
        self.assertEqual(len(self.launches), 2)
        self.assertEqual(len(procs), 2)
        self.assertEqual(procs[1].terminate_calls, 0,
                         "rollback relaunch must never be terminated")

    def test_terminate_timeout_falls_back_to_kill(self):
        launch, procs = self._stuck_launch_with_proc(ignore_terminate=True)
        self._expect_startup_rollback(launch)
        self.assertEqual(procs[0].terminate_calls, 1)
        self.assertEqual(procs[0].kill_calls, 1)
        self.assertEqual(procs[1].terminate_calls, 0)
        self.assertEqual(procs[1].kill_calls, 0)

    def test_already_exited_child_not_terminated(self):
        procs = []

        def _launch(exe):
            self.launches.append(exe)
            proc = FakeProcess(exit_code=1, pid=55555)
            procs.append(proc)
            return proc

        sha = make_release_zip(self.pkg, "1.0.0-beta.2")
        manifest = self._signed_manifest("1.0.0-beta.2", sha)
        engine = self._engine(launch_fn=_launch, startup_timeout=0.1)
        engine.run(manifest, str(self.pkg), sha, "1.0.0-beta.1")
        self.assertEqual(procs[0].terminate_calls, 0)
        self.assertEqual(procs[0].kill_calls, 0)

    def test_unterminable_child_skips_rollback_and_keeps_backup(self):
        """If the child cannot be confirmed dead, rollback must NOT delete
        possibly-locked files; backup is preserved for manual recovery."""
        launch, _holder = self._stuck_launch_with_proc(
            ignore_terminate=True, ignore_kill=True)
        sha = make_release_zip(self.pkg, "1.0.0-beta.2")
        manifest = self._signed_manifest("1.0.0-beta.2", sha)
        engine = self._engine(launch_fn=launch, startup_timeout=0.1)
        result = engine.run(manifest, str(self.pkg), sha, "1.0.0-beta.1")
        self.assertFalse(result.success)
        self.assertIn("could not be terminated", result.message)
        self.assertIn("rollback skipped", result.message)
        # Install files left untouched (new version still in place, readable).
        self.assertEqual(
            json.loads((self.install / "_internal" / "version.json").read_text())["version"],
            "1.0.0-beta.2",
        )
        backups = [b for b in self.backups.iterdir() if b.is_dir()]
        self.assertTrue(backups, "backup must be preserved")

    def test_rollback_retries_transient_file_lock(self):
        """A transient PermissionError during rollback file ops (observed
        live as WinError 5 right after child termination) must be retried,
        not treated as fatal."""
        launch, _procs = self._stuck_launch_with_proc()
        real_rmtree = shutil.rmtree
        state = {"failed_once": False}

        def flaky_rmtree(path, *args, **kwargs):
            if (not state["failed_once"]
                    and Path(path) == self.install):
                state["failed_once"] = True
                raise PermissionError(13, "locked by another process", str(path))
            return real_rmtree(path, *args, **kwargs)

        sha = make_release_zip(self.pkg, "1.0.0-beta.2")
        manifest = self._signed_manifest("1.0.0-beta.2", sha)
        engine = self._engine(launch_fn=launch, startup_timeout=0.1)
        with mock.patch("shutil.rmtree", side_effect=flaky_rmtree):
            result = engine.run(manifest, str(self.pkg), sha, "1.0.0-beta.1")
        self.assertFalse(result.success)
        self.assertIn("Attempting rollback", result.message)
        self.assertNotIn("Rollback also failed", result.message)
        # Old version fully restored despite the transient lock.
        self.assertEqual(
            json.loads((self.install / "_internal" / "version.json").read_text())["version"],
            "1.0.0-beta.1",
        )


class RetryFsTests(unittest.TestCase):
    def test_retries_transient_permission_error(self):
        calls = {"n": 0}

        def op():
            calls["n"] += 1
            if calls["n"] < 3:
                raise PermissionError(13, "denied")
            return "ok"

        self.assertEqual(_retry_fs(op, attempts=5, delay=0.01), "ok")
        self.assertEqual(calls["n"], 3)

    def test_non_transient_error_raises_immediately(self):
        calls = {"n": 0}

        def op():
            calls["n"] += 1
            raise FileNotFoundError("gone")

        with self.assertRaises(FileNotFoundError):
            _retry_fs(op, attempts=5, delay=0.01)
        self.assertEqual(calls["n"], 1)

    def test_gives_up_after_attempts(self):
        calls = {"n": 0}

        def op():
            calls["n"] += 1
            raise PermissionError(13, "denied")

        with self.assertRaises(PermissionError):
            _retry_fs(op, attempts=3, delay=0.01)
        self.assertEqual(calls["n"], 3)


class RestoreBackupRetryTests(unittest.TestCase):
    """Per-operation transient-lock retries inside restore_backup (3H.5R-B)."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.install = self.root / "install"
        self.backups = self.root / "backups"
        self.install.mkdir()
        (self.install / "app.txt").write_text("old")
        self.backup = create_backup(self.install, self.backups)
        (self.install / "app.txt").write_text("damaged")
        self.failed = self.root / "install.failed"

    def test_copytree_two_transient_errors_then_success(self):
        real_copy = shutil.copytree
        calls = []

        def flaky_copy(src, dst, *args, **kwargs):
            calls.append((dst, Path(dst).exists()))
            if len(calls) <= 2:
                Path(dst).mkdir(parents=True, exist_ok=True)
                (Path(dst) / "partial.txt").write_text("partial")
                raise PermissionError(13, "locked by another process")
            return real_copy(src, dst, *args, **kwargs)

        with mock.patch("shutil.copytree", side_effect=flaky_copy):
            restore_backup(self.backup, self.install)

        self.assertEqual(len(calls), 3)
        # Partial install was removed before every retry: dst absent at
        # call time for attempts 2 and 3.
        self.assertFalse(calls[1][1])
        self.assertFalse(calls[2][1])
        self.assertEqual((self.install / "app.txt").read_text(), "old")
        # Quarantined old install (.failed) was never deleted by retries.
        self.assertEqual((self.failed / "app.txt").read_text(), "damaged")
        # Backup untouched.
        self.assertEqual((self.backup / "app.txt").read_text(), "old")

    def test_copytree_permanent_lock_exhausts_and_restores_quarantine(self):
        def always_locked(src, dst, *args, **kwargs):
            Path(dst).mkdir(parents=True, exist_ok=True)
            (Path(dst) / "partial.txt").write_text("partial")
            raise PermissionError(13, "locked by another process")

        with mock.patch("shutil.copytree", side_effect=always_locked), \
                mock.patch("updater.rollback.time.sleep"):
            with self.assertRaises(RollbackError) as ctx:
                restore_backup(self.backup, self.install)

        self.assertIn("after 30 attempts", str(ctx.exception))
        self.assertIsInstance(ctx.exception.__cause__, PermissionError)
        # Quarantine restore ran: old install is back in place.
        self.assertEqual((self.install / "app.txt").read_text(), "damaged")
        # .failed consumed by the restore-back; backup still intact.
        self.assertTrue((self.backup / "app.txt").is_file())

    def test_copytree_non_transient_error_stops_immediately(self):
        with mock.patch("shutil.copytree",
                        side_effect=FileNotFoundError("gone")) as copy_mock:
            with self.assertRaises(RollbackError):
                restore_backup(self.backup, self.install)
        self.assertEqual(copy_mock.call_count, 1)
        self.assertEqual((self.install / "app.txt").read_text(), "damaged")

    def test_partial_cleanup_failure_stops_immediately(self):
        real_rmtree = shutil.rmtree
        install_str = str(self.install)

        def locked_rmtree(path, *args, **kwargs):
            if str(path) == install_str:
                raise PermissionError(13, "still locked")
            return real_rmtree(path, *args, **kwargs)

        def partial_copy(src, dst, *args, **kwargs):
            Path(dst).mkdir(parents=True, exist_ok=True)
            (Path(dst) / "partial.txt").write_text("partial")
            raise PermissionError(13, "locked by another process")

        with mock.patch("shutil.copytree", side_effect=partial_copy) as copy_mock, \
                mock.patch("shutil.rmtree", side_effect=locked_rmtree):
            with self.assertRaises(RollbackError):
                restore_backup(self.backup, self.install)
        # No retry into an uncertain state: copytree ran exactly once.
        self.assertEqual(copy_mock.call_count, 1)
        # Quarantine and backup both preserved.
        self.assertEqual((self.failed / "app.txt").read_text(), "damaged")
        self.assertTrue((self.backup / "app.txt").is_file())

    def test_rmtree_failed_transient_error_retried(self):
        self.failed.mkdir()
        (self.failed / "stale.txt").write_text("stale")
        real_rmtree = shutil.rmtree
        state = {"failed_once": False}

        def flaky_rmtree(path, *args, **kwargs):
            if (not state["failed_once"]
                    and Path(path) == self.failed):
                state["failed_once"] = True
                raise PermissionError(13, "locked")
            return real_rmtree(path, *args, **kwargs)

        with mock.patch("shutil.rmtree", side_effect=flaky_rmtree):
            restore_backup(self.backup, self.install)
        self.assertTrue(state["failed_once"])
        self.assertEqual((self.install / "app.txt").read_text(), "old")

    def test_install_replace_transient_error_retried(self):
        real_replace = Path.replace
        state = {"n": 0}

        def flaky_replace(self_path, target):
            state["n"] += 1
            if state["n"] == 1:
                raise PermissionError(13, "locked")
            return real_replace(self_path, target)

        with mock.patch.object(Path, "replace", flaky_replace):
            restore_backup(self.backup, self.install)
        self.assertEqual(state["n"], 2)
        self.assertEqual((self.install / "app.txt").read_text(), "old")

    def test_quarantine_replace_transient_then_success(self):
        real_replace = Path.replace
        real_copy = shutil.copytree
        replace_calls = {"n": 0}

        def failing_copy(src, dst, *args, **kwargs):
            raise FileNotFoundError("gone")

        def flaky_replace(self_path, target):
            replace_calls["n"] += 1
            # Calls: 1 = install->failed (succeeds), 2-3 = failed->install retries.
            if replace_calls["n"] in (2, 3):
                raise PermissionError(13, "locked")
            return real_replace(self_path, target)

        with mock.patch("shutil.copytree", side_effect=failing_copy), \
                mock.patch.object(Path, "replace", flaky_replace), \
                mock.patch("updater.rollback.time.sleep"):
            with self.assertRaises(RollbackError):
                restore_backup(self.backup, self.install)
        self.assertEqual(replace_calls["n"], 4)
        # Quarantine restore succeeded after retries: old install back.
        self.assertEqual((self.install / "app.txt").read_text(), "damaged")

    def test_quarantine_replace_permanent_failure_keeps_failed_and_backup(self):
        real_replace = Path.replace
        replace_calls = {"n": 0}

        def failing_copy(src, dst, *args, **kwargs):
            raise FileNotFoundError("gone")

        def flaky_replace(self_path, target):
            replace_calls["n"] += 1
            if replace_calls["n"] >= 2:  # failed->install always locked
                raise PermissionError(13, "locked")
            return real_replace(self_path, target)

        with mock.patch("shutil.copytree", side_effect=failing_copy), \
                mock.patch.object(Path, "replace", flaky_replace), \
                mock.patch("updater.rollback.time.sleep"):
            with self.assertRaises(RollbackError):
                restore_backup(self.backup, self.install)
        # .failed and backup both survive a failed restore attempt.
        self.assertEqual((self.failed / "app.txt").read_text(), "damaged")
        self.assertTrue((self.backup / "app.txt").is_file())

    @unittest.skipUnless(sys.platform == "win32", "Windows-only")
    def test_restore_backup_real_file_lock(self):
        """A genuinely locked file must produce bounded retries, a
        RollbackError, and zero destruction — then succeed once released."""
        stale = self.failed
        stale.mkdir()
        locked_file = stale / "locked.txt"
        locked_file.write_text("x")
        handle = open(locked_file, "rb")
        try:
            with mock.patch("updater.rollback.time.sleep"):
                with self.assertRaises(RollbackError):
                    restore_backup(self.backup, self.install)
        finally:
            handle.close()
        # Nothing was destroyed while the lock was held.
        self.assertEqual((self.install / "app.txt").read_text(), "damaged")
        self.assertTrue((self.failed / "locked.txt").is_file())
        self.assertTrue((self.backup / "app.txt").is_file())
        # Same restore succeeds once the handle is released.
        restore_backup(self.backup, self.install)
        self.assertEqual((self.install / "app.txt").read_text(), "old")


class ChildTerminationTests(unittest.TestCase):
    """Real Windows process termination — not mocked."""

    @unittest.skipUnless(sys.platform == "win32", "Windows-only")
    def test_terminates_real_child_process(self):
        proc = subprocess.Popen(
            [sys.executable, "-c", "import time; time.sleep(60)"])
        try:
            self.assertTrue(_terminate_process(proc, grace=5.0))
            self.assertIsNotNone(proc.poll())
        finally:
            if proc.poll() is None:
                proc.kill()

    @unittest.skipUnless(sys.platform == "win32", "Windows-only")
    def test_already_exited_process_returns_true(self):
        proc = subprocess.Popen([sys.executable, "-c", "pass"])
        proc.wait(timeout=10)
        self.assertTrue(_terminate_process(proc, grace=1.0))


class UpdaterAppArgTests(unittest.TestCase):
    """CLI argument resolution for --startup-timeout / --verify-delay (B3/B6)."""

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="mos-updater-app-"))
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.install = make_install(self.tmp)

    def _startup_timeout_for(self, extra_argv):
        import updater_app
        captured = {}

        class _FakeEngine:
            def __init__(self, **kwargs):
                captured.update(kwargs)

            def run(self, manifest, url, sha256, current):
                return EngineResult(True, "ok")

        manifest = mock.Mock()
        manifest.asset_for.return_value = SimpleNamespace(
            url="https://example.com/x.zip", sha256="ab" * 32,
            filename="x.zip")
        argv = ["--install-dir", str(self.install)] + extra_argv
        with mock.patch.object(updater_app, "_single_instance",
                               return_value=False), \
             mock.patch.object(updater_app, "_load_manifest",
                               return_value=manifest), \
             mock.patch.object(updater_app, "UpdateEngine", _FakeEngine):
            code = updater_app.main(argv)
        self.assertEqual(code, 0)
        return captured["startup_timeout"]

    def test_startup_timeout_flag(self):
        self.assertEqual(self._startup_timeout_for(["--startup-timeout", "5"]), 5.0)

    def test_verify_delay_alias(self):
        self.assertEqual(self._startup_timeout_for(["--verify-delay", "7"]), 7.0)

    def test_startup_timeout_wins_over_alias(self):
        self.assertEqual(
            self._startup_timeout_for(
                ["--startup-timeout", "5", "--verify-delay", "7"]),
            5.0)

    def test_default_startup_timeout_is_120(self):
        self.assertEqual(self._startup_timeout_for([]), 120.0)


@unittest.skipUnless(sys.platform == "win32", "Windows-only process checks")
class PidExitTests(unittest.TestCase):
    """Fail-safe process-exit detection (B8)."""

    DEAD_PID = 4194303  # above the Windows pid range -> cannot exist

    def test_nonpositive_pid_is_gone(self):
        self.assertTrue(_wait_for_pid_exit(0))
        self.assertTrue(_wait_for_pid_exit(-3))

    def test_dead_pid_confirmed_by_snapshot(self):
        self.assertTrue(
            _wait_for_pid_exit(self.DEAD_PID, timeout=2.0, poll=0.05))

    def test_live_pid_times_out(self):
        self.assertFalse(
            _wait_for_pid_exit(os.getpid(), timeout=0.2, poll=0.05))

    def test_uncertain_status_never_counts_as_exited(self):
        with mock.patch("updater.orchestrator._pid_exists_snapshot",
                        return_value=None):
            self.assertFalse(
                _wait_for_pid_exit(self.DEAD_PID, timeout=0.2, poll=0.05))

    def test_snapshot_contradiction_keeps_waiting(self):
        with mock.patch("updater.orchestrator._pid_exists_snapshot",
                        return_value=True):
            self.assertFalse(
                _wait_for_pid_exit(self.DEAD_PID, timeout=0.2, poll=0.05))

    def test_snapshot_absent_allows_exit(self):
        with mock.patch("updater.orchestrator._pid_exists_snapshot",
                        return_value=False):
            self.assertTrue(
                _wait_for_pid_exit(self.DEAD_PID, timeout=2.0, poll=0.05))


class SingleInstanceTests(unittest.TestCase):
    def test_mutex_blocks_second_instance(self):
        import updater_app
        first = updater_app._single_instance()
        second = updater_app._single_instance()
        self.assertFalse(first)
        self.assertTrue(second)


if __name__ == "__main__":
    unittest.main(verbosity=2)
