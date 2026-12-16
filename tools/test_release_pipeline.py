"""WP-OWNER-CONSOLE-RELEASE-CENTER-01 tests — Release Center pipeline.

Covers the 13 required scenarios with fully mocked externals: the GitHub
"remote" is the in-process SimulationPublicationClient persisted to a temp
dir, git is a scripted fake, the website deployer uses a scripted runner +
fetcher, and HTTP verification is an injected url_fetcher. NO real network,
no real git pushes, no real Cloudflare calls.
"""

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

from core.release_config import ReleaseConfig
from core.release_credentials import MemoryCredentialProvider
from core.release_execution import ExecutionMode
from core.release_git_remote import GitRemote
from core.release_pipeline import (
    PhaseState, PipelineError, PipelineState, ReleasePipeline)
from core.release_simulation_client import SimulationPublicationClient
from core.release_state import WorkflowState
from core.website_deploy import WebsiteDeployer, WebsiteDeployResult
from tools.test_release_execution import R4Fixture
from tools.test_release_orchestrator import VERSION


def _proc(rc: int = 0, out: str = "", err: str = ""):
    return subprocess.CompletedProcess(args=[], returncode=rc,
                                       stdout=out, stderr=err)


class FakeGit:
    """Scripted git remote — records pushes, never executes them."""

    def __init__(self, *, on_remote: bool = True, push_ok: bool = True):
        self.on_remote = on_remote
        self.push_ok = push_ok
        self.pushes: list[tuple[str, str]] = []
        self._repo = Path(".")

    def head_commit(self):
        return "a" * 40

    def remote_has_commit(self, api_client, commit: str) -> bool:
        return self.on_remote

    def push_commit(self, commit: str, remote_ref: str, *, remote="origin"):
        if not self.push_ok:
            from core.release_git_remote import GitRemoteError
            raise GitRemoteError("push rejected (fake)")
        self.pushes.append((commit, remote_ref))
        return remote_ref

    def tag_exists_remote(self, api_client, tag: str) -> bool:
        return False


class FakeWebsite:
    """Scripted website deployer."""

    def __init__(self, *, ok: bool = True, detail: str = ""):
        self.ok = ok
        self.detail = detail
        self.calls: list[str] = []

    def repo_status(self):
        return {"available": True, "dirty_entries": 0, "head": "abc123",
                "remote": "https://example.test/site.git",
                "production_url": "https://site.test/"}

    def deploy(self, version: str) -> WebsiteDeployResult:
        self.calls.append(version)
        return WebsiteDeployResult(ok=self.ok, committed=True, pushed=True,
                                   verified=self.ok, commit="deadbeef",
                                   detail=self.detail, attempts=1)


def _ed25519_pem(path: Path) -> str:
    from cryptography.hazmat.primitives import serialization
    from cryptography.hazmat.primitives.asymmetric import ed25519
    key = ed25519.Ed25519PrivateKey.generate()
    pem = key.private_bytes(
        serialization.Encoding.PEM,
        serialization.PrivateFormat.PKCS8,
        serialization.NoEncryption())
    path.write_bytes(pem)
    pub = key.public_key().public_bytes(
        serialization.Encoding.Raw, serialization.PublicFormat.Raw).hex()
    return pub


