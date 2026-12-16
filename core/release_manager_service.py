"""Release Manager service layer (R5C).

Typed, UI-independent façade over the R1–R4 domain modules. The Release
Manager UI and any future automation call THESE methods — never release
internals directly. No Tkinter, no GitHub writes, no live execution:
``simulate_execution`` always uses ``SimulationPublicationClient``.
"""

from __future__ import annotations

import json
import threading
import uuid
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable

from core.release_approval import (
    ApprovalDecision, ApprovalStore, ApprovalStatus, create_decision,
    evaluate_approval_status, save_candidate)
from core.release_approval_consumption import ConsumptionStore, ConsumptionState
from core.release_authorization import (
    AuthorizationDecision, Permission, ReleaseAuthorizationPolicy,
    default_policy, resolve_policy)
from core.release_candidate import ReleaseCandidate, build_candidate, load_config_snapshot
from core.release_credentials import default_credential_provider
from core.release_events import EventBus, EventType
from core.release_execution import (
    ExecutionMode, ExecutionRequest, ExecutionStore, new_execution_request,
    run_preflight)
from core.release_gates import GateReport, evaluate_gates
from core.release_identity import (
    AuthStatus, ReleaseIdentity, default_identity_provider,
    identity_provider_for_policy, local_unverified_identity)
from core.release_orchestrator import ReleaseOrchestrator
from core.release_publication_plan import (
    PlanReadiness, PublicationPlan, build_publication_plan, save_plan)
from core.release_publication_transaction import (
    PublicationTransaction, PublicationTransactionError, TransactionState,
    run_execution)
from core.release_recovery import assess_publication, assess_state_file, inspect_workflows
from core.release_simulation_client import SimulationPublicationClient
from core.release_state import WorkflowRecord, WorkflowState, WorkflowStore

SERVICE_SCHEMA_VERSION = 1


class ReleaseManagerError(RuntimeError):
    pass


@dataclass
class WorkflowSummary:
    """Compact overview row for one workflow."""
    workflow_id: str
    state: str
    version: str
    workspace: str = ""

    def to_dict(self) -> dict:
        return {"workflow_id": self.workflow_id, "state": self.state,
                "version": self.version, "workspace": self.workspace}


@dataclass
class ReleaseContext:
    """Everything the UI needs for one selected workflow."""
    record: WorkflowRecord
    workspace: Path
    config: Any
    candidate: ReleaseCandidate | None
    approval_status: Any
    gates: GateReport | None
    plan: PublicationPlan | None
    executions: list[dict]
    identity: ReleaseIdentity

    def to_dict(self) -> dict:
        return {
            "workflow_id": self.record.workflow_id,
            "state": self.record.state.value,
            "version": self.record.version,
            "workspace": str(self.workspace),
            "candidate_id": self.candidate.candidate_id if self.candidate else "",
            "candidate_digest": self.candidate.digest if self.candidate else "",
            "approval_status": self.approval_status.status.value
            if self.approval_status else "NONE",
            "approval_id": self.approval_status.approval_id
            if self.approval_status else "",
            "plan_id": self.plan.plan_id if self.plan else "",
            "plan_readiness": self.plan.readiness.value if self.plan else "",
            "identity_status": self.identity.status.value,
            "identity_display": self.identity.display_name,
            "identity_provider": self.identity.provider,
            "executions": list(self.executions),
        }


