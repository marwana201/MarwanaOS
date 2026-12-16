"""Owner-console boundary tests for Release Management (R5D).

Release Management is an owner-only system function living inside the
Owner Console. These tests prove the boundary holds at every layer:

- service: every public entry point is fail-closed without a live
  local-owner session — no admin/user/connected-account fallback;
- session lifecycle: logout (revocation) and expiry deny immediately;
- CLI: subprocesses without owner credentials are REFUSED;
- UI wiring: the App Registry exposes no Release Manager entry point and
  the Owner Console embeds the panel behind the session token.

All fixtures are local; no production credentials or network access.
"""

import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

import core.owner_auth as auth_mod
from core.owner_auth import owner_auth_service
from core.release_approval import ApprovalDecision
from core.release_authorization import Permission
from core.release_events import EventBus, EventType, ReleaseEvent
from core.release_manager_service import (
    ReleaseManagerError, ReleaseManagerService)
from tools.cli_test_owner import owner_env
from tools.test_release_approval_cli import R3CLIFixture, run_cli


# ---------------------------------------------------------------------------
# helpers
# ---------------------------------------------------------------------------

def _public_calls(svc):
    """(name, callable) pairs for every public service entry point."""
    return [
        ("list_workflows", lambda: svc.list_workflows()),
        ("load_context", lambda: svc.load_context("wf-x")),
        ("current_identity", lambda: svc.current_identity()),
        ("identity_status", lambda: svc.identity_status()),
        ("authorize", lambda: svc.authorize(Permission.VIEW_RELEASES)),
        ("require", lambda: svc.require(Permission.VIEW_RELEASES)),
        ("policy_mode", lambda: svc.policy_mode()),
        ("run_dry_run", lambda: svc.run_dry_run("nope.json")),
        ("compute_candidate", lambda: svc.compute_candidate("wf-x")),
        ("evaluate_gates", lambda: svc.evaluate_gates("wf-x")),
        ("approval_status", lambda: svc.approval_status("wf-x")),
        ("decide", lambda: svc.decide(
            "wf-x", ApprovalDecision.APPROVED, approver="x")),
        ("build_plan", lambda: svc.build_plan("wf-x")),
        ("simulate_execution", lambda: svc.simulate_execution("wf-x")),
        ("execution_preview", lambda: svc.execution_preview("wf-x")),
        ("execution_status",
         lambda: svc.execution_status("wf-x", "ex-x")),
        ("assess_execution",
         lambda: svc.assess_execution("wf-x", "ex-x")),
        ("assess_workflow", lambda: svc.assess_workflow("wf-x")),
        ("list_executions", lambda: svc.list_executions("wf-x")),
        ("credential_status", lambda: svc.credential_status()),
        ("live_status", lambda: svc.live_status()),
    ]


class _OwnerProfileMixin:
    """Patch owner_auth storage into a temp dir (test_broadcast_drafts
    pattern) and provision a throwaway owner + session."""

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        d = Path(self._tmp.name)
        self._orig = {
            "data": auth_mod.OWNER_DATA_FILE,
            "lock": auth_mod.OWNER_LOCK_FILE,
            "tok": auth_mod.PROVISIONING_TOKEN_FILE,
            "audit": auth_mod.AUDIT_LOG_FILE,
        }
        auth_mod.OWNER_DATA_FILE = d / "owner.json"
        auth_mod.OWNER_LOCK_FILE = d / "owner_lock.json"
        auth_mod.PROVISIONING_TOKEN_FILE = d / "provisioning.token"
        auth_mod.AUDIT_LOG_FILE = d / "owner_audit.json"
        owner_auth_service._active_sessions.clear()
        owner_auth_service._failed_attempts = 0
        owner_auth_service._lockout_until = None
        tok = owner_auth_service.generate_provisioning_token()
        ok, msg = owner_auth_service.provision_owner(
            "marwana", "MasterSecret123#", provisioning_token=tok)
        assert ok, msg
        self.session, _ = owner_auth_service.authenticate(
            "marwana", "MasterSecret123#")
        assert self.session is not None

    def tearDown(self):
        for k, v in self._orig.items():
            setattr(auth_mod, k, v)
        owner_auth_service._active_sessions.clear()
        owner_auth_service._failed_attempts = 0
        owner_auth_service._lockout_until = None
        self._tmp.cleanup()