class PipelineCase(unittest.TestCase):
    """Shared fixture: real R4 release workflow + mocked externals."""

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        tmp = Path(self._tmp.name)
        self.f = R4Fixture(tmp / "fx")
        self.ws = self.f.ws
        self.plan = self.f.plan
        self.record = self.f.record
        self.candidate = self.f.candidate
        self.approval = self.f.approval

        # fake repo root with everything prepare() requires
        self.repo = tmp / "repo"
        self.repo.mkdir()
        (self.repo / "version.json").write_text(
            json.dumps({"version": VERSION}), encoding="utf-8")
        (self.repo / "RELEASE_NOTES.md").write_text("# notes\n", encoding="utf-8")
        (self.repo / "RELEASE_NOTES_NL.md").write_text("# notes\n", encoding="utf-8")

        # signing key
        self.key_path = tmp / "key.pem"
        self.pub_hex = _ed25519_pem(self.key_path)

        # simulated remote + website
        self.remote_dir = tmp / "remote"
        self.sim = SimulationPublicationClient(
            self.remote_dir, repository=self.plan.repository)
        self.website = FakeWebsite()
        self.git = FakeGit()
        self._make_pipeline()

    def tearDown(self):
        self._tmp.cleanup()

    def _make_pipeline(self, *, credentials=None, website=None,
                       git=None, fetcher=None, manifest_pubkey=None):
        tmp_repo = self.repo
        key_path = self.key_path
        sim = self.sim

        def api_factory(repo, **kw):
            return SimulationPublicationClient(sim._dir, repository=repo)

        cfg = ReleaseConfig(version=VERSION,
                            signing_key_path=str(key_path))
        self.pipeline = ReleasePipeline(
            workspace=self.ws,
            repo_root=tmp_repo,
            config=cfg,
            website=website if website is not None else self.website,
            credential_provider=(credentials if credentials is not None
                                 else MemoryCredentialProvider()),
            git_factory=lambda path: (git if git is not None else self.git),
            api_client_factory=api_factory,
            manifest_public_key=(manifest_pubkey or self.pub_hex),
            url_fetcher=fetcher or self._default_fetcher)
        return self.pipeline

    def _default_fetcher(self, url: str, timeout: float = 20.0):
        if "/releases/tag/" in url:
            return 200, "<html>release</html>"
        if url.endswith("updater_manifest.json"):
            state_file = self.remote_dir / "remote_state.json"
            if state_file.is_file():
                data = json.loads(state_file.read_text(encoding="utf-8"))
                for m in (data.get("manifests") or {}).values():
                    return 200, json.dumps(m)
            return 404, ""
        return 200, "ok"

    def _fresh_sim(self):
        """Reload the simulated remote from disk (state persists there)."""
        return SimulationPublicationClient(
            self.remote_dir, repository=self.plan.repository)

    def _artifacts(self):
        from core.release_manager_service import ReleaseManagerService
        return ReleaseManagerService._plan_artifacts(self.plan, self.record)

    def _run(self, **kw):
        args = dict(
            workflow_id=self.record.workflow_id,
            version=VERSION, channel=self.plan.channel,
            repository=self.plan.repository,
            plan=self.plan, approval_record=self.approval,
            record=self.record, candidate=self.candidate,
            artifacts=self._artifacts(), owner_confirmed=True)
        args.update(kw)
        return self.pipeline.run(**args)


class TestHappyPath(PipelineCase):
    """Scenarios 1, 5, 6, 13 — valid prep, GitHub publish, website deploy,
    final live verification."""

    def test_full_pipeline_completes(self):
        rec = self._run()
        self.assertEqual(rec.state, PipelineState.COMPLETED)
        for phase in ("prepare", "validate", "publish_github",
                      "publish_website", "verify"):
            self.assertEqual(rec.phase(phase).state, PhaseState.COMPLETED,
                             phase)
        # GitHub release really exists in the simulated remote
        releases = self._fresh_sim().all_releases()
        self.assertEqual(len(releases), 1)
        self.assertFalse(releases[0]["draft"])
        self.assertTrue(releases[0]["published"])
        # manifest published + signed
        manifests = list((self.remote_dir / "remote_state.json")
                         .read_text(encoding="utf-8") and
                         json.loads((self.remote_dir / "remote_state.json")
                                    .read_text(encoding="utf-8"))
                         .get("manifests", {}).values())
        self.assertTrue(manifests)
        self.assertTrue(manifests[0].get("signature"))
        # website deployed once
        self.assertEqual(self.website.calls, [VERSION])
        # history journal written
        hist = self.ws / "release-history.jsonl"
        self.assertTrue(hist.is_file())
        events = [json.loads(l) for l in
                  hist.read_text(encoding="utf-8").splitlines() if l.strip()]
        self.assertTrue(any(e["event"] == "completed" for e in events))

    def test_owner_confirmation_required(self):
        with self.assertRaises(PipelineError):
            self.pipeline.run(
                workflow_id=self.record.workflow_id, version=VERSION,
                channel="stable", repository=self.plan.repository,
                plan=self.plan, approval_record=self.approval,
                record=self.record, candidate=self.candidate,
                artifacts=[], owner_confirmed=False)


