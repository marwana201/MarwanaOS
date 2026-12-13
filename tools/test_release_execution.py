"""R4 tests — execution model, approval consumption, simulation transaction,
idempotency, recovery and network safety. All remote interaction is the
in-process SimulationPublicationClient; NO real network is touched."""

import json
import sys
import tempfile
import unittest
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

from core.release_approval import (
    ApprovalDecision, ApprovalStore, create_decision, evaluate_approval_status)
from core.release_approval_consumption import (
    ConsumptionError, ConsumptionState, ConsumptionStore)
from core.release_candidate import build_candidate
from core.release_events import EventBus
from core.release_execution import (
    ExecutionError, ExecutionMode, LiveCapability, PublicationAdapter,
    new_execution_request, run_preflight)
from core.release_gates import evaluate_gates
from core.release_publication_client import (
    PublicationClientError, RemoteResultUnknown, validate_api_path)
from core.release_publication_plan import (
    PlanReadiness, build_publication_plan, save_plan)
from core.release_publication_transaction import (
    PublicationTransaction, PublicationTransactionError, TransactionState,
    run_execution)
from core.release_recovery import assess_publication, PublicationVerdict
from core.release_simulation_client import SimulationPublicationClient
from core.release_state import WorkflowState
from tools.test_release_orchestrator import Fixture


def _utc():
    from datetime import datetime, timezone
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


class R4Fixture:
    """Dry-run workflow + gates + VALID approval + APPROVED plan (in-process)."""

    def __init__(self, tmp: Path):
        self.tmp = tmp
        self.fx = Fixture(tmp / "fx")
        self.record = self.fx.orchestrator().run(
            artifact_search_dirs=[self.fx.artifacts])
        assert self.record.state is WorkflowState.DRY_RUN_COMPLETED
        self.ws_root = self.fx.root
        stage = self.record.stages["workspace"]
        self.ws = Path(stage.data["workspace_path"])
        from core.release_candidate import load_config_snapshot
        self.config = load_config_snapshot(self.ws)
        self.candidate = build_candidate(
            self.record, config=self.config, workspace_path=self.ws)
        self.approval_store = ApprovalStore(self.ws)
        self.gates = evaluate_gates(
            self.record, self.candidate, config=self.config,
            workspace_path=self.ws, approval_status="none")
        assert self.gates.approval_permitted
        self.approval = create_decision(
            self.approval_store, self.candidate, ApprovalDecision.APPROVED,
            approver="tester", confirm_digest=self.candidate.digest,
            approval_permitted=True)
        status = evaluate_approval_status(self.approval_store, self.candidate,
                                          record_invalidation=False)
        assert status.status.value == "VALID"
        self.plan = build_publication_plan(
            self.candidate, self.gates,
            approval_record=self.approval.to_dict(),
            approval_status=status.status.value)
        assert self.plan.readiness is PlanReadiness.APPROVED_FOR_FUTURE_REVIEW
        self.remote_dir = tmp / "remote"
        self.adapter = SimulationPublicationClient(
            self.remote_dir, repository=self.plan.repository)

    def request(self):
        return new_execution_request(self.plan, self.approval,
                                     mode=ExecutionMode.SIMULATED)


