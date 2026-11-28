"""Tests for core.owner_recovery — controlled Owner credential recovery.

All tests use temporary directories and synthetic credentials only.
"""

import json
import os
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import core.owner_auth as auth_mod
import core.owner_recovery as rec_mod
from core.owner_auth import owner_auth_service
from core.owner_recovery import (
    RecoveryError, preflight, resolve_interrupted, run_recovery,
    validate_new_passphrase,
)

OLD_HANDLE = "testowner"
OLD_SECRET = "OldPassphrase123!"
NEW_SECRET = "BrandNewPassphrase456!"


def _write_registry(directory: Path, secret: str = OLD_SECRET,
                    handle: str = OLD_HANDLE) -> None:
    import hashlib, secrets
    salt = secrets.token_hex(32)
    h = hashlib.scrypt(secret.encode(), salt=salt.encode("utf-8"),
                       n=16384, r=8, p=1, maxmem=32 * 1024 * 1024).hex()
    (directory / "owner_registry.json").write_text(json.dumps({
        "owner_id": "test-owner-id-001",
        "owner_handle": handle,
        "password_hash": h,
        "salt": salt,
        "registered_at": "2026-01-01T00:00:00",
        "is_provisioned": True,
        "public_signing_key": "",
    }), encoding="utf-8")


class RecoveryTestBase(unittest.TestCase):
    def setUp(self):
        self.temp_dir = Path(tempfile.mkdtemp(prefix="owner_rec_"))
        self._saved = {
            k: getattr(auth_mod, k) for k in (
                "SECURITY_DIR", "OWNER_DATA_FILE", "OWNER_LOCK_FILE",
                "PROVISIONING_TOKEN_FILE", "AUDIT_LOG_FILE")}
        auth_mod.SECURITY_DIR = self.temp_dir
        auth_mod.OWNER_DATA_FILE = self.temp_dir / "owner_registry.json"
        auth_mod.OWNER_LOCK_FILE = self.temp_dir / "owner_lock.json"
        auth_mod.PROVISIONING_TOKEN_FILE = self.temp_dir / "provisioning.token"
        auth_mod.AUDIT_LOG_FILE = self.temp_dir / "owner_audit.json"
        self._orig_running = rec_mod._app_is_running
        rec_mod._app_is_running = lambda: False
        self._orig_acquire = rec_mod._acquire_app_mutex
        rec_mod._acquire_app_mutex = lambda: False  # no mutex on test box
        owner_auth_service._active_sessions.clear()
        owner_auth_service._failed_attempts = 0
        owner_auth_service._lockout_until = None
        _write_registry(self.temp_dir)
        (self.temp_dir / "owner_audit.json").write_text("[]", encoding="utf-8")

    def tearDown(self):
        rec_mod._app_is_running = self._orig_running
        rec_mod._acquire_app_mutex = self._orig_acquire
        for k, v in self._saved.items():
            setattr(auth_mod, k, v)
        owner_auth_service._active_sessions.clear()

    def _registry(self):
        return json.loads(auth_mod.OWNER_DATA_FILE.read_text())

    def _journal_on_disk(self):
        p = self.temp_dir / "recovery_journal.json"
        return json.loads(p.read_text()) if p.exists() else None


class TestPreflight(RecoveryTestBase):
    def test_valid_recovery(self):
        result = run_recovery(NEW_SECRET)
        self.assertTrue(result["ok"])
        self.assertTrue(auth_mod.OWNER_LOCK_FILE.exists())

    def test_missing_registry_blocks(self):
        auth_mod.OWNER_DATA_FILE.unlink()
        with self.assertRaises(RecoveryError):
            run_recovery(NEW_SECRET)

    def test_corrupt_registry_blocks(self):
        auth_mod.OWNER_DATA_FILE.write_text("{not json", encoding="utf-8")
        report = preflight()
        self.assertFalse(report.ok)

    def test_corrupt_audit_preserved_in_archive(self):
        auth_mod.AUDIT_LOG_FILE.write_text('{"broken": true', encoding="utf-8")
        result = run_recovery(NEW_SECRET)
        self.assertTrue(result["ok"])
        archived = Path(result["archive_dir"]) / "owner_audit.json"
        self.assertEqual(archived.read_text(), '{"broken": true')

    def test_missing_lock_warns_and_recreates(self):
        self.assertFalse(auth_mod.OWNER_LOCK_FILE.exists())
        report = preflight()
        self.assertTrue(any("lock" in w for w in report.warnings))
        run_recovery(NEW_SECRET)
        self.assertTrue(auth_mod.OWNER_LOCK_FILE.exists())

    def test_app_running_blocks(self):
        rec_mod._app_is_running = lambda: True
        report = preflight()
        self.assertFalse(report.ok)


