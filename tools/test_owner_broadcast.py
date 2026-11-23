"""Comprehensive Security, Owner Authentication, and Broadcast System Tests."""

from pathlib import Path
import shutil
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from core.auto_update import UpdateCheckStatus, auto_update_service
from core.broadcast_service import (
    BroadcastCategory,
    broadcast_service,
)
from core.event_bus import event_bus
from core.event_catalog import SystemEvents
from core.notification_service import notification_service
from core.owner_auth import owner_auth_service


class TestOwnerAndBroadcastSystem(unittest.TestCase):
    def setUp(self):
        self.temp_dir = Path(tempfile.mkdtemp())

        # Redirect security and broadcast storage
        self.orig_owner_file = sys.modules["core.owner_auth"].OWNER_DATA_FILE
        self.orig_lock_file = sys.modules["core.owner_auth"].OWNER_LOCK_FILE
        self.orig_tok_file = sys.modules["core.owner_auth"].PROVISIONING_TOKEN_FILE
        self.orig_audit_file = sys.modules["core.owner_auth"].AUDIT_LOG_FILE
        self.orig_bc_file = sys.modules["core.broadcast_service"].BROADCAST_STORE
        self.orig_proc_file = sys.modules["core.broadcast_service"].CLIENT_PROCESSED_FILE

        sys.modules["core.owner_auth"].OWNER_DATA_FILE = self.temp_dir / "owner.json"
        sys.modules["core.owner_auth"].OWNER_LOCK_FILE = self.temp_dir / "owner_lock.json"
        sys.modules["core.owner_auth"].PROVISIONING_TOKEN_FILE = self.temp_dir / "provisioning.token"
        sys.modules["core.owner_auth"].AUDIT_LOG_FILE = self.temp_dir / "audit.json"
        sys.modules["core.broadcast_service"].BROADCAST_STORE = self.temp_dir / "broadcasts.json"
        sys.modules["core.broadcast_service"].CLIENT_PROCESSED_FILE = self.temp_dir / "processed.json"

        owner_auth_service._active_sessions.clear()
        owner_auth_service._failed_attempts = 0
        owner_auth_service._lockout_until = None

    def tearDown(self):
        sys.modules["core.owner_auth"].OWNER_DATA_FILE = self.orig_owner_file
        sys.modules["core.owner_auth"].OWNER_LOCK_FILE = self.orig_lock_file
        sys.modules["core.owner_auth"].PROVISIONING_TOKEN_FILE = self.orig_tok_file
        sys.modules["core.owner_auth"].AUDIT_LOG_FILE = self.orig_audit_file
        sys.modules["core.broadcast_service"].BROADCAST_STORE = self.orig_bc_file
        sys.modules["core.broadcast_service"].CLIENT_PROCESSED_FILE = self.orig_proc_file
        shutil.rmtree(self.temp_dir, ignore_errors=True)

    def test_owner_provisioning_requires_authorization_token(self):
        self.assertFalse(owner_auth_service.is_provisioned())

        # 1. Provisioning without token must fail
        ok_no_tok, msg_no_tok = owner_auth_service.provision_owner("marwana", "MasterSecret123#", provisioning_token="")
        self.assertFalse(ok_no_tok)
        self.assertIn("token", msg_no_tok.lower())

        # 2. Generate authorization token
        token = owner_auth_service.generate_provisioning_token()
        self.assertTrue(owner_auth_service.has_provisioning_token())

        # 3. Provisioning with wrong token must fail
        ok_bad_tok, msg_bad = owner_auth_service.provision_owner("marwana", "MasterSecret123#", provisioning_token="invalid_hex_token")
        self.assertFalse(ok_bad_tok)
        self.assertIn("invalid", msg_bad.lower())

        # 4. Provisioning with valid token succeeds
        ok, msg = owner_auth_service.provision_owner("marwana", "MasterSecret123#", provisioning_token=token)
        self.assertTrue(ok)
        self.assertTrue(owner_auth_service.is_provisioned())
        self.assertTrue(owner_auth_service.is_lock_active())
        self.assertEqual(owner_auth_service.get_owner_handle(), "marwana")

        # 5. Token must be destroyed after successful provisioning
        self.assertFalse(owner_auth_service.has_provisioning_token())

        # 6. Second provisioning attempt must be rejected
        ok_dup, _ = owner_auth_service.provision_owner("intruder", "HackerSecret999#", provisioning_token="any")
        self.assertFalse(ok_dup)

    def test_tamper_detection_on_deleted_registry(self):
        token = owner_auth_service.generate_provisioning_token()
        owner_auth_service.provision_owner("marwana", "MasterSecret123#", provisioning_token=token)
        self.assertTrue(owner_auth_service.is_lock_active())

        # Delete owner.json to simulate an attacker trying to reset the owner
        sys.modules["core.owner_auth"].OWNER_DATA_FILE.unlink()

        # The system must detect tampering and refuse any re-provisioning
        self.assertTrue(owner_auth_service.is_tampered())
        ok_reset, msg_tamper = owner_auth_service.provision_owner("intruder", "HackerSecret999#", provisioning_token="any")
        self.assertFalse(ok_reset)
        self.assertIn("tamper", msg_tamper.lower())

    def test_owner_authentication_and_session(self):
        token = owner_auth_service.generate_provisioning_token()
        owner_auth_service.provision_owner("marwana", "MasterSecret123#", provisioning_token=token)

        # Authenticate with bad password
        sess_bad, _ = owner_auth_service.authenticate("marwana", "WrongPassword!")
        self.assertIsNone(sess_bad)

        # Authenticate with correct credentials
        sess, auth_msg = owner_auth_service.authenticate("marwana", "MasterSecret123#")
        self.assertIsNotNone(sess)
        self.assertTrue(sess.is_valid())
        self.assertTrue(owner_auth_service.verify_session(sess.token))

        # Revoke session
        owner_auth_service.revoke_session(sess.token)
        self.assertFalse(owner_auth_service.verify_session(sess.token))

    def test_unauthorized_broadcast_blocked(self):
        msg, err = broadcast_service.publish_broadcast(
            token="invalid_token",
            title="Unauthorized",
            body="Should fail",
        )
        self.assertIsNone(msg)
        self.assertIn("Unauthorized", err)

    def test_owner_broadcast_publish_and_client_receive(self):
        tok = owner_auth_service.generate_provisioning_token()
        owner_auth_service.provision_owner("marwana", "MasterSecret123#", provisioning_token=tok)
        sess, _ = owner_auth_service.authenticate("marwana", "MasterSecret123#")
        self.assertIsNotNone(sess)

        received_events = []
        event_bus.subscribe(SystemEvents.BROADCAST_PUBLISHED, lambda ev: received_events.append(ev.data))

        # Publish broadcast
        msg, err = broadcast_service.publish_broadcast(
            token=sess.token,
            title="Scheduled Maintenance",
            body="System restart planned at midnight.",
            category=BroadcastCategory.MAINTENANCE.value,
            priority="high",
        )
        self.assertIsNotNone(msg)
        self.assertEqual(len(received_events), 1)
        self.assertEqual(received_events[0]["broadcast"]["title"], "Scheduled Maintenance")

        # Client-side fetch
        applied = broadcast_service.fetch_and_apply_new_broadcasts()
        self.assertEqual(applied, 1)

        # Verify notification was created in NotificationService
        notifs = notification_service.get_notifications()
        self.assertTrue(any("Scheduled Maintenance" in n.title for n in notifs))

        # Second fetch should NOT create duplicate
        applied_again = broadcast_service.fetch_and_apply_new_broadcasts()
        self.assertEqual(applied_again, 0)


if __name__ == "__main__":
    unittest.main()