class TestPrepareBlocks(PipelineCase):
    """Scenarios 2, 4 — missing artifacts / hash mismatch block publish."""

    def test_missing_artifact_blocks(self):
        arts = self._artifacts()
        arts[0]["path"] = str(self.repo / "does-not-exist.zip")
        with self.assertRaises(PipelineError) as ctx:
            self._run(artifacts=arts)
        self.assertTrue(any("artifact missing" in i for i in ctx.exception.issues))
        rec = self.pipeline.load(self.record.workflow_id)
        self.assertEqual(rec.phase("prepare").state, PhaseState.FAILED)
        self.assertEqual(rec.state, PipelineState.FAILED)
        # nothing remote happened
        self.assertEqual(self._fresh_sim().all_releases(), [])

    def test_hash_mismatch_blocks(self):
        arts = self._artifacts()
        arts[0]["sha256"] = "0" * 64
        with self.assertRaises(PipelineError):
            self._run(artifacts=arts)
        rec = self.pipeline.load(self.record.workflow_id)
        self.assertEqual(rec.phase("prepare").state, PhaseState.FAILED)

    def test_test_broadcasts_block(self):
        (self.repo / "broadcasts.json").write_text(
            json.dumps({"broadcasts": [{"title": "HI WORLD"}]}),
            encoding="utf-8")
        with self.assertRaises(PipelineError) as ctx:
            self._run()
        self.assertTrue(any("broadcasts" in i for i in ctx.exception.issues))

    def test_missing_signing_key_blocks(self):
        self.key_path.unlink()
        with self.assertRaises(PipelineError) as ctx:
            self._run()
        self.assertTrue(any("signing key" in i for i in ctx.exception.issues))


class TestCredentialBlocks(PipelineCase):
    """Scenario 11 — insufficient rights / missing credentials."""

    def test_no_credentials_blocks_github_phase(self):
        self._make_pipeline(credentials=MemoryCredentialProvider(token=""))
        with self.assertRaises(PipelineError) as ctx:
            self._run()
        self.assertTrue(any("credential" in i.lower() for i in ctx.exception.issues) or "credential" in str(ctx.exception).lower())
        rec = self.pipeline.load(self.record.workflow_id)
        self.assertEqual(rec.phase("prepare").state, PhaseState.COMPLETED)
        self.assertEqual(rec.phase("publish_github").state, PhaseState.FAILED)
        self.assertEqual(self._fresh_sim().all_releases(), [])


class TestPartialFailureAndRetry(PipelineCase):
    """Scenarios 7, 8 — GitHub ok + website fails; website-only retry."""

    def test_website_failure_partial_state_then_retry(self):
        self.website.ok = False
        self.website.detail = "push failed: rejected"
        with self.assertRaises(PipelineError) as ctx:
            self._run()
        self.assertTrue("website" in str(ctx.exception).lower() or any("website" in i.lower() for i in ctx.exception.issues))
        rec = self.pipeline.load(self.record.workflow_id)
        self.assertEqual(rec.state, PipelineState.GITHUB_DONE_WEBSITE_FAILED)
        self.assertEqual(rec.phase("publish_github").state, PhaseState.COMPLETED)
        self.assertEqual(rec.phase("publish_website").state, PhaseState.FAILED)
        # GitHub release exists — must NOT be recreated on retry
        releases_before = len(self._fresh_sim().all_releases())
        self.assertEqual(releases_before, 1)

        # retry website only
        self.website.ok = True
        rec2 = self._run(phases=("publish_website", "verify"))
        self.assertEqual(rec2.state, PipelineState.COMPLETED)
        self.assertEqual(len(self._fresh_sim().all_releases()), 1)  # no duplicate
        self.assertEqual(self.website.calls, [VERSION, VERSION])

    def test_website_only_retry_never_republishes(self):
        self._run()
        calls_before = len(self._fresh_sim().all_releases())
        self._run(phases=("publish_website", "verify"))
        self.assertEqual(len(self._fresh_sim().all_releases()), calls_before)