class TestTransaction(RecoveryTestBase):
    def test_rollback_on_write_failure(self):
        before = auth_mod.OWNER_DATA_FILE.read_bytes()
        orig_replace = rec_mod.os.replace
        def fake_replace(src, dst, *a, **k):
            if "owner_registry" in str(dst):
                raise OSError("disk full")
            return orig_replace(src, dst, *a, **k)
        rec_mod.os.replace = fake_replace
        try:
            with self.assertRaises(RecoveryError):
                run_recovery(NEW_SECRET)
        finally:
            rec_mod.os.replace = orig_replace
        # Original registry restored byte-for-byte.
        self.assertEqual(auth_mod.OWNER_DATA_FILE.read_bytes(), before)
        journal = json.loads((self.temp_dir / "recovery_journal.json").read_text())
        self.assertEqual(journal["status"], "rolled_back")

    def test_interrupted_transaction_rolls_back(self):
        # Simulate: archive exists, registry was already replaced, crash.
        run_recovery(NEW_SECRET)  # completes once -> done
        # Forge an in_progress journal pointing at a bogus archive.
        journal = {
            "txid": "deadbeef", "status": "in_progress",
            "started_at": "2026-01-01T00:00:00", "steps": {},
            "archive_dir": str(self.temp_dir / "archive" / "deadbeef"),
        }
        (self.temp_dir / "archive" / "deadbeef").mkdir(parents=True)
        (self.temp_dir / "archive" / "deadbeef" / "owner_registry.json").write_text(
            json.dumps({"owner_id": "old", "is_provisioned": True}), encoding="utf-8")
        (self.temp_dir / "recovery_journal.json").write_text(
            json.dumps(journal), encoding="utf-8")
        msg = resolve_interrupted()
        self.assertIn("rolled back", msg)
        reg = self._registry()
        # Bogus archived registry was restored (interrupted tx semantics).
        self.assertEqual(reg.get("owner_id"), "old")

    def test_repeated_recovery_allowed(self):
        r1 = run_recovery(NEW_SECRET)
        r2 = run_recovery("ThirdPassphrase789!")
        self.assertNotEqual(r1["txid"], r2["txid"])
        sess, _ = owner_auth_service.authenticate(OLD_HANDLE, "ThirdPassphrase789!")
        self.assertIsNotNone(sess)


class TestIdentityAndAudit(RecoveryTestBase):
    def test_handle_preserved(self):
        run_recovery(NEW_SECRET)
        self.assertEqual(self._registry()["owner_handle"], OLD_HANDLE)

    def test_owner_id_preserved(self):
        run_recovery(NEW_SECRET)
        self.assertEqual(self._registry()["owner_id"], "test-owner-id-001")

    def test_audit_history_preserved_plus_event(self):
        log = json.loads(auth_mod.AUDIT_LOG_FILE.read_text())
        log.append({"timestamp": "2026-01-01T00:00:00",
                    "action": "AUTH_SUCCESS", "details": "old", "success": True})
        auth_mod.AUDIT_LOG_FILE.write_text(json.dumps(log), encoding="utf-8")
        run_recovery(NEW_SECRET)
        after = json.loads(auth_mod.AUDIT_LOG_FILE.read_text())
        self.assertTrue(any(e["action"] == "AUTH_SUCCESS" for e in after))
        rec = [e for e in after if e["action"] == "OWNER_CREDENTIAL_RECOVERY"]
        self.assertEqual(len(rec), 1)
        self.assertTrue(rec[0]["success"])
        # No secrets in the event.
        blob = json.dumps(rec[0])
        self.assertNotIn(NEW_SECRET, blob)
        self.assertNotIn(OLD_SECRET, blob)


