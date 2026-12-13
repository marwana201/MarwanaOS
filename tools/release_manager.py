"""MarwanaOS Release Manager CLI — Phase R2+R3 (local only, dry-run/approval).

Commands:
    dry-run           Execute a full local release dry-run (validate -> preview).
    validate          Validate a release-config file only.
    inspect           Assess one persisted workflow state file.
    recover           Assess all persisted workflows under a store root.
    candidate         Compute + persist the immutable candidate identity.
    integrity         Run all R3 integrity gates fresh; write gate report.
    approve           Record an APPROVED decision bound to the candidate digest.
    reject            Record a REJECTED decision.
    revoke            Revoke a previous approval by approval_id.
    approval-status   Recompute whether the approval still binds to the candidate.
    publication-plan  Build the passive publication plan (never executable).

There is intentionally NO publish/upload/release/deploy/execute command —
R3 cannot publish anything; approval is not publication permission.

Exit codes:
    0  success (dry-run completed, inspection clean, approval valid,
       or plan needs/has approval)
    1  usage / I/O error
    2  workflow BLOCKED, gates failed, or approval refused
    3  workflow FAILED (unexpected error)
    4  workflow CANCELLED
    5  recovery/inspection problem (corrupt or missing state)
"""

import argparse
import sys
import uuid
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from core.release_approval import (
    ApprovalDecision,
    ApprovalError,
    ApprovalStatus,
    ApprovalStore,
    evaluate_approval_status,
    save_candidate,
)
from core.release_candidate import ReleaseCandidate, build_candidate
from core.release_config import ReleaseConfig
from core.release_events import EventBus, EventType, ReleaseEvent
from core.release_gates import GateName, evaluate_gates
from core.release_orchestrator import ReleaseOrchestrator
from core.release_authorization import Permission
from core.release_manager_service import (
    ReleaseManagerError, ReleaseManagerService)
from core.release_publication_plan import PlanReadiness, build_publication_plan, save_plan
from core.release_recovery import AssessmentVerdict, assess_state_file, inspect_workflows
from core.release_state import TERMINAL_STATES, WorkflowState, WorkflowStore, atomic_write_json


class PrintSink:
    """CLI event sink — prints structured events to stdout."""

    def emit(self, event: ReleaseEvent) -> None:
        marker = {
            "WORKFLOW_STARTED": "==",
            "STAGE_STARTED": "  >",
            "STAGE_COMPLETED": "  +",
            "VALIDATION_WARNING": "  !",
            "VALIDATION_FAILED": "  x",
            "WORKFLOW_BLOCKED": "BLOCKED",
            "WORKFLOW_FAILED": "FAILED",
            "WORKFLOW_CANCELLED": "CANCELLED",
            "PREVIEW_READY": "PREVIEW",
            "DRY_RUN_COMPLETED": "DONE",
            "STATE_CHANGED": "  .",
        }.get(event.type.value, "  -")
        print(f"[{event.timestamp[11:19]}] {marker:8} [{event.stage}] {event.message}")


def _exit_for_state(state: WorkflowState) -> int:
    if state is WorkflowState.DRY_RUN_COMPLETED:
        return 0
    if state is WorkflowState.BLOCKED:
        return 2
    if state is WorkflowState.FAILED:
        return 3
    if state is WorkflowState.CANCELLED:
        return 4
    return 1


def _owner_token(args) -> str | None:
    """Authenticate the LOCAL OWNER for this CLI invocation.

    Release Management is owner-only (Owner Console integration): the CLI
    performs the same owner_auth_service.authenticate() the console gate
    uses — handle + passphrase — and hands the resulting session token to
    the service, which re-verifies it on every call. Credentials come from
    ``--owner-handle`` + ``MARWANAOS_OWNER_PASSPHRASE`` env, or an
    interactive getpass prompt on a TTY. No token → every service call is
    refused (fail-closed); there is no admin/user fallback.
    """
    import getpass
    import os
    from core.owner_auth import owner_auth_service
    handle = (getattr(args, "owner_handle", None)
              or os.environ.get("MARWANAOS_OWNER_HANDLE") or "").strip()
    secret = os.environ.get("MARWANAOS_OWNER_PASSPHRASE") or ""
    # Interactive prompt only on a real terminal: on Windows isatty() also
    # reports True for NUL/DEVNULL, so require BOTH stdin and stdout to be
    # TTYs — piped/subprocess callers (tests, CI, scripts) must supply the
    # passphrase via MARWANAOS_OWNER_PASSPHRASE instead of blocking forever.
    if (not secret and sys.stdin.isatty() and sys.stdout.isatty()):
        secret = getpass.getpass("Owner passphrase: ")
    if not handle or not secret:
        return None
    session, _msg = owner_auth_service.authenticate(handle, secret)
    return session.token if session else None


