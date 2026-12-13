"""Tests for core.release_gates — central gate evaluator."""

import json
import sys
import tempfile
import unittest
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

from core.release_candidate import build_candidate
from core.release_gates import GateName, GateReport, evaluate_gates
from core.release_state import WorkflowState
from tools.test_release_orchestrator import Fixture, VERSION


class GateFixture:
    def __init__(self, tmp: Path, name: str = "gate"):
        self.fx = Fixture(tmp / name)
        self.record = self.fx.orchestrator().run(
            artifact_search_dirs=[self.fx.artifacts])
        assert self.record.state is WorkflowState.DRY_RUN_COMPLETED
        self.ws = Path(self.fx.root) / VERSION
        self.config = self.fx.config
        self.candidate = build_candidate(self.record, config=self.config,
                                         workspace_path=self.ws)

    def gates(self, **kwargs):
        kwargs.setdefault("config", self.config)
        kwargs.setdefault("workspace_path", self.ws)
        return evaluate_gates(self.record, self.candidate, **kwargs)

    def gate(self, report, name):
        return report.result(name)


class TestAllGatesPass(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.g = GateFixture(Path(self._tmp.name))

    def tearDown(self):
        self._tmp.cleanup()

    def test_all_gates_present(self):
        report = self.g.gates()
        self.assertEqual(len(report.results), len(GateName))
        names = {r.gate for r in report.results}
        self.assertEqual(names, set(GateName))

    def test_clean_candidate_permits_approval(self):
        report = self.g.gates()
        self.assertTrue(report.ok, [r.to_dict() for r in report.results if r.blocking])
        self.assertTrue(report.approval_permitted)

    def test_approval_gate_warns_when_none(self):
        report = self.g.gates()
        appr = self.g.gate(report, GateName.APPROVAL)
        self.assertEqual(appr.status, "WARNING")
        self.assertIn("no approval", appr.message)

    def test_gate_report_serializable(self):
        report = self.g.gates()
        data = report.to_dict()
        json.dumps(data)
        self.assertEqual(data["candidate_digest"], self.g.candidate.digest)


class TestGateFailures(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.g = GateFixture(Path(self._tmp.name))

    def tearDown(self):
        self._tmp.cleanup()

    def test_modified_artifact_stale(self):
        zips = list(self.g.fx.artifacts.glob("*.zip"))
        with zips[0].open("ab") as h:
            h.write(b"changed")
        report = self.g.gates()
        hgate = self.g.gate(report, GateName.ARTIFACT_HASH)
        self.assertEqual(hgate.status, "STALE")
        self.assertFalse(report.approval_permitted)

    def test_missing_artifact_fails(self):
        for p in self.g.fx.artifacts.glob("*.zip"):
            p.unlink()
        report = self.g.gates()
        self.assertFalse(report.ok)
        statuses = {r.gate: r.status for r in report.results}
        self.assertIn("FAIL", statuses.values())

    def test_manifest_tamper_fails(self):
        mpath = self.g.ws / "manifest" / "updater_manifest.candidate.json"
        data = json.loads(mpath.read_text())
        data["version"] = "0.0.1"
        mpath.write_text(json.dumps(data))
        report = self.g.gates()
        mgate = self.g.gate(report, GateName.MANIFEST_CONSISTENCY)
        self.assertEqual(mgate.status, "FAIL")
        self.assertFalse(report.approval_permitted)

    def test_notes_modified_stale(self):
        # notes content hash is bound in candidate; simulate by building a
        # candidate, then changing notes file content is impossible (repo
        # file) — instead verify STALE path via preview hash mismatch:
        Path(self.g.record.preview_path).write_text('{"x":1}')
        report = self.g.gates()
        pgate = self.g.gate(report, GateName.PREVIEW_INTEGRITY)
        self.assertEqual(pgate.status, "STALE")
        self.assertFalse(report.approval_permitted)

    def test_unexpected_file_fails_inventory(self):
        from tools.test_release_orchestrator import make_zip
        make_zip(self.g.fx.artifacts / "MarwanaOS-1.2.3-win-x64.zip")
        report = self.g.gates()
        igate = self.g.gate(report, GateName.ARTIFACT_INVENTORY)
        self.assertEqual(igate.status, "FAIL")
        self.assertFalse(report.ok)

    def test_no_config_gives_skipped_configuration(self):
        # remove snapshot + pass no config -> CONFIGURATION SKIPPED -> blocks
        snap = self.g.ws / "config" / "release-config.snapshot.json"
        if snap.exists():
            snap.unlink()
        report = evaluate_gates(self.g.record, self.g.candidate,
                                config=None, workspace_path=self.g.ws)
        cgate = self.g.gate(report, GateName.CONFIGURATION)
        self.assertEqual(cgate.status, "SKIPPED")
        self.assertFalse(report.ok)  # required gate skipped -> blocked

    def test_incomplete_workflow_all_fail(self):
        from core.release_state import WorkflowRecord
        rec = WorkflowRecord(workflow_id="wf-inc", version="1.0.0")
        from core.release_candidate import ReleaseCandidate
        cand = ReleaseCandidate(candidate_id="cand-x", digest="0" * 64,
                                schema_version=1, created_at="t",
                                workflow_id="wf-inc", version="1.0.0",
                                payload={})
        report = evaluate_gates(rec, cand)
        self.assertFalse(report.ok)
        self.assertTrue(all(r.status == "FAIL" for r in report.results))


class TestApprovalGateStatuses(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.g = GateFixture(Path(self._tmp.name))

    def tearDown(self):
        self._tmp.cleanup()

    def test_valid_approval_passes_gate(self):
        report = self.g.gates(approval_status="valid",
                              approval_details={"approval_id": "appr-x"})
        appr = self.g.gate(report, GateName.APPROVAL)
        self.assertEqual(appr.status, "PASS")

    def test_invalidated_approval_stale(self):
        report = self.g.gates(approval_status="invalidated")
        appr = self.g.gate(report, GateName.APPROVAL)
        self.assertEqual(appr.status, "STALE")
        self.assertFalse(report.approval_permitted)


class TestApprovalStatusNormalization(unittest.TestCase):
    """Audit F-01: APPROVAL_GATE must treat enum, .value and any-case
    strings identically; unknown values must never pass as valid."""

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.g = GateFixture(Path(self._tmp.name))

    def tearDown(self):
        self._tmp.cleanup()

    def _approval(self, status):
        report = self.g.gates(approval_status=status)
        return self.g.gate(report, GateName.APPROVAL)

    def test_enum_member_valid(self):
        from core.release_approval import ApprovalStatus
        appr = self._approval(ApprovalStatus.VALID)
        self.assertEqual(appr.status, "PASS")

    def test_uppercase_value_string_valid(self):
        # regression: service/CLI passed "VALID" -> gate wrongly warned
        appr = self._approval("VALID")
        self.assertEqual(appr.status, "PASS")

    def test_mixed_case_value_string_valid(self):
        appr = self._approval("VaLiD")
        self.assertEqual(appr.status, "PASS")

    def test_enum_str_form_valid(self):
        # str(ApprovalStatus.VALID) -> "ApprovalStatus.VALID"
        from core.release_approval import ApprovalStatus
        appr = self._approval(str(ApprovalStatus.VALID))
        self.assertEqual(appr.status, "PASS")

    def test_invalidated_variants_stale(self):
        for status in ("INVALIDATED", "Invalidated", "invalidated"):
            appr = self._approval(status)
            self.assertEqual(appr.status, "STALE", status)
            self.assertFalse(self.g.gates(approval_status=status).approval_permitted)

    def test_rejected_and_revoked_warn(self):
        for status, word in (("REJECTED", "rejected"), ("revoked", "revoked"),
                             ("Rejected", "rejected")):
            appr = self._approval(status)
            self.assertEqual(appr.status, "WARNING", status)
            self.assertIn(word, appr.message.lower())

    def test_missing_status_warns_no_approval(self):
        for status in ("none", "", None):
            appr = self._approval(status)
            self.assertEqual(appr.status, "WARNING", repr(status))
            self.assertIn("no approval", appr.message)

    def test_unknown_status_never_passes(self):
        for status in ("bogus", "VALID-ish", "approved", 42, object()):
            appr = self._approval(status)
            self.assertEqual(appr.status, "WARNING", repr(status))
            self.assertNotIn("valid approval bound", appr.message)

    def test_service_context_uses_normalized_status(self):
        # end-to-end: service path must report PASS for a VALID approval
        from core.release_approval import ApprovalDecision
        from core.release_manager_service import ReleaseManagerService
        service = ReleaseManagerService(root=self.g.fx.root,
                                        owner_authorizer=lambda: True)
        service.decide(self.g.record.workflow_id, ApprovalDecision.APPROVED,
                       approver="dev")
        context = service.load_context(self.g.record.workflow_id)
        appr = context.gates.result(GateName.APPROVAL)
        self.assertEqual(appr.status, "PASS")


if __name__ == "__main__":
    unittest.main()