class TestNetworkInterruption(PipelineCase):
    """Scenario 9 — ambiguous remote outcome survives as resumable state."""

    def test_timeout_during_upload_is_resumable(self):
        # fail the first upload_asset with a lost-response timeout
        flaky = SimulationPublicationClient(
            self.remote_dir, repository=self.plan.repository,
            fail_plan={"upload_asset": 1})

        def api_factory(repo, **kw):
            return flaky

        # rebuild pipeline with flaky adapter factory
        from core.release_pipeline import ReleasePipeline
        self.pipeline = ReleasePipeline(
            workspace=self.ws, repo_root=self.repo,
            config=self.pipeline._config,
            website=self.website,
            credential_provider=MemoryCredentialProvider(),
            git_factory=lambda p: self.git,
            api_client_factory=api_factory,
            manifest_public_key=self.pub_hex,
            url_fetcher=self._default_fetcher)
        with self.assertRaises(PipelineError):
            self._run()
        rec = self.pipeline.load(self.record.workflow_id)
        self.assertIn(rec.state, (PipelineState.FAILED,
                                  PipelineState.GITHUB_DONE_WEBSITE_FAILED))
        # transaction journal shows the unknown outcome was recorded
        txdir = self.ws / "publication-execution"
        txs = list(txdir.glob("*.json")) if txdir.is_dir() else []
        self.assertTrue(txs)
        tx = json.loads(txs[0].read_text(encoding="utf-8"))
        self.assertIn(tx["state"], ("REMOTE_RESULT_UNKNOWN",
                                    "ASSET_UPLOAD_PARTIAL", "FAILED"))

        # The first execution consumed the approval AND left a remote
        # draft — honest recovery blocks a duplicate instead of creating
        # a second draft for the same tag (WP-06: preserve identity).
        from core.release_approval import (
            ApprovalDecision, ApprovalStore, create_decision)
        store = ApprovalStore(self.ws)
        # revoke the consumed approval, then re-approve (UI flow)
        create_decision(
            store, self.candidate, ApprovalDecision.REVOKED,
            approver="tester", revokes_approval_id=self.approval.approval_id,
            confirm_digest=self.candidate.digest,
            approval_permitted=True)
        fresh = create_decision(
            store, self.candidate, ApprovalDecision.APPROVED,
            approver="tester", confirm_digest=self.candidate.digest,
            approval_permitted=True)
        self._make_pipeline()
        with self.assertRaises(PipelineError) as ctx:
            self._run(approval_record=fresh)
        self.assertIn("draft", str(ctx.exception).lower())
        # still exactly one remote release — no duplicates
        self.assertEqual(len(self._fresh_sim().all_releases()), 1)