def _policy_service(args, bus=None) -> ReleaseManagerService:
    """Service bound to the CLI's policy mode — same boundary as the UI."""
    return ReleaseManagerService(
        root=getattr(args, "root", None),
        bus=bus or EventBus([PrintSink()]),
        policy_mode=getattr(args, "policy_mode", None),
        owner_token=_owner_token(args))


def _check_perm(args, permission: Permission, bus=None) -> int | None:
    """Enforce the shared authorization policy at the CLI boundary (R6A).

    Returns an exit code when denied, None when allowed. The CLI never
    gets a privileged path — every command checks the same policy the
    service and UI enforce.
    """
    try:
        _policy_service(args, bus).require(permission)
    except ReleaseManagerError as exc:
        print(f"REFUSED: {exc}", file=sys.stderr)
        return 2
    return None


def cmd_dry_run(args) -> int:
    denied = _check_perm(args, Permission.PREPARE_RELEASE)
    if denied is not None:
        return denied
    orchestrator = ReleaseOrchestrator(
        config_path=args.config,
        workspace_root=args.workspace_root,
        github_client=None,  # R2 is local-only; remote inspection is opt-in read-only
        event_sink=PrintSink(),
    )
    try:
        record = orchestrator.run(
            artifact_search_dirs=args.artifacts_dir or (),
            build_dir=args.build_dir,
            remote_inspection=args.remote,
        )
    except Exception as exc:
        print(f"ERROR: dry-run could not start: {exc}", file=sys.stderr)
        return 1

    print()
    print("=" * 60)
    print(f"Workflow : {record.workflow_id}")
    print(f"Version  : {record.version or '?'} ({record.channel})")
    print(f"State    : {record.state.value}")
    print(f"Preview  : {record.preview_path or '(none)'}")
    if record.blocking_issues:
        print(f"Blocking : {len(record.blocking_issues)} issue(s)")
        for issue in record.blocking_issues[:10]:
            print(f"  - {issue}")
    if record.warnings:
        print(f"Warnings : {len(record.warnings)}")
    print()
    if record.state is WorkflowState.DRY_RUN_COMPLETED:
        print("DRY-RUN ONLY — NOTHING HAS BEEN PUBLISHED.")
        print("A future approved phase may publish; R2 cannot.")
        return 0
    print(f"Workflow ended in {record.state.value} — see state file for diagnostics.")
    return _exit_for_state(record.state)


def cmd_validate(args) -> int:
    denied = _check_perm(args, Permission.VIEW_RELEASES)
    if denied is not None:
        return denied
    path = Path(args.config)
    if not path.is_file():
        print(f"ERROR: config not found: {path}", file=sys.stderr)
        return 1
    try:
        config = ReleaseConfig.load(path)
    except Exception as exc:
        print(f"ERROR: cannot parse config: {exc}", file=sys.stderr)
        return 1
    issues = config.validate()
    errors = [i for i in issues if i.severity == "error"]
    warnings = [i for i in issues if i.severity == "warning"]
    for issue in warnings:
        print(f"  [WARN] {issue}")
    for issue in errors:
        print(f"  [ERR ] {issue}")
    if errors:
        print(f"CONFIG INVALID ({len(errors)} error(s))")
        return 2
    print(f"CONFIG VALID{f' ({len(warnings)} warning(s))' if warnings else ''}")
    return 0


def cmd_inspect(args) -> int:
    denied = _check_perm(args, Permission.INSPECT_RECOVERY)
    if denied is not None:
        return denied
    state_file = args.state
    if not state_file and args.workflow_id:
        store = WorkflowStore(args.root)
        candidate = store.path_for(args.workflow_id)
        state_file = str(candidate) if candidate.is_file() else None
    if not state_file:
        print("ERROR: provide --state <path> or --workflow-id <id> [--root <dir>]", file=sys.stderr)
        return 1
    assessment = assess_state_file(state_file)
    print(f"Workflow : {assessment.workflow_id}")
    print(f"State    : {assessment.state or '(unreadable)'}")
    print(f"Verdict  : {assessment.verdict.value}")
    print(f"Advice   : {assessment.recommendation}")
    for issue in assessment.issues:
        print(f"  - {issue}")
    stale = [a for a in assessment.artifact_checks if a.hash_state == "stale"]
    missing = [a for a in assessment.artifact_checks if a.hash_state == "missing"]
    if stale:
        print(f"Stale artifacts: {len(stale)} (changed since validation)")
    if missing:
        print(f"Missing artifacts: {len(missing)}")
    return 0 if assessment.verdict not in {AssessmentVerdict.CORRUPT, AssessmentVerdict.MISSING} else 5