class TestCredentials(RecoveryTestBase):
    def test_invalid_passphrase_rejected(self):
        with self.assertRaises(RecoveryError):
            run_recovery("short")
        self.assertIsNone(validate_new_passphrase("waytoolongbutok123") or None)

    def test_session_invalidated_after_recovery(self):
        sess, _ = owner_auth_service.authenticate(OLD_HANDLE, OLD_SECRET)
        self.assertIsNotNone(sess)
        old_token = sess.token
        run_recovery(NEW_SECRET)
        self.assertFalse(owner_auth_service.verify_session(old_token))

    def test_auth_with_new_credentials(self):
        run_recovery(NEW_SECRET)
        sess, msg = owner_auth_service.authenticate(OLD_HANDLE, NEW_SECRET)
        self.assertIsNotNone(sess, msg)

    def test_old_credentials_rejected(self):
        run_recovery(NEW_SECRET)
        sess, _ = owner_auth_service.authenticate(OLD_HANDLE, OLD_SECRET)
        self.assertIsNone(sess)

    def test_tamper_detection_healthy_after_recovery(self):
        run_recovery(NEW_SECRET)
        self.assertFalse(owner_auth_service.is_tampered())
        self.assertTrue(owner_auth_service.is_lock_active())

    def test_passphrase_with_spaces_roundtrip(self):
        """Raw-input consistency with owner_auth: spaces are significant."""
        padded = "  Padded Passphrase!!  "
        run_recovery(padded)
        sess, msg = owner_auth_service.authenticate(OLD_HANDLE, padded)
        self.assertIsNotNone(sess, msg)
        # The stripped variant must NOT authenticate — recovery hashes the
        # exact raw input, exactly like provision_owner/authenticate.
        sess2, _ = owner_auth_service.authenticate(
            OLD_HANDLE, padded.strip())
        self.assertIsNone(sess2)


def _patch_module_attr(testcase, obj, name, replacement):
    orig = getattr(obj, name)
    setattr(obj, name, replacement)
    testcase.addCleanup(setattr, obj, name, orig)
    return orig


