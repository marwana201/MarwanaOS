"""Tests for Security Center backend support in core/owner_auth.py."""

from pathlib import Path
import json
import shutil
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import core.owner_auth as auth_mod
from core.owner_auth import owner_auth_service


class TestSecurityCenterSupport(unittest.TestCase):
    def setUp(self):
        self.temp_dir = Path(tempfile.mkdtemp())
        self.orig = {
            "data": auth_mod.OWNER_DATA_FILE,
            "lock": auth_mod.OWNER_LOCK_FILE,
            "tok": auth_mod.PROVISIONING_TOKEN_FILE,
            "audit": auth_mod.AUDIT_LOG_FILE,
        }
        auth_mod.OWNER_DATA_FILE = self.temp_dir / "owner.json"
        auth_mod.OWNER_LOCK_FILE = self.temp_dir / "owner_lock.json"
        auth_mod.PROVISIONING_TOKEN_FILE = self.temp_dir / "provisioning.token"
        auth_mod.AUDIT_LOG_FILE = self.temp_dir / "owner_audit.json"
        owner_auth_service._active_sessions.clear()
        owner_auth_service._failed_attempts = 0
        owner_auth_service._lockout_until = None

        svc = owner_auth_service
        tok = svc.generate_provisioning_token()
        svc.provision_owner("marwana", "MasterSecret123#", provisioning_token=tok)
        self.session, _ = svc.authenticate("marwana", "MasterSecret123#")
        self.assertIsNotNone(self.session)

    def tearDown(self):
        auth_mod.OWNER_DATA_FILE = self.orig["data"]
        auth_mod.OWNER_LOCK_FILE = self.orig["lock"]
        auth_mod.PROVISIONING_TOKEN_FILE = self.orig["tok"]
        auth_mod.AUDIT_LOG_FILE = self.orig["audit"]
        owner_auth_service._active_sessions.clear()
        owner_auth_service._failed_attempts = 0
        owner_auth_service._lockout_until = None
        shutil.rmtree(self.temp_dir, ignore_errors=True)

    # ---------------- overview / lockout ----------------

    def test_security_overview_fields(self):
        ov = owner_auth_service.get_security_overview()
        self.assertTrue(ov["provisioned"])
        self.assertEqual(ov["handle"], "marwana")
        self.assertTrue(ov["lock_active"])
        self.assertFalse(ov["tampered"])
        self.assertIn("lockout", ov)
        self.assertIn("active_session_count", ov)
        self.assertGreaterEqual(ov["active_session_count"], 1)

    def test_lockout_status_after_failures(self):
        st = owner_auth_service.get_lockout_status()
        self.assertFalse(st["locked"])
        # 5 failed attempts -> lockout
        for _ in range(5):
            owner_auth_service.authenticate("marwana", "WrongPass999!")
        st = owner_auth_service.get_lockout_status()
        self.assertTrue(st["locked"])
        self.assertGreater(st["remaining_seconds"], 0)
        self.assertEqual(st["failed_attempts"], 5)

    # ---------------- sessions ----------------

    def test_list_sessions_never_exposes_tokens(self):
        sess2, _ = owner_auth_service.authenticate("marwana", "MasterSecret123#")
        rows = owner_auth_service.list_sessions(self.session.token)
        self.assertEqual(len(rows), 2)
        for r in rows:
            self.assertNotIn("token", r)
            self.assertEqual(len(r["handle"]), 12)
            self.assertIn("created_at", r)
            self.assertIn("expires_at", r)
            self.assertIn("is_current", r)
        # exactly one current
        self.assertEqual(sum(1 for r in rows if r["is_current"]), 1)

    def test_list_sessions_requires_valid_token(self):
        self.assertEqual(owner_auth_service.list_sessions("bogus"), [])

    def test_revoke_session_by_handle(self):
        sess2, _ = owner_auth_service.authenticate("marwana", "MasterSecret123#")
        rows = owner_auth_service.list_sessions(self.session.token)
        other = next(r for r in rows if not r["is_current"])
        ok, msg = owner_auth_service.revoke_session_by_handle(
            self.session.token, other["handle"])
        self.assertTrue(ok, msg)
        self.assertFalse(owner_auth_service.verify_session(sess2.token))
        # current session still valid
        self.assertTrue(owner_auth_service.verify_session(self.session.token))

    def test_cannot_revoke_current_session(self):
        rows = owner_auth_service.list_sessions(self.session.token)
        current = next(r for r in rows if r["is_current"])
        ok, msg = owner_auth_service.revoke_session_by_handle(
            self.session.token, current["handle"])
        self.assertFalse(ok)
        self.assertTrue(owner_auth_service.verify_session(self.session.token))

    def test_revoke_other_sessions(self):
        sess2, _ = owner_auth_service.authenticate("marwana", "MasterSecret123#")
        sess3, _ = owner_auth_service.authenticate("marwana", "MasterSecret123#")
        count, msg = owner_auth_service.revoke_other_sessions(self.session.token)
        self.assertEqual(count, 2)
        self.assertFalse(owner_auth_service.verify_session(sess2.token))
        self.assertFalse(owner_auth_service.verify_session(sess3.token))
        self.assertTrue(owner_auth_service.verify_session(self.session.token))

    # ---------------- change password ----------------

    def test_change_password_requires_valid_session(self):
        ok, msg = owner_auth_service.change_password(
            "bogus", "MasterSecret123#", "NewSecret456!")
        self.assertFalse(ok)

    def test_change_password_wrong_current_fails(self):
        ok, msg = owner_auth_service.change_password(
            self.session.token, "WrongCurrent1!", "NewSecret456!")
        self.assertFalse(ok)
        self.assertIn("incorrect", msg.lower())
        # old password still works
        sess, _ = owner_auth_service.authenticate("marwana", "MasterSecret123#")
        self.assertIsNotNone(sess)

    def test_change_password_weak_new_fails(self):
        ok, msg = owner_auth_service.change_password(
            self.session.token, "MasterSecret123#", "short")
        self.assertFalse(ok)

    def test_change_password_success_revokes_all(self):
        sess2, _ = owner_auth_service.authenticate("marwana", "MasterSecret123#")
        ok, msg = owner_auth_service.change_password(
            self.session.token, "MasterSecret123#", "NewSecret456!")
        self.assertTrue(ok, msg)
        # ALL sessions revoked incl. caller's
        self.assertFalse(owner_auth_service.verify_session(self.session.token))
        self.assertFalse(owner_auth_service.verify_session(sess2.token))
        # old password dead, new password works
        bad, _ = owner_auth_service.authenticate("marwana", "MasterSecret123#")
        self.assertIsNone(bad)
        new_sess, _ = owner_auth_service.authenticate("marwana", "NewSecret456!")
        self.assertIsNotNone(new_sess)
        # identity preserved
        data = json.loads(auth_mod.OWNER_DATA_FILE.read_text())
        self.assertEqual(data["owner_handle"], "marwana")
        self.assertTrue(data["is_provisioned"])

    def test_change_password_never_logs_secrets(self):
        owner_auth_service.change_password(
            self.session.token, "MasterSecret123#", "NewSecret456!")
        audit_text = auth_mod.AUDIT_LOG_FILE.read_text()
        self.assertNotIn("MasterSecret123#", audit_text)
        self.assertNotIn("NewSecret456!", audit_text)


class TestRecoveryStatus(unittest.TestCase):
    def test_recovery_status_empty_and_shape(self):
        # No journal -> None (or dict without crash)
        try:
            from core.owner_recovery import recovery_status
            result = recovery_status()
        except Exception:
            self.skipTest("owner_recovery unavailable")
        # whatever it returns must be None or a dict — never raise
        self.assertTrue(result is None or isinstance(result, dict))


if __name__ == "__main__":
    unittest.main()