# ---------------------------------------------------------------------------
# R3 helpers — load workflow context, build candidate, run gates
# ---------------------------------------------------------------------------

def _r3_context(args):
    """Load record + workspace + config snapshot + fresh candidate.

    Returns (record, workspace_path, config, candidate, approval_store, bus)
    or raises SystemExit-style exception handled by caller.
    """
    store = WorkflowStore(args.root)
    record = store.load(args.workflow_id)
    ws_str = ""
    stage = record.stages.get("workspace")
    if stage and isinstance(stage.data, dict):
        ws_str = str(stage.data.get("workspace_path", ""))
    if not ws_str:
        raise ValueError("workflow has no workspace path recorded")
    from pathlib import Path as _P
    ws = _P(ws_str)
    if not ws.is_dir():
        raise ValueError(f"workspace missing: {ws}")

    from core.release_candidate import load_config_snapshot
    config = load_config_snapshot(ws)

    candidate = build_candidate(record, config=config, workspace_path=ws)
    approval_store = ApprovalStore(ws)
    bus = EventBus([PrintSink()])
    return record, ws, config, candidate, approval_store, bus


def _emit_r3(bus, event_type: EventType, stage: str, message: str, **meta):
    bus.emit("r3-cli", event_type, stage, message, meta or None)


def cmd_candidate(args) -> int:
    denied = _check_perm(args, Permission.RUN_VALIDATION)
    if denied is not None:
        return denied
    try:
        record, ws, config, candidate, _, bus = _r3_context(args)
    except Exception as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1
    _emit_r3(bus, EventType.CANDIDATE_CREATED, "candidate",
             f"Candidate {candidate.candidate_id} computed")
    path = save_candidate(ws, candidate)
    print(f"Candidate : {candidate.candidate_id}")
    print(f"Digest    : {candidate.digest}")
    print(f"Version   : {candidate.version} ({candidate.payload.get('channel', '?')})")
    print(f"Workflow  : {candidate.workflow_id}")
    print(f"Saved     : {path}")
    print()
    print("APPROVAL NOTE: this digest binds the exact reviewed inputs.")
    print("Any change to version, source, artifacts, notes, manifest or")
    print("preview produces a different digest and invalidates approval.")
    return 0


def cmd_integrity(args) -> int:
    denied = _check_perm(args, Permission.RUN_VALIDATION)
    if denied is not None:
        return denied
    try:
        record, ws, config, candidate, _, bus = _r3_context(args)
    except Exception as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1
    _emit_r3(bus, EventType.INTEGRITY_CHECK_STARTED, "integrity",
             f"Running {len(GateName)} integrity gates")
    report = evaluate_gates(record, candidate, config=config,
                            workspace_path=ws)
    out = ws / "integrity" / "gate-report.json"
    atomic_write_json(out, report.to_dict())
    for r in report.results:
        marker = {"PASS": "PASS", "WARNING": "WARN", "FAIL": "FAIL",
                  "STALE": "STALE", "SKIPPED": "SKIP"}[r.status]
        print(f"  [{marker:5}] {r.gate.value:28} {r.message}")
    print()
    print(f"Candidate : {candidate.candidate_id}")
    print(f"Digest    : {candidate.digest}")
    print(f"Gates     : {'ALL PASS' if report.ok else 'BLOCKING ISSUES PRESENT'}")
    print(f"Approval permitted: {'YES' if report.approval_permitted else 'NO'}")
    print(f"Report    : {out}")
    _emit_r3(bus,
             EventType.INTEGRITY_CHECK_COMPLETED if report.ok else EventType.INTEGRITY_CHECK_FAILED,
             "integrity", f"gate evaluation {'passed' if report.ok else 'failed'}")
    return 0 if report.approval_permitted else 2


def _approval_common(args) -> tuple:
    record, ws, config, candidate, store, bus = _r3_context(args)
    return record, ws, config, candidate, store, bus