class TestRestartAndDoublePublish(PipelineCase):
    """Scenarios 10, 12 — restart resume + duplicate-publication guard."""

    def test_restart_resumes_completed_phases(self):
        # simulate crash after prepare+validate by pre-seeding the record
        self.pipeline._save(__import__("core.release_pipeline",
                                       fromlist=["PipelineRecord"])
                            .PipelineRecord(
                                workflow_id=self.record.workflow_id,
                                version=VERSION, channel=self.plan.channel,
                                repository=self.plan.repository,
                                state=PipelineState.RUNNING))
        rec = self.pipeline.load(self.record.workflow_id)
        rec.set_phase("prepare", PhaseState.COMPLETED, "pre-seeded")
        rec.set_phase("validate", PhaseState.COMPLETED, "pre-seeded")
        self.pipeline._save(rec)

        result = self._run()
        self.assertEqual(result.state, PipelineState.COMPLETED)
        # prepare/validate were skipped (still marked completed, no rerun)
        self.assertEqual(result.phase("prepare").detail, "pre-seeded")

    def test_double_publish_is_idempotent(self):
        self._run()
        releases_before = len(self._fresh_sim().all_releases())
        # resume on the SAME record skips completed phases — no duplicate
        rec2 = self._run()
        self.assertEqual(rec2.state, PipelineState.COMPLETED)
        self.assertEqual(len(self._fresh_sim().all_releases()), releases_before)

        # a FRESH pipeline record against the already-published remote must
        # detect the existing release instead of creating a duplicate
        rec = self.pipeline.load(self.record.workflow_id)
        rec.set_phase("publish_github", PhaseState.PENDING)
        rec.set_phase("verify", PhaseState.PENDING)
        rec.state = PipelineState.RUNNING
        self.pipeline._save(rec)
        rec3 = self._run()
        self.assertEqual(rec3.state, PipelineState.COMPLETED)
        self.assertEqual(len(self._fresh_sim().all_releases()), releases_before)
        gh = rec3.phase("publish_github")
        self.assertIn("already published", gh.detail)


class TestVerifyFailure(PipelineCase):
    """Scenario 3 — invalid signature on the live manifest fails verify."""

    def test_invalid_manifest_signature_fails_verify(self):
        # publish with a DIFFERENT key than the verifier expects
        other_repo = self.repo
        other_key = Path(self._tmp.name) / "other.pem"
        _ed25519_pem(other_key)
        cfg = ReleaseConfig(version=VERSION, signing_key_path=str(other_key))
        # pipeline signs with other_key but verifies against self.pub_hex
        self.pipeline._config = cfg
        bad_fetcher = self._default_fetcher

        def fetcher(url, timeout=20.0):
            return bad_fetcher(url, timeout)

        self.pipeline._fetch = fetcher
        with self.assertRaises(PipelineError) as ctx:
            self._run()
        self.assertTrue("verification" in str(ctx.exception).lower() or any("verification" in i.lower() or "signature" in i.lower() for i in ctx.exception.issues))
        rec = self.pipeline.load(self.record.workflow_id)
        self.assertEqual(rec.phase("verify").state, PhaseState.FAILED)


class TestServiceGating(unittest.TestCase):
    """Scenario 11 (service level) — PUBLISH_RELEASE permission + owner."""

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.f = R4Fixture(Path(self._tmp.name) / "fx")

    def tearDown(self):
        self._tmp.cleanup()

    def test_publish_requires_owner(self):
        from core.release_manager_service import ReleaseManagerService
        svc = ReleaseManagerService(root=self.f.ws_root)
        # no owner_token/authorizer -> fail closed
        with self.assertRaises(Exception):
            svc.publish_release(self.f.record.workflow_id,
                                owner_confirmed=True)

    def test_publish_requires_confirmation(self):
        from core.release_manager_service import ReleaseManagerService
        svc = ReleaseManagerService(root=self.f.ws_root,
                                    owner_authorizer=lambda: True)
        # owner ok but no explicit confirmation -> refused before any work
        with self.assertRaises(Exception) as ctx:
            svc.publish_release(self.f.record.workflow_id,
                                owner_confirmed=False)
        self.assertIn("confirmation", str(ctx.exception).lower())

    def test_status_reports_blockers(self):
        from core.release_manager_service import ReleaseManagerService
        svc = ReleaseManagerService(root=self.f.ws_root,
                                    owner_authorizer=lambda: True)
        status = svc.release_center_status(self.f.record.workflow_id)
        self.assertIn("publish_ready", status)
        self.assertIn("blockers", status)
        self.assertIn("pipeline", status)


if __name__ == "__main__":
    unittest.main()
