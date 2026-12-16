"""R6 tests — CLI authorization boundary (audit F-01), approval identity
binding, service/CLI policy consistency, Release Manager window
lifecycle cleanup, and live-publication guards."""

import json
import sys
import tempfile
import time
import unittest
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))
sys.path.insert(0, str(PROJECT_ROOT / "tools"))

from core.release_approval import ApprovalDecision, ApprovalError
from core.release_authorization import (
    Permission, ReleaseAuthorizationPolicy, default_policy)
from core.release_identity import (
    AssuranceLevel, AuthStatus, ConnectedAccountProvider,
    LocalIdentityProvider, ReleaseIdentity, missing_identity)
from core.release_events import EventType
from core.release_manager_service import (
    ReleaseManagerError, ReleaseManagerService as _ReleaseManagerService)
from core.release_state import WorkflowState
from tools.test_release_orchestrator import Fixture
from tools.test_release_approval_cli import R3CLIFixture, run_cli
from tools.test_release_r5 import _FakeSession


def ReleaseManagerService(*args, **kwargs):
    """Test seam: these suites exercise release logic/policy, not the
    Owner Console boundary — inject an always-true owner authorizer.
    Owner-gate behavior itself is covered in test_release_owner_console."""
    kwargs.setdefault("owner_authorizer", lambda: True)
    return _ReleaseManagerService(*args, **kwargs)


# ---------------------------------------------------------------------------
# WP-R6-1 — CLI decisions go through the service authorization boundary
# ---------------------------------------------------------------------------

class TestCliDecisionBoundary(unittest.TestCase):
    """Subprocess CLI tests: approve/reject must bind identity and cannot
    bypass the policy (F-01)."""

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.cf = R3CLIFixture(Path(self._tmp.name))

    def tearDown(self):
        self._tmp.cleanup()

    def _digest(self):
        r = run_cli("candidate", *self.cf.base())
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        for line in r.stdout.splitlines():
            if line.startswith("Digest"):
                return line.split(":", 1)[1].strip()
        self.fail("no digest in candidate output")

    def _workspace(self):
        stage = self.cf.record.stages["workspace"]
        return Path(stage.data["workspace_path"])

    def _last_record(self):
        path = self._workspace() / "approval" / "decisions.jsonl"
        lines = [l for l in path.read_text(encoding="utf-8").splitlines()
                 if l.strip()]
        return json.loads(lines[-1])

    def test_approve_binds_local_unverified_identity(self):
        digest = self._digest()
        r = run_cli("approve", *self.cf.base(),
                    "--approver", "marwa", "--confirm-digest", digest)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("Identity", r.stdout)
        rec = self._last_record()
        binding = rec["approver_identity"]
        # fresh CLI process has no Connected session -> honest local identity
        self.assertEqual(binding["subject_id"], "local:local-operator")
        self.assertEqual(binding["provider"], "local-unverified")
        self.assertEqual(binding["auth_status"], "unverified")
        self.assertEqual(rec["approver"], "marwa")
        # no secrets/tokens anywhere in the binding
        self.assertNotIn("token", json.dumps(binding))

    def test_reject_binds_identity_too(self):
        digest = self._digest()
        r = run_cli("reject", *self.cf.base(),
                    "--approver", "marwa", "--confirm-digest", digest)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        rec = self._last_record()
        self.assertEqual(rec["decision"], "REJECTED")
        self.assertEqual(rec["approver_identity"]["auth_status"],
                         "unverified")

    def test_cli_source_has_no_direct_create_decision(self):
        """F-01 regression guard: the CLI must not call the domain
        create_decision directly — every decision goes through the
        service authorization path."""
        src = (PROJECT_ROOT / "tools" / "release_manager.py"
               ).read_text(encoding="utf-8")
        self.assertNotIn("create_decision(", src)
        self.assertIn("ReleaseManagerService", src)
        self.assertIn("_run_decision", src)


# ---------------------------------------------------------------------------
# WP-R6-1 — service-level policy enforcement + identity binding
# ---------------------------------------------------------------------------

class _StaticIdentityProvider:
    """Test provider returning a fixed ReleaseIdentity."""
    name = "test-static"

    def __init__(self, identity):
        self._identity = identity

    def get_current_identity(self):
        return self._identity

    def get_identity_status(self):
        return {"provider": self.name,
                "status": self._identity.status.value,
                "assurance": self._identity.assurance.value,
                "subject_present": bool(self._identity.subject_id),
                "display_name": self._identity.display_name}

    def require_verified_identity(self, *, freshness_seconds=0.0):
        return self._identity