def _run_decision(args, bus, decision: ApprovalDecision, **kwargs):
    """Record a decision through the R5/R6 service boundary.

    Every approve/reject/revoke goes through ``ReleaseManagerService.decide``
    so the authorization policy and typed identity binding apply identically
    to the UI and the CLI — there is no privileged CLI path (R6 F-01).
    Returns ``(record, exit_code)``; ``record`` is None on refusal/error.
    """
    service = _policy_service(args, bus)
    ident = service.identity_status()
    print(f"  Identity   : {ident.get('display_name') or '-'} "
          f"[{ident.get('provider')} / {ident.get('status')}]")
    try:
        record = service.decide(
            args.workflow_id, decision, approver=args.approver,
            confirm_digest=args.confirm_digest, **kwargs)
    except ApprovalError as exc:
        print(f"APPROVAL REFUSED: {exc}", file=sys.stderr)
        return None, 2
    except ReleaseManagerError as exc:
        if str(exc).startswith("authorization denied"):
            print(f"APPROVAL REFUSED: {exc}", file=sys.stderr)
            return None, 2
        print(f"ERROR: {exc}", file=sys.stderr)
        return None, 1
    return record, 0


def cmd_approve(args) -> int:
    try:
        record, ws, config, candidate, store, bus = _approval_common(args)
    except Exception as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1

    # Fresh gate evaluation is mandatory before approval.
    _emit_r3(bus, EventType.APPROVAL_REQUESTED, "approval",
             f"Approval requested for {candidate.candidate_id}")
    report = evaluate_gates(record, candidate, config=config, workspace_path=ws)
    atomic_write_json(ws / "integrity" / "gate-report.json", report.to_dict())
    if not report.approval_permitted:
        print("APPROVAL REFUSED — integrity gates do not permit approval:")
        for r in report.results:
            if r.blocking or r.status == "SKIPPED":
                print(f"  [{r.status:5}] {r.gate.value}: {r.message}")
        return 2

    print("Review the exact candidate before approving:")
    print(f"  Version    : {candidate.version} ({candidate.payload.get('channel', '?')})")
    print(f"  Repository : {candidate.payload.get('repository', '?')}")
    print(f"  Source     : {candidate.payload.get('source_ref', '?')} @ "
          f"{str(candidate.payload.get('source_commit', ''))[:12]}")
    print(f"  Candidate  : {candidate.candidate_id}")
    print(f"  Digest     : {candidate.digest}")
    for a in candidate.payload.get("app_packages", []):
        print(f"  ZIP        : {a['filename']}  sha256={a['sha256'][:16]}…")
    inst = candidate.payload.get("installer")
    if inst:
        print(f"  Installer  : {inst['filename']}  sha256={inst['sha256'][:16]}…")
    print(f"  Notes sha  : {str(candidate.payload.get('release_notes_sha256', ''))[:16]}…")
    print(f"  Manifest   : {str(candidate.payload.get('manifest_candidate_sha256', ''))[:16]}…")
    print(f"  Approver   : {args.approver}")

    record_obj, rc = _run_decision(
        args, bus, ApprovalDecision.APPROVED, note=args.note or "")
    if record_obj is None:
        return rc
    print()
    print(f"APPROVED: {record_obj.approval_id}")
    print(f"  candidate : {record_obj.candidate_id}")
    print(f"  digest    : {record_obj.candidate_digest}")
    print("  This approves the LOCAL PLAN only — nothing was published.")
    return 0


def cmd_reject(args) -> int:
    try:
        record, ws, config, candidate, store, bus = _approval_common(args)
    except Exception as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1
    record_obj, rc = _run_decision(
        args, bus, ApprovalDecision.REJECTED, note=args.note or "")
    if record_obj is None:
        return rc
    print(f"REJECTED: {record_obj.approval_id} for {candidate.candidate_id}")
    return 0


def cmd_revoke(args) -> int:
    try:
        record, ws, config, candidate, store, bus = _approval_common(args)
    except Exception as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1
    record_obj, rc = _run_decision(
        args, bus, ApprovalDecision.REVOKED, note=args.note or "",
        revokes=args.revokes)
    if record_obj is None:
        return rc
    print(f"REVOKED: {record_obj.approval_id} (revokes {args.revokes})")
    return 0