# ---------------------------------------------------------------------------
# service boundary
# ---------------------------------------------------------------------------

class TestServiceOwnerGate(unittest.TestCase):
    """No token / wrong authorizer -> every entry point refused."""

    def test_no_token_denies_every_public_method(self):
        svc = ReleaseManagerService()   # no owner_token, no authorizer
        for name, call in _public_calls(svc):
            with self.assertRaises(ReleaseManagerError, msg=name):
                call()

    def test_false_authorizer_denies(self):
        svc = ReleaseManagerService(owner_authorizer=lambda: False)
        for name, call in _public_calls(svc):
            with self.assertRaises(ReleaseManagerError, msg=name):
                call()

    def test_empty_token_denies(self):
        svc = ReleaseManagerService(owner_token="")
        with self.assertRaises(ReleaseManagerError):
            svc.list_workflows()

    def test_unknown_token_denies(self):
        svc = ReleaseManagerService(owner_token="not-a-real-session")
        with self.assertRaises(ReleaseManagerError):
            svc.list_workflows()

    def test_no_fallback_for_verified_connected_identity(self):
        """A VERIFIED connected-account identity is NOT an owner session —
        identity assurance cannot substitute for owner authentication."""
        from core.release_identity import (
            AssuranceLevel, AuthStatus, ReleaseIdentity)
        import time

        class _VerifiedProvider:
            def get_current_identity(self):
                return ReleaseIdentity(
                    subject_id="u-connected", display_name="Connected",
                    provider="connected-account", status=AuthStatus.VERIFIED,
                    assurance=AssuranceLevel.FRESH_SESSION,
                    verified_at=time.time())

            def get_identity_status(self):
                return {"status": "verified"}

        svc = ReleaseManagerService(identity_provider=_VerifiedProvider())
        with self.assertRaises(ReleaseManagerError):
            svc.list_workflows()
        with self.assertRaises(ReleaseManagerError):
            svc.decide("wf-x", ApprovalDecision.APPROVED, approver="x")

    def test_authorizer_seam_is_explicit_only(self):
        """The injectable seam exists for tests/alt providers; production
        wiring (UI/CLI) never passes it — only owner_token."""
        svc = ReleaseManagerService(root=tempfile.mkdtemp(),
                                    owner_authorizer=lambda: True)
        self.assertEqual(svc.list_workflows(), [])


class TestOwnerSessionLifecycle(_OwnerProfileMixin, unittest.TestCase):
    """Live session verification: logout and expiry deny immediately."""

    def _svc(self):
        return ReleaseManagerService(root=tempfile.mkdtemp(),
                                     owner_token=self.session.token)

    def test_authenticated_owner_allowed(self):
        svc = self._svc()
        self.assertEqual(svc.list_workflows(), [])
        self.assertIsNotNone(svc.current_identity())

    def test_logout_revokes_access_immediately(self):
        svc = self._svc()
        self.assertEqual(svc.list_workflows(), [])
        owner_auth_service.revoke_session(self.session.token)
        for name, call in _public_calls(svc):
            with self.assertRaises(ReleaseManagerError, msg=name):
                call()

    def test_expired_session_denied(self):
        session = owner_auth_service._active_sessions[self.session.token]
        session.expires_at = "2000-01-01T00:00:00"
        svc = self._svc()
        with self.assertRaises(ReleaseManagerError):
            svc.list_workflows()

    def test_wrong_token_same_profile_denied(self):
        svc = ReleaseManagerService(owner_token="forged-token")
        with self.assertRaises(ReleaseManagerError):
            svc.list_workflows()


# ---------------------------------------------------------------------------
# CLI boundary (real subprocesses)
# ---------------------------------------------------------------------------