class TestServiceDecisionAuthorization(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.fx = Fixture(Path(self._tmp.name) / "fx")
        self.record = self.fx.orchestrator().run(
            artifact_search_dirs=[self.fx.artifacts])
        assert self.record.state is WorkflowState.DRY_RUN_COMPLETED
        self.wid = self.record.workflow_id
        self.root = self.fx.root

    def tearDown(self):
        self._tmp.cleanup()

    def _service(self, provider=None, policy=None):
        kwargs = {}
        if provider is not None:
            kwargs["identity_provider"] = provider
        if policy is not None:
            kwargs["policy"] = policy
        return ReleaseManagerService(root=self.root, **kwargs)

    def _verified_policy(self):
        return ReleaseAuthorizationPolicy(require_verified_approval=True,
                                          approval_freshness_seconds=900)

    # -- denials ---------------------------------------------------------
    def test_verified_policy_denies_local_unverified(self):
        svc = self._service(provider=LocalIdentityProvider("dev"),
                            policy=self._verified_policy())
        with self.assertRaises(ReleaseManagerError) as ctx:
            svc.decide(self.wid, ApprovalDecision.APPROVED, approver="dev")
        self.assertIn("authorization denied", str(ctx.exception))

    def test_verified_policy_denies_revoke_for_local(self):
        svc = self._service(provider=LocalIdentityProvider("dev"),
                            policy=self._verified_policy())
        with self.assertRaises(ReleaseManagerError):
            svc.decide(self.wid, ApprovalDecision.REVOKED, approver="dev",
                       revokes="appr-x")

    def test_missing_identity_denied_even_in_dev_mode(self):
        provider = ConnectedAccountProvider(session_getter=lambda: None)
        svc = self._service(provider=provider, policy=default_policy())
        with self.assertRaises(ReleaseManagerError) as ctx:
            svc.decide(self.wid, ApprovalDecision.APPROVED, approver="x")
        self.assertIn("authorization denied", str(ctx.exception))

    def test_expired_connected_session_denied_when_verified_required(self):
        provider = ConnectedAccountProvider(
            session_getter=lambda: _FakeSession(expires_in=-10))
        svc = self._service(provider=provider, policy=self._verified_policy())
        with self.assertRaises(ReleaseManagerError):
            svc.decide(self.wid, ApprovalDecision.APPROVED, approver="x")

    def test_stale_verified_identity_denied_by_freshness(self):
        stale = ReleaseIdentity(
            subject_id="u1", display_name="m", provider="connected-account",
            status=AuthStatus.VERIFIED, assurance=AssuranceLevel.SESSION,
            verified_at=time.time() - 7200)
        policy = ReleaseAuthorizationPolicy(
            require_verified_approval=True, approval_freshness_seconds=60)
        svc = self._service(provider=_StaticIdentityProvider(stale),
                            policy=policy)
        with self.assertRaises(ReleaseManagerError):
            svc.decide(self.wid, ApprovalDecision.APPROVED, approver="x")

    # -- allowed + binding ----------------------------------------------
    def test_verified_connected_identity_binds_subject(self):
        provider = ConnectedAccountProvider(
            session_getter=lambda: _FakeSession())
        svc = self._service(provider=provider, policy=self._verified_policy())
        rec = svc.decide(self.wid, ApprovalDecision.APPROVED,
                         approver="marwa")
        binding = rec.approver_identity
        self.assertEqual(binding["subject_id"], "user-123")
        self.assertEqual(binding["provider"], "connected-account")
        self.assertEqual(binding["auth_status"], "verified")
        self.assertEqual(binding["assurance"], "fresh-session")
        self.assertNotIn("token", json.dumps(binding))

    def test_display_name_change_keeps_subject_identity(self):
        s1 = _FakeSession(user={"id": "user-123", "username": "marwa"})
        s2 = _FakeSession(user={"id": "user-123", "username": "MarwanaOS"})
        i1 = ConnectedAccountProvider(session_getter=lambda: s1
                                      ).get_current_identity()
        i2 = ConnectedAccountProvider(session_getter=lambda: s2
                                      ).get_current_identity()
        self.assertEqual(i1.subject_id, i2.subject_id)
        self.assertNotEqual(i1.display_name, i2.display_name)
        # and the binding carries the stable subject, not the display name
        svc = self._service(
            provider=ConnectedAccountProvider(session_getter=lambda: s2),
            policy=self._verified_policy())
        rec = svc.decide(self.wid, ApprovalDecision.APPROVED, approver="m")
        self.assertEqual(rec.approver_identity["subject_id"], "user-123")

    def test_dev_mode_local_approval_still_honest(self):
        svc = self._service(provider=LocalIdentityProvider("dev"),
                            policy=default_policy())
        rec = svc.decide(self.wid, ApprovalDecision.APPROVED, approver="dev")
        self.assertEqual(rec.approver_identity["auth_status"], "unverified")
        self.assertEqual(rec.approver_identity["provider"],
                         "local-unverified")

    def test_reject_allowed_for_local_in_dev_mode(self):
        svc = self._service(provider=LocalIdentityProvider("dev"),
                            policy=default_policy())
        rec = svc.decide(self.wid, ApprovalDecision.REJECTED, approver="dev")
        self.assertEqual(rec.decision, ApprovalDecision.REJECTED)

    def test_local_ops_do_not_require_verified_identity(self):
        """Signed-out/local use: listing, context, plan, simulation all
        work with a local-unverified identity — only verified-only
        permissions are gated."""
        svc = self._service(provider=LocalIdentityProvider("dev"))
        self.assertTrue(svc.list_workflows())
        ctx = svc.load_context(self.wid)
        self.assertIsNotNone(ctx.candidate)
        plan = svc.build_plan(self.wid)
        self.assertIsNotNone(plan.plan_id)

    # -- digest echo -----------------------------------------------------
    def test_confirm_digest_mismatch_refused(self):
        svc = self._service(provider=LocalIdentityProvider("dev"))
        with self.assertRaises(ApprovalError):
            svc.decide(self.wid, ApprovalDecision.APPROVED, approver="dev",
                       confirm_digest="0" * 64)

    def test_confirm_digest_match_accepted(self):
        svc = self._service(provider=LocalIdentityProvider("dev"))
        ctx = svc.load_context(self.wid)
        rec = svc.decide(self.wid, ApprovalDecision.APPROVED, approver="dev",
                         confirm_digest=ctx.candidate.digest)
        self.assertEqual(rec.candidate_digest, ctx.candidate.digest)


# ---------------------------------------------------------------------------
# Live-publication guards (must remain impossible)
# ---------------------------------------------------------------------------

class TestLivePublicationGuards(unittest.TestCase):
    def test_live_adapter_construction_always_refused(self):
        from core.release_execution import LiveCapability
        from core.release_publication_client import (
            LivePublicationAdapter, PublicationClientError)
        cap = LiveCapability("x" * 32)
        with self.assertRaises(PublicationClientError):
            LivePublicationAdapter(cap, token="x" * 32,
                                   authorize_live=lambda: True)

    def test_wrong_capability_token_refused(self):
        from core.release_execution import LiveCapability
        from core.release_publication_client import (
            LivePublicationAdapter, PublicationClientError)
        cap = LiveCapability("x" * 32)
        with self.assertRaises(PublicationClientError):
            LivePublicationAdapter(cap, token="y" * 32,
                                   authorize_live=lambda: True)

    def test_service_has_no_live_execution_path(self):
        svc = ReleaseManagerService()
        for forbidden in ("publish_live", "execute_live", "live_execute",
                          "publish", "upload_release"):
            self.assertFalse(hasattr(svc, forbidden), forbidden)
        # Release Center: the only live entry point is the owner-gated,
        # permission-checked publish_release — never an unguarded path.
        status = svc.live_status()
        self.assertIn(status["live_publication"], ("AVAILABLE", "BLOCKED"))
        self.assertTrue(hasattr(svc, "publish_release"))


# ---------------------------------------------------------------------------
# WP-R6-2 — Release Manager window lifecycle cleanup
# ---------------------------------------------------------------------------

class TestReleaseManagerWindowLifecycle(unittest.TestCase):
    """Real CTk windows: every destruction path must release the EventBus
    sink and block post-destroy callbacks."""

    def setUp(self):
        try:
            from ctk_testutil import new_ctk_root
            self.root = new_ctk_root()
        except Exception as exc:
            self.skipTest(f"no CTk display: {exc}")
        self.errors = []
        self._orig_report = self.root.report_callback_exception
        self.root.report_callback_exception = \
            lambda *a: self.errors.append(a)
        self._wins = []

    def tearDown(self):
        for w in self._wins:
            try:
                w.destroy()
            except Exception:
                pass
        try:
            self.root.report_callback_exception = self._orig_report
            self.root.destroy()
        except Exception:
            pass

    def _open(self):
        from ui.release_manager_window import open_release_manager_window
        win = open_release_manager_window(self.root)
        self._wins.append(win)
        return win

    def _pump(self, ms=200):
        end = time.time() + ms / 1000.0
        while time.time() < end:
            try:
                self.root.update()
            except Exception:
                break
            time.sleep(0.01)

    def _ctrl(self, win):
        return win._rm_controller

    def test_programmatic_destroy_releases_sink(self):
        win = self._open()
        ctrl = self._ctrl(win)
        self.assertFalse(ctrl._closed)
        self.assertEqual(len(ctrl.bus._sinks), 1)
        win.destroy()          # bypasses WM_DELETE_WINDOW entirely
        self._pump(150)
        self.assertTrue(ctrl._closed)
        self.assertEqual(ctrl.bus._sinks, [])

    def test_wm_close_releases_sink(self):
        win = self._open()
        ctrl = self._ctrl(win)
        ctrl._on_close()
        self._pump(150)
        self.assertTrue(ctrl._closed)
        self.assertEqual(ctrl.bus._sinks, [])

    def test_repeated_destroy_is_safe(self):
        win = self._open()
        ctrl = self._ctrl(win)
        ctrl._on_close()
        ctrl._on_close()       # idempotent
        self._pump(100)
        self.assertTrue(ctrl._closed)
        self.assertEqual(ctrl.bus._sinks, [])
        try:
            win.destroy()      # already destroyed — must not raise
        except Exception:
            pass

    def test_reopen_does_not_accumulate_sinks(self):
        controllers = []
        for _ in range(3):
            win = self._open()
            ctrl = self._ctrl(win)
            controllers.append((win, ctrl))
            self.assertEqual(len(ctrl.bus._sinks), 1)
            win.destroy()
            self._pump(80)
            self.assertEqual(ctrl.bus._sinks, [])
        self.assertEqual(len({id(c.bus) for _, c in controllers}), 3)

    def test_bg_completion_after_destroy_is_dropped(self):
        win = self._open()
        ctrl = self._ctrl(win)
        delivered = []

        def slow():
            time.sleep(0.35)
            return "result"

        ctrl._run_bg(slow, lambda r: delivered.append(r))
        win.destroy()
        self._pump(600)        # worker finishes well inside this window
        self.assertEqual(delivered, [])
        self.assertTrue(ctrl._closed)
        self.assertEqual(self.errors, [])

    def test_event_after_destroy_is_noop(self):
        win = self._open()
        ctrl = self._ctrl(win)
        win.destroy()
        self._pump(100)
        # bus no longer has the sink; even a direct emit must be harmless
        try:
            ctrl.bus.emit("wf", EventType.APPROVAL_CREATED,
                          "approval", "late event")
        except Exception:
            pass
        self._pump(100)
        self.assertEqual(self.errors, [])


# ---------------------------------------------------------------------------
# R6A — typed policy modes, fail-closed production-readiness, policy binding
# ---------------------------------------------------------------------------

from core.release_events import EventBus
from core.release_authorization import (
    PolicyMode, production_readiness_policy, resolve_policy)
from core.release_identity import (
    identity_provider_for_policy, strict_identity_provider)


class TestPolicyModes(unittest.TestCase):
    def test_production_mode_forces_verified(self):
        cfg = resolve_policy(PolicyMode.PRODUCTION_READINESS)
        self.assertTrue(cfg.require_verified_approval)
        self.assertEqual(cfg.mode, PolicyMode.PRODUCTION_READINESS)
        self.assertTrue(cfg.digest)

    def test_production_mode_rejects_weakening_override(self):
        with self.assertRaises(ValueError):
            resolve_policy(PolicyMode.PRODUCTION_READINESS,
                           require_verified_approval=False)

    def test_invalid_policy_values_rejected(self):
        with self.assertRaises(ValueError):
            resolve_policy(PolicyMode.DEVELOPMENT, required_approvals=0)
        with self.assertRaises(ValueError):
            resolve_policy(PolicyMode.DEVELOPMENT,
                           approval_freshness_seconds=0)
        with self.assertRaises(ValueError):
            resolve_policy(PolicyMode.DEVELOPMENT, bogus=1)

    def test_strict_provider_never_local(self):
        provider = strict_identity_provider(session_getter=lambda: None)
        ident = provider.get_current_identity()
        self.assertIs(ident.status, AuthStatus.MISSING)
        self.assertNotEqual(ident.provider, "local-unverified")

    def test_provider_selection_by_mode(self):
        dev = resolve_policy(PolicyMode.DEVELOPMENT).to_policy()
        prod = resolve_policy(PolicyMode.PRODUCTION_READINESS).to_policy()
        self.assertEqual(
            identity_provider_for_policy(prod, None).name,
            "connected-account")
        # injected provider always wins (explicit test seam)
        injected = LocalIdentityProvider("t")
        self.assertIs(identity_provider_for_policy(prod, injected), injected)


class TestProductionReadinessEnforcement(unittest.TestCase):
    """Scenario B/C/D/E: production-readiness mode fails closed."""

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.fx = Fixture(Path(self._tmp.name) / "fx")
        self.record = self.fx.orchestrator().run(
            artifact_search_dirs=[self.fx.artifacts])
        assert self.record.state is WorkflowState.DRY_RUN_COMPLETED
        self.wid = self.record.workflow_id
        self.root = self.fx.root

    def tearDown(self):
        self._tmp.cleanup()

    def _prod_service(self, session=None):
        provider = ConnectedAccountProvider(session_getter=lambda: session)
        return ReleaseManagerService(
            root=self.root, identity_provider=provider,
            policy=production_readiness_policy())

    def test_missing_session_blocks_approval(self):
        svc = self._prod_service(session=None)
        with self.assertRaises(ReleaseManagerError) as ctx:
            svc.decide(self.wid, ApprovalDecision.APPROVED, approver="x")
        self.assertIn("authorization denied", str(ctx.exception))

    def test_missing_session_blocks_every_permission(self):
        svc = self._prod_service(session=None)
        for perm in (Permission.PREPARE_RELEASE, Permission.RUN_VALIDATION,
                     Permission.RUN_SIMULATION, Permission.VIEW_RELEASES):
            with self.assertRaises(ReleaseManagerError):
                svc.require(perm)

    def test_verified_session_approves_with_policy_binding(self):
        svc = self._prod_service(session=_FakeSession())
        rec = svc.decide(self.wid, ApprovalDecision.APPROVED, approver="m")
        authz = rec.authorization
        self.assertEqual(authz["mode"], "production-readiness")
        self.assertTrue(authz["require_verified_approval"])
        self.assertEqual(authz["permission"], "approve-release")
        self.assertTrue(authz["policy_digest"])
        self.assertEqual(rec.approver_identity["auth_status"], "verified")

    def test_expired_session_blocked_in_prod_mode(self):
        svc = self._prod_service(session=_FakeSession(expires_in=-5))
        with self.assertRaises(ReleaseManagerError):
            svc.decide(self.wid, ApprovalDecision.APPROVED, approver="x")

    def test_policy_mode_constructor_wiring(self):
        svc = ReleaseManagerService(root=self.root,
                                    policy_mode="production-readiness")
        self.assertEqual(svc.policy_mode, "production-readiness")
        # no Connected session in test env -> strict provider -> MISSING
        self.assertIs(svc.current_identity().status, AuthStatus.MISSING)

    def test_cli_policy_mode_flag_end_to_end(self):
        """CLI --policy-mode production-readiness refuses approve with no
        Connected session — same boundary as the service."""
        cf = R3CLIFixture(Path(self._tmp.name) / "cli")
        r = run_cli("candidate", *cf.base())
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        digest = next(l.split(":", 1)[1].strip() for l in r.stdout.splitlines()
                      if l.startswith("Digest"))
        r = run_cli("--policy-mode", "production-readiness",
                    "approve", *cf.base(),
                    "--approver", "x", "--confirm-digest", digest)
        self.assertEqual(r.returncode, 2, r.stdout + r.stderr)
        self.assertIn("REFUSED", r.stderr + r.stdout)


# ---------------------------------------------------------------------------
# R6B — installer asset pipeline end-to-end
# ---------------------------------------------------------------------------

from tools.test_release_execution import R4Fixture
from core.release_publication_transaction import (
    PublicationTransaction, TransactionState, run_execution)
from core.release_execution import ExecutionMode, new_execution_request
from core.release_simulation_client import SimulationPublicationClient
from core.release_recovery import assess_publication


class TestInstallerPipeline(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.f = R4Fixture(Path(self._tmp.name))

    def tearDown(self):
        self._tmp.cleanup()

    def test_candidate_binds_all_installers(self):
        payload = self.f.candidate.payload
        self.assertTrue(payload["installers"])
        names = [i["filename"] for i in payload["installers"]]
        self.assertIn(self.f.fx.installer_path.name, names)
        # installer kept separate from app packages
        self.assertNotIn(self.f.fx.installer_path.name,
                         [a["filename"] for a in payload["app_packages"]])

    def test_installer_change_invalidates_candidate(self):
        before = self.f.candidate.digest
        self.f.fx.installer_path.write_bytes(b"tampered-installer-bytes")
        from core.release_candidate import build_candidate
        after = build_candidate(self.f.record, config=self.f.config,
                                workspace_path=self.f.ws)
        self.assertNotEqual(before, after.digest)

    def test_manifest_candidate_contains_installer_assets(self):
        mpath = self.f.ws / "manifest" / "updater_manifest.candidate.json"
        data = json.loads(mpath.read_text(encoding="utf-8"))
        self.assertIn("installer_assets", data)
        inst = data["installer_assets"]
        self.assertEqual(len(inst), 1)
        self.assertEqual(inst[0]["filename"], self.f.fx.installer_path.name)
        self.assertEqual(len(inst[0]["sha256"]), 64)
        # strict schema parses it; installers never enter assets[]
        from updater.manifest import ReleaseManifest
        m = ReleaseManifest.from_dict(data, require_signature=False)
        self.assertEqual(len(m.installer_assets), 1)
        self.assertNotIn(self.f.fx.installer_path.name,
                         [a.filename for a in m.assets])
        # installer is never selectable as an update package
        self.assertIsNone(m.asset_for("installer"))

    def test_simulated_execution_uploads_and_verifies_installer(self):
        req = self.f.request()
        tx = run_execution(req, self.f.plan, self.f.approval, self.f.record,
                           workspace_path=self.f.ws, adapter=self.f.adapter,
                           bus=EventBus())
        self.assertIs(tx.state, TransactionState.COMPLETED)
        rid = tx.remote["release_id"]
        remote = self.f.adapter.get_release(rid)
        names = [a["name"] for a in remote["assets"]]
        self.assertIn(self.f.fx.installer_path.name, names)
        # remote manifest carries installer_assets with matching hashes
        manifest = self.f.adapter.get_manifest()
        self.assertIn("installer_assets", manifest)
        inst = manifest["installer_assets"][0]
        plan_inst = self.f.plan.installers[0]
        self.assertEqual(inst["filename"], plan_inst["filename"])
        self.assertEqual(inst["sha256"], plan_inst["sha256"])
        self.assertEqual(inst["size_bytes"],
                         int(plan_inst.get("size_bytes") or plan_inst.get("size")))
        # strict schema accepts the emitted manifest
        from updater.manifest import ReleaseManifest
        ReleaseManifest.from_dict(manifest, require_signature=False)

    def test_installer_tamper_blocks_execution(self):
        """Scenario H: installer changed after approval -> hash mismatch at
        resolve/upload boundary -> execution cannot proceed."""
        self.f.fx.installer_path.write_bytes(b"changed-after-approval")
        req = self.f.request()
        with self.assertRaises(Exception):
            run_execution(req, self.f.plan, self.f.approval, self.f.record,
                          workspace_path=self.f.ws, adapter=self.f.adapter,
                          bus=EventBus())

    def test_plan_exposes_installers_list(self):
        self.assertTrue(self.f.plan.installers)
        self.assertEqual(self.f.plan.installer["filename"],
                         self.f.plan.installers[0]["filename"])


# ---------------------------------------------------------------------------
# R6C — credential broker (scope enforcement, fail-closed, redaction)
# ---------------------------------------------------------------------------

from core.release_credentials import (
    CredentialBroker, CredentialGrant, CredentialScope, InsufficientScopeError,
    MemoryCredentialProvider, REQUIRED_SCOPES_FOR_PUBLICATION)


class TestCredentialBroker(unittest.TestCase):
    def test_default_broker_fails_closed(self):
        broker = CredentialBroker()
        self.assertIsNone(broker.acquire(CredentialScope.UPLOAD_ASSETS))
        with self.assertRaises(InsufficientScopeError) as ctx:
            broker.acquire_for_publication()
        self.assertIn("missing-scopes", str(ctx.exception))

    def test_publication_requires_all_scopes(self):
        broker = CredentialBroker(MemoryCredentialProvider("fake-token"))
        grants = broker.acquire_for_publication()
        self.assertEqual(set(grants), set(REQUIRED_SCOPES_FOR_PUBLICATION))
        # grant is memory-only and redacted
        self.assertNotIn("fake-token", repr(grants[CredentialScope.UPLOAD_ASSETS]))

    def test_unknown_scope_rejected(self):
        broker = CredentialBroker(MemoryCredentialProvider("t"))
        with self.assertRaises(Exception):
            broker.acquire("not-a-scope")

    def test_status_never_contains_token(self):
        broker = CredentialBroker(MemoryCredentialProvider("super-secret"))
        status = broker.status()
        self.assertNotIn("super-secret", json.dumps(status))
        self.assertIn("required_for_publication", status)


# ---------------------------------------------------------------------------
# R6D — secret hygiene, live isolation, invalidation
# ---------------------------------------------------------------------------

class TestSecretHygieneAndIsolation(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.f = R4Fixture(Path(self._tmp.name))

    def tearDown(self):
        self._tmp.cleanup()

    def test_no_secrets_in_journals(self):
        req = self.f.request()
        run_execution(req, self.f.plan, self.f.approval, self.f.record,
                      workspace_path=self.f.ws, adapter=self.f.adapter,
                      bus=EventBus())
        ws = self.f.ws
        for path in [ws / "execution" / "executions.jsonl",
                     ws / "publication-execution" / f"{req.execution_id}.json",
                     ws / "approval" / "decisions.jsonl"]:
            text = path.read_text(encoding="utf-8")
            for needle in ("token", "secret", "password", "Bearer"):
                self.assertNotIn(needle, text, f"{needle} in {path.name}")

    def test_credential_grant_repr_redacted(self):
        grant = CredentialGrant(scope=CredentialScope.UPLOAD_ASSETS,
                                token="ghp_supersecret", provider="t")
        self.assertNotIn("ghp_supersecret", repr(grant))
        self.assertNotIn("to_dict", dir(grant))

    def test_env_vars_cannot_enable_live(self):
        """Scenario L: no env/config path reaches LIVE execution."""
        import os
        os.environ["MARWANAOS_LIVE_PUBLICATION"] = "1"
        os.environ["GITHUB_TOKEN"] = "fake"
        try:
            svc = ReleaseManagerService()
            for forbidden in ("publish_live", "execute_live", "live_execute"):
                self.assertFalse(hasattr(svc, forbidden))
            req = new_execution_request(self.f.plan, self.f.approval,
                                        mode=ExecutionMode.SIMULATED)
            self.assertEqual(req.mode, ExecutionMode.SIMULATED)
            # LIVE request construction is refused unconditionally
            with self.assertRaises(Exception):
                new_execution_request(self.f.plan, self.f.approval,
                                      mode=ExecutionMode.LIVE)
        finally:
            os.environ.pop("MARWANAOS_LIVE_PUBLICATION", None)
            os.environ.pop("GITHUB_TOKEN", None)

    def test_cli_has_no_publish_command(self):
        r = run_cli("--help")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        for forbidden in ("publish-release", "upload", "deploy",
                          "create-release"):
            self.assertNotIn(forbidden, r.stdout)

    def test_candidate_invalidation_blocks_simulation(self):
        """Scenario G: artifact change after approval invalidates and the
        service refuses simulation."""
        svc = ReleaseManagerService(root=self.f.fx.root)
        # R4Fixture already approved and planned this candidate; tamper with
        # the installer -> candidate digest changes -> approval invalidated.
        self.f.fx.installer_path.write_bytes(b"post-approval-tamper")
        ctx = svc.load_context(self.f.record.workflow_id)
        from core.release_approval import ApprovalStatus
        self.assertIsNot(ctx.approval_status.status, ApprovalStatus.VALID)
        svc.build_plan(self.f.record.workflow_id)
        with self.assertRaises(ReleaseManagerError):
            svc.simulate_execution(self.f.record.workflow_id)


# ---------------------------------------------------------------------------
# A-01 — decide() resolves identity exactly once (authorize == binding)
# ---------------------------------------------------------------------------

class _SequenceIdentityProvider:
    """Returns queued identities; records every lookup."""
    name = "test-sequence"

    def __init__(self, identities):
        self._idents = list(identities)
        self.calls = 0

    def get_current_identity(self):
        self.calls += 1
        idx = min(self.calls - 1, len(self._idents) - 1)
        return self._idents[idx]

    def get_identity_status(self):
        ident = self.get_current_identity()
        return {"provider": self.name, "status": ident.status.value,
                "assurance": ident.assurance.value,
                "subject_present": bool(ident.subject_id),
                "display_name": ident.display_name}

    def require_verified_identity(self, *, freshness_seconds=0.0):
        return self.get_current_identity()


class TestSingleReadIdentity(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.fx = Fixture(Path(self._tmp.name) / "fx")
        self.record = self.fx.orchestrator().run(
            artifact_search_dirs=[self.fx.artifacts])
        assert self.record.state is WorkflowState.DRY_RUN_COMPLETED
        self.wid = self.record.workflow_id
        self.root = self.fx.root
        stage = self.record.stages["workspace"]
        self.ws = Path(stage.data["workspace_path"])

    def tearDown(self):
        self._tmp.cleanup()

    def _decisions_file(self):
        return self.ws / "approval" / "decisions.jsonl"

    def _decision_count(self):
        path = self._decisions_file()
        if not path.is_file():
            return 0
        return len([l for l in path.read_text(encoding="utf-8").splitlines()
                    if l.strip()])

    def test_identity_provider_called_exactly_once(self):
        provider = _SequenceIdentityProvider(
            [_local_ident() for _ in range(5)])
        svc = ReleaseManagerService(root=self.root,
                                    identity_provider=provider)
        rec = svc.decide(self.wid, ApprovalDecision.APPROVED,
                         approver="a01")
        self.assertEqual(provider.calls, 1,
                         "decide() must resolve identity exactly once")
        self.assertEqual(rec.approver_identity["subject_id"],
                         provider._idents[0].subject_id)

    def test_authorized_identity_is_bound_identity(self):
        """A provider whose SECOND answer differs cannot cause
        authorize/bind divergence — there is no second read."""
        verified = ReleaseIdentity(
            subject_id="u-verified", display_name="V",
            provider="connected-account", status=AuthStatus.VERIFIED,
            assurance=AssuranceLevel.FRESH_SESSION,
            verified_at=time.time())
        provider = _SequenceIdentityProvider(
            [verified, missing_identity(), missing_identity()])
        svc = ReleaseManagerService(
            root=self.root, identity_provider=provider,
            policy=ReleaseAuthorizationPolicy(
                require_verified_approval=True,
                approval_freshness_seconds=900))
        rec = svc.decide(self.wid, ApprovalDecision.APPROVED, approver="v")
        self.assertEqual(provider.calls, 1)
        self.assertEqual(rec.approver_identity["subject_id"], "u-verified")
        self.assertEqual(rec.approver_identity["auth_status"], "verified")

    def test_missing_identity_denied_and_no_record(self):
        provider = _SequenceIdentityProvider([missing_identity()])
        svc = ReleaseManagerService(root=self.root,
                                    identity_provider=provider)
        before = self._decision_count()
        with self.assertRaises(ReleaseManagerError):
            svc.decide(self.wid, ApprovalDecision.APPROVED, approver="x")
        self.assertEqual(provider.calls, 1)   # denied at the single read
        self.assertEqual(self._decision_count(), before)

    def test_failed_authorization_writes_nothing(self):
        provider = _SequenceIdentityProvider(
            [_local_ident() for _ in range(3)])
        svc = ReleaseManagerService(
            root=self.root, identity_provider=provider,
            policy=ReleaseAuthorizationPolicy(
                require_verified_approval=True,
                approval_freshness_seconds=900))
        before = self._decision_count()
        with self.assertRaises(ReleaseManagerError):
            svc.decide(self.wid, ApprovalDecision.REVOKED, approver="x",
                       revokes="appr-none")
        self.assertEqual(self._decision_count(), before)

    def test_reject_still_local_scope_single_read(self):
        provider = _SequenceIdentityProvider(
            [_local_ident() for _ in range(3)])
        svc = ReleaseManagerService(root=self.root,
                                    identity_provider=provider)
        rec = svc.decide(self.wid, ApprovalDecision.REJECTED,
                         approver="r")
        self.assertEqual(provider.calls, 1)
        self.assertEqual(rec.decision, ApprovalDecision.REJECTED)
        self.assertEqual(rec.approver_identity["auth_status"], "unverified")

    def test_digest_echo_still_enforced(self):
        provider = _SequenceIdentityProvider(
            [_local_ident() for _ in range(3)])
        svc = ReleaseManagerService(root=self.root,
                                    identity_provider=provider)
        with self.assertRaises(ApprovalError):
            svc.decide(self.wid, ApprovalDecision.APPROVED, approver="x",
                       confirm_digest="0" * 64)


def _local_ident():
    from core.release_identity import local_unverified_identity
    return local_unverified_identity("a01-tester")


# ---------------------------------------------------------------------------
# Audit F-03 — cross-process approval consumption must be single-use
# ---------------------------------------------------------------------------

_RESERVE_CHILD = """
import sys
sys.path.insert(0, sys.argv[1])
from core.release_approval_consumption import (
    ConsumptionError, ConsumptionStore)
s = ConsumptionStore(sys.argv[2])
try:
    s.reserve(approval_id="appr-race", candidate_digest="d" * 64,
              plan_id="plan-race", execution_id=sys.argv[3],
              workflow_id="wf-race")
    print("RESERVED")
except ConsumptionError:
    print("DENIED")
"""


class TestCrossProcessConsumption(unittest.TestCase):
    """Two+ OS processes racing reserve() on the same approval: exactly
    one may win; losers must get ConsumptionError, never a silent steal."""

    def setUp(self):
        import subprocess
        self._tmp = tempfile.TemporaryDirectory()
        self.ws = Path(self._tmp.name) / "ws"
        self.ws.mkdir(parents=True)
        self._subprocess = subprocess

    def tearDown(self):
        self._tmp.cleanup()

    def _race(self, n: int = 4):
        procs = [
            self._subprocess.Popen(
                [sys.executable, "-c", _RESERVE_CHILD,
                 str(PROJECT_ROOT), str(self.ws), f"exec-{i}"],
                stdout=self._subprocess.PIPE,
                stderr=self._subprocess.PIPE,
                text=True)
            for i in range(n)
        ]
        outs = [p.communicate(timeout=60) for p in procs]
        return [o[0].strip().splitlines()[-1] if o[0].strip() else "CRASH"
                for o in outs], [p.returncode for p in procs]

    def test_only_one_process_reserves(self):
        results, codes = self._race(4)
        self.assertTrue(all(c == 0 for c in codes), results)
        self.assertEqual(results.count("RESERVED"), 1, results)
        self.assertEqual(results.count("DENIED"), 3, results)

        from core.release_approval_consumption import (
            ConsumptionState, ConsumptionStore)
        store = ConsumptionStore(self.ws)
        rec = store.get("appr-race")
        self.assertIsNotNone(rec)
        self.assertEqual(rec.state, ConsumptionState.RESERVED)
        # exactly one execution owns the reservation
        winner = rec.execution_id
        self.assertTrue(winner.startswith("exec-"))

    def test_loser_cannot_consume_winners_reservation(self):
        results, _ = self._race(2)
        self.assertEqual(results.count("RESERVED"), 1, results)
        from core.release_approval_consumption import (
            ConsumptionError, ConsumptionStore)
        store = ConsumptionStore(self.ws)
        rec = store.get("appr-race")
        loser = "exec-9" if rec.execution_id != "exec-9" else "exec-8"
        with self.assertRaises(ConsumptionError):
            store.consume("appr-race", execution_id=loser)
        # winner can still consume; afterwards nobody can
        store.consume("appr-race", execution_id=rec.execution_id)
        with self.assertRaises(ConsumptionError):
            store.consume("appr-race", execution_id=rec.execution_id)


if __name__ == "__main__":
    unittest.main(verbosity=2)