def cmd_approval_status(args) -> int:
    denied = _check_perm(args, Permission.VIEW_RELEASES)
    if denied is not None:
        return denied
    try:
        record, ws, config, candidate, store, bus = _approval_common(args)
    except Exception as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1
    status = evaluate_approval_status(store, candidate, record_invalidation=True)
    print(f"Candidate : {candidate.candidate_id}")
    print(f"Digest    : {candidate.digest}")
    print(f"Status    : {status.status.value}")
    if status.detail:
        print(f"Detail    : {status.detail}")
    if status.changed_inputs:
        print(f"Changed inputs ({len(status.changed_inputs)}):")
        for change in status.changed_inputs[:20]:
            print(f"  - {change}")
    if status.status is ApprovalStatus.VALID:
        _emit_r3(bus, EventType.APPROVAL_REVALIDATED, "approval",
                 "approval revalidated against fresh candidate")
        return 0
    if status.status is ApprovalStatus.INVALIDATED:
        _emit_r3(bus, EventType.APPROVAL_INVALIDATED, "approval",
                 "approval invalidated by changed inputs")
    return 2


def cmd_publication_plan(args) -> int:
    denied = _check_perm(args, Permission.PREPARE_RELEASE)
    if denied is not None:
        return denied
    try:
        record, ws, config, candidate, store, bus = _approval_common(args)
    except Exception as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1
    status = evaluate_approval_status(store, candidate, record_invalidation=False)
    approval_dict = None
    if status.status is ApprovalStatus.VALID:
        latest = store.latest_for_candidate(candidate.candidate_id)
        approval_dict = latest.to_dict() if latest else None
    report = evaluate_gates(record, candidate, config=config, workspace_path=ws,
                            approval_status=status.status,
                            approval_details=status.to_dict())
    plan = build_publication_plan(
        candidate, report,
        approval_record=approval_dict,
        approval_status=status.status.value)
    try:
        path = save_plan(ws, plan)
    except FileExistsError:
        # plan ids are unique; a collision is effectively impossible —
        # regenerate once defensively
        plan.plan_id = f"{plan.plan_id}-{uuid.uuid4().hex[:4]}"
        path = save_plan(ws, plan)
    print(f"Plan      : {plan.plan_id}")
    print(f"Candidate : {plan.candidate_id}")
    print(f"Digest    : {plan.candidate_digest}")
    print(f"Readiness : {plan.readiness.value}")
    for err in plan.binding_errors:
        print(f"  BINDING ERROR: {err}")
    print(f"Saved     : {path}")
    print()
    print(plan.disclaimer)
    print("This plan is passive data — it cannot execute anything.")
    _emit_r3(bus,
             EventType.PUBLICATION_PLAN_CREATED if plan.readiness is not PlanReadiness.BLOCKED
             else EventType.PUBLICATION_PLAN_BLOCKED,
             "publication-plan", f"plan {plan.plan_id} readiness={plan.readiness.value}")
    return 0 if plan.readiness is not PlanReadiness.BLOCKED else 2


# ---------------------------------------------------------------------------
# R4 — controlled publication execution (SIMULATED mode only)
# ---------------------------------------------------------------------------

def _load_plan(ws, plan_id: str):
    from core.release_publication_plan import PublicationPlan
    import json as _json
    path = ws / "publication-plan" / f"{plan_id}.json"
    if not path.is_file():
        # fall back: latest plan file
        plans = sorted((ws / "publication-plan").glob("plan-*.json")) \
            if (ws / "publication-plan").is_dir() else []
        if not plans:
            raise ValueError("no publication plan found — run 'publication-plan' first")
        path = plans[-1]
    data = _json.loads(path.read_text(encoding="utf-8"))
    plan = PublicationPlan(
        plan_id=str(data.get("plan_id", path.stem)),
        schema_version=int(data.get("plan_schema_version", 1)),
        candidate_id=str(data.get("candidate_id", "")),
        candidate_digest=str(data.get("candidate_digest", "")),
        workflow_id=str(data.get("workflow_id", "")),
        version=str(data.get("version", "")),
        channel=str(data.get("channel", "")),
        repository=str(data.get("repository", "")),
        source_ref=str(data.get("source_ref", "")),
        source_commit=str(data.get("source_commit", "")),
        architectures=list(data.get("architectures", [])),
        minimum_version=data.get("minimum_version"),
        app_packages=list(data.get("app_packages", [])),
        installer=data.get("installer"),
        installers=list(data.get("installers")
                        or ([data["installer"]] if data.get("installer") else [])),
        release_notes_sha256=str(data.get("release_notes_sha256", "")),
        manifest_candidate_sha256=str(data.get("manifest_candidate_sha256", "")),
        preview_sha256=str(data.get("preview_sha256", "")),
        gate_summary=dict(data.get("gate_summary", {})),
        approval=data.get("approval"),
        readiness=PlanReadiness(str(data.get("readiness", "BLOCKED"))),
        binding_errors=list(data.get("binding_errors", [])),
        future_operations=list(data.get("future_operations", [])),
        disclaimer=str(data.get("disclaimer", "")),
        created_at=str(data.get("created_at", "")),
    )
    return plan