class TestWriteFailures(RecoveryTestBase):
    """Every mandatory write returning False must abort + roll back —
    a transaction may never reach 'done' on an unproven write."""

    def _patch_write_json(self, pred):
        orig = rec_mod.write_json
        def fake(path, data, *a, **k):
            if pred(Path(path), data):
                return False
            return orig(path, data, *a, **k)
        _patch_module_attr(self, rec_mod, "write_json", fake)

    def _patch_atomic_write(self, pred):
        orig = rec_mod.atomic_write
        def fake(path, content, *a, **k):
            if pred(Path(path)):
                return False
            return orig(path, content, *a, **k)
        _patch_module_attr(self, rec_mod, "atomic_write", fake)

    def test_journal_init_write_failure(self):
        self._patch_write_json(lambda p, d: p.name == "recovery_journal.json")
        before = auth_mod.OWNER_DATA_FILE.read_bytes()
        with self.assertRaises(RecoveryError):
            run_recovery(NEW_SECRET)
        self.assertEqual(auth_mod.OWNER_DATA_FILE.read_bytes(), before)
        j = self._journal_on_disk()
        self.assertFalse(j and j.get("status") == "done")

    def test_registry_tmp_write_failure(self):
        self._patch_atomic_write(
            lambda p: p.name.startswith(".owner_registry.") and p.suffix == ".tmp")
        before = auth_mod.OWNER_DATA_FILE.read_bytes()
        with self.assertRaises(RecoveryError):
            run_recovery(NEW_SECRET)
        self.assertEqual(auth_mod.OWNER_DATA_FILE.read_bytes(), before)
        self.assertEqual(self._journal_on_disk()["status"], "rolled_back")

    def test_lock_write_failure_restores_old_credentials(self):
        self._patch_atomic_write(lambda p: p.name == "owner_lock.json")
        with self.assertRaises(RecoveryError):
            run_recovery(NEW_SECRET)
        # Registry was replaced then rolled back — OLD secret works again.
        sess, _ = owner_auth_service.authenticate(OLD_HANDLE, OLD_SECRET)
        self.assertIsNotNone(sess)
        self.assertEqual(self._journal_on_disk()["status"], "rolled_back")

    def test_audit_write_failure_rolls_back(self):
        self._patch_write_json(lambda p, d: p.name == "owner_audit.json")
        with self.assertRaises(RecoveryError):
            run_recovery(NEW_SECRET)
        sess, _ = owner_auth_service.authenticate(OLD_HANDLE, OLD_SECRET)
        self.assertIsNotNone(sess)
        audit = json.loads(auth_mod.AUDIT_LOG_FILE.read_text())
        self.assertFalse(any(e.get("action") == "OWNER_CREDENTIAL_RECOVERY"
                             for e in audit))
        self.assertEqual(self._journal_on_disk()["status"], "rolled_back")

    def test_done_marker_write_failure_never_reports_success(self):
        """If the final 'done' journal write fails, the transaction must
        roll back instead of claiming success."""
        orig_write = rec_mod.write_json
        def fake(path, data, *a, **k):
            if (isinstance(data, dict)
                    and data.get("status") == "done"):
                return False
            return orig_write(path, data, *a, **k)
        _patch_module_attr(self, rec_mod, "write_json", fake)
        with self.assertRaises(RecoveryError):
            run_recovery(NEW_SECRET)
        # Rolled back: old credentials live again, no 'done' on disk.
        sess, _ = owner_auth_service.authenticate(OLD_HANDLE, OLD_SECRET)
        self.assertIsNotNone(sess)
        j = self._journal_on_disk()
        self.assertNotEqual(j.get("status") if j else None, "done")

    def test_rollback_restore_failure_is_truthful_and_retryable(self):
        """Restore write fails -> journal must say rollback_failed (not
        claim files restored), live files keep the NEW state, and a later
        resolve_interrupted completes the rollback."""
        orig_atomic = rec_mod.atomic_write
        self._patch_atomic_write(
            lambda p: p.name in ("owner_lock.json", "owner_registry.json"))
        with self.assertRaises(RecoveryError):
            run_recovery(NEW_SECRET)
        j = self._journal_on_disk()
        self.assertEqual(j["status"], "rollback_failed")
        self.assertIn("rollback_error", j)
        rb = j["steps"]["rollback"]
        self.assertNotIn("owner_registry.json", rb["restored"])
        # Live state genuinely holds the NEW credentials — nothing was
        # falsely claimed as restored.
        sess, _ = owner_auth_service.authenticate(OLD_HANDLE, NEW_SECRET)
        self.assertIsNotNone(sess)
        # Retry path: restore the real writer, then resolve_interrupted
        # completes the rollback from the preserved archive.
        rec_mod.atomic_write = orig_atomic
        msg = resolve_interrupted()
        self.assertIn("rolled back", msg)
        sess_old, _ = owner_auth_service.authenticate(OLD_HANDLE, OLD_SECRET)
        self.assertIsNotNone(sess_old)

    def test_rollback_journal_write_failure_keeps_in_progress(self):
        """If persisting 'rolled_back' fails, the on-disk journal must stay
        in_progress so a later run retries the rollback."""
        orig_atomic = rec_mod.atomic_write
        orig_write = rec_mod.write_json
        self._patch_atomic_write(lambda p: p.name == "owner_lock.json")
        self._patch_write_json(
            lambda p, d: isinstance(d, dict)
            and d.get("status") in ("rolled_back", "rollback_failed"))
        with self.assertRaises(RecoveryError):
            run_recovery(NEW_SECRET)
        j = self._journal_on_disk()
        self.assertEqual(j["status"], "in_progress")  # truthful, not done
        # Restore the real helpers now (addCleanup would only run at end)
        # and let resolve_interrupted finish the rollback.
        rec_mod.write_json = orig_write
        rec_mod.atomic_write = orig_atomic
        msg = resolve_interrupted()
        self.assertIn("rolled back", msg)
        sess, _ = owner_auth_service.authenticate(OLD_HANDLE, OLD_SECRET)
        self.assertIsNotNone(sess)


