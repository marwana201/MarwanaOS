"""R5 tests — identity, authorization, credentials, installer_assets
manifest compatibility, and the ReleaseManagerService layer."""

import json
import sys
import tempfile
import unittest
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

from core.release_approval import (
    ApprovalDecision, ApprovalStore, create_decision, evaluate_approval_status)
from core.release_authorization import (
    Permission, ReleaseAuthorizationPolicy, default_policy)
from core.release_candidate import build_candidate
from core.release_credentials import (
    CredentialError, CredentialScope, GitCredentialManagerWriteProvider,
    MemoryCredentialProvider, default_credential_provider)
from core.release_gates import evaluate_gates
from core.release_identity import (
    AssuranceLevel, AuthStatus, ConnectedAccountProvider,
    LocalIdentityProvider, ReleaseIdentity, default_identity_provider,
    local_unverified_identity, missing_identity)
from core.release_manager_service import (
    ReleaseManagerError, ReleaseManagerService)
from core.release_state import WorkflowState
from tools.test_release_orchestrator import Fixture


class _FakeSession:
    def __init__(self, user=None, authenticated=True, expires_in=3600):
        import time
        self.user = ({"id": "user-123", "username": "marwa"}
                     if user is None else user)
        self.access_token = "tok" if authenticated else ""
        self.refresh_token = "ref" if authenticated else ""
        self.expires_at = time.time() + expires_in

    @property
    def is_authenticated(self):
        return bool(self.access_token and self.refresh_token)

    def access_valid(self, skew=30.0):
        import time
        return bool(self.access_token) and time.time() < self.expires_at - skew


class TestIdentity(unittest.TestCase):
    def test_local_unverified_is_honest(self):
        ident = local_unverified_identity("dev")
        self.assertEqual(ident.status, AuthStatus.UNVERIFIED)
        self.assertEqual(ident.assurance, AssuranceLevel.LOCAL)
        self.assertTrue(ident.subject_id.startswith("local:"))
        self.assertFalse(ident.is_usable_for_approval(require_verified=True))

    def test_missing_identity(self):
        ident = missing_identity()
        self.assertEqual(ident.status, AuthStatus.MISSING)
        self.assertFalse(ident.is_usable_for_approval(require_verified=False))

    def test_connected_verified_identity(self):
        provider = ConnectedAccountProvider(
            session_getter=lambda: _FakeSession())
        ident = provider.get_current_identity()
        self.assertEqual(ident.status, AuthStatus.VERIFIED)
        self.assertEqual(ident.subject_id, "user-123")
        self.assertEqual(ident.provider, "connected-account")
        self.assertTrue(ident.is_usable_for_approval(require_verified=True))
        binding = ident.approval_binding()
        self.assertNotIn("token", json.dumps(binding))
        self.assertNotIn("access", json.dumps(binding))

    def test_connected_expired_identity(self):
        provider = ConnectedAccountProvider(
            session_getter=lambda: _FakeSession(expires_in=-10))
        ident = provider.get_current_identity()
        self.assertIn(ident.status, (AuthStatus.EXPIRED, AuthStatus.STALE))
        self.assertFalse(ident.is_usable_for_approval(
            require_verified=True, freshness_seconds=60))

    def test_connected_signed_out_is_missing(self):
        provider = ConnectedAccountProvider(
            session_getter=lambda: _FakeSession(authenticated=False, user={}))
        ident = provider.get_current_identity()
        self.assertEqual(ident.status, AuthStatus.MISSING)

    def test_display_name_not_subject(self):
        # a user dict with only a display name must NOT yield a subject id
        provider = ConnectedAccountProvider(
            session_getter=lambda: _FakeSession(
                user={"username": "marwa", "display_name": "Marwa"}))
        ident = provider.get_current_identity()
        self.assertEqual(ident.subject_id, "")

    def test_local_provider_cannot_require_verified(self):
        provider = LocalIdentityProvider("dev")
        with self.assertRaises(PermissionError):
            provider.require_verified_identity()

    def test_default_provider_never_crashes(self):
        p = default_identity_provider()
        ident = p.get_current_identity()
        self.assertTrue(ident.subject_id or ident.status is AuthStatus.MISSING)