def _r4_context(args):
    """Load workflow + workspace + plan + latest VALID approval."""
    record, ws, config, candidate, approval_store, bus = _r3_context(args)
    plan = _load_plan(ws, getattr(args, "plan_id", "") or "")
    status = evaluate_approval_status(approval_store, candidate,
                                      record_invalidation=False)
    approval_record = None
    if status.status is ApprovalStatus.VALID:
        latest = approval_store.latest_for_candidate(candidate.candidate_id)
        approval_record = latest
    return record, ws, config, candidate, approval_store, bus, plan, approval_record, status


def cmd_execution_preview(args) -> int:
    """Show what a simulated execution WOULD do — no side effects."""
    try:
        from core.release_publication_transaction import STAGE_ORDER
        denied = _check_perm(args, Permission.VIEW_RELEASES)
        if denied is not None:
            return denied
        record, ws, config, candidate, store, bus, plan, approval, status = _r4_context(args)
    except Exception as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1
    print("EXECUTION PREVIEW — SIMULATED MODE ONLY")
    print("=" * 60)
    print(f"Plan      : {plan.plan_id}  (readiness {plan.readiness.value})")
    print(f"Candidate : {plan.candidate_id}")
    print(f"Digest    : {plan.candidate_digest}")
    print(f"Approval  : {approval.approval_id if approval else 'NONE'} "
          f"(status {status.status.value})")
    print(f"Version   : {plan.version}  channel={plan.channel}")
    print(f"Repo      : {plan.repository}")
    print(f"Source    : {plan.source_ref} @ {plan.source_commit[:12]}")
    print(f"Artifacts : {len(plan.app_packages)} package(s)"
          + (f" + {plan.installer.get('filename')}" if plan.installer else ""))
    print()
    print("Operation sequence:")
    for i, stage in enumerate(STAGE_ORDER, 1):
        print(f"  {i}. {stage}")
    print()
    print("SIMULATED — NO GITHUB CHANGES HAVE OCCURRED.")
    print("Run 'execution-simulate' to execute against the simulated remote.")
    return 0 if approval is not None and status.status is ApprovalStatus.VALID else 2


def cmd_execution_simulate(args) -> int:
    """Run the full publication sequence against the SIMULATED remote."""
    denied = _check_perm(args, Permission.RUN_SIMULATION)
    if denied is not None:
        return denied
    try:
        record, ws, config, candidate, store, bus, plan, approval, status = _r4_context(args)
    except Exception as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1
    if approval is None or status.status is not ApprovalStatus.VALID:
        print(f"ERROR: no VALID approval (status={status.status.value}) — "
              "approve the candidate first.", file=sys.stderr)
        return 2
    if plan.readiness is not PlanReadiness.APPROVED_FOR_FUTURE_REVIEW:
        print(f"ERROR: plan readiness {plan.readiness.value} — rebuild plan.",
              file=sys.stderr)
        return 2

    from core.release_execution import ExecutionMode, new_execution_request
    from core.release_simulation_client import SimulationPublicationClient
    from core.release_publication_transaction import (
        PublicationTransactionError, run_execution)

    request = new_execution_request(plan, approval, mode=ExecutionMode.SIMULATED)
    remote_dir = getattr(args, "remote_dir", None)
    adapter = SimulationPublicationClient(remote_dir, repository=plan.repository)

    print(f"Execution : {request.execution_id}")
    print(f"Mode      : SIMULATED (no real GitHub calls)")
    print(f"Plan      : {plan.plan_id}")
    print(f"Approval  : {approval.approval_id}")
    print(f"Candidate : {plan.candidate_id}")
    print(f"Digest    : {plan.candidate_digest}")
    print()

    try:
        tx = run_execution(request, plan, approval, record,
                           workspace_path=ws, adapter=adapter, bus=bus)
    except PublicationTransactionError as exc:
        print(f"EXECUTION FAILED/BLOCKED: {exc}", file=sys.stderr)
        return 2
    except Exception as exc:
        from core.release_approval_consumption import ConsumptionError
        if isinstance(exc, ConsumptionError):
            print(f"EXECUTION REFUSED: {exc}", file=sys.stderr)
            return 2
        print(f"EXECUTION ERROR: {exc}", file=sys.stderr)
        return 1

    print(f"State     : {tx.state.value}")
    print(f"Remote    : {tx.remote.get('release_id', 'n/a')} "
          f"(simulated)")
    for op in tx.operations:
        print(f"  [{op.state.value:8}] {op.stage}/{op.kind}/{op.target}"
              + (f" — {op.error}" if op.error else ""))
    print()
    print("SIMULATED — NO GITHUB CHANGES HAVE OCCURRED.")
    return 0 if tx.state.value == "COMPLETED" else 2


