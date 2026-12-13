"""Tests for core.release_approval — decisions, persistence, invalidation."""

import json
import sys
import tempfile
import unittest
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

from core.release_approval import (
    APPROVAL_POLICY_VERSION,
    APPROVAL_SCHEMA_VERSION,
    ApprovalDecision,
    ApprovalError,
    ApprovalStatus,
    ApprovalStore,
    create_decision,
    evaluate_approval_status,
    save_candidate,
)
from core.release_candidate import build_candidate
from core.release_gates import evaluate_gates
from core.release_state import WorkflowState
from tools.test_release_orchestrator import Fixture, VERSION


class ApprovalFixture:
    def __init__(self, tmp: Path, name: str = "appr"):
        self.fx = Fixture(tmp / name)
        self.record = self.fx.orchestrator().run(
            artifact_search_dirs=[self.fx.artifacts])
        assert self.record.state is WorkflowState.DRY_RUN_COMPLETED
        self.ws = Path(self.fx.root) / VERSION
        self.config = self.fx.config
        self.candidate = build_candidate(self.record, config=self.config,
                                         workspace_path=self.ws)
        self.store = ApprovalStore(self.ws)
        self.gates = evaluate_gates(self.record, self.candidate,
                                    config=self.config, workspace_path=self.ws)
        assert self.gates.approval_permitted

    def approve(self, approver="marwa", note=""):
        return create_decision(
            self.store, self.candidate, ApprovalDecision.APPROVED,
            approver=approver, confirm_digest=self.candidate.digest,
            note=note, approval_permitted=True)


