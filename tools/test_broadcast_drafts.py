"""Tests for Broadcast Center 2.0: drafts, preview data, retraction."""

from pathlib import Path
import json
import shutil
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import core.owner_auth as auth_mod
import core.broadcast_service as bc_mod
from core.broadcast_service import broadcast_service
from core.notification_service import notification_service


class TestBroadcastCenter2(unittest.TestCase):
    def setUp(self):
        self.temp_dir = Path(tempfile.mkdtemp())
        self.orig = {
            "data": auth_mod.OWNER_DATA_FILE,
            "lock": auth_mod.OWNER_LOCK_FILE,
            "tok": auth_mod.PROVISIONING_TOKEN_FILE,
            "audit": auth_mod.AUDIT_LOG_FILE,
            "store": bc_mod.BROADCAST_STORE,
            "proc": bc_mod.CLIENT_PROCESSED_FILE,
            "draft": bc_mod.DRAFT_STORE,
        }
        auth_mod.OWNER_DATA_FILE = self.temp_dir / "owner.json"
        auth_mod.OWNER_LOCK_FILE = self.temp_dir / "owner_lock.json"
        auth_mod.PROVISIONING_TOKEN_FILE = self.temp_dir / "provisioning.token"
        auth_mod.AUDIT_LOG_FILE = self.temp_dir / "owner_audit.json"
        bc_mod.BROADCAST_STORE = self.temp_dir / "broadcasts.json"
        bc_mod.CLIENT_PROCESSED_FILE = self.temp_dir / "processed.json"
        bc_mod.DRAFT_STORE = self.temp_dir / "drafts.json"

        auth_mod.owner_auth_service._active_sessions.clear()
        auth_mod.owner_auth_service._failed_attempts = 0
        auth_mod.owner_auth_service._lockout_until = None

        # provision + session
        svc = auth_mod.owner_auth_service
        tok = svc.generate_provisioning_token()
        svc.provision_owner("marwana", "MasterSecret123#", provisioning_token=tok)
        self.session, _ = svc.authenticate("marwana", "MasterSecret123#")
        self.assertIsNotNone(self.session)

    def tearDown(self):
        auth_mod.OWNER_DATA_FILE = self.orig["data"]
        auth_mod.OWNER_LOCK_FILE = self.orig["lock"]
        auth_mod.PROVISIONING_TOKEN_FILE = self.orig["tok"]
        auth_mod.AUDIT_LOG_FILE = self.orig["audit"]
        bc_mod.BROADCAST_STORE = self.orig["store"]
        bc_mod.CLIENT_PROCESSED_FILE = self.orig["proc"]
        bc_mod.DRAFT_STORE = self.orig["draft"]
        shutil.rmtree(self.temp_dir, ignore_errors=True)

    # ---------------- drafts ----------------

    def test_draft_requires_session(self):
        draft, err = broadcast_service.save_draft("bad_token", "T", "B")
        self.assertIsNone(draft)
        self.assertIn("Unauthorized", err)
        self.assertEqual(broadcast_service.list_drafts("bad_token"), [])

    def test_draft_save_list_update_delete(self):
        d1, err = broadcast_service.save_draft(
            self.session.token, "Concept A", "Body A", category="update",
            priority="high", expires_days=7, target_version="1.1.0")
        self.assertIsNotNone(d1, err)
        self.assertTrue(d1.id.startswith("bd_"))

        drafts = broadcast_service.list_drafts(self.session.token)
        self.assertEqual(len(drafts), 1)
        self.assertEqual(drafts[0].title, "Concept A")

        # update same draft
        d2, err = broadcast_service.save_draft(
            self.session.token, "Concept A2", "Body A2",
            draft_id=d1.id)
        self.assertIsNotNone(d2)
        self.assertEqual(d2.id, d1.id)
        drafts = broadcast_service.list_drafts(self.session.token)
        self.assertEqual(len(drafts), 1)
        self.assertEqual(drafts[0].title, "Concept A2")

        # second draft
        d3, _ = broadcast_service.save_draft(self.session.token, "B", "BB")
        self.assertEqual(len(broadcast_service.list_drafts(self.session.token)), 2)

        ok, _ = broadcast_service.delete_draft(self.session.token, d1.id)
        self.assertTrue(ok)
        remaining = broadcast_service.list_drafts(self.session.token)
        self.assertEqual(len(remaining), 1)
        self.assertEqual(remaining[0].id, d3.id)

    def test_draft_validation(self):
        draft, err = broadcast_service.save_draft(self.session.token, "", "body")
        self.assertIsNone(draft)
        self.assertIn("required", err.lower())

    def test_publish_draft_publishes_and_removes(self):
        d, _ = broadcast_service.save_draft(
            self.session.token, "Draft to publish", "content here",
            priority="critical")
        msg, err = broadcast_service.publish_draft(self.session.token, d.id)
        self.assertIsNotNone(msg, err)
        self.assertEqual(msg.priority, "critical")
        # draft consumed
        self.assertEqual(broadcast_service.list_drafts(self.session.token), [])
        # present in published history
        published = broadcast_service.get_published_broadcasts()
        self.assertTrue(any(p.id == msg.id for p in published))

    def test_publish_missing_draft_fails(self):
        msg, err = broadcast_service.publish_draft(self.session.token, "bd_nope")
        self.assertIsNone(msg)
        self.assertIn("not found", err.lower())

    # ---------------- retraction ----------------

    def _publish(self, title="Hello"):
        msg, err = broadcast_service.publish_broadcast(
            token=self.session.token, title=title, body="body")
        self.assertIsNotNone(msg, err)
        return msg

    def test_retract_marks_status(self):
        msg = self._publish()
        rmsg, err = broadcast_service.retract_broadcast(
            self.session.token, msg.id)
        self.assertIsNotNone(rmsg, err)
        self.assertEqual(rmsg.status, "retracted")
        self.assertIsNotNone(rmsg.retracted_at)

        # idempotent
        rmsg2, err2 = broadcast_service.retract_broadcast(
            self.session.token, msg.id)
        self.assertIsNotNone(rmsg2)
        self.assertIn("already", err2.lower())

        # history keeps it with retracted status
        published = broadcast_service.get_published_broadcasts()
        found = next(p for p in published if p.id == msg.id)
        self.assertEqual(found.status, "retracted")

    def test_retracted_never_notified(self):
        # publish then retract BEFORE client fetch
        msg = self._publish("Retracted early")
        broadcast_service.retract_broadcast(self.session.token, msg.id)
        applied = broadcast_service.fetch_and_apply_new_broadcasts()
        self.assertEqual(applied, 0)
        notifs = notification_service.get_notifications()
        self.assertFalse(any("Retracted early" in n.title for n in notifs))

    def test_retract_requires_session_and_exists(self):
        msg = self._publish()
        bad, err = broadcast_service.retract_broadcast("bad_token", msg.id)
        self.assertIsNone(bad)
        self.assertIn("Unauthorized", err)
        missing, err2 = broadcast_service.retract_broadcast(
            self.session.token, "bc_nope")
        self.assertIsNone(missing)
        self.assertIn("not found", err2.lower())

    def test_retraction_persists_through_store_roundtrip(self):
        """Status field survives JSON serialization (feed compatibility)."""
        msg = self._publish()
        broadcast_service.retract_broadcast(self.session.token, msg.id)
        raw = json.loads(bc_mod.BROADCAST_STORE.read_text())
        item = next(i for i in raw if i["id"] == msg.id)
        self.assertEqual(item["status"], "retracted")
        self.assertIn("retracted_at", item)
        # from_dict on legacy items without status still works
        legacy = {k: v for k, v in item.items() if k not in ("status", "retracted_at")}
        from core.broadcast_service import BroadcastMessage
        parsed = BroadcastMessage.from_dict(legacy)
        self.assertEqual(parsed.status, "published")

    def test_existing_publish_flow_unchanged(self):
        """Regression: original publish + client receive still works."""
        msg, err = broadcast_service.publish_broadcast(
            token=self.session.token, title="Compat", body="b",
            category="announcement", priority="normal")
        self.assertIsNotNone(msg, err)
        applied = broadcast_service.fetch_and_apply_new_broadcasts()
        self.assertEqual(applied, 1)

    # ---------------- Phase A.2: draft preservation (F5) ----------------

    def test_failed_publish_keeps_draft(self):
        """F5: if publish_broadcast fails, the draft must survive."""
        from unittest import mock
        d, _ = broadcast_service.save_draft(
            self.session.token, "Do not lose me", "body")
        with mock.patch.object(
                broadcast_service, "publish_broadcast",
                return_value=(None, "simulated failure")):
            msg, err = broadcast_service.publish_draft(
                self.session.token, d.id)
        self.assertIsNone(msg)
        self.assertIn("simulated failure", err)
        drafts = broadcast_service.list_drafts(self.session.token)
        self.assertEqual(len(drafts), 1)
        self.assertEqual(drafts[0].id, d.id)
        # and it can still be published afterwards
        msg2, err2 = broadcast_service.publish_draft(
            self.session.token, d.id)
        self.assertIsNotNone(msg2, err2)
        self.assertEqual(broadcast_service.list_drafts(self.session.token), [])

    def test_publish_draft_invalid_session_keeps_draft(self):
        """F5: unauthorized publish attempt must not consume the draft."""
        d, _ = broadcast_service.save_draft(
            self.session.token, "Keep me", "body")
        msg, err = broadcast_service.publish_draft("bad_token", d.id)
        self.assertIsNone(msg)
        self.assertEqual(len(broadcast_service.list_drafts(self.session.token)), 1)


if __name__ == "__main__":
    unittest.main()