class TestAuthorization(unittest.TestCase):
    def test_permissions_are_distinct(self):
        policy = default_policy()
        ident = local_unverified_identity("dev")
        prep = policy.check(ident, Permission.PREPARE_RELEASE)
        appr = policy.check(ident, Permission.APPROVE_RELEASE)
        self.assertTrue(prep.allowed)
        self.assertTrue(appr.allowed)  # dev mode allows, honestly labeled
        self.assertIn("unverified", appr.reason)

    def test_verified_required_blocks_local(self):
        policy = ReleaseAuthorizationPolicy(require_verified_approval=True)
        ident = local_unverified_identity("dev")
        decision = policy.check(ident, Permission.APPROVE_RELEASE)
        self.assertFalse(decision.allowed)

    def test_missing_identity_blocked(self):
        policy = default_policy()
        decision = policy.check(missing_identity(), Permission.VIEW_RELEASES)
        self.assertFalse(decision.allowed)

    def test_verified_identity_passes_production(self):
        policy = ReleaseAuthorizationPolicy(require_verified_approval=True)
        ident = ReleaseIdentity(
            subject_id="u1", display_name="marwa", provider="connected-account",
            status=AuthStatus.VERIFIED, assurance=AssuranceLevel.FRESH_SESSION,
            verified_at=__import__("time").time())
        decision = policy.check(ident, Permission.APPROVE_RELEASE)
        self.assertTrue(decision.allowed)

    def test_stale_identity_blocked_when_freshness_required(self):
        policy = ReleaseAuthorizationPolicy(
            require_verified_approval=True, approval_freshness_seconds=60)
        import time
        ident = ReleaseIdentity(
            subject_id="u1", display_name="m", provider="connected-account",
            status=AuthStatus.VERIFIED, assurance=AssuranceLevel.SESSION,
            verified_at=time.time() - 3600)
        self.assertFalse(policy.check(ident, Permission.APPROVE_RELEASE).allowed)


class TestCredentials(unittest.TestCase):
    def test_write_provider_reports_unavailable(self):
        p = GitCredentialManagerWriteProvider()
        self.assertIsNone(p.acquire(CredentialScope.UPLOAD_ASSETS))
        status = p.status()
        self.assertFalse(status["available"])

    def test_default_provider_is_write_deferred(self):
        p = default_credential_provider()
        self.assertFalse(p.status()["available"])

    def test_memory_grant_never_serializes_token(self):
        p = MemoryCredentialProvider("sekret")
        grant = p.acquire(CredentialScope.UPLOAD_ASSETS)
        self.assertEqual(grant.use(), "sekret")
        self.assertNotIn("sekret", repr(grant))
        self.assertFalse(hasattr(grant, "to_dict"))

    def test_expired_grant_refused(self):
        import time
        p = MemoryCredentialProvider("x", expires_in=-5)
        grant = p.acquire(CredentialScope.UPLOAD_ASSETS)
        with self.assertRaises(CredentialError):
            grant.use()

    def test_scopes_documented(self):
        self.assertIn(CredentialScope.UPLOAD_ASSETS, CredentialScope)
        self.assertIn(CredentialScope.PUBLISH_RELEASE, CredentialScope)
        self.assertIn(CredentialScope.MANIFEST_WRITE, CredentialScope)