class TestCliOwnerBoundary(unittest.TestCase):
    """Subprocess CLI: no credentials -> REFUSED; owner env -> allowed."""

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.cf = R3CLIFixture(Path(self._tmp.name))
        self._clean_env = {
            k: v for k, v in os.environ.items()
            if not k.startswith("MARWANAOS_OWNER")}

    def tearDown(self):
        self._tmp.cleanup()

    def _cli(self, *args, env=None):
        return subprocess.run(
            [sys.executable,
             str(PROJECT_ROOT / "tools" / "release_manager.py"), *args],
            capture_output=True, text=True, timeout=120,
            cwd=str(PROJECT_ROOT),
            env=env if env is not None else self._clean_env,
            stdin=subprocess.DEVNULL)

    def test_no_credentials_refused(self):
        r = self._cli("inspect", "--workflow-id", self.cf.wid,
                      "--root", str(self.cf.ws_root))
        self.assertEqual(r.returncode, 2, r.stdout + r.stderr)
        self.assertIn("REFUSED", r.stderr)

    def test_wrong_passphrase_refused(self):
        env = {**self._clean_env,
               "MARWANAOS_OWNER_HANDLE": "marwana",
               "MARWANAOS_OWNER_PASSPHRASE": "wrong-passphrase"}
        # point at an isolated empty profile so the real owner is untouched
        env["MARWANAOS_DATA_DIR"] = self._tmp.name
        r = self._cli("inspect", "--workflow-id", self.cf.wid,
                      "--root", str(self.cf.ws_root), env=env)
        self.assertEqual(r.returncode, 2, r.stdout + r.stderr)
        self.assertIn("REFUSED", r.stderr)

    def test_owner_credentials_allowed(self):
        r = run_cli("inspect", "--workflow-id", self.cf.wid,
                    "--root", str(self.cf.ws_root))
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("Verdict", r.stdout)


# ---------------------------------------------------------------------------
# UI wiring (source-level; Tkinter is not instantiated headless)
# ---------------------------------------------------------------------------

class TestUiWiring(unittest.TestCase):

    def test_app_registry_has_no_release_manager_entry(self):
        src = (PROJECT_ROOT / "core" / "app_registry.py").read_text(
            encoding="utf-8")
        # no AppDefinition may launch the release manager window
        self.assertNotIn('"Release Manager"', src)
        self.assertNotIn("release_manager_window", src)
        self.assertNotIn("open_release_manager_window", src)

    def test_owner_console_embeds_panel_with_session_token(self):
        src = (PROJECT_ROOT / "ui" / "owner_console.py").read_text(
            encoding="utf-8")
        self.assertIn('"releases"', src)
        self.assertIn("embed_release_manager_panel", src)
        self.assertIn("owner_token=token", src)

    def test_embedded_panel_passes_owner_token_to_service(self):
        src = (PROJECT_ROOT / "ui" / "release_manager_window.py"
               ).read_text(encoding="utf-8")
        self.assertIn("owner_token=owner_token", src)
        self.assertIn("_require_owner", src)   # fail-closed denied view

    def test_no_standalone_registry_launch_path(self):
        """open_release_manager_window remains internal/test-only — it is
        not referenced by the registry or start-menu code."""
        for path in (PROJECT_ROOT / "core").rglob("*.py"):
            text = path.read_text(encoding="utf-8", errors="ignore")
            if "app_registry" in path.name:
                continue
            self.assertNotIn("open_release_manager_window(", text,
                             msg=str(path))


class TestEmbeddedControllerLifecycle(unittest.TestCase):
    """EventBus sink cleanup without instantiating Tkinter widgets."""

    def _bare_controller(self):
        from ui.release_manager_window import _Controller
        c = _Controller.__new__(_Controller)
        c._closed = False
        c.bus = EventBus()
        c._posted = []
        c._post = lambda fn: c._posted.append(fn)
        return c

    def test_cleanup_releases_sink_and_blocks_events(self):
        c = self._bare_controller()
        c._subscribe_events()
        self.assertEqual(len(c.bus._sinks), 1)
        # live event reaches the UI queue while the session view is open
        c._sink.emit(ReleaseEvent(
            event_id="e0", workflow_id="w", timestamp="t",
            type=EventType.APPROVAL_CREATED,
            stage="approval", message="x"))
        self.assertEqual(len(c._posted), 1)
        c._cleanup()
        self.assertTrue(c._closed)
        self.assertEqual(len(c.bus._sinks), 0)
        # a late event must not reach the UI queue
        c._sink.emit(ReleaseEvent(
            event_id="e1", workflow_id="w", timestamp="t",
            type=EventType.APPROVAL_CREATED,
            stage="approval", message="x"))
        self.assertEqual(len(c._posted), 1)

    def test_cleanup_is_idempotent(self):
        c = self._bare_controller()
        c._cleanup()
        c._cleanup()   # must not raise
        self.assertTrue(c._closed)


if __name__ == "__main__":
    unittest.main()