def cmd_execution_status(args) -> int:
    denied = _check_perm(args, Permission.INSPECT_RECOVERY)
    if denied is not None:
        return denied
    try:
        from core.release_publication_transaction import PublicationTransaction
        record, ws, *_ = _r3_context(args)
        tx = PublicationTransaction.load(ws, args.execution_id)
    except Exception as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1
    print(f"Execution : {tx.execution_id}")
    print(f"State     : {tx.state.value}")
    print(f"Request   : {tx.request.get('mode')} plan={tx.request.get('plan_id')}")
    print(f"Remote    : {tx.remote}")
    for op in tx.operations:
        print(f"  [{op.state.value:8}] {op.op_id} {op.stage}/{op.kind}/{op.target}"
              f" attempt={op.attempt}" + (f" — {op.error}" if op.error else ""))
    return 0


def cmd_execution_verify(args) -> int:
    """Read-only assessment of a publication execution (local + simulated remote)."""
    denied = _check_perm(args, Permission.INSPECT_RECOVERY)
    if denied is not None:
        return denied
    try:
        from core.release_recovery import assess_publication
        from core.release_simulation_client import SimulationPublicationClient
        record, ws, *_ = _r3_context(args)
        adapter = None
        if getattr(args, "remote_dir", None):
            adapter = SimulationPublicationClient(args.remote_dir)
        a = assess_publication(ws, args.execution_id, adapter=adapter)
    except Exception as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1
    print(f"Execution : {a.execution_id}")
    print(f"Verdict   : {a.verdict.value}  (state={a.state})")
    print(f"Side effects possible: {a.remote_side_effects_possible}")
    print(f"Approval consumed: {a.approval_consumed}")
    for issue in a.issues:
        print(f"  - {issue}")
    for risk in a.duplicate_risk:
        print(f"  DUPLICATE RISK: {risk}")
    print(f"Recommendation: {a.recommendation}")
    return 0 if a.verdict.value in ("COMPLETED", "NOT_STARTED") else 2


def cmd_recover(args) -> int:
    denied = _check_perm(args, Permission.INSPECT_RECOVERY)
    if denied is not None:
        return denied
    assessments = inspect_workflows(args.root)
    if not assessments:
        print("No persisted workflows found.")
        return 0
    bad = 0
    for a in assessments:
        print(f"{a.workflow_id:40} {a.state or '?':20} -> {a.verdict.value}")
        if a.verdict in {AssessmentVerdict.CORRUPT, AssessmentVerdict.MISSING, AssessmentVerdict.STALE}:
            bad += 1
    print(f"\n{len(assessments)} workflow(s) inspected; {bad} need attention.")
    return 5 if bad else 0


