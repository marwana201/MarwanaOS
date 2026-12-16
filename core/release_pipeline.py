"""Release Center pipeline — one-click stable release publication.

Orchestrates phases A–F around the existing R1–R6 release machinery:

    PREPARE  — repository/artifact/signing/website readiness checks
    VALIDATE — plan readiness, approval validity, gate state
    PUBLISH_GITHUB — commit push (if needed) + live release transaction
                     (draft → assets → publish → signed manifest → verify)
    PUBLISH_WEBSITE — git-push deploy to Cloudflare Pages + live verify
    VERIFY   — final remote checks + history record

Every phase transition is journaled to ``<workspace>/release-history.jsonl``
and mirrored in ``<workspace>/release-pipeline/<workflow_id>.json`` so a
crash or Owner Console restart resumes idempotently — completed phases are
never repeated, and a failed website deploy can be retried alone.

Nothing external happens before ``run()`` is invoked with
``owner_confirmed=True`` — the service layer only sets that after the
owner's explicit confirmation in the UI.
"""

from __future__ import annotations

import json
import threading
import time
import uuid
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable

from core.release_approval import ApprovalRecord, ApprovalStatus
from core.release_candidate import ReleaseCandidate
from core.release_config import ReleaseConfig, PROJECT_ROOT
from core.release_events import EventBus
from core.release_execution import ExecutionMode, LiveCapability
from core.release_gates import evaluate_gates
from core.release_git_remote import GitRemote, GitRemoteError
from core.release_live_client import GitHubReleaseWriteClient
from core.release_manifesting import load_signing_key
from core.release_publication_client import PublicationClientError
from core.release_publication_plan import PublicationPlan, PlanReadiness
from core.release_publication_transaction import PublicationTransaction, run_execution
from core.release_state import WorkflowRecord, atomic_write_json, utc_now
from core.website_deploy import WebsiteDeployer, WebsiteDeployResult
from updater.integrity import OFFICIAL_RELEASE_PUBLIC_KEY, sha256_file, verify_manifest_authenticity


def _default_url_fetch(url: str, timeout: float = 20.0) -> tuple[int, str]:
    import urllib.request
    request = urllib.request.Request(
        url, headers={"User-Agent": "MarwanaOS-ReleaseCenter/1.0"})
    try:
        with urllib.request.urlopen(request, timeout=timeout) as resp:
            return resp.status, resp.read().decode("utf-8", "replace")
    except urllib.error.HTTPError as exc:
        return exc.code, ""
    except Exception:
        return 0, ""

PIPELINE_SCHEMA_VERSION = 1
PIPELINE_DIRNAME = "release-pipeline"
HISTORY_FILENAME = "release-history.jsonl"

SUSPICIOUS_ROOT_FILES = (
    "nul", "%TEMP%ggb-host.log", "_selftest_out.txt", "_selftest_err.txt",
    "X core.config", "math_studio_documents.json",
)


class PipelineError(RuntimeError):
    def __init__(self, message: str, issues: list[str] | None = None):
        super().__init__(message)
        self.issues = list(issues or [message])


# Per-workflow in-process execution locks (mirrors release_execution).
_pipeline_locks: dict[str, threading.Lock] = {}
_pipeline_locks_guard = threading.Lock()


def _acquire_pipeline_lock(workflow_id: str) -> threading.Lock:
    with _pipeline_locks_guard:
        lock = _pipeline_locks.setdefault(workflow_id, threading.Lock())
    if not lock.acquire(blocking=False):
        raise PipelineError(
            f"a publication pipeline is already running for {workflow_id}")
    return lock


class PhaseState:
    PENDING = "PENDING"
    RUNNING = "RUNNING"
    COMPLETED = "COMPLETED"
    FAILED = "FAILED"
    SKIPPED = "SKIPPED"


PHASE_ORDER = ("prepare", "validate", "publish_github",
               "publish_website", "verify")

# Pipeline-level states (coarser than per-phase).
class PipelineState:
    NOT_STARTED = "NOT_STARTED"
    RUNNING = "RUNNING"
    AWAITING_APPROVAL = "AWAITING_APPROVAL"
    PUBLISHING = "PUBLISHING"
    GITHUB_DONE_WEBSITE_FAILED = "GITHUB_DONE_WEBSITE_FAILED"
    COMPLETED = "COMPLETED"
    FAILED = "FAILED"
    BLOCKED = "BLOCKED"


