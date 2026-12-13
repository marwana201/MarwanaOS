"""Tests for core.release_publication_plan — passive bound plan."""

import json
import sys
import tempfile
import unittest
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

from core.release_approval import (
    ApprovalDecision,
    ApprovalStore,
    create_decision,
    evaluate_approval_status,
)
from core.release_candidate import build_candidate
from core.release_gates import evaluate_gates
from core.release_publication_plan import (
    FUTURE_OPERATIONS,
    PLAN_DISCLAIMER,
    PlanReadiness,
    PublicationPlan,
    build_publication_plan,
    save_plan,
)
from core.release_state import WorkflowState
from tools.test_release_orchestrator import Fixture, VERSION


class PlanFixture:
    def __init__(self, tmp: Path, name: str = "plan"):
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

    def approve(self):
        return create_decision(
            self.store, self.candidate, ApprovalDecision.APPROVED,
            approver="marwa", confirm_digest=self.candidate.digest,
            approval_permitted=True)

    def valid_approval_dict(self):
        rec = self.approve()
        return rec.to_dict()


class TestPlanReadiness(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.pf = PlanFixture(Path(self._tmp.name))

    def tearDown(self):
        self._tmp.cleanup()

    def test_unapproved_plan_needs_approval(self):
        plan = build_publication_plan(self.pf.candidate, self.pf.gates,
                                      approval_status="none")
        self.assertEqual(plan.readiness, PlanReadiness.NEEDS_APPROVAL)
        self.assertIn("NOTHING HAS BEEN PUBLISHED", plan.disclaimer)
        self.assertIsNone(plan.approval)

    def test_approved_plan_for_future_review(self):
        approval = self.pf.valid_approval_dict()
        status = evaluate_approval_status(self.pf.store, self.pf.candidate)
        assert status.status.value == "VALID"
        plan = build_publication_plan(self.pf.candidate, self.pf.gates,
                                      approval_record=approval,
                                      approval_status="valid")
        self.assertEqual(plan.readiness, PlanReadiness.APPROVED_FOR_FUTURE_REVIEW)
        self.assertEqual(plan.disclaimer, PLAN_DISCLAIMER)
        self.assertEqual(plan.approval["candidate_digest"], self.pf.candidate.digest)
        self.assertEqual(plan.approval["approval_id"], approval["approval_id"])

    def test_blocked_gates_block_plan(self):
        zips = list(self.pf.fx.artifacts.glob("*.zip"))
        with zips[0].open("ab") as h:
            h.write(b"tamper")
        gates = evaluate_gates(self.pf.record, self.pf.candidate,
                               config=self.pf.config, workspace_path=self.pf.ws)
        plan = build_publication_plan(self.pf.candidate, gates,
                                      approval_status="none")
        self.assertEqual(plan.readiness, PlanReadiness.BLOCKED)
        self.assertFalse(gates.approval_permitted)

    def test_mismatched_approval_digest_blocks(self):
        approval = self.pf.valid_approval_dict()
        approval["candidate_digest"] = "0" * 64  # forged/tampered
        plan = build_publication_plan(self.pf.candidate, self.pf.gates,
                                      approval_record=approval,
                                      approval_status="valid")
        self.assertEqual(plan.readiness, PlanReadiness.BLOCKED)
        self.assertTrue(any("approval digest" in e for e in plan.binding_errors))

    def test_mismatched_gate_report_blocks(self):
        other = evaluate_gates(self.pf.record, self.pf.candidate,
                               config=self.pf.config, workspace_path=self.pf.ws)
        other.candidate_digest = "f" * 64
        plan = build_publication_plan(self.pf.candidate, other,
                                      approval_status="none")
        self.assertEqual(plan.readiness, PlanReadiness.BLOCKED)
        self.assertTrue(plan.binding_errors)

    def test_valid_status_without_record_blocks(self):
        plan = build_publication_plan(self.pf.candidate, self.pf.gates,
                                      approval_status="valid")
        self.assertEqual(plan.readiness, PlanReadiness.BLOCKED)
        self.assertTrue(any("no approval record" in e for e in plan.binding_errors))


class TestPlanContents(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.pf = PlanFixture(Path(self._tmp.name))

    def tearDown(self):
        self._tmp.cleanup()

    def _plan(self):
        return build_publication_plan(self.pf.candidate, self.pf.gates,
                                      approval_status="none")

    def test_plan_fields_complete(self):
        plan = self._plan()
        self.assertTrue(plan.plan_id.startswith("plan-"))
        self.assertEqual(plan.candidate_id, self.pf.candidate.candidate_id)
        self.assertEqual(plan.candidate_digest, self.pf.candidate.digest)
        self.assertEqual(plan.workflow_id, self.pf.record.workflow_id)
        self.assertEqual(plan.version, VERSION)
        self.assertEqual(plan.repository, "marwana201/MarwanaOS")
        self.assertEqual(plan.source_ref, "main")
        self.assertEqual(len(plan.source_commit), 40)
        self.assertEqual(plan.architectures, ["x64"])
        self.assertEqual(plan.minimum_version, "0.9.0")
        self.assertTrue(plan.app_packages)
        self.assertIsNotNone(plan.installer)
        self.assertEqual(len(plan.release_notes_sha256), 64)
        self.assertEqual(len(plan.manifest_candidate_sha256), 64)
        self.assertEqual(len(plan.preview_sha256), 64)
        self.assertEqual(len(plan.gate_summary), 12)
        self.assertEqual(len(plan.future_operations), len(FUTURE_OPERATIONS))

    def test_installer_separate_from_app_packages(self):
        plan = self._plan()
        for pkg in plan.app_packages:
            self.assertTrue(pkg["filename"].lower().endswith(".zip"))
            self.assertNotIn("Setup", pkg["filename"])
        self.assertIn("Setup", plan.installer["filename"])

    def test_no_executable_surface(self):
        plan = self._plan()
        data = plan.to_dict()
        # no callables/commands: everything must be JSON-serializable plain data
        text = json.dumps(data)
        for banned in ("subprocess", "os.system", "eval(", "exec(", "http.client",
                       "requests.", "urllib.request"):
            self.assertNotIn(banned, text)
        # future_operations are descriptions only
        for op in plan.future_operations:
            self.assertIsInstance(op, str)
            self.assertNotIn("--", op.split(":")[0])  # no CLI flags
        # no method can execute: PublicationPlan has no run/execute/publish
        for forbidden in ("execute", "run_plan", "publish", "upload", "deploy"):
            self.assertFalse(hasattr(plan, forbidden), forbidden)

    def test_serialization_roundtrip(self):
        plan = self._plan()
        data = plan.to_dict()
        json.dumps(data)
        self.assertEqual(data["readiness"], "NEEDS_APPROVAL")
        self.assertEqual(data["candidate_digest"], plan.candidate_digest)

    def test_never_published_states_only(self):
        plan = self._plan()
        self.assertIn(plan.readiness.value,
                      {"BLOCKED", "NEEDS_APPROVAL", "APPROVED_FOR_FUTURE_REVIEW"})
        for banned in ("PUBLISHED", "DEPLOYED", "RELEASED", "READY_TO_UPLOAD"):
            self.assertNotEqual(plan.readiness.value, banned)

    def test_save_plan_unique_files(self):
        p1 = self._plan()
        p2 = self._plan()
        path1 = save_plan(self.pf.ws, p1)
        path2 = save_plan(self.pf.ws, p2)
        self.assertNotEqual(path1, path2)
        self.assertTrue(path1.is_file() and path2.is_file())
        # plan dir under publication-plan/
        self.assertIn("publication-plan", str(path1))

    def test_save_plan_collision_raises(self):
        plan = self._plan()
        path = save_plan(self.pf.ws, plan)
        with self.assertRaises(FileExistsError):
            save_plan(self.pf.ws, plan)


if __name__ == "__main__":
    unittest.main()