def main() -> None:
    parser = argparse.ArgumentParser(
        prog="release_manager",
        description="MarwanaOS Release Manager — local dry-run workflow (R2). No publication commands exist.")
    parser.add_argument("--policy-mode", default=None,
                        choices=["development", "test", "production-readiness"],
                        help="Authorization policy mode (R6). 'production-readiness' "
                             "requires a verified Connected identity for approve/revoke "
                             "and fails closed when no session exists. Must precede the "
                             "subcommand. Default: development.")
    parser.add_argument("--owner-handle", default=None,
                        help="Local owner handle for owner authentication "
                             "(or set MARWANAOS_OWNER_HANDLE; passphrase via "
                             "MARWANAOS_OWNER_PASSPHRASE or interactive prompt). "
                             "Must precede the subcommand.")
    sub = parser.add_subparsers(dest="command", required=True)

    dry = sub.add_parser("dry-run", help="Run a full local release dry-run.")
    dry.add_argument("--config", required=True, help="Path to release-config.json")
    dry.add_argument("--artifacts-dir", action="append", default=[],
                     help="Directory to scan for release artifacts (repeatable)")
    dry.add_argument("--build-dir", default=None, help="Optional PyInstaller build dir to validate")
    dry.add_argument("--workspace-root", default=None, help="Override workspace root")
    dry.add_argument("--remote", action="store_true",
                     help="Also inspect source ref via GET-only GitHub client (read-only)")
    dry.set_defaults(func=cmd_dry_run)

    val = sub.add_parser("validate", help="Validate a release-config file only.")
    val.add_argument("--config", required=True)
    val.set_defaults(func=cmd_validate)

    ins = sub.add_parser("inspect", help="Assess one persisted workflow state.")
    ins.add_argument("--state", default=None, help="Path to release_state.json")
    ins.add_argument("--workflow-id", default=None)
    ins.add_argument("--root", default=None, help="Workflow store root (default: %LOCALAPPDATA%\\MarwanaOS\\release-work)")
    ins.set_defaults(func=cmd_inspect)

    rec = sub.add_parser("recover", help="Assess all persisted workflows.")
    rec.add_argument("--root", default=None, help="Workflow store root")
    rec.set_defaults(func=cmd_recover)

    # -- R3 commands ---------------------------------------------------------
    def _wf_args(p):
        p.add_argument("--workflow-id", required=True)
        p.add_argument("--root", required=True,
                       help="Workspace root containing _workflows/ and the version workspace")

    cand = sub.add_parser("candidate", help="Compute the immutable candidate identity.")
    _wf_args(cand)
    cand.set_defaults(func=cmd_candidate)

    integ = sub.add_parser("integrity", help="Run all R3 integrity gates (fresh verification).")
    _wf_args(integ)
    integ.set_defaults(func=cmd_integrity)

    appr = sub.add_parser("approve", help="Record APPROVED bound to the candidate digest.")
    _wf_args(appr)
    appr.add_argument("--approver", required=True,
                      help="Approver display label — the typed ReleaseIdentity "
                           "(Connected session or local-unverified) is bound "
                           "automatically by the service")
    appr.add_argument("--confirm-digest", required=True,
                      help="Must equal the freshly computed candidate digest")
    appr.add_argument("--note", default="")
    appr.set_defaults(func=cmd_approve)

    rej = sub.add_parser("reject", help="Record REJECTED for the candidate.")
    _wf_args(rej)
    rej.add_argument("--approver", required=True)
    rej.add_argument("--confirm-digest", required=True)
    rej.add_argument("--note", default="")
    rej.set_defaults(func=cmd_reject)

    rev = sub.add_parser("revoke", help="Revoke a previous approval.")
    _wf_args(rev)
    rev.add_argument("--approver", required=True)
    rev.add_argument("--confirm-digest", required=True)
    rev.add_argument("--revokes", required=True, help="approval_id to revoke")
    rev.add_argument("--note", default="")
    rev.set_defaults(func=cmd_revoke)

    stat = sub.add_parser("approval-status", help="Check if approval still binds to candidate.")
    _wf_args(stat)
    stat.set_defaults(func=cmd_approval_status)

    plan_cmd = sub.add_parser("publication-plan", help="Build the passive publication plan.")
    _wf_args(plan_cmd)
    plan_cmd.set_defaults(func=cmd_publication_plan)

    # -- R4 commands (SIMULATED execution only — no live option exists) ------
    def _wf_plan_args(p):
        _wf_args(p)
        p.add_argument("--plan-id", default="",
                       help="Publication plan id (default: latest plan)")

    ep = sub.add_parser("execution-preview",
                        help="Show what a simulated execution would do (no side effects).")
    _wf_plan_args(ep)
    ep.set_defaults(func=cmd_execution_preview)

    es = sub.add_parser("execution-simulate",
                        help="Run the full publication sequence against the SIMULATED remote.")
    _wf_plan_args(es)
    es.add_argument("--remote-dir", default=None,
                    help="Directory for simulated remote state (default: temp)")
    es.set_defaults(func=cmd_execution_simulate)

    est = sub.add_parser("execution-status", help="Show a persisted execution journal.")
    _wf_args(est)
    est.add_argument("--execution-id", required=True)
    est.set_defaults(func=cmd_execution_status)

    ev = sub.add_parser("execution-verify",
                        help="Read-only assessment of a publication execution.")
    _wf_args(ev)
    ev.add_argument("--execution-id", required=True)
    ev.add_argument("--remote-dir", default=None,
                    help="Simulated remote dir for remote-state inspection")
    ev.set_defaults(func=cmd_execution_verify)

    args = parser.parse_args()
    sys.exit(args.func(args))


if __name__ == "__main__":
    main()