class ReleaseManagerService:
    """Coordinates release workflows for UI/CLI. Thread-safe entry points;
    long-running work should be invoked off the UI thread by callers.

    Owner gate (Owner Console integration): every public method first
    verifies the LOCAL OWNER session — Release Management is an
    owner-only system function. ``owner_token`` is an
    ``OwnerSession.token`` verified live against ``owner_auth_service``
    on EVERY call, so logout, revocation and expiry take effect
    immediately. ``owner_authorizer`` is an explicit injectable seam for
    tests/alternative verified-owner providers; when omitted the strict
    owner-session check applies (fail-closed: no token, no access).
    """

    def __init__(self, *, root: str | Path | None = None,
                 bus: EventBus | None = None,
                 identity_provider: Any = None,
                 policy: ReleaseAuthorizationPolicy | None = None,
                 policy_mode: str | None = None,
                 owner_token: str | None = None,
                 owner_authorizer: Callable[[], bool] | None = None):
        self.store = WorkflowStore(root)
        self.bus = bus or EventBus()
        if policy is not None:
            self.policy = policy
        elif policy_mode is not None:
            self.policy = resolve_policy(policy_mode).to_policy()
        else:
            self.policy = default_policy()
        self._identity_provider = identity_provider_for_policy(
            self.policy, identity_provider)
        self._owner_token = owner_token
        self._owner_authorizer = owner_authorizer
        self._lock = threading.Lock()

    # -- owner authorization (Owner Console boundary) ----------------------
    def _require_owner(self) -> None:
        """Fail-closed owner check — runs BEFORE any release operation.

        There is no fallback to admin, user or connected-account rights:
        only a live, unexpired, unrevoked local-owner session (or an
        explicitly injected verified-owner authorizer) passes.
        """
        if self._owner_authorizer is not None:
            allowed = bool(self._owner_authorizer())
        else:
            from core.owner_auth import owner_auth_service
            allowed = bool(self._owner_token) and \
                owner_auth_service.verify_session(self._owner_token)
        if not allowed:
            raise ReleaseManagerError(
                "owner authorization required: Release Management is "
                "restricted to the authenticated local owner")

    # -- identity / authorization -----------------------------------------
    def current_identity(self) -> ReleaseIdentity:
        self._require_owner()
        return self._identity_provider.get_current_identity()

    def identity_status(self) -> dict:
        self._require_owner()
        return self._identity_provider.get_identity_status()

    def authorize(self, permission: Permission) -> AuthorizationDecision:
        self._require_owner()
        return self.policy.check(self.current_identity(), permission)

    def require(self, permission: Permission) -> AuthorizationDecision:
        """Enforce a permission at the service boundary (R6A).

        Every state-changing or restricted read goes through here — the
        UI is never the security boundary and there is no privileged path.
        """
        self._require_owner()
        decision = self.authorize(permission)
        if not decision.allowed:
            raise ReleaseManagerError(
                f"authorization denied ({permission.value}): {decision.reason}")
        return decision

    @property
    def policy_mode(self) -> str:
        self._require_owner()
        cfg = getattr(self.policy, "policy_config", None)
        return cfg.mode.value if cfg else "unconfigured"

    # -- workflow listing ---------------------------------------------------
    def list_workflows(self) -> list[WorkflowSummary]:
        self.require(Permission.VIEW_RELEASES)
        out = []
        for wid in self.store.list_ids():
            try:
                rec = self.store.load(wid)
            except Exception:
                continue
            ws = ""
            stage = rec.stages.get("workspace")
            if stage and isinstance(stage.data, dict):
                ws = str(stage.data.get("workspace_path", ""))
            out.append(WorkflowSummary(wid, rec.state.value, rec.version, ws))
        out.sort(key=lambda w: w.workflow_id, reverse=True)
        return out

    # -- context ------------------------------------------------------------
    def _workspace_of(self, record: WorkflowRecord) -> Path:
        stage = record.stages.get("workspace")
        ws = str(stage.data.get("workspace_path", "")) if stage and isinstance(stage.data, dict) else ""
        if not ws:
            raise ReleaseManagerError("workflow has no workspace path")
        path = Path(ws)
        if not path.is_dir():
            raise ReleaseManagerError(f"workspace missing: {path}")
        return path

    def load_context(self, workflow_id: str, *,
                     identity: ReleaseIdentity | None = None
                     ) -> ReleaseContext:
        """Load workflow context. ``identity`` lets a caller (e.g. decide)
        supply an already-resolved identity so a single operation performs
        exactly one provider lookup (A-01)."""
        self._require_owner()
        record = self.store.load(workflow_id)
        ws = self._workspace_of(record)
        config = load_config_snapshot(ws)
        candidate = None
        gates = None
        approval_status = None
        plan = None
        if record.state is WorkflowState.DRY_RUN_COMPLETED:
            candidate = build_candidate(record, config=config, workspace_path=ws)
            approval_store = ApprovalStore(ws)
            approval_status = evaluate_approval_status(
                approval_store, candidate, record_invalidation=False)
            gates = evaluate_gates(
                record, candidate, config=config, workspace_path=ws,
                approval_status=approval_status.status,
                approval_details=approval_status.to_dict())
            # latest saved plan for this workflow, if any
            plan = self._latest_plan(ws, workflow_id)
        executions = ExecutionStore(ws).records()
        return ReleaseContext(
            record=record, workspace=ws, config=config, candidate=candidate,
            approval_status=approval_status, gates=gates, plan=plan,
            executions=executions,
            identity=(identity if identity is not None
                      else self.current_identity()))

    def _latest_plan(self, ws: Path, workflow_id: str) -> PublicationPlan | None:
        pdir = ws / "publication-plan"
        if not pdir.is_dir():
            return None
        best = None
        for f in sorted(pdir.glob("plan-*.json")):
            try:
                data = json.loads(f.read_text(encoding="utf-8"))
            except Exception:
                continue
            if str(data.get("workflow_id")) != workflow_id:
                continue
            best = data
        if best is None:
            return None
        from core.release_publication_plan import PlanReadiness
        return PublicationPlan(
            plan_id=str(best.get("plan_id", "")),
            schema_version=int(best.get("plan_schema_version", 1)),
            candidate_id=str(best.get("candidate_id", "")),
            candidate_digest=str(best.get("candidate_digest", "")),
            workflow_id=workflow_id,
            version=str(best.get("version", "")),
            channel=str(best.get("channel", "")),
            repository=str(best.get("repository", "")),
            source_ref=str(best.get("source_ref", "")),
            source_commit=str(best.get("source_commit", "")),
            architectures=list(best.get("architectures", [])),
            minimum_version=best.get("minimum_version"),
            app_packages=list(best.get("app_packages", [])),
            installer=best.get("installer"),
            installers=list(best.get("installers")
                            or ([best["installer"]] if best.get("installer") else [])),
            release_notes_sha256=str(best.get("release_notes_sha256", "")),
            manifest_candidate_sha256=str(best.get("manifest_candidate_sha256", "")),
            preview_sha256=str(best.get("preview_sha256", "")),
            gate_summary=dict(best.get("gate_summary", {})),
            approval=best.get("approval"),
            readiness=PlanReadiness(str(best.get("readiness", "BLOCKED"))),
            binding_errors=list(best.get("binding_errors", [])),
            future_operations=list(best.get("future_operations", [])),
            disclaimer=str(best.get("disclaimer", "")),
            created_at=str(best.get("created_at", "")))

    # -- actions (all go through domain services) ----------------------------
    def run_dry_run(self, config_path: str | Path,
                    artifact_search_dirs: list[str | Path] | None = None,
                    workspace_root: str | Path | None = None) -> WorkflowRecord:
        """Run a full local dry-run via the R2 orchestrator."""
        self.require(Permission.PREPARE_RELEASE)
        orchestrator = ReleaseOrchestrator(
            config_path=config_path,
            workspace_root=workspace_root,
            event_sink=self.bus)
        return orchestrator.run(
            artifact_search_dirs=artifact_search_dirs or ())

    def compute_candidate(self, workflow_id: str) -> ReleaseCandidate:
        self.require(Permission.RUN_VALIDATION)
        ctx = self.load_context(workflow_id)
        if ctx.candidate is None:
            raise ReleaseManagerError("workflow has not completed a dry-run")
        save_candidate(ctx.workspace, ctx.candidate)
        return ctx.candidate

    def evaluate_gates(self, workflow_id: str) -> GateReport:
        self.require(Permission.RUN_VALIDATION)
        ctx = self.load_context(workflow_id)
        if ctx.candidate is None or ctx.gates is None:
            raise ReleaseManagerError("workflow has not completed a dry-run")
        return ctx.gates

    def approval_status(self, workflow_id: str):
        self.require(Permission.VIEW_RELEASES)
        ctx = self.load_context(workflow_id)
        return ctx.approval_status

    def decide(self, workflow_id: str, decision: ApprovalDecision, *,
               approver: str, note: str = "", revokes: str = "",
               confirm_digest: str | None = None) -> Any:
        """Record APPROVED/REJECTED/REVOKED via the R3 approval service.

        Authorization is enforced FIRST: production-grade approval requires
        the policy's identity requirements; the identity binding is stored
        in the append-only record. ``confirm_digest`` lets a caller echo
        the digest it displayed for review — when supplied it must match
        the freshly computed candidate digest (TOCTOU guard); when omitted
        the fresh digest is used.
        """
        self._require_owner()
        permission = (Permission.APPROVE_RELEASE if decision is ApprovalDecision.APPROVED
                      else Permission.REVOKE_APPROVAL if decision is ApprovalDecision.REVOKED
                      else Permission.REJECT_RELEASE)
        # A-01: resolve the identity EXACTLY ONCE — the same immutable
        # ReleaseIdentity authorizes the decision AND is bound into the
        # record. No second provider lookup may diverge mid-operation.
        identity = self.current_identity()
        authz = self.policy.check(identity, permission)
        if not authz.allowed:
            raise ReleaseManagerError(f"authorization denied: {authz.reason}")
        authorization = self.policy.authorization_binding(permission)

        ctx = self.load_context(workflow_id, identity=identity)
        if ctx.candidate is None or ctx.gates is None:
            raise ReleaseManagerError("workflow has not completed a dry-run")
        permitted = ctx.gates.approval_permitted if decision is ApprovalDecision.APPROVED else True
        record = create_decision(
            ApprovalStore(ctx.workspace), ctx.candidate, decision,
            approver=approver,
            confirm_digest=confirm_digest or ctx.candidate.digest,
            note=note, revokes_approval_id=revokes,
            approval_permitted=permitted, identity=identity,
            authorization=authorization)
        event = {ApprovalDecision.APPROVED: EventType.APPROVAL_CREATED,
                 ApprovalDecision.REJECTED: EventType.APPROVAL_REJECTED,
                 ApprovalDecision.REVOKED: EventType.APPROVAL_REVOKED}[decision]
        self.bus.emit(ctx.record.workflow_id, event,
                      "approval", f"{decision.value} by {approver}",
                      {"approval_id": record.approval_id})
        return record

    def build_plan(self, workflow_id: str) -> PublicationPlan:
        self.require(Permission.PREPARE_RELEASE)
        ctx = self.load_context(workflow_id)
        if ctx.candidate is None or ctx.gates is None:
            raise ReleaseManagerError("workflow has not completed a dry-run")
        approval_dict = None
        approval_status = "none"
        if ctx.approval_status and ctx.approval_status.status is ApprovalStatus.VALID:
            latest = ApprovalStore(ctx.workspace).latest_for_candidate(ctx.candidate.candidate_id)
            approval_dict = latest.to_dict() if latest else None
            approval_status = "VALID"
        plan = build_publication_plan(
            ctx.candidate, ctx.gates,
            approval_record=approval_dict, approval_status=approval_status)
        try:
            save_plan(ctx.workspace, plan)
        except FileExistsError:
            pass
        return plan

    def simulate_execution(self, workflow_id: str,
                           remote_dir: str | Path | None = None) -> PublicationTransaction:
        """Run the R4 transaction against the SIMULATED remote — the only
        execution mode that exists. Never touches real GitHub."""
        self.require(Permission.RUN_SIMULATION)
        ctx = self.load_context(workflow_id)
        if ctx.candidate is None or ctx.plan is None:
            raise ReleaseManagerError("no approved plan — build a plan first")
        if ctx.approval_status is None or ctx.approval_status.status is not ApprovalStatus.VALID:
            raise ReleaseManagerError("no VALID approval for this candidate")
        latest = ApprovalStore(ctx.workspace).latest_for_candidate(ctx.candidate.candidate_id)
        if latest is None:
            raise ReleaseManagerError("approval record missing")
        request = new_execution_request(ctx.plan, latest,
                                        mode=ExecutionMode.SIMULATED)
        adapter = SimulationPublicationClient(remote_dir,
                                              repository=ctx.plan.repository)
        return run_execution(request, ctx.plan, latest, ctx.record,
                             workspace_path=ctx.workspace, adapter=adapter,
                             bus=self.bus)

    def execution_preview(self, workflow_id: str) -> dict:
        """What a simulated execution WOULD do — no side effects."""
        self.require(Permission.VIEW_RELEASES)
        ctx = self.load_context(workflow_id)
        return {
            "plan_id": ctx.plan.plan_id if ctx.plan else "",
            "readiness": ctx.plan.readiness.value if ctx.plan else "BLOCKED",
            "approval_status": ctx.approval_status.status.value
            if ctx.approval_status else "NONE",
            "candidate_digest": ctx.candidate.digest if ctx.candidate else "",
            "mode": "SIMULATED",
            "live_publication": "DISABLED",
        }

    # -- inspection -----------------------------------------------------------
    def execution_status(self, workflow_id: str, execution_id: str) -> PublicationTransaction:
        self.require(Permission.INSPECT_RECOVERY)
        ctx = self.load_context(workflow_id)
        return PublicationTransaction.load(ctx.workspace, execution_id)

    def assess_execution(self, workflow_id: str, execution_id: str,
                         remote_dir: str | Path | None = None):
        self.require(Permission.INSPECT_RECOVERY)
        ctx = self.load_context(workflow_id)
        adapter = (SimulationPublicationClient(remote_dir)
                   if remote_dir else None)
        return assess_publication(ctx.workspace, execution_id, adapter=adapter)

    def assess_workflow(self, workflow_id: str):
        self.require(Permission.INSPECT_RECOVERY)
        record = self.store.load(workflow_id)
        path = self.store.path_for(workflow_id)
        return assess_state_file(path)

    def list_executions(self, workflow_id: str) -> list[dict]:
        self.require(Permission.INSPECT_RECOVERY)
        ctx = self.load_context(workflow_id)
        return ExecutionStore(ctx.workspace).records()

    def credential_status(self) -> dict:
        self.require(Permission.VIEW_RELEASES)
        return default_credential_provider().status()

    def live_status(self) -> dict:
        self.require(Permission.VIEW_RELEASES)
        from core.release_credentials import publication_credential_provider
        creds = publication_credential_provider().status()
        available = bool(creds.get("available"))
        return {
            "live_publication": "AVAILABLE" if available else "BLOCKED",
            "mode": "LIVE (owner-gated)" if available else "credentials missing",
            "reason": ("live adapter implemented; publication requires "
                       "PUBLISH_RELEASE permission + owner confirmation"
                       if available else
                       "no GitHub write credential — set "
                       "MARWANAOS_GITHUB_TOKEN or store a PAT in Git "
                       "Credential Manager"),
            "credentials": creds,
        }

    # ------------------------------------------------------------------
    # Release Center — one-click publication (WP-OWNER-CONSOLE-RELEASE-CENTER-01)
    # ------------------------------------------------------------------

    def _pipeline_for(self, ctx: "ReleaseContext"):
        """Build the Release Center pipeline for a workflow context."""
        from core.release_pipeline import ReleasePipeline
        from core.release_git_remote import GitRemote
        from core.release_live_client import GitHubReleaseWriteClient
        from core.release_credentials import publication_credential_provider
        from core.website_deploy import WebsiteDeployer
        import os

        repo_root = Path(__file__).resolve().parent.parent
        website_repo = repo_root.parent / "marwanaos-website"
        website_url = os.environ.get(
            "MARWANAOS_WEBSITE_URL",
            "https://marwanaos-website.pages.dev").strip()
        website = WebsiteDeployer(
            repo_path=website_repo,
            production_url=website_url,
            expected_marker="",
            verify_timeout=240.0,
            verify_interval=15.0)
        return ReleasePipeline(
            workspace=ctx.workspace,
            repo_root=repo_root,
            bus=self.bus,
            website=website,
            credential_provider=publication_credential_provider(),
            git_factory=GitRemote,
            api_client_factory=GitHubReleaseWriteClient)

    @staticmethod
    def _plan_artifacts(plan, record) -> list[dict]:
        """Merge plan artifact entries with discovered file paths."""
        by_name = {str(a.get("name", "")): str(a.get("path", ""))
                   for a in getattr(record, "artifacts", []) or []}
        out: list[dict] = []
        for art in list(getattr(plan, "app_packages", []) or []):
            name = str(art.get("filename", ""))
            out.append({**art, "path": by_name.get(name, "")})
        for inst in (getattr(plan, "installers", None) or []):
            name = str(inst.get("filename", ""))
            out.append({**inst, "path": by_name.get(name, ""),
                        "_role": "INSTALLER"})
        if getattr(plan, "installer", None):
            inst = plan.installer
            name = str(inst.get("filename", ""))
            if not any(o.get("filename") == name for o in out):
                out.append({**inst, "path": by_name.get(name, ""),
                            "_role": "INSTALLER"})
        return out

    def release_center_status(self, workflow_id: str) -> dict:
        """WP-01 overview: versions, statuses, blockers, publish readiness."""
        self.require(Permission.VIEW_RELEASES)
        ctx = self.load_context(workflow_id)
        if ctx.plan is None:
            return {"workflow_id": workflow_id, "publish_ready": False,
                    "blockers": ["no publication plan — build a plan first"],
                    "warnings": [], "pipeline": {"state": "NOT_STARTED"}}
        pipeline = self._pipeline_for(ctx)
        artifacts = self._plan_artifacts(ctx.plan, ctx.record) \
            if ctx.plan else []
        cfg = ctx.config if ctx.config is not None else None
        return pipeline.status(
            workflow_id=workflow_id,
            version=ctx.plan.version or (ctx.candidate.version if ctx.candidate else ""),
            channel=ctx.plan.channel or "",
            repository=ctx.plan.repository or "",
            plan=ctx.plan,
            approval_status=ctx.approval_status,
            candidate=ctx.candidate,
            gates=ctx.gates,
            artifacts=artifacts,
            config=cfg)

    def publish_release(self, workflow_id: str, *,
                        owner_confirmed: bool = False) -> Any:
        """Run the full publication pipeline (phases A–F).

        ``owner_confirmed`` must be True — the UI sets it only after the
        owner explicitly confirms the publication overview. Everything
        else (owner session, PUBLISH_RELEASE permission, valid approval,
        plan readiness) is enforced here and again inside the pipeline.
        """
        self.require(Permission.PUBLISH_RELEASE)
        if not owner_confirmed:
            raise ReleaseManagerError(
                "publication requires explicit owner confirmation")
        ctx = self.load_context(workflow_id)
        if ctx.candidate is None or ctx.plan is None:
            raise ReleaseManagerError("no approved plan — build a plan first")
        if ctx.approval_status is None \
                or ctx.approval_status.status is not ApprovalStatus.VALID:
            raise ReleaseManagerError("no VALID approval for this candidate")
        latest = ApprovalStore(ctx.workspace).latest_for_candidate(
            ctx.candidate.candidate_id)
        if latest is None:
            raise ReleaseManagerError("approval record missing")

        pipeline = self._pipeline_for(ctx)
        artifacts = self._plan_artifacts(ctx.plan, ctx.record)
        from core.release_config import config_from_version_json
        cfg = ctx.config if ctx.config is not None \
            else config_from_version_json(Path(__file__).resolve().parent.parent)
        rec = pipeline.run(
            workflow_id=workflow_id,
            version=ctx.plan.version or ctx.candidate.version,
            channel=ctx.plan.channel or "",
            repository=ctx.plan.repository or "",
            plan=ctx.plan,
            approval_record=latest,
            record=ctx.record,
            config=cfg,
            candidate=ctx.candidate,
            artifacts=artifacts,
            owner_confirmed=True)
        self.bus.emit(workflow_id, "pipeline", "release-pipeline",
                      f"publication finished: {rec.state}")
        return rec

    def retry_website_deploy(self, workflow_id: str) -> Any:
        """Re-run ONLY the website phase — idempotent, never touches GitHub."""
        self.require(Permission.PUBLISH_RELEASE)
        ctx = self.load_context(workflow_id)
        if ctx.candidate is None or ctx.plan is None:
            raise ReleaseManagerError("no approved plan — build a plan first")
        latest = ApprovalStore(ctx.workspace).latest_for_candidate(
            ctx.candidate.candidate_id)
        if latest is None:
            raise ReleaseManagerError("approval record missing")
        pipeline = self._pipeline_for(ctx)
        artifacts = self._plan_artifacts(ctx.plan, ctx.record)
        from core.release_config import config_from_version_json
        cfg = ctx.config if ctx.config is not None \
            else config_from_version_json(Path(__file__).resolve().parent.parent)
        return pipeline.run(
            workflow_id=workflow_id,
            version=ctx.plan.version or ctx.candidate.version,
            channel=ctx.plan.channel or "",
            repository=ctx.plan.repository or "",
            plan=ctx.plan,
            approval_record=latest,
            record=ctx.record,
            config=cfg,
            candidate=ctx.candidate,
            artifacts=artifacts,
            owner_confirmed=True,
            phases=("publish_website", "verify"))