class TestInstallerAssetsManifest(unittest.TestCase):
    def _manifest_dict(self):
        return {
            "version": "1.0.0", "channel": "stable",
            "assets": [{"architecture": "x64",
                        "url": "https://example.com/a.zip",
                        "sha256": "a" * 64, "filename": "a.zip"}],
        }

    def test_old_manifest_without_field_parses(self):
        from updater.manifest import ReleaseManifest
        m = ReleaseManifest.from_dict(self._manifest_dict(),
                                      require_signature=False)
        self.assertEqual(m.installer_assets, ())
        self.assertEqual(len(m.assets), 1)

    def test_new_manifest_with_installer_assets_parses(self):
        from updater.manifest import ReleaseManifest
        data = self._manifest_dict()
        data["installer_assets"] = [{
            "filename": "MarwanaOS-Setup.exe",
            "url": "https://example.com/MarwanaOS-Setup.exe",
            "sha256": "b" * 64, "size_bytes": 12345,
            "architecture": "x64", "version": "1.0.0"}]
        m = ReleaseManifest.from_dict(data, require_signature=False)
        self.assertEqual(len(m.installer_assets), 1)
        self.assertEqual(m.installer_assets[0].filename, "MarwanaOS-Setup.exe")
        # installers never enter package selection
        self.assertIsNone(m.asset_for("installer"))
        self.assertEqual(len(m.assets), 1)

    def test_malformed_installer_rejected(self):
        from updater.manifest import ManifestError, ReleaseManifest
        data = self._manifest_dict()
        data["installer_assets"] = [{"filename": "../evil.exe",
                                     "url": "https://x/y", "sha256": "b" * 64}]
        with self.assertRaises(ManifestError):
            ReleaseManifest.from_dict(data, require_signature=False)
        data["installer_assets"] = [{"filename": "ok.exe",
                                     "url": "http://insecure/x",
                                     "sha256": "b" * 64}]
        with self.assertRaises(ManifestError):
            ReleaseManifest.from_dict(data, require_signature=False)

    def test_signature_covers_installer_assets_symmetrically(self):
        """A manifest WITH installer_assets still verifies: canonicalization
        includes the field on both sign and verify sides."""
        from core.release_manifesting import (
            sign_manifest_dict, verify_manifest_dict, public_key_hex)
        from cryptography.hazmat.primitives.asymmetric import ed25519
        key = ed25519.Ed25519PrivateKey.generate()
        data = self._manifest_dict()
        data["installer_assets"] = [{
            "filename": "setup.exe", "url": "https://example.com/setup.exe",
            "sha256": "c" * 64, "size_bytes": 1}]
        signed = sign_manifest_dict(data, key)
        self.assertTrue(verify_manifest_dict(
            signed, public_key_hex=public_key_hex(key)))
        # old client behavior: unknown top-level field ignored by parser
        from updater.manifest import ReleaseManifest
        m = ReleaseManifest.from_dict(signed, require_signature=False)
        self.assertEqual(len(m.assets), 1)

    def test_installer_never_in_assets(self):
        """An installer filename inside assets[] is caught by arch rules —
        installer_assets keeps the separation explicit."""
        from core.release_manifesting import installer_asset_for_file
        with tempfile.TemporaryDirectory() as t:
            f = Path(t) / "MarwanaOS-Setup-1.0.0.exe"
            f.write_bytes(b"fake-installer")
            entry = installer_asset_for_file(
                f, download_base_url="https://example.com/releases/download/v1.0.0/",
                architecture="x64", version="1.0.0")
            self.assertEqual(entry["filename"], f.name)
            self.assertEqual(len(entry["sha256"]), 64)
            self.assertIn("size_bytes", entry)