@dataclass
class PhaseRecord:
    state: str = PhaseState.PENDING
    detail: str = ""
    at: str = ""
    data: dict = field(default_factory=dict)

    def to_dict(self) -> dict:
        return {"state": self.state, "detail": self.detail,
                "at": self.at, "data": dict(self.data)}

    @classmethod
    def from_dict(cls, data: dict) -> "PhaseRecord":
        return cls(state=str(data.get("state", PhaseState.PENDING)),
                   detail=str(data.get("detail", "")),
                   at=str(data.get("at", "")),
                   data=dict(data.get("data", {})))


@dataclass
class PipelineRecord:
    """Persisted pipeline state — one per workflow."""

    workflow_id: str
    version: str = ""
    channel: str = ""
    repository: str = ""
    state: str = PipelineState.NOT_STARTED
    phases: dict[str, PhaseRecord] = field(default_factory=dict)
    created_at: str = field(default_factory=utc_now)
    updated_at: str = field(default_factory=utc_now)
    last_error: str = ""
    result: dict = field(default_factory=dict)
    schema_version: int = PIPELINE_SCHEMA_VERSION

    def phase(self, name: str) -> PhaseRecord:
        return self.phases.setdefault(name, PhaseRecord())

    def set_phase(self, name: str, state: str, detail: str = "",
                  **data) -> None:
        rec = self.phase(name)
        rec.state = state
        rec.detail = detail
        rec.at = utc_now()
        if data:
            rec.data.update(data)
        self.updated_at = utc_now()

    def to_dict(self) -> dict:
        return {
            "pipeline_schema_version": self.schema_version,
            "workflow_id": self.workflow_id,
            "version": self.version, "channel": self.channel,
            "repository": self.repository, "state": self.state,
            "phases": {k: v.to_dict() for k, v in self.phases.items()},
            "created_at": self.created_at, "updated_at": self.updated_at,
            "last_error": self.last_error, "result": dict(self.result),
        }

    @classmethod
    def from_dict(cls, data: dict) -> "PipelineRecord":
        return cls(
            workflow_id=str(data.get("workflow_id", "")),
            version=str(data.get("version", "")),
            channel=str(data.get("channel", "")),
            repository=str(data.get("repository", "")),
            state=str(data.get("state", PipelineState.NOT_STARTED)),
            phases={k: PhaseRecord.from_dict(v)
                    for k, v in data.get("phases", {}).items()},
            created_at=str(data.get("created_at", "")),
            updated_at=str(data.get("updated_at", "")),
            last_error=str(data.get("last_error", "")),
            result=dict(data.get("result", {})),
            schema_version=int(data.get("pipeline_schema_version", 1)))


class _TransactionSigner:
    """Adapts an Ed25519 private key to the transaction's signer contract.

    ``sign_manifest(manifest)`` returns the hex signature; the canonical
    payload excludes ``signature``/``ed25519_signature`` exactly like the
    client verifier. Self-verifies before returning — a broken signer can
    never emit an unverifiable manifest.
    """

    def __init__(self, private_key):
        self._key = private_key

    def sign_manifest(self, manifest: dict) -> str:
        from updater.integrity import canonicalize_manifest_payload
        payload = {k: v for k, v in manifest.items()
                   if k not in {"signature", "ed25519_signature"}}
        canonical = canonicalize_manifest_payload(payload)
        signature = self._key.sign(canonical).hex()
        # self-verify under the matching public key
        from cryptography.hazmat.primitives import serialization
        pub_hex = self._key.public_key().public_bytes(
            serialization.Encoding.Raw,
            serialization.PublicFormat.Raw).hex()
        check = dict(manifest)
        check["ed25519_signature"] = signature
        if not verify_manifest_authenticity(check, public_key_hex=pub_hex):
            raise PipelineError("manifest self-verification failed after signing")
        return signature