class TestConsumption(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.f = R4Fixture(Path(self._tmp.name))

    def tearDown(self):
        self._tmp.cleanup()

    def test_reserve_then_consume(self):
        store = ConsumptionStore(self.f.ws)
        req = self.f.request()
        rec = store.reserve(approval_id=self.f.approval.approval_id,
                            candidate_digest=self.f.plan.candidate_digest,
                            plan_id=self.f.plan.plan_id,
                            execution_id=req.execution_id,
                            workflow_id=self.f.plan.workflow_id)
        self.assertIs(rec.state, ConsumptionState.RESERVED)
        store.consume(self.f.approval.approval_id, execution_id=req.execution_id)
        self.assertIs(store.state_of(self.f.approval.approval_id),
                      ConsumptionState.CONSUMED)

    def test_double_reserve_blocked(self):
        store = ConsumptionStore(self.f.ws)
        req = self.f.request()
        store.reserve(approval_id=self.f.approval.approval_id,
                      candidate_digest=self.f.plan.candidate_digest,
                      plan_id=self.f.plan.plan_id,
                      execution_id=req.execution_id,
                      workflow_id=self.f.plan.workflow_id)
        req2 = new_execution_request(self.f.plan, self.f.approval)
        with self.assertRaises(ConsumptionError):
            store.reserve(approval_id=self.f.approval.approval_id,
                          candidate_digest=self.f.plan.candidate_digest,
                          plan_id=self.f.plan.plan_id,
                          execution_id=req2.execution_id,
                          workflow_id=self.f.plan.workflow_id)

    def test_consumed_cannot_be_reused(self):
        store = ConsumptionStore(self.f.ws)
        req = self.f.request()
        store.reserve(approval_id=self.f.approval.approval_id,
                      candidate_digest=self.f.plan.candidate_digest,
                      plan_id=self.f.plan.plan_id,
                      execution_id=req.execution_id,
                      workflow_id=self.f.plan.workflow_id)
        store.consume(self.f.approval.approval_id, execution_id=req.execution_id)
        req2 = new_execution_request(self.f.plan, self.f.approval)
        with self.assertRaises(ConsumptionError):
            store.reserve(approval_id=self.f.approval.approval_id,
                          candidate_digest=self.f.plan.candidate_digest,
                          plan_id=self.f.plan.plan_id,
                          execution_id=req2.execution_id,
                          workflow_id=self.f.plan.workflow_id)

    def test_release_only_when_reserved(self):
        store = ConsumptionStore(self.f.ws)
        with self.assertRaises(ConsumptionError):
            store.release(self.f.approval.approval_id, execution_id="x")

    def test_consumed_is_terminal(self):
        store = ConsumptionStore(self.f.ws)
        req = self.f.request()
        store.reserve(approval_id=self.f.approval.approval_id,
                      candidate_digest=self.f.plan.candidate_digest,
                      plan_id=self.f.plan.plan_id,
                      execution_id=req.execution_id,
                      workflow_id=self.f.plan.workflow_id)
        store.consume(self.f.approval.approval_id, execution_id=req.execution_id)
        with self.assertRaises(ConsumptionError):
            store.release(self.f.approval.approval_id, execution_id=req.execution_id)


class TestExecutionModel(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.f = R4Fixture(Path(self._tmp.name))

    def tearDown(self):
        self._tmp.cleanup()

    def test_preflight_passes(self):
        result = run_preflight(self.f.record, self.f.plan, self.f.approval,
                               workspace_path=self.f.ws, bus=EventBus())
        self.assertTrue(result.ok, result.issues)
        self.assertEqual(result.candidate_digest, self.f.plan.candidate_digest)

    def test_live_mode_refused(self):
        with self.assertRaises(ExecutionError):
            new_execution_request(self.f.plan, self.f.approval,
                                  mode=ExecutionMode.LIVE)

    def test_live_capability_requires_strong_token(self):
        with self.assertRaises(ValueError):
            LiveCapability("weak")

    def test_request_is_typed_and_bound(self):
        req = self.f.request()
        self.assertEqual(req.candidate_digest, self.f.plan.candidate_digest)
        self.assertEqual(req.approval_id, self.f.approval.approval_id)
        self.assertEqual(req.mode, ExecutionMode.SIMULATED)

    def test_preflight_blocks_on_digest_mismatch(self):
        # tamper: approval for a DIFFERENT candidate digest
        from core.release_approval import ApprovalRecord
        fake = ApprovalRecord(
            approval_id="appr-fake", decision=ApprovalDecision.APPROVED,
            candidate_id=self.f.candidate.candidate_id,
            candidate_digest="0" * 64, workflow_id=self.f.plan.workflow_id,
            preview_sha256="", approver="x", decided_at=_utc())
        result = run_preflight(self.f.record, self.f.plan, fake,
                               workspace_path=self.f.ws)
        self.assertFalse(result.ok)


class TestApiPathGuard(unittest.TestCase):
    def test_allowlist_accepts_release_paths(self):
        p = validate_api_path("/repos/owner/repo/releases",
                              repository="owner/repo")
        self.assertIn("/releases", p)

    def test_allowlist_rejects_arbitrary(self):
        with self.assertRaises(PublicationClientError):
            validate_api_path("/repos/owner/repo/git/refs", repository="owner/repo")
        with self.assertRaises(PublicationClientError):
            validate_api_path("https://evil.example.com/x", repository="owner/repo")
        with self.assertRaises(PublicationClientError):
            validate_api_path("/repos/other/repo/releases", repository="owner/repo")


class TestSimulationTransaction(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.f = R4Fixture(Path(self._tmp.name))

    def tearDown(self):
        self._tmp.cleanup()

    def test_full_simulated_execution_completes(self):
        req = self.f.request()
        tx = run_execution(req, self.f.plan, self.f.approval, self.f.record,
                           workspace_path=self.f.ws, adapter=self.f.adapter,
                           bus=EventBus())
        self.assertIs(tx.state, TransactionState.COMPLETED)
        self.assertTrue(tx.remote.get("release_id"))
        # approval consumed exactly once
        store = ConsumptionStore(self.f.ws)
        self.assertIs(store.state_of(self.f.approval.approval_id),
                      ConsumptionState.CONSUMED)
        # remote state really exists in the simulated remote
        remote = self.f.adapter.get_release(tx.remote["release_id"])
        self.assertTrue(remote["published"])
        self.assertFalse(remote["draft"])
        self.assertGreaterEqual(len(remote["assets"]), 1)

    def test_second_execution_blocked_by_consumed_approval(self):
        req = self.f.request()
        run_execution(req, self.f.plan, self.f.approval, self.f.record,
                      workspace_path=self.f.ws, adapter=self.f.adapter,
                      bus=EventBus())
        req2 = new_execution_request(self.f.plan, self.f.approval)
        with self.assertRaises(Exception):
            run_execution(req2, self.f.plan, self.f.approval, self.f.record,
                          workspace_path=self.f.ws, adapter=self.f.adapter,
                          bus=EventBus())

    def test_draft_idempotent_no_duplicate(self):
        req = self.f.request()
        tx1 = run_execution(req, self.f.plan, self.f.approval, self.f.record,
                            workspace_path=self.f.ws, adapter=self.f.adapter,
                            bus=EventBus())
        # same adapter: a second draft call with same idempotency key → same release
        again = self.f.adapter.create_draft_release({
            "tag": "v" + self.f.plan.version,
            "target_commitish": self.f.plan.source_commit,
            "repository": self.f.plan.repository,
            "idempotency_key": f"{req.execution_id}:draft"})
        self.assertEqual(again["release_id"], tx1.remote["release_id"])
        self.assertEqual(len(self.f.adapter.all_releases()), 1)

    def test_upload_idempotent_no_duplicate_asset(self):
        req = self.f.request()
        tx = run_execution(req, self.f.plan, self.f.approval, self.f.record,
                           workspace_path=self.f.ws, adapter=self.f.adapter,
                           bus=EventBus())
        rid = tx.remote["release_id"]
        names = [a["name"] for a in self.f.adapter.list_assets(rid)]
        self.assertEqual(len(names), len(set(names)))

    def test_timeout_leaves_unknown_and_blocks_blind_retry(self):
        # inject timeout on draft creation — remote effect APPLIED, response lost
        adapter = SimulationPublicationClient(
            self.f.tmp / "remote2", repository=self.f.plan.repository,
            fail_plan={"create_draft": 1, "timeout": 0})
        # 'timeout' kind triggers RemoteResultUnknown after side effect;
        # use kind create_draft -> timeout variant:
        adapter._fail_plan = {"create_draft_timeout": 0}
        # simpler: directly test RemoteResultUnknown path via upload timeout
        adapter2 = SimulationPublicationClient(
            self.f.tmp / "remote3", repository=self.f.plan.repository,
            fail_plan={"upload_asset": 0})
        req = self.f.request()
        # monkey-style: wrap adapter to raise RemoteResultUnknown once on upload
        orig = adapter2.upload_asset
        calls = {"n": 0}
        def flaky(release_id, asset):
            calls["n"] += 1
            if calls["n"] == 1:
                # apply side effect then raise unknown — mimic lost response
                result = orig(release_id, asset)
                raise RemoteResultUnknown("simulated lost response")
            return orig(release_id, asset)
        adapter2.upload_asset = flaky
        tx = run_execution(req, self.f.plan, self.f.approval, self.f.record,
                           workspace_path=self.f.ws, adapter=adapter2,
                           bus=EventBus())
        self.assertIs(tx.state, TransactionState.REMOTE_RESULT_UNKNOWN)
        # approval must NOT be silently reusable
        store = ConsumptionStore(self.f.ws)
        self.assertIn(store.state_of(self.f.approval.approval_id),
                      {ConsumptionState.RESERVED, ConsumptionState.CONSUMED})

    def test_recovery_assesses_partial_publication(self):
        req = self.f.request()
        tx = run_execution(req, self.f.plan, self.f.approval, self.f.record,
                           workspace_path=self.f.ws, adapter=self.f.adapter,
                           bus=EventBus())
        a = assess_publication(self.f.ws, req.execution_id,
                               adapter=self.f.adapter)
        self.assertIs(a.verdict, PublicationVerdict.COMPLETED)
        self.assertTrue(a.approval_consumed)

    def test_recovery_unknown_state(self):
        req = self.f.request()
        adapter2 = SimulationPublicationClient(
            self.f.tmp / "remote4", repository=self.f.plan.repository)
        orig = adapter2.publish_release
        def flaky(rid):
            orig(rid)  # side effect happens
            raise RemoteResultUnknown("lost publish response")
        adapter2.publish_release = flaky
        try:
            run_execution(req, self.f.plan, self.f.approval, self.f.record,
                          workspace_path=self.f.ws, adapter=adapter2,
                          bus=EventBus())
            self.fail("expected unknown")
        except RemoteResultUnknown:
            pass
        a = assess_publication(self.f.ws, req.execution_id, adapter=adapter2)
        self.assertIs(a.verdict, PublicationVerdict.REMOTE_RESULT_UNKNOWN)
        self.assertTrue(a.remote_side_effects_possible)
        self.assertIn("reconcile", a.recommendation.lower())

    def test_no_real_network_guard(self):
        """The simulation client must never touch the network — it has no
        HTTP imports and all ids are sim- prefixed."""
        import core.release_simulation_client as sim
        src = Path(sim.__file__).read_text(encoding="utf-8")
        for forbidden in ("urllib.request", "requests.", "http.client",
                          "api.github.com"):
            self.assertNotIn(forbidden, src)
        req = self.f.request()
        tx = run_execution(req, self.f.plan, self.f.approval, self.f.record,
                           workspace_path=self.f.ws, adapter=self.f.adapter,
                           bus=EventBus())
        self.assertTrue(tx.remote["release_id"].startswith("sim-"))

    def test_get_only_client_unchanged(self):
        """GitHubClient exposes no write methods."""
        from core.github_client import GitHubClient
        for forbidden in ("create_release", "upload_asset", "publish",
                          "delete_release", "create_tag"):
            self.assertFalse(hasattr(GitHubClient, forbidden),
                             f"GitHubClient must not have {forbidden}")

    def test_live_adapter_cannot_be_constructed(self):
        from core.release_publication_client import LivePublicationAdapter
        cap = LiveCapability("x" * 32)
        with self.assertRaises(PublicationClientError):
            LivePublicationAdapter(cap, token="x" * 32)


if __name__ == "__main__":
    unittest.main(verbosity=2)