class TestMutexAndArchive(RecoveryTestBase):
    def test_mutex_exception_is_fail_closed(self):
        def boom():
            raise RuntimeError("ctypes exploded")
        _patch_module_attr(self, rec_mod, "_open_app_mutex", boom)
        rec_mod._app_is_running = self._orig_running  # real checker
        self.assertTrue(rec_mod._app_is_running())
        self.assertFalse(preflight().ok)

    def test_acquire_mutex_undetermined_raises(self):
        def boom():
            raise RuntimeError("no kernel32")
        rec_mod._acquire_app_mutex = self._orig_acquire  # real acquire
        _patch_module_attr(self, rec_mod, "_kernel32", boom)
        with self.assertRaises(RecoveryError):
            rec_mod._acquire_app_mutex()

    @unittest.skipUnless(os.name == "nt", "Windows mutex only")
    def test_real_mutex_blocks_second_acquire(self):
        rec_mod._acquire_app_mutex = self._orig_acquire
        rec_mod._app_is_running = self._orig_running
        handle = rec_mod._acquire_app_mutex()
        if handle is None:
            self.skipTest("MarwanaOS is running — mutex legitimately held")
        try:
            self.assertTrue(rec_mod._app_is_running())
            self.assertIsNone(rec_mod._acquire_app_mutex())
        finally:
            if handle:
                rec_mod._close_mutex(handle)
        self.assertFalse(rec_mod._app_is_running())

    def test_archive_collision_blocked(self):
        txid = "ab" * 8  # deterministic: token_hex(8) -> 16 hex chars
        def fake_hex(n):
            return ("ab" * 32)[: n * 2]
        _patch_module_attr(self, rec_mod.secrets, "token_hex", fake_hex)
        archive_dir = self.temp_dir / "archive" / txid
        archive_dir.mkdir(parents=True)
        sentinel = archive_dir / "sentinel.txt"
        sentinel.write_text("do not touch", encoding="utf-8")
        before = auth_mod.OWNER_DATA_FILE.read_bytes()
        with self.assertRaises(RecoveryError):
            run_recovery(NEW_SECRET)
        self.assertEqual(sentinel.read_text(), "do not touch")
        self.assertEqual(auth_mod.OWNER_DATA_FILE.read_bytes(), before)

    def test_unexpected_exception_mid_transaction_rolls_back(self):
        """A non-False exception (e.g. audit write raising) still triggers
        full rollback and never reports success."""
        orig_write = rec_mod.write_json
        def fake(path, data, *a, **k):
            if Path(path).name == "owner_audit.json":
                raise RuntimeError("simulated crash")
            return orig_write(path, data, *a, **k)
        _patch_module_attr(self, rec_mod, "write_json", fake)
        with self.assertRaises(RecoveryError):
            run_recovery(NEW_SECRET)
        sess, _ = owner_auth_service.authenticate(OLD_HANDLE, OLD_SECRET)
        self.assertIsNotNone(sess)
        self.assertEqual(self._journal_on_disk()["status"], "rolled_back")