class ReleasePipeline:
    """Drives phases A–F for one release workflow.

    All external collaborators are injectable: ``credential_provider``,
    ``api_client_factory``, ``deployer``, ``git_factory``, ``runner`` —
    tests substitute fakes; production wiring lives in the service.
    """

    def __init__(
        self,
        *,
        workspace: str | Path,
        repo_root: str | Path = PROJECT_ROOT,
        config: ReleaseConfig | None = None,
        website: WebsiteDeployer | None = None,
        credential_provider: Any = None,
        git_factory: Callable[[str | Path], GitRemote] | None = None,
        api_client_factory: Callable[..., Any] | None = None,
        signer_loader: Callable[[str | Path], Any] | None = None,
        bus: EventBus | None = None,
        history_path: str | Path | None = None,
        url_fetcher: Callable[[str, float], tuple[int, str]] | None = None,
        manifest_public_key: str = OFFICIAL_RELEASE_PUBLIC_KEY,
    ):
        self._ws = Path(workspace)
        self._repo = Path(repo_root)
        self._config = config
        self._website = website
        self._credentials = credential_provider
        self._git_factory = git_factory or GitRemote
        self._api_factory = api_client_factory or GitHubReleaseWriteClient
        self._signer_loader = signer_loader or load_signing_key
        self._bus = bus or EventBus()
        self._history = (Path(history_path) if history_path
                         else self._ws / HISTORY_FILENAME)
        self._pipe_dir = self._ws / PIPELINE_DIRNAME
        self._fetch = url_fetcher or _default_url_fetch
        self._manifest_pubkey = manifest_public_key

    # --------------------------------------------------------- persist --
    def _record_path(self, workflow_id: str) -> Path:
        safe = "".join(c if c.isalnum() or c in "-_" else "_"
                       for c in workflow_id)
        return self._pipe_dir / f"{safe}.json"

    def load(self, workflow_id: str) -> PipelineRecord | None:
        path = self._record_path(workflow_id)
        if not path.is_file():
            return None
        try:
            return PipelineRecord.from_dict(
                json.loads(path.read_text(encoding="utf-8")))
        except Exception:
            return None

    def _save(self, rec: PipelineRecord) -> None:
        self._pipe_dir.mkdir(parents=True, exist_ok=True)
        atomic_write_json(self._record_path(rec.workflow_id), rec.to_dict())

    def _journal(self, rec: PipelineRecord, phase: str, event: str,
                 detail: str = "", **extra) -> None:
        entry = {
            "ts": utc_now(), "workflow_id": rec.workflow_id,
            "version": rec.version, "phase": phase, "event": event,
            "detail": detail, **extra,
        }
        try:
            self._history.parent.mkdir(parents=True, exist_ok=True)
            with self._history.open("a", encoding="utf-8", newline="\n") as fh:
                fh.write(json.dumps(entry, sort_keys=True) + "\n")
        except OSError:
            pass
        self._bus.emit(rec.workflow_id, "pipeline", "release-pipeline",
                       f"{phase}:{event} {detail}".strip(), extra or None)

    # ---------------------------------------------------------- status --
    def status(self, *, workflow_id: str, version: str, channel: str,
               repository: str, plan: PublicationPlan | None,
               approval_status: Any, candidate: ReleaseCandidate | None,
               gates: Any, artifacts: list[dict],
               config: ReleaseConfig | None = None) -> dict:
        """Release Center overview — WP-01 status grid + blockers."""
        cfg = config or self._config
        blockers: list[str] = []
        warnings: list[str] = []
        rec = self.load(workflow_id)

        # --- local artifact checks -------------------------------------
        artifacts_ok = True
        missing_artifacts: list[str] = []
        hash_mismatch: list[str] = []
        for art in artifacts:
            name = str(art.get("filename", ""))
            path = art.get("path") or art.get("resolved_path") or ""
            sha = str(art.get("sha256", ""))
            p = Path(path) if path else None
            if p is None or not p.is_file():
                artifacts_ok = False
                missing_artifacts.append(name or "?")
                continue
            if sha:
                try:
                    if sha256_file(p) != sha:
                        artifacts_ok = False
                        hash_mismatch.append(name)
                except OSError:
                    artifacts_ok = False
                    missing_artifacts.append(name)
        if missing_artifacts:
            blockers.append(
                "missing artifacts: " + ", ".join(missing_artifacts[:5]))
        if hash_mismatch:
            blockers.append(
                "artifact hash mismatch: " + ", ".join(hash_mismatch[:5]))

        # --- repository checks ------------------------------------------
        repo_status = {"is_git": False, "dirty_entries": -1, "head": ""}
        try:
            git = self._git_factory(self._repo)
            head = git.head_commit()
            proc_dirty = git._runner(
                ["git", "status", "--porcelain"], git._repo, 30)
            dirty = len([l for l in (proc_dirty.stdout or "").splitlines()
                         if l.strip()])
            repo_status = {"is_git": True, "dirty_entries": dirty,
                           "head": head[:12]}
        except Exception:
            repo_status = {"is_git": False}
            warnings.append("repository git status unavailable")

        # version.json consistency
        version_json = self._repo / "version.json"
        installed_version = ""
        if version_json.is_file():
            try:
                installed_version = str(json.loads(
                    version_json.read_text(encoding=""))["version"])
            except Exception:
                warnings.append("version.json unreadable")
        if version and installed_version and installed_version != version:
            blockers.append(
                f"version.json is {installed_version}, expected {version}")

        # broadcasts.json test-data check (WP-02 requirement)
        broadcasts = self._repo / "broadcasts.json"
        broadcasts_status = "absent"
        if broadcasts.is_file():
            try:
                text = broadcasts.read_text(encoding="utf-8", errors="replace")
                if "HI WORLD" in text or '"test"' in text.lower():
                    broadcasts_status = "TEST_DATA"
                    blockers.append(
                        "broadcasts.json contains test broadcast data")
                else:
                    broadcasts_status = "ok"
            except OSError:
                broadcasts_status = "unreadable"
                warnings.append("broadcasts.json unreadable")

        # suspicious untracked root files
        junk = [name for name in SUSPICIOUS_ROOT_FILES
                if (self._repo / name).exists()]
        if junk:
            warnings.append("suspicious root files: " + ", ".join(junk))

        # --- signing ------------------------------------------------------
        signing_key = ""
        signing_ok = False
        if cfg is not None:
            key_path = cfg.resolved_signing_key_path
            signing_key = str(key_path)
            signing_ok = key_path.is_file()
        if not signing_ok:
            blockers.append("release signing key not found "
                            f"({signing_key or 'unconfigured'})")

        # --- updater manifest ----------------------------------------------
        manifest_path = self._repo / "updater_manifest.json"
        manifest_status = "missing"
        manifest_signed = False
        if manifest_path.is_file():
            try:
                mdata = json.loads(manifest_path.read_text(encoding="utf-8"))
                manifest_status = str(mdata.get("version", "?"))
                manifest_signed = bool(
                    mdata.get("ed25519_signature") or mdata.get("signature"))
            except Exception:
                manifest_status = "unreadable"
        if manifest_status == "missing":
            warnings.append("updater_manifest.json missing — will be "
                            "generated+signed during publish")
        elif not manifest_signed:
            warnings.append("updater_manifest.json is unsigned/stale — "
                            "will be regenerated+signed during publish")

        # --- release notes ---------------------------------------------------
        notes_missing = [n for n in ("RELEASE_NOTES.md", "RELEASE_NOTES_NL.md")
                         if not (self._repo / n).is_file()]
        if notes_missing:
            blockers.append("missing release notes: " + ", ".join(notes_missing))

        # --- plan / approval -------------------------------------------------
        plan_ready = bool(plan and plan.readiness is PlanReadiness.APPROVED_FOR_FUTURE_REVIEW)
        approval_valid = bool(
            approval_status is not None
            and getattr(approval_status.status, "value", "") == ApprovalStatus.VALID.value)
        if plan is None:
            blockers.append("no publication plan — build a plan first")
        elif not plan_ready:
            blockers.append(f"plan readiness is {plan.readiness.value}")
        if not approval_valid:
            blockers.append("no VALID approval for this candidate")
        gates_ok = bool(gates is not None and getattr(gates, "approval_permitted", False))
        if gates is not None and not gates_ok:
            blockers.append("integrity gates do not permit publication")

        # --- website ----------------------------------------------------------
        website_status: dict[str, Any] = {"configured": self._website is not None}
        if self._website is not None:
            try:
                website_status.update(self._website.repo_status())
            except Exception as exc:
                website_status["available"] = False
                website_status["reason"] = str(exc)[:120]
        else:
            blockers.append("website deployment not configured")
        if isinstance(website_status, dict) and website_status.get("available") is False:
            blockers.append("website repo unavailable: "
                            + str(website_status.get("reason", "?")))

        # --- github credential -------------------------------------------------
        credential_status = {"available": False}
        if self._credentials is not None:
            try:
                credential_status = dict(self._credentials.status())
            except Exception:
                pass
        github_cred_available = bool(credential_status.get("available"))

        # remote release state is checked during publish; status stays
        # local-only so the overview never requires credentials.
        github_release = {"status": "checked-at-publish"}

        # --- pipeline record ---------------------------------------------------
        pipeline_state = rec.state if rec else PipelineState.NOT_STARTED
        phase_states = {k: v.state for k, v in rec.phases.items()} if rec else {}

        publish_ready = not blockers
        return {
            "workflow_id": workflow_id,
            "installed_version": installed_version,
            "target_version": version,
            "channel": channel,
            "release_channel": "Stable" if channel == "stable" else channel,
            "repository": repository,
            "repo_status": repo_status,
            "artifacts": {
                "total": len(artifacts), "ok": artifacts_ok,
                "missing": missing_artifacts, "hash_mismatch": hash_mismatch,
            },
            "signing": {"key_configured": signing_key,
                        "key_present": signing_ok},
            "manifest": {"file_version": manifest_status,
                         "signed": manifest_signed},
            "broadcasts": broadcasts_status,
            "suspicious_files": junk,
            "release_notes_missing": notes_missing,
            "plan_ready": plan_ready,
            "approval_valid": approval_valid,
            "gates_ok": gates_ok,
            "website": website_status,
            "github_credentials": credential_status,
            "github_release": github_release,
            "pipeline": {"state": pipeline_state,
                         "phases": phase_states,
                         "last_error": rec.last_error if rec else "",
                         "updated_at": rec.updated_at if rec else ""},
            "blockers": blockers,
            "warnings": warnings,
            "publish_ready": publish_ready,
            "history_path": str(self._history),
        }

    # ------------------------------------------------------------ run -----
    def run(
        self,
        *,
        workflow_id: str,
        version: str,
        channel: str,
        repository: str,
        plan: PublicationPlan,
        approval_record: ApprovalRecord,
        record: WorkflowRecord,
        config: ReleaseConfig | None = None,
        candidate: ReleaseCandidate | None = None,
        artifacts: list[dict] | None = None,
        owner_confirmed: bool = False,
        phases: tuple[str, ...] | None = None,
    ) -> PipelineRecord:
        """Execute the pipeline. ``owner_confirmed`` MUST be True — the
        service sets it only after explicit owner approval in the UI.
        ``phases`` restricts execution (e.g. ``("publish_website",)`` for
        a website-only retry)."""
        if not owner_confirmed:
            raise PipelineError(
                "external publication requires explicit owner confirmation")

        cfg = config or self._config or ReleaseConfig(version=version)
        rec = self.load(workflow_id) or PipelineRecord(
            workflow_id=workflow_id, version=version, channel=channel,
            repository=repository)
        rec.version = version
        rec.channel = channel
        rec.repository = repository
        wanted = tuple(phases) if phases else PHASE_ORDER
        # Website-only retry: publish_website must run even when previously
        # COMPLETED (explicit owner retry) — GitHub phases are untouched.
        website_only_retry = (
            "publish_website" in wanted and "publish_github" not in wanted)

        # Per-workflow in-process lock: a double-click or concurrent caller
        # can never run two pipelines for the same release at once.
        lock = _acquire_pipeline_lock(workflow_id)
        try:
            return self._run_locked(
                rec, wanted=wanted, website_only_retry=website_only_retry,
                cfg=cfg, plan=plan, approval_record=approval_record,
                record=record, candidate=candidate, artifacts=artifacts or [])
        finally:
            lock.release()

    def _run_locked(self, rec: PipelineRecord, *, wanted, website_only_retry,
                    cfg, plan, approval_record, record, candidate,
                    artifacts) -> PipelineRecord:
        self._save(rec)
        self._journal(rec, "run", "started",
                      f"phases={','.join(wanted)}")

        try:
            for phase in wanted:
                # Idempotent resume: completed phases are never repeated —
                # EXCEPT an explicit website-only retry, which always runs.
                if not website_only_retry \
                        and rec.phase(phase).state == PhaseState.COMPLETED:
                    continue
                getattr(self, f"_phase_{phase}")(
                    rec, cfg=cfg, plan=plan, approval_record=approval_record,
                    record=record, candidate=candidate,
                    artifacts=artifacts or [])
                self._save(rec)
        except PipelineError as exc:
            if rec.state != PipelineState.GITHUB_DONE_WEBSITE_FAILED:
                rec.state = PipelineState.FAILED
            rec.last_error = str(exc)
            self._save(rec)
            self._journal(rec, "run", "failed", str(exc),
                          issues=exc.issues[:8])
            raise
        except Exception as exc:
            if rec.state != PipelineState.GITHUB_DONE_WEBSITE_FAILED:
                rec.state = PipelineState.FAILED
            rec.last_error = f"{exc.__class__.__name__}: {exc}"
            self._save(rec)
            self._journal(rec, "run", "failed", rec.last_error)
            raise PipelineError(rec.last_error) from exc

        self._journal(rec, "run", "finished", f"state={rec.state}")
        return rec

    # --------------------------------------------------------- phases ----
    def _phase_prepare(self, rec: PipelineRecord, *, cfg: ReleaseConfig,
                       plan: PublicationPlan, approval_record, record,
                       candidate, artifacts: list[dict]) -> None:
        rec.set_phase("prepare", PhaseState.RUNNING)
        self._save(rec)
        issues: list[str] = []

        # version consistency
        vpath = self._repo / "version.json"
        if vpath.is_file():
            try:
                v = str(json.loads(vpath.read_text(encoding="utf-8"))["version"])
                if v != rec.version:
                    issues.append(f"version.json {v} != release {rec.version}")
            except Exception:
                issues.append("version.json unreadable")
        else:
            issues.append("version.json missing")

        # broadcasts.json test-data guard
        bpath = self._repo / "broadcasts.json"
        if bpath.is_file():
            try:
                text = bpath.read_text(encoding="utf-8", errors="replace")
                if "HI WORLD" in text:
                    issues.append("broadcasts.json contains test broadcasts")
            except OSError:
                issues.append("broadcasts.json unreadable")

        # artifacts exist + hash
        for art in artifacts:
            name = str(art.get("filename", "?"))
            path = art.get("path") or ""
            p = Path(path) if path else None
            if p is None or not p.is_file():
                issues.append(f"artifact missing: {name}")
                continue
            sha = str(art.get("sha256", ""))
            if sha:
                try:
                    if sha256_file(p) != sha:
                        issues.append(f"artifact hash mismatch: {name}")
                except OSError:
                    issues.append(f"artifact unreadable: {name}")

        # release notes EN+NL
        for note in ("RELEASE_NOTES.md", "RELEASE_NOTES_NL.md"):
            if not (self._repo / note).is_file():
                issues.append(f"missing {note}")

        # signing key present (never read contents here — only existence)
        key_path = cfg.resolved_signing_key_path
        if not key_path.is_file():
            issues.append(f"signing key not found: {key_path}")

        if issues:
            rec.set_phase("prepare", PhaseState.FAILED,
                          "; ".join(issues[:6]))
            self._journal(rec, "prepare", "blocked", "; ".join(issues[:6]))
            raise PipelineError("prepare checks failed", issues)

        rec.set_phase("prepare", PhaseState.COMPLETED,
                      f"{len(artifacts)} artifacts verified")
        self._journal(rec, "prepare", "completed",
                      f"{len(artifacts)} artifacts verified")

    def _phase_validate(self, rec: PipelineRecord, *, cfg, plan,
                        approval_record, record, candidate, artifacts) -> None:
        rec.set_phase("validate", PhaseState.RUNNING)
        self._save(rec)
        issues: list[str] = []
        if plan.readiness is not PlanReadiness.APPROVED_FOR_FUTURE_REVIEW:
            issues.append(f"plan readiness {plan.readiness.value}")
        if approval_record is None:
            issues.append("no approval record")
        # Fresh candidate rebuild, gate re-evaluation and approval
        # re-validation all happen inside run_preflight during
        # publish_github — nothing stored is trusted there either.
        if issues:
            rec.set_phase("validate", PhaseState.FAILED, "; ".join(issues))
            self._journal(rec, "validate", "blocked", "; ".join(issues))
            raise PipelineError("validation failed", issues)
        rec.set_phase("validate", PhaseState.COMPLETED,
                      "plan+approval valid")
        self._journal(rec, "validate", "completed", "plan+approval valid")

    def _phase_publish_github(self, rec: PipelineRecord, *, cfg, plan,
                              approval_record, record, candidate,
                              artifacts) -> None:
        rec.set_phase("publish_github", PhaseState.RUNNING)
        self._save(rec)

        # credential — required for ANY remote call
        if self._credentials is None:
            rec.set_phase("publish_github", PhaseState.FAILED,
                          "no credential provider configured")
            raise PipelineError("no GitHub credential provider configured")
        grant = None
        for scope_name in ("UPLOAD_ASSETS", "PUBLISH_RELEASE", "MANIFEST_WRITE"):
            from core.release_credentials import CredentialScope
            scope = getattr(CredentialScope, scope_name)
            g = self._credentials.acquire(scope)
            if g is None:
                rec.set_phase("publish_github", PhaseState.FAILED,
                              f"missing credential scope {scope.value}")
                self._journal(rec, "publish_github", "blocked",
                              f"missing scope {scope.value}")
                raise PipelineError(
                    f"GitHub write credential unavailable "
                    f"(missing scope {scope.value}) — configure "
                    f"MARWANAOS_GITHUB_TOKEN or Git Credential Manager")
            if grant is None:
                grant = g
        token = grant.use()

        # live adapter — capability minted HERE, only after owner confirm
        import secrets
        cap_token = secrets.token_hex(24)
        capability = LiveCapability(cap_token)
        adapter = self._api_factory(
            plan.repository, capability=capability, token=cap_token,
            authorize_live=lambda: True)

        git = self._git_factory(self._repo)
        tag = f"v{rec.version}"

        # idempotency: a published release for this tag already exists?
        try:
            existing = adapter.inspect_release_by_tag(tag)
        except PublicationClientError as exc:
            rec.set_phase("publish_github", PhaseState.FAILED,
                          f"release lookup failed: {exc}")
            raise PipelineError(f"cannot inspect remote release: {exc}") from exc

        if existing and existing.get("published") and not existing.get("draft"):
            # verify expected assets are present — never duplicate
            expected = {str(a.get("filename"))
                        for a in getattr(plan, "app_packages", [])}
            for inst in (getattr(plan, "installers", None) or []):
                expected.add(str(inst.get("filename")))
            remote_names = {str(a.get("name"))
                            for a in existing.get("assets", [])}
            if expected.issubset(remote_names):
                rec.set_phase("publish_github", PhaseState.COMPLETED,
                              f"release {tag} already published — verified",
                              release_id=existing.get("release_id"),
                              html_url=existing.get("html_url"))
                self._journal(rec, "publish_github", "skipped-existing",
                              f"{tag} already live with all assets")
                rec.result["github"] = {
                    "release_id": existing.get("release_id"),
                    "html_url": existing.get("html_url"),
                    "reused": True}
                return
            rec.set_phase("publish_github", PhaseState.FAILED,
                          f"release {tag} exists but assets incomplete: "
                          f"{sorted(expected - remote_names)}")
            raise PipelineError(
                f"release {tag} already exists with missing assets — "
                f"manual reconciliation required")

        if existing and existing.get("draft"):
            # A previous execution left a draft behind (crash/timeout).
            # Creating a second draft for the same tag would conflict on
            # GitHub (422) and duplicate state — block honestly instead.
            rec.set_phase(
                "publish_github", PhaseState.FAILED,
                f"draft release {tag} already exists remotely "
                f"(id={existing.get('release_id')}) — reconcile via the "
                f"Recovery section or delete the draft, then re-approve")
            self._journal(rec, "publish_github", "draft-conflict",
                          tag, release_id=existing.get("release_id"))
            raise PipelineError(
                f"draft release {tag} already exists remotely — "
                f"reconcile before retrying (no duplicate created)")

        # ensure the approved source commit exists on the remote
        source_commit = str(getattr(plan, "source_commit", "") or "")
        if source_commit:
            try:
                on_remote = git.remote_has_commit(adapter, source_commit)
            except GitRemoteError as exc:
                rec.set_phase("publish_github", PhaseState.FAILED, str(exc))
                raise PipelineError(str(exc)) from exc
            if not on_remote:
                source_ref = str(getattr(plan, "source_ref", "") or "main")
                try:
                    git.push_commit(source_commit,
                                    f"refs/heads/{source_ref}")
                except GitRemoteError as exc:
                    rec.set_phase("publish_github", PhaseState.FAILED,
                                  f"push failed: {exc}")
                    self._journal(rec, "publish_github", "push-failed",
                                  str(exc))
                    raise PipelineError(
                        f"source commit {source_commit[:12]} not on remote "
                        f"and push failed: {exc}") from exc
                self._journal(rec, "publish_github", "commit-pushed",
                              f"{source_commit[:12]} -> {source_ref}")

        # signer — production Ed25519 key, loaded only now
        signer = None
        key_path = cfg.resolved_signing_key_path
        try:
            private_key = self._signer_loader(key_path)
            signer = _TransactionSigner(private_key)
        except Exception as exc:
            rec.set_phase("publish_github", PhaseState.FAILED,
                          f"signing key unusable: {exc}")
            raise PipelineError(
                f"cannot load signing key {key_path}: {exc}") from exc

        from core.release_execution import new_execution_request
        request = new_execution_request(
            plan, approval_record, mode=ExecutionMode.LIVE,
            live_capability=capability, live_token=cap_token)

        tx = run_execution(
            request, plan, approval_record, record,
            workspace_path=self._ws, adapter=adapter,
            bus=self._bus, signer=signer,
            manifest_url=(f"https://raw.githubusercontent.com/"
                          f"{plan.repository}/main/updater_manifest.json"))

        if tx.state.value != "COMPLETED":
            rec.set_phase("publish_github", PhaseState.FAILED,
                          f"transaction ended {tx.state.value}")
            self._journal(rec, "publish_github", "failed",
                          tx.state.value)
            raise PipelineError(
                f"GitHub publication transaction ended {tx.state.value}")

        rec.set_phase("publish_github", PhaseState.COMPLETED,
                      f"release v{rec.version} published + manifest live",
                      execution_id=tx.execution_id,
                      release_id=tx.remote.get("release_id"))
        self._journal(rec, "publish_github", "completed",
                      tx.execution_id,
                      release_id=tx.remote.get("release_id"))
        rec.result["github"] = {
            "execution_id": tx.execution_id,
            "release_id": tx.remote.get("release_id"),
            "transaction_state": tx.state.value,
        }

    def _phase_publish_website(self, rec: PipelineRecord, *, cfg, plan,
                               approval_record, record, candidate,
                               artifacts) -> None:
        if self._website is None:
            rec.set_phase("publish_website", PhaseState.FAILED,
                          "website deployer not configured")
            raise PipelineError("website deployment not configured")
        rec.set_phase("publish_website", PhaseState.RUNNING)
        self._save(rec)
        self._journal(rec, "publish_website", "started", rec.version)
        result: WebsiteDeployResult = self._website.deploy(rec.version)
        data = result.to_dict()
        if result.ok:
            rec.set_phase("publish_website", PhaseState.COMPLETED,
                          "website deployed and verified live",
                          deploy_detail=data.get("detail", ""),
                          committed=data.get("committed"),
                          pushed=data.get("pushed"),
                          verified=data.get("verified"),
                            commit=data.get("commit", ""),
                            attempts=data.get("attempts", 0))
            journal_extra = {k: v for k, v in data.items() if k != "detail"}
            self._journal(rec, "publish_website", "completed",
                          result.detail or "verified", **journal_extra)
            rec.result["website"] = data
        else:
            rec.set_phase("publish_website", PhaseState.FAILED,
                          result.detail or "deploy failed",
                          deploy_detail=data.get("detail", ""),
                          committed=data.get("committed"),
                          pushed=data.get("pushed"),
                          verified=data.get("verified"))
            journal_extra = {k: v for k, v in data.items() if k != "detail"}
            self._journal(rec, "publish_website", "failed",
                          result.detail, **journal_extra)
            rec.state = PipelineState.GITHUB_DONE_WEBSITE_FAILED
            raise PipelineError(
                f"website deployment failed: {result.detail} "
                f"(GitHub release remains published — retry website only)")

    def _phase_verify(self, rec: PipelineRecord, *, cfg, plan,
                      approval_record, record, candidate, artifacts) -> None:
        rec.set_phase("verify", PhaseState.RUNNING)
        self._save(rec)
        issues: list[str] = []

        # GitHub release public + assets
        gh = rec.result.get("github", {})
        release_id = str(gh.get("release_id", ""))
        if release_id:
            tag_url = (f"https://github.com/{rec.repository}"
                       f"/releases/tag/v{rec.version}")
            status, _body = self._fetch(tag_url, 20.0)
            if status != 200:
                issues.append(f"release page status {status}")

        # updater manifest live + signature valid
        manifest_url = (f"https://raw.githubusercontent.com/{rec.repository}"
                        f"/main/updater_manifest.json")
        status, body = self._fetch(manifest_url, 20.0)
        if status != 200:
            issues.append(f"manifest fetch status {status}")
        else:
            try:
                mdata = json.loads(body)
            except Exception:
                mdata = None
            if mdata is None:
                issues.append("live manifest is not valid JSON")
            else:
                if str(mdata.get("version")) != rec.version:
                    issues.append(
                        f"live manifest version {mdata.get('version')} "
                        f"!= {rec.version}")
                elif not verify_manifest_authenticity(
                        mdata, public_key_hex=self._manifest_pubkey):
                    issues.append("live manifest signature INVALID")

        # website live marker
        web = rec.result.get("website", {})
        if self._website is not None and web.get("verified"):
            pass  # already verified during deploy
        elif self._website is not None:
            issues.append("website verification missing")

        if issues:
            rec.set_phase("verify", PhaseState.FAILED, "; ".join(issues[:6]))
            self._journal(rec, "verify", "failed", "; ".join(issues[:6]))
            raise PipelineError("final verification failed", issues)

        rec.set_phase("verify", PhaseState.COMPLETED,
                      "release verified live")
        rec.state = PipelineState.COMPLETED
        rec.result["completed_at"] = utc_now()
        self._journal(rec, "verify", "completed", "release verified live")