class TestApprovalIdentityBinding(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.fx = Fixture(Path(self._tmp.name) / "fx")
        self.record = self.fx.orchestrator().run(
            artifact_search_dirs=[self.fx.artifacts])
        assert self.record.state is WorkflowState.DRY_RUN_COMPLETED
        stage = self.record.stages["workspace"]
        self.ws = Path(stage.data["workspace_path"])
        from core.release_candidate import load_config_snapshot
        self.config = load_config_snapshot(self.ws)
        self.candidate = build_candidate(
            self.record, config=self.config, workspace_path=self.ws)
        self.store = ApprovalStore(self.ws)

    def tearDown(self):
        self._tmp.cleanup()

    def test_approval_binds_identity(self):
        ident = local_unverified_identity("tester")
        rec = create_decision(
            self.store, self.candidate, ApprovalDecision.APPROVED,
            approver="tester", confirm_digest=self.candidate.digest,
            approval_permitted=True, identity=ident)
        self.assertEqual(rec.approver_identity["subject_id"], "local:tester")
        self.assertEqual(rec.approver_identity["auth_status"], "unverified")
        # round-trip through JSONL
        loaded = self.store.latest_for_candidate(self.candidate.candidate_id)
        self.assertEqual(loaded.approver_identity["provider"],
                         "local-unverified")

    def test_old_records_without_identity_still_readable(self):
        # simulate an R3 record (no approver_identity key)
        rec = create_decision(
            self.store, self.candidate, ApprovalDecision.REJECTED,
            approver="old", confirm_digest=self.candidate.digest)
        self.assertEqual(rec.approver_identity, {})
        loaded = self.store.latest_for_candidate(self.candidate.candidate_id)
        self.assertIsNotNone(loaded)


class TestReleaseManagerService(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        tmp = Path(self._tmp.name)
        self.fx = Fixture(tmp / "fx")
        self.record = self.fx.orchestrator().run(
            artifact_search_dirs=[self.fx.artifacts])
        assert self.record.state is WorkflowState.DRY_RUN_COMPLETED
        stage = self.record.stages["workspace"]
        self.ws = Path(stage.data["workspace_path"])
        self.root = self.fx.root

    def tearDown(self):
        self._tmp.cleanup()

    def _service(self):
        # owner gate covered separately; this suite tests service logic
        return ReleaseManagerService(
            root=self.root, owner_authorizer=lambda: True)

    def test_list_workflows(self):
        svc = self._service()
        workflows = svc.list_workflows()
        ids = [w.workflow_id for w in workflows]
        self.assertIn(self.record.workflow_id, ids)

    def test_load_context_completed(self):
        svc = self._service()
        ctx = svc.load_context(self.record.workflow_id)
        self.assertIsNotNone(ctx.candidate)
        self.assertIsNotNone(ctx.gates)
        self.assertEqual(ctx.identity.status.value, "unverified")

    def test_decide_approve_then_status(self):
        svc = self._service()
        from core.release_approval import ApprovalDecision
        rec = svc.decide(self.record.workflow_id, ApprovalDecision.APPROVED,
                         approver="svc-test")
        self.assertEqual(rec.decision, ApprovalDecision.APPROVED)
        status = svc.approval_status(self.record.workflow_id)
        self.assertEqual(status.status.value, "VALID")

    def test_build_plan_via_service(self):
        svc = self._service()
        from core.release_approval import ApprovalDecision
        svc.decide(self.record.workflow_id, ApprovalDecision.APPROVED,
                   approver="svc-test")
        plan = svc.build_plan(self.record.workflow_id)
        self.assertEqual(plan.readiness.value, "APPROVED_FOR_FUTURE_REVIEW")

    def test_simulate_via_service_completes(self):
        svc = self._service()
        from core.release_approval import ApprovalDecision
        svc.decide(self.record.workflow_id, ApprovalDecision.APPROVED,
                   approver="svc-test")
        svc.build_plan(self.record.workflow_id)
        tx = svc.simulate_execution(self.record.workflow_id)
        self.assertEqual(tx.state.value, "COMPLETED")
        self.assertTrue(str(tx.remote.get("release_id", "")).startswith("sim-"))

    def test_simulate_without_approval_refused(self):
        svc = self._service()
        svc.build_plan(self.record.workflow_id)
        with self.assertRaises(ReleaseManagerError):
            svc.simulate_execution(self.record.workflow_id)

    def test_live_status_disabled(self):
        svc = self._service()
        status = svc.live_status()
        # Release Center: live publication exists but is credential-gated —
        # AVAILABLE only when a write token is configured, else BLOCKED.
        self.assertIn(status["live_publication"], ("AVAILABLE", "BLOCKED"))

    def test_credential_status_no_write(self):
        svc = self._service()
        status = svc.credential_status()
        self.assertFalse(status["available"])

    def test_service_has_no_live_path(self):
        svc = self._service()
        for forbidden in ("publish_live", "execute_live", "live_execute"):
            self.assertFalse(hasattr(svc, forbidden))


class TestUiModuleBoundaries(unittest.TestCase):
    def test_ui_imports_no_github_client(self):
        src = (PROJECT_ROOT / "ui" / "release_manager_window.py"
               ).read_text(encoding="utf-8")
        self.assertNotIn("github_client", src)
        self.assertNotIn("GitHubClient", src)
        self.assertNotIn("LivePublicationAdapter(", src)

    def test_ui_uses_service(self):
        src = (PROJECT_ROOT / "ui" / "release_manager_window.py"
               ).read_text(encoding="utf-8")
        self.assertIn("ReleaseManagerService", src)
        self.assertIn("release_manager_service", src)

    def test_no_tkinter_in_domain_modules(self):
        for mod in ("core/release_identity.py", "core/release_authorization.py",
                    "core/release_credentials.py", "core/release_manager_service.py"):
            src = (PROJECT_ROOT / mod).read_text(encoding="utf-8")
            self.assertNotIn("tkinter", src, mod)
            self.assertNotIn("customtkinter", src, mod)


if __name__ == "__main__":
    unittest.main(verbosity=2)