class TestJournalIntegrity(RecoveryTestBase):
    """R2.4: corrupt/invalid/unknown journals must fail CLOSED — never
    treated as a normal starting state, never silently resolved."""

    def _write_journal_raw(self, content):
        (self.temp_dir / "recovery_journal.json").write_text(
            content, encoding="utf-8")

    def _snapshot(self):
        return {
            "registry": auth_mod.OWNER_DATA_FILE.read_bytes(),
            "audit": auth_mod.AUDIT_LOG_FILE.read_bytes(),
            "journal": (self.temp_dir / "recovery_journal.json").read_bytes(),
        }

    def _assert_blocked_and_untouched(self):
        before = self._snapshot()
        report = preflight()
        self.assertFalse(report.ok)
        self.assertTrue(any("journal" in p.lower() for p in report.problems))
        msg = resolve_interrupted()
        self.assertNotEqual(msg, "")  # never silently ""
        after = self._snapshot()
        self.assertEqual(before, after)  # nothing modified
        with self.assertRaises(RecoveryError):
            run_recovery(NEW_SECRET)

    def test_corrupt_json_journal_blocked(self):
        self._write_journal_raw("{broken json")
        self._assert_blocked_and_untouched()

    def test_non_dict_journal_blocked(self):
        self._write_journal_raw('["not", "a", "dict"]')
        self._assert_blocked_and_untouched()

    def test_unknown_status_blocked(self):
        self._write_journal_raw(json.dumps(
            {"txid": "zz", "status": "mystery_state"}))
        self._assert_blocked_and_untouched()

    def test_missing_status_blocked(self):
        self._write_journal_raw(json.dumps({"txid": "zz"}))
        self._assert_blocked_and_untouched()

    def test_missing_journal_is_normal(self):
        self.assertFalse((self.temp_dir / "recovery_journal.json").exists())
        self.assertEqual(resolve_interrupted(), "")
        self.assertTrue(preflight().ok)

    def test_done_journal_is_terminal(self):
        self._write_journal_raw(json.dumps(
            {"txid": "t1", "status": "done"}))
        self.assertEqual(resolve_interrupted(), "")
        self.assertTrue(preflight().ok)
        # A completed transaction may be followed by a fresh one.
        result = run_recovery(NEW_SECRET)
        self.assertTrue(result["ok"])

    def test_rolled_back_journal_is_terminal(self):
        self._write_journal_raw(json.dumps(
            {"txid": "t2", "status": "rolled_back"}))
        self.assertEqual(resolve_interrupted(), "")
        self.assertTrue(preflight().ok)

    def test_aborted_journal_is_terminal(self):
        self._write_journal_raw(json.dumps(
            {"txid": "t3", "status": "aborted"}))
        self.assertEqual(resolve_interrupted(), "")
        self.assertTrue(preflight().ok)

    def test_in_progress_journal_rolls_back(self):
        # Forge an in_progress journal with an archive of the ORIGINAL
        # registry (as a real interrupted tx would have produced).
        import hashlib, secrets as _sec
        salt = _sec.token_hex(32)
        h = hashlib.scrypt(OLD_SECRET.encode(), salt=salt.encode(),
                           n=16384, r=8, p=1,
                           maxmem=32 * 1024 * 1024).hex()
        orig_reg = json.dumps({
            "owner_id": "test-owner-id-001", "owner_handle": OLD_HANDLE,
            "password_hash": h, "salt": salt,
            "registered_at": "2026-01-01T00:00:00",
            "is_provisioned": True, "public_signing_key": ""})
        arch = self.temp_dir / "archive" / "deadbeef"
        arch.mkdir(parents=True)
        (arch / "owner_registry.json").write_text(orig_reg, encoding="utf-8")
        (arch / "owner_audit.json").write_text("[]", encoding="utf-8")
        # Simulate mid-transaction state: NEW registry live.
        _write_registry(self.temp_dir, secret="DifferentSecret999!")
        self._write_journal_raw(json.dumps({
            "txid": "deadbeef", "status": "in_progress",
            "archive_dir": str(arch), "steps": {}}))
        msg = resolve_interrupted()
        self.assertIn("rolled back", msg)
        sess, _ = owner_auth_service.authenticate(OLD_HANDLE, OLD_SECRET)
        self.assertIsNotNone(sess)  # original credentials restored
        self.assertTrue(preflight().ok)  # journal now terminal

    def test_rollback_failed_journal_retries(self):
        arch = self.temp_dir / "archive" / "cafebabe"
        arch.mkdir(parents=True)
        (arch / "owner_registry.json").write_text(
            auth_mod.OWNER_DATA_FILE.read_text(), encoding="utf-8")
        self._write_journal_raw(json.dumps({
            "txid": "cafebabe", "status": "rollback_failed",
            "archive_dir": str(arch), "steps": {}}))
        self.assertFalse(preflight().ok)  # still blocks
        msg = resolve_interrupted()
        self.assertIn("rolled back", msg)
        self.assertTrue(preflight().ok)


if __name__ == "__main__":
    unittest.main()