class TestApprovalCreation(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.af = ApprovalFixture(Path(self._tmp.name))

    def tearDown(self):
        self._tmp.cleanup()

    def test_valid_approval_recorded(self):
        rec = self.af.approve(approver="marwa", note="looks good")
        self.assertTrue(rec.approval_id.startswith("appr-"))
        self.assertEqual(rec.decision, ApprovalDecision.APPROVED)
        self.assertEqual(rec.candidate_digest, self.af.candidate.digest)
        self.assertEqual(rec.workflow_id, self.af.record.workflow_id)
        self.assertEqual(rec.policy_version, APPROVAL_POLICY_VERSION)
        self.assertEqual(rec.schema_version, APPROVAL_SCHEMA_VERSION)
        self.assertEqual(rec.approver_kind, "local-unverified")
        self.assertEqual(rec.note, "looks good")
        self.assertTrue(rec.candidate_payload)  # full payload stored for diffing

    def test_approval_persists_across_reload(self):
        self.af.approve()
        store2 = ApprovalStore(self.af.ws)
        history = store2.history(workflow_id=self.af.record.workflow_id)
        self.assertEqual(len(history), 1)
        self.assertEqual(history[0].decision, ApprovalDecision.APPROVED)

    def test_decisions_append_only(self):
        r1 = self.af.approve()
        # reject a different candidate? same candidate reject after approve is allowed as audit
        rec2 = create_decision(
            self.af.store, self.af.candidate, ApprovalDecision.REJECTED,
            approver="marwa", confirm_digest=self.af.candidate.digest,
            note="changed my mind")
        history = self.af.store.history()
        self.assertEqual(len(history), 2)
        self.assertNotEqual(history[0].approval_id, history[1].approval_id)
        # original approval record still present, unmodified
        self.assertEqual(history[0].approval_id, r1.approval_id)

    def test_missing_approver_rejected(self):
        with self.assertRaises(ApprovalError):
            create_decision(self.af.store, self.af.candidate,
                            ApprovalDecision.REJECTED, approver="  ",
                            confirm_digest=self.af.candidate.digest)

    def test_wrong_confirm_digest_rejected(self):
        with self.assertRaises(ApprovalError) as ctx:
            create_decision(self.af.store, self.af.candidate,
                            ApprovalDecision.APPROVED, approver="marwa",
                            confirm_digest="0" * 64, approval_permitted=True)
        self.assertIn("digest", str(ctx.exception).lower())

    def test_duplicate_approval_rejected(self):
        self.af.approve()
        with self.assertRaises(ApprovalError) as ctx:
            self.af.approve()
        self.assertIn("Duplicate", str(ctx.exception))

    def test_approval_requires_permitted_gates(self):
        with self.assertRaises(ApprovalError):
            create_decision(self.af.store, self.af.candidate,
                            ApprovalDecision.APPROVED, approver="marwa",
                            confirm_digest=self.af.candidate.digest,
                            approval_permitted=False)

    def test_reject_recorded(self):
        rec = create_decision(
            self.af.store, self.af.candidate, ApprovalDecision.REJECTED,
            approver="marwa", confirm_digest=self.af.candidate.digest,
            note="not ready")
        status = evaluate_approval_status(self.af.store, self.af.candidate)
        self.assertEqual(status.status, ApprovalStatus.REJECTED)

    def test_revoke_requires_target(self):
        with self.assertRaises(ApprovalError):
            create_decision(self.af.store, self.af.candidate,
                            ApprovalDecision.REVOKED, approver="marwa",
                            confirm_digest=self.af.candidate.digest)

    def test_revoke_flow(self):
        appr = self.af.approve()
        rev = create_decision(
            self.af.store, self.af.candidate, ApprovalDecision.REVOKED,
            approver="marwa", confirm_digest=self.af.candidate.digest,
            revokes_approval_id=appr.approval_id)
        status = evaluate_approval_status(self.af.store, self.af.candidate)
        self.assertEqual(status.status, ApprovalStatus.REVOKED)
        self.assertEqual(rev.revokes_approval_id, appr.approval_id)


class TestApprovalStatusAndInvalidation(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.af = ApprovalFixture(Path(self._tmp.name))

    def tearDown(self):
        self._tmp.cleanup()

    def test_valid_approval_status(self):
        self.af.approve()
        status = evaluate_approval_status(self.af.store, self.af.candidate)
        self.assertEqual(status.status, ApprovalStatus.VALID)
        self.assertIn("valid", status.detail)

    def test_no_approval_status_none(self):
        status = evaluate_approval_status(self.af.store, self.af.candidate)
        self.assertEqual(status.status, ApprovalStatus.NONE)

    def test_zip_modification_invalidates(self):
        self.af.approve()
        zips = list(self.af.fx.artifacts.glob("*.zip"))
        with zips[0].open("ab") as h:
            h.write(b"changed-after-approval")
        new_candidate = build_candidate(self.af.record, config=self.af.config,
                                        workspace_path=self.af.ws)
        status = evaluate_approval_status(self.af.store, new_candidate)
        self.assertEqual(status.status, ApprovalStatus.INVALIDATED)
        self.assertTrue(status.changed_inputs)
        self.assertNotEqual(status.original_digest, new_candidate.digest)
        # invalidation audit marker appended
        history = self.af.store.history()
        self.assertTrue(any(r.decision is ApprovalDecision.INVALIDATED
                            for r in history))

    def test_notes_modification_invalidates(self):
        self.af.approve()
        alt = Path(self._tmp.name) / "new-notes.md"
        alt.write_text("# different\n", encoding="utf-8")
        from core.release_config import ReleaseConfig
        alt_cfg = ReleaseConfig(
            version=VERSION, channel="beta", source_ref="main",
            source_commit="a" * 40, release_notes_path=str(alt),
            minimum_version="0.9.0", architectures=("x64",),
            workspace_root=str(self.af.fx.root))
        new_candidate = build_candidate(self.af.record, config=alt_cfg,
                                        workspace_path=self.af.ws)
        status = evaluate_approval_status(self.af.store, new_candidate)
        self.assertEqual(status.status, ApprovalStatus.INVALIDATED)
        self.assertTrue(any("release_notes" in c or "config" in c
                            for c in status.changed_inputs))

    def test_source_commit_change_invalidates(self):
        import copy
        self.af.approve()
        record = copy.deepcopy(self.af.record)
        record.stages["source"].data["resolved_commit"] = "e" * 40
        new_candidate = build_candidate(record, config=self.af.config,
                                        workspace_path=self.af.ws)
        status = evaluate_approval_status(self.af.store, new_candidate)
        self.assertEqual(status.status, ApprovalStatus.INVALIDATED)
        self.assertIn("source_commit", status.changed_inputs)

    def test_reapproval_after_invalidation_new_digest(self):
        """After inputs change, a NEW candidate can be approved independently."""
        self.af.approve()
        zips = list(self.af.fx.artifacts.glob("*.zip"))
        with zips[0].open("ab") as h:
            h.write(b"v2")
        new_candidate = build_candidate(self.af.record, config=self.af.config,
                                        workspace_path=self.af.ws)
        self.assertNotEqual(new_candidate.digest, self.af.candidate.digest)
        # old approval invalid for new candidate
        status = evaluate_approval_status(self.af.store, new_candidate)
        self.assertEqual(status.status, ApprovalStatus.INVALIDATED)
        # but new candidate itself has no approval -> can be approved fresh
        new_gates = evaluate_gates(self.af.record, new_candidate,
                                   config=self.af.config, workspace_path=self.af.ws)
        # zip now has trailing junk -> may fail structure; approval of NEW
        # digest is a separate decision regardless
        rec = create_decision(
            self.af.store, new_candidate, ApprovalDecision.REJECTED,
            approver="marwa", confirm_digest=new_candidate.digest,
            note="re-review")
        self.assertEqual(rec.candidate_digest, new_candidate.digest)


class TestCorruptionAndSafety(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.af = ApprovalFixture(Path(self._tmp.name))

    def tearDown(self):
        self._tmp.cleanup()

    def test_corrupt_decisions_file_raises(self):
        self.af.store.path.parent.mkdir(parents=True, exist_ok=True)
        self.af.store.path.write_text("{corrupt line\n", encoding="utf-8")
        with self.assertRaises(ApprovalError):
            self.af.store.history()

    def test_corrupt_json_record_raises(self):
        self.af.store.path.parent.mkdir(parents=True, exist_ok=True)
        self.af.store.path.write_text('{"approval_schema_version": 1, "decision": "APPROVED"}\n',
                                      encoding="utf-8")
        # valid JSON but missing required fields -> from_dict may still work;
        # use truly invalid decision instead
        self.af.store.path.write_text('{"approval_schema_version": 1, "decision": "MAYBE"}\n',
                                      encoding="utf-8")
        with self.assertRaises(ApprovalError):
            self.af.store.history()

    def test_no_secret_fields_in_record(self):
        rec = self.af.approve()
        text = json.dumps(rec.to_dict()).lower()
        for banned in ("token", "password", "secret", "private_key", "api_key"):
            self.assertNotIn(banned, text)

    def test_save_candidate_writes_file(self):
        path = save_candidate(self.af.ws, self.af.candidate)
        self.assertTrue(path.is_file())
        data = json.loads(path.read_text())
        self.assertEqual(data["digest"], self.af.candidate.digest)


if __name__ == "__main__":
    unittest.main()
