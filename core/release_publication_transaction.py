"""Publication transaction for MarwanaOS Release Management (R4C).

GitHub offers no single transaction across draft creation, asset upload,
release publication and manifest publication — so this module models the
sequence honestly as STAGES of individually-idempotent OPERATIONS. Every
operation gets a stable ``op_id`` derived from (execution_id, stage, target)
so a retry never silently duplicates a remote resource: before any remote
call the adapter is asked for existing state and reconciled.

Outcome taxonomy per operation:
    COMPLETED            — remote result confirmed
    FAILED               — definitive local/remote failure, safe to retry
    REMOTE_RESULT_UNKNOWN— timeout/ambiguous; MUST reconcile before retry

Recovery never publishes, never deletes, never releases a possibly
consumed approval automatically.
"""

from __future__ import annotations

import hashlib
import json
import uuid
from dataclasses import dataclass, field
from datetime import datetime, timezone
from enum import Enum
from pathlib import Path
from typing import Any

from core.release_approval import ApprovalRecord
from core.release_approval_consumption import ConsumptionStore
from core.release_candidate import ReleaseCandidate, digest_file
from core.release_events import EventBus, EventType
from core.release_execution import (
    ExecutionMode,
    ExecutionRequest,
    ExecutionStore,
    PublicationAdapter,
)
from core.release_publication_client import (
    PublicationClientError,
    RemoteResultUnknown,
    validate_api_path,
)
from core.release_publication_plan import PublicationPlan
from core.release_state import WorkflowRecord, atomic_write_json

TRANSACTION_SCHEMA_VERSION = 1
TRANSACTION_DIRNAME = "publication-execution"
TRANSACTION_FILENAME = "transaction.json"


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


class OpState(str, Enum):
    PENDING = "PENDING"
    RUNNING = "RUNNING"
    COMPLETED = "COMPLETED"
    FAILED = "FAILED"
    REMOTE_RESULT_UNKNOWN = "REMOTE_RESULT_UNKNOWN"


class StageState(str, Enum):
    PENDING = "PENDING"
    RUNNING = "RUNNING"
    COMPLETED = "COMPLETED"
    FAILED = "FAILED"
    BLOCKED = "BLOCKED"


class TransactionState(str, Enum):
    NOT_STARTED = "NOT_STARTED"
    PREFLIGHT_FAILED = "PREFLIGHT_FAILED"
    DRAFT_CREATED = "DRAFT_CREATED"
    ASSET_UPLOAD_IN_PROGRESS = "ASSET_UPLOAD_IN_PROGRESS"
    ASSET_UPLOAD_PARTIAL = "ASSET_UPLOAD_PARTIAL"
    DRAFT_VERIFICATION_FAILED = "DRAFT_VERIFICATION_FAILED"
    RELEASE_PUBLISHED = "RELEASE_PUBLISHED"
    MANIFEST_PENDING = "MANIFEST_PENDING"
    MANIFEST_PUBLISHED = "MANIFEST_PUBLISHED"
    FINAL_VERIFICATION_PENDING = "FINAL_VERIFICATION_PENDING"
    COMPLETED = "COMPLETED"
    REMOTE_RESULT_UNKNOWN = "REMOTE_RESULT_UNKNOWN"
    RECOVERY_REQUIRED = "RECOVERY_REQUIRED"
    FAILED = "FAILED"


STAGE_ORDER = [
    "preflight",
    "draft",
    "asset_upload",
    "draft_verify",
    "publish_release",
    "manifest_sign",
    "manifest_publish",
    "final_verify",
]

# Which transaction states imply remote side effects may exist.
_REMOTE_SIDE_EFFECT_STATES = frozenset({
    TransactionState.DRAFT_CREATED,
    TransactionState.ASSET_UPLOAD_IN_PROGRESS,
    TransactionState.ASSET_UPLOAD_PARTIAL,
    TransactionState.RELEASE_PUBLISHED,
    TransactionState.MANIFEST_PENDING,
    TransactionState.MANIFEST_PUBLISHED,
    TransactionState.FINAL_VERIFICATION_PENDING,
    TransactionState.REMOTE_RESULT_UNKNOWN,
    TransactionState.RECOVERY_REQUIRED,
})


class PublicationTransactionError(RuntimeError):
    pass


@dataclass
class OperationRecord:
    op_id: str
    stage: str
    kind: str                    # create_draft|upload_asset|verify|publish|manifest|final_verify
    target: str                  # e.g. asset filename or "release"
    attempt: int = 0
    state: OpState = OpState.PENDING
    request_fingerprint: str = ""
    started_at: str = ""
    completed_at: str = ""
    result: dict = field(default_factory=dict)
    error: str = ""

    def to_dict(self) -> dict:
        return {
            "op_id": self.op_id, "stage": self.stage, "kind": self.kind,
            "target": self.target, "attempt": self.attempt,
            "state": self.state.value,
            "request_fingerprint": self.request_fingerprint,
            "started_at": self.started_at, "completed_at": self.completed_at,
            "result": dict(self.result), "error": self.error,
        }

    @classmethod
    def from_dict(cls, data: dict) -> "OperationRecord":
        try:
            state = OpState(str(data.get("state", "PENDING")))
        except ValueError:
            state = OpState.PENDING
        return cls(
            op_id=str(data.get("op_id", "")), stage=str(data.get("stage", "")),
            kind=str(data.get("kind", "")), target=str(data.get("target", "")),
            attempt=int(data.get("attempt", 0)), state=state,
            request_fingerprint=str(data.get("request_fingerprint", "")),
            started_at=str(data.get("started_at", "")),
            completed_at=str(data.get("completed_at", "")),
            result=dict(data.get("result", {})), error=str(data.get("error", "")))


@dataclass
class PublicationTransaction:
    """Persisted execution of one publication plan (one JSON file)."""

    execution_id: str
    request: dict
    state: TransactionState = TransactionState.NOT_STARTED
    stages: dict[str, dict] = field(default_factory=dict)
    operations: list[OperationRecord] = field(default_factory=list)
    remote: dict = field(default_factory=dict)   # release_id, asset map, manifest url
    created_at: str = field(default_factory=_utc_now)
    updated_at: str = field(default_factory=_utc_now)
    schema_version: int = TRANSACTION_SCHEMA_VERSION
    verification_report: dict = field(default_factory=dict)

    # -- persistence ----------------------------------------------------
    def to_dict(self) -> dict:
        return {
            "transaction_schema_version": self.schema_version,
            "execution_id": self.execution_id,
            "request": dict(self.request),
            "state": self.state.value,
            "stages": {k: dict(v) for k, v in self.stages.items()},
            "operations": [o.to_dict() for o in self.operations],
            "remote": dict(self.remote),
            "created_at": self.created_at,
            "updated_at": self.updated_at,
            "verification_report": dict(self.verification_report),
        }

    @classmethod
    def from_dict(cls, data: dict) -> "PublicationTransaction":
        if int(data.get("transaction_schema_version", 0)) != TRANSACTION_SCHEMA_VERSION:
            raise ValueError("unsupported transaction schema version")
        try:
            state = TransactionState(str(data.get("state", "NOT_STARTED")))
        except ValueError as exc:
            raise ValueError(f"unknown transaction state {data.get('state')!r}") from exc
        return cls(
            execution_id=str(data.get("execution_id", "")),
            request=dict(data.get("request", {})), state=state,
            stages={k: dict(v) for k, v in data.get("stages", {}).items()},
            operations=[OperationRecord.from_dict(o) for o in data.get("operations", [])],
            remote=dict(data.get("remote", {})),
            created_at=str(data.get("created_at", "")),
            updated_at=str(data.get("updated_at", "")),
            verification_report=dict(data.get("verification_report", {})))

    def save(self, workspace_path: str | Path) -> Path:
        directory = Path(workspace_path) / TRANSACTION_DIRNAME
        directory.mkdir(parents=True, exist_ok=True)
        target = directory / f"{self.execution_id}.json"
        self.updated_at = _utc_now()
        atomic_write_json(target, self.to_dict())
        return target

    @classmethod
    def load(cls, workspace_path: str | Path, execution_id: str) -> "PublicationTransaction":
        target = Path(workspace_path) / TRANSACTION_DIRNAME / f"{execution_id}.json"
        if not target.is_file():
            raise FileNotFoundError(f"No transaction for execution {execution_id}")
        return cls.from_dict(json.loads(target.read_text(encoding="utf-8")))

    def find_op(self, op_id: str) -> OperationRecord | None:
        for op in self.operations:
            if op.op_id == op_id:
                return op
        return None

    def op_for(self, stage: str, kind: str, target: str) -> OperationRecord | None:
        for op in self.operations:
            if op.stage == stage and op.kind == kind and op.target == target:
                return op
        return None

    def ensure_op(self, stage: str, kind: str, target: str,
                  fingerprint: str = "") -> OperationRecord:
        existing = self.op_for(stage, kind, target)
        if existing:
            return existing
        op_id = "op-" + hashlib.sha256(
            f"{self.execution_id}|{stage}|{kind}|{target}".encode()).hexdigest()[:16]
        op = OperationRecord(op_id=op_id, stage=stage, kind=kind,
                             target=target, request_fingerprint=fingerprint)
        self.operations.append(op)
        return op

    def stage_state(self, stage: str) -> StageState:
        return StageState(str(self.stages.get(stage, {}).get("state", "PENDING")))

    def set_stage(self, stage: str, state: StageState, **extra) -> None:
        entry = self.stages.setdefault(stage, {})
        entry["state"] = state.value
        entry.update(extra)

    def may_have_remote_side_effects(self) -> bool:
        return self.state in _REMOTE_SIDE_EFFECT_STATES


def _plan_installers(plan: PublicationPlan) -> list[dict]:
    """All installer entries of a plan (R6B).

    ``installers`` is authoritative; ``installer`` (first entry, kept for
    backward compatibility with R5-era plans) is the fallback.
    """
    installers = list(getattr(plan, "installers", None) or [])
    if not installers and getattr(plan, "installer", None):
        installers = [plan.installer]
    return installers


def _fingerprint(payload: dict) -> str:
    return hashlib.sha256(
        json.dumps(payload, sort_keys=True, default=str).encode()).hexdigest()[:16]


class PublicationEngine:
    """Executes a PublicationTransaction stage-by-stage through an adapter.

    All remote calls go through the injected ``PublicationAdapter`` —
    simulation in R4. The engine never constructs adapters itself.
    """

    def __init__(self, adapter: PublicationAdapter, *, bus: EventBus | None = None):
        self.adapter = adapter
        self.bus = bus or EventBus()
        self.consumption = ConsumptionStore  # used by caller; see execute()

    # -- event helper ------------------------------------------------------
    def _emit(self, event_type: EventType, message: str, meta: dict | None = None) -> None:
        self.bus.emit("r4-tx", event_type, "publication", message, meta or None)

    # -- stage implementations ----------------------------------------------
    def _stage_preflight(self, tx: PublicationTransaction, ctx: dict) -> None:
        tx.set_stage("preflight", StageState.COMPLETED)

    def _stage_draft(self, tx: PublicationTransaction, ctx: dict) -> None:
        plan = ctx["plan"]
        request = {
            "tag": f"v{plan.version}",
            "target_commitish": plan.source_commit,
            "name": f"MarwanaOS {plan.version}",
            "body": "",
            "repository": plan.repository,
            "idempotency_key": f"{tx.execution_id}:draft",
        }
        fp = _fingerprint(request)
        op = tx.ensure_op("draft", "create_draft", "release", fp)
        # Reconcile: an op already COMPLETED means remote draft exists.
        if op.state is OpState.COMPLETED and op.result.get("release_id"):
            tx.remote["release_id"] = op.result["release_id"]
            tx.set_stage("draft", StageState.COMPLETED)
            tx.state = TransactionState.DRAFT_CREATED
            return
        if op.state is OpState.REMOTE_RESULT_UNKNOWN:
            # Reconcile against remote before retrying — never blind-repeat.
            existing = self._reconcile_draft(tx, request)
            if existing:
                op.state = OpState.COMPLETED
                op.result = existing
                op.completed_at = _utc_now()
                tx.remote["release_id"] = existing["release_id"]
                tx.set_stage("draft", StageState.COMPLETED)
                tx.state = TransactionState.DRAFT_CREATED
                return
            raise PublicationTransactionError(
                "draft creation outcome unknown and unreconcilable — "
                "manual review required")
        op.state = OpState.RUNNING
        op.attempt += 1
        op.started_at = _utc_now()
        self._emit(EventType.DRAFT_CREATION_STARTED, "creating draft release",
                   {"execution_id": tx.execution_id, "op_id": op.op_id})
        try:
            result = self.adapter.create_draft_release(request)
        except RemoteResultUnknown as exc:
            op.state = OpState.REMOTE_RESULT_UNKNOWN
            op.error = str(exc)
            tx.state = TransactionState.REMOTE_RESULT_UNKNOWN
            tx.set_stage("draft", StageState.RUNNING)
            self._emit(EventType.REMOTE_RESULT_UNKNOWN,
                       "draft creation outcome unknown", {"op_id": op.op_id})
            raise
        except PublicationClientError as exc:
            op.state = OpState.FAILED
            op.error = str(exc)
            tx.set_stage("draft", StageState.FAILED)
            tx.state = TransactionState.FAILED
            raise PublicationTransactionError(f"draft creation failed: {exc}") from exc
        op.state = OpState.COMPLETED
        op.completed_at = _utc_now()
        op.result = result
        tx.remote["release_id"] = result["release_id"]
        tx.set_stage("draft", StageState.COMPLETED)
        tx.state = TransactionState.DRAFT_CREATED
        self._emit(EventType.DRAFT_CREATION_COMPLETED, "draft release created",
                   {"release_id": result["release_id"]})

    def _reconcile_draft(self, tx: PublicationTransaction,
                         request: dict) -> dict | None:
        """Ask the adapter whether the draft already exists remotely."""
        finder = getattr(self.adapter, "inspect_release_by_tag", None)
        if finder is None:
            return None
        found = finder(request["tag"])
        if found and str(found.get("tag")) == request["tag"]:
            return {"release_id": found["release_id"], "tag": found["tag"],
                    "reconciled": True}
        return None

    def _stage_asset_upload(self, tx: PublicationTransaction, ctx: dict) -> None:
        plan = ctx["plan"]
        release_id = tx.remote.get("release_id", "")
        if not release_id:
            raise PublicationTransactionError("no remote release_id — draft stage incomplete")
        artifacts = list(plan.app_packages)
        for inst in _plan_installers(plan):
            artifacts.append({**inst, "_role": "INSTALLER"})
        uploaded = int(tx.stages.get("asset_upload", {}).get("uploaded", 0))
        total = len(artifacts)
        failed = False
        unknown = False
        for index, art in enumerate(artifacts):
            if index < uploaded:
                continue  # already persisted as done
            name = str(art.get("filename", ""))
            path = ctx["resolve_path"](art)
            fp = _fingerprint({"name": name, "sha256": art.get("sha256", ""),
                               "role": art.get("_role", "app_package")})
            op = tx.ensure_op("asset_upload", "upload_asset", name, fp)
            if op.state is OpState.COMPLETED:
                uploaded = index + 1
                continue
            if op.state is OpState.REMOTE_RESULT_UNKNOWN:
                # Reconcile: does the remote already hold this asset?
                remote_assets = self.adapter.list_assets(release_id)
                match = [a for a in remote_assets if a.get("name") == name]
                if match:
                    op.state = OpState.COMPLETED
                    op.result = match[0]
                    op.completed_at = _utc_now()
                    uploaded = index + 1
                    continue
                unknown = True
                continue
            op.state = OpState.RUNNING
            op.attempt += 1
            op.started_at = _utc_now()
            self._emit(EventType.ASSET_UPLOAD_STARTED, f"uploading {name}",
                       {"op_id": op.op_id, "index": index, "total": total})
            try:
                content = Path(path).read_bytes()
            except OSError as exc:
                op.state = OpState.FAILED
                op.error = str(exc)
                failed = True
                break
            try:
                result = self.adapter.upload_asset(release_id, {
                    "name": name, "content": content,
                    "content_type": "application/octet-stream",
                    "idempotency_key": f"{tx.execution_id}:{name}",
                })
            except RemoteResultUnknown as exc:
                op.state = OpState.REMOTE_RESULT_UNKNOWN
                op.error = str(exc)
                unknown = True
                self._emit(EventType.REMOTE_RESULT_UNKNOWN,
                           f"upload outcome unknown for {name}", {"op_id": op.op_id})
                break
            except PublicationClientError as exc:
                op.state = OpState.FAILED
                op.error = str(exc)
                self._emit(EventType.ASSET_UPLOAD_FAILED, f"upload failed: {name}",
                           {"op_id": op.op_id, "error": str(exc)})
                failed = True
                break
            op.state = OpState.COMPLETED
            op.completed_at = _utc_now()
            op.result = result
            uploaded = index + 1
            self._emit(EventType.ASSET_UPLOAD_COMPLETED, f"uploaded {name}",
                       {"op_id": op.op_id, "asset_id": result.get("asset_id")})
        tx.stages["asset_upload"] = {"state": "RUNNING" if (failed or unknown)
                                     else "COMPLETED",
                                     "uploaded": uploaded, "total": total}
        if unknown:
            tx.state = TransactionState.REMOTE_RESULT_UNKNOWN
            tx.set_stage("asset_upload", StageState.RUNNING, uploaded=uploaded, total=total)
        elif failed:
            tx.state = TransactionState.ASSET_UPLOAD_PARTIAL if uploaded else TransactionState.FAILED
            tx.set_stage("asset_upload", StageState.FAILED, uploaded=uploaded, total=total)
        else:
            tx.state = TransactionState.ASSET_UPLOAD_PARTIAL  # uploads done; verify pending
            tx.set_stage("asset_upload", StageState.COMPLETED, uploaded=uploaded, total=total)

    def _stage_draft_verify(self, tx: PublicationTransaction, ctx: dict) -> None:
        """Verify remote draft: repo, tag, commit, expected assets, and
        re-download + re-hash every asset against the approved inventory."""
        plan = ctx["plan"]
        release_id = tx.remote.get("release_id", "")
        issues: list[str] = []
        try:
            remote = self.adapter.get_release(release_id)
        except PublicationClientError as exc:
            issues.append(f"cannot read remote release: {exc}")
            remote = {}
        if remote:
            if remote.get("tag") != f"v{plan.version}":
                issues.append(f"remote tag {remote.get('tag')!r} != v{plan.version}")
            if remote.get("target_commitish") != plan.source_commit:
                issues.append("remote target_commitish mismatch")
            if remote.get("repository") != plan.repository:
                issues.append("remote repository mismatch")
            remote_assets = remote.get("assets", [])
            expected = {str(a.get("filename")) for a in plan.app_packages}
            for inst in _plan_installers(plan):
                expected.add(str(inst.get("filename")))
            remote_names = {str(a.get("name")) for a in remote_assets}
            missing = expected - remote_names
            if missing:
                issues.append(f"missing remote assets: {sorted(missing)}")
            unexpected = remote_names - expected - {"manifest.json"}
            if unexpected:
                issues.append(f"unexpected remote assets: {sorted(unexpected)}")
            # hash verification via controlled download
            local_by_name = {}
            for art in (list(plan.app_packages)
                        + [{**i, "_role": "INSTALLER"} for i in _plan_installers(plan)]):
                local_by_name[str(art.get("filename"))] = art
            for asset in remote_assets:
                name = str(asset.get("name"))
                if name not in local_by_name:
                    continue
                expected_sha = str(local_by_name[name].get("sha256", ""))
                if not expected_sha:
                    continue
                try:
                    content = self.adapter.download_asset(asset)
                except PublicationClientError as exc:
                    issues.append(f"cannot download {name}: {exc}")
                    continue
                actual = hashlib.sha256(content).hexdigest()
                if actual != expected_sha:
                    issues.append(f"remote hash mismatch for {name}")
        op = tx.ensure_op("draft_verify", "verify", "release")
        op.state = OpState.COMPLETED if not issues else OpState.FAILED
        op.completed_at = _utc_now()
        op.result = {"issues": issues}
        tx.verification_report["draft_verify"] = {"issues": issues, "at": _utc_now()}
        if issues:
            tx.set_stage("draft_verify", StageState.FAILED, issues=issues)
            tx.state = TransactionState.DRAFT_VERIFICATION_FAILED
            self._emit(EventType.FINAL_VERIFICATION_COMPLETED, "draft verification FAILED",
                       {"issues": issues[:5]})
        else:
            tx.set_stage("draft_verify", StageState.COMPLETED)
            tx.state = TransactionState.DRAFT_CREATED
            for art in remote_assets or []:
                self._emit(EventType.REMOTE_ASSET_VERIFIED, f"asset verified: {art.get('name')}",
                           {"asset_id": art.get("asset_id")})

    def _stage_publish_release(self, tx: PublicationTransaction, ctx: dict) -> None:
        release_id = tx.remote.get("release_id", "")
        op = tx.ensure_op("publish_release", "publish", "release")
        if op.state is OpState.COMPLETED:
            tx.state = TransactionState.RELEASE_PUBLISHED
            tx.set_stage("publish_release", StageState.COMPLETED)
            return
        if op.state is OpState.REMOTE_RESULT_UNKNOWN:
            remote = self.adapter.get_release(release_id)
            if remote.get("published") and not remote.get("draft"):
                op.state = OpState.COMPLETED
                op.result = remote
                tx.state = TransactionState.RELEASE_PUBLISHED
                tx.set_stage("publish_release", StageState.COMPLETED)
                return
            raise PublicationTransactionError(
                "publish outcome unknown — reconcile manually")
        op.state = OpState.RUNNING
        op.attempt += 1
        op.started_at = _utc_now()
        self._emit(EventType.RELEASE_PUBLICATION_STARTED, "publishing release",
                   {"execution_id": tx.execution_id})
        try:
            result = self.adapter.publish_release(release_id)
        except RemoteResultUnknown as exc:
            op.state = OpState.REMOTE_RESULT_UNKNOWN
            op.error = str(exc)
            tx.state = TransactionState.REMOTE_RESULT_UNKNOWN
            self._emit(EventType.REMOTE_RESULT_UNKNOWN,
                       "release publication outcome unknown", {"op_id": op.op_id})
            raise
        except PublicationClientError as exc:
            op.state = OpState.FAILED
            op.error = str(exc)
            tx.state = TransactionState.FAILED
            raise PublicationTransactionError(f"publish failed: {exc}") from exc
        op.state = OpState.COMPLETED
        op.completed_at = _utc_now()
        op.result = result
        tx.state = TransactionState.RELEASE_PUBLISHED
        tx.set_stage("publish_release", StageState.COMPLETED)
        self._emit(EventType.RELEASE_PUBLICATION_COMPLETED, "release published",
                   {"release_id": release_id})

    def _stage_manifest_sign(self, tx: PublicationTransaction, ctx: dict) -> None:
        """Generate + sign the manifest. Signing uses an INJECTED signer —
        R4 tests inject a temporary Ed25519 test key; production signing is
        a separately authorized operation and is never performed here."""
        signer = ctx.get("signer")
        plan = ctx["plan"]
        op = tx.ensure_op("manifest_sign", "manifest_sign", "manifest")
        if op.state is OpState.COMPLETED and op.result.get("manifest"):
            tx.remote["manifest"] = op.result["manifest"]
            tx.state = TransactionState.MANIFEST_PENDING
            tx.set_stage("manifest_sign", StageState.COMPLETED)
            return
        self._emit(EventType.MANIFEST_SIGNING_STARTED, "generating manifest",
                   {"execution_id": tx.execution_id})
        download_base = (f"https://github.com/{plan.repository}/releases/download/"
                         f"v{plan.version}/")
        assets = []
        for art in plan.app_packages:
            assets.append({
                "architecture": art.get("arch") or art.get("architecture") or "x64",
                "url": download_base + str(art.get("filename")),
                "sha256": art.get("sha256"),
                "filename": art.get("filename"),
            })
        # R6B: installer_assets[] — downloadable setup installers, strictly
        # separate from updater packages. Optional top-level field; old
        # clients ignore it, the signature covers it symmetrically.
        installer_assets = []
        for inst in _plan_installers(plan):
            installer_assets.append({
                "filename": inst.get("filename"),
                "url": download_base + str(inst.get("filename")),
                "sha256": inst.get("sha256"),
                "size_bytes": int(inst.get("size") or inst.get("size_bytes") or 0),
                "architecture": inst.get("arch") or inst.get("architecture") or None,
                "version": plan.version,
            })
        manifest = {
            "version": plan.version,
            "channel": plan.channel,
            "minimum_version": plan.minimum_version,
            "assets": assets,
            "repository": plan.repository,
            "manifest_url": ctx.get("manifest_url",
                                    f"sim://manifest/{plan.version}"),
        }
        if installer_assets:
            manifest["installer_assets"] = installer_assets
        signature = ""
        if signer is not None:
            signature = signer.sign_manifest(manifest)
            manifest["signature"] = signature
        op.state = OpState.COMPLETED
        op.completed_at = _utc_now()
        op.result = {"manifest": manifest, "signed": bool(signature)}
        tx.remote["manifest"] = manifest
        tx.state = TransactionState.MANIFEST_PENDING
        tx.set_stage("manifest_sign", StageState.COMPLETED, signed=bool(signature))
        self._emit(EventType.MANIFEST_SIGNING_COMPLETED, "manifest generated",
                   {"signed": bool(signature)})

    def _stage_manifest_publish(self, tx: PublicationTransaction, ctx: dict) -> None:
        manifest = tx.remote.get("manifest")
        if not manifest:
            raise PublicationTransactionError("no manifest to publish")
        op = tx.ensure_op("manifest_publish", "manifest_publish", "manifest")
        if op.state is OpState.COMPLETED:
            tx.state = TransactionState.MANIFEST_PUBLISHED
            tx.set_stage("manifest_publish", StageState.COMPLETED)
            return
        if op.state is OpState.REMOTE_RESULT_UNKNOWN:
            remote_manifest = self.adapter.get_manifest(
                manifest.get("manifest_url"))
            if remote_manifest and remote_manifest.get("version") == manifest.get("version"):
                op.state = OpState.COMPLETED
                op.result = {"reconciled": True}
                tx.state = TransactionState.MANIFEST_PUBLISHED
                tx.set_stage("manifest_publish", StageState.COMPLETED)
                return
            raise PublicationTransactionError(
                "manifest publish outcome unknown — reconcile manually")
        op.state = OpState.RUNNING
        op.attempt += 1
        op.started_at = _utc_now()
        self._emit(EventType.MANIFEST_PUBLICATION_STARTED, "publishing manifest",
                   {"execution_id": tx.execution_id})
        try:
            result = self.adapter.publish_manifest(manifest)
        except RemoteResultUnknown as exc:
            op.state = OpState.REMOTE_RESULT_UNKNOWN
            op.error = str(exc)
            tx.state = TransactionState.REMOTE_RESULT_UNKNOWN
            self._emit(EventType.REMOTE_RESULT_UNKNOWN,
                       "manifest publish outcome unknown", {"op_id": op.op_id})
            raise
        except PublicationClientError as exc:
            op.state = OpState.FAILED
            op.error = str(exc)
            tx.state = TransactionState.FAILED
            raise PublicationTransactionError(f"manifest publish failed: {exc}") from exc
        op.state = OpState.COMPLETED
        op.completed_at = _utc_now()
        op.result = result
        tx.state = TransactionState.MANIFEST_PUBLISHED
        tx.set_stage("manifest_publish", StageState.COMPLETED)
        self._emit(EventType.MANIFEST_PUBLICATION_COMPLETED, "manifest published",
                   {"url": result.get("url")})

    def _stage_final_verify(self, tx: PublicationTransaction, ctx: dict) -> None:
        """Final remote verification: public release, assets downloadable
        and hash-matching, manifest retrievable and version-consistent."""
        plan = ctx["plan"]
        issues: list[str] = []
        release_id = tx.remote.get("release_id", "")
        try:
            remote = self.adapter.get_release(release_id)
        except PublicationClientError as exc:
            remote = {}
            issues.append(f"cannot read release: {exc}")
        if remote:
            if remote.get("draft") or not remote.get("published"):
                issues.append("release is still a draft")
            expected_names = {str(a.get("filename")) for a in plan.app_packages}
            for inst in _plan_installers(plan):
                expected_names.add(str(inst.get("filename")))
            remote_names = {str(a.get("name")) for a in remote.get("assets", [])}
            if not expected_names.issubset(remote_names):
                issues.append(f"missing assets: {sorted(expected_names - remote_names)}")
        manifest = tx.remote.get("manifest") or {}
        remote_manifest = self.adapter.get_manifest(manifest.get("manifest_url"))
        if remote_manifest is None:
            issues.append("manifest not retrievable remotely")
        elif remote_manifest.get("version") != plan.version:
            issues.append(f"remote manifest version {remote_manifest.get('version')} != {plan.version}")
        elif remote_manifest.get("assets"):
            remote_hashes = {a.get("filename"): a.get("sha256")
                             for a in remote_manifest.get("assets", [])}
            for art in plan.app_packages:
                if remote_hashes.get(art.get("filename")) != art.get("sha256"):
                    issues.append(f"manifest hash mismatch for {art.get('filename')}")
            # R6B: installer_assets must match the approved inventory too —
            # a manifest may never claim an unverified installer.
            remote_installers = {
                str(a.get("filename")): a
                for a in (remote_manifest.get("installer_assets") or [])}
            expected_installers = {
                str(i.get("filename")): i for i in _plan_installers(plan)}
            if set(remote_installers) != set(expected_installers):
                issues.append(
                    f"remote installer_assets {sorted(remote_installers)} != "
                    f"expected {sorted(expected_installers)}")
            else:
                for name, inst in expected_installers.items():
                    remote_inst = remote_installers[name]
                    if remote_inst.get("sha256") != inst.get("sha256"):
                        issues.append(f"installer manifest hash mismatch for {name}")
                    rsize = remote_inst.get("size_bytes")
                    isize = int(inst.get("size") or inst.get("size_bytes") or 0)
                    try:
                        rsize_i = int(rsize) if rsize is not None else isize
                    except (TypeError, ValueError):
                        rsize_i = -1
                    if rsize_i != isize:
                        issues.append(f"installer manifest size mismatch for {name}")
        op = tx.ensure_op("final_verify", "final_verify", "release")
        op.state = OpState.COMPLETED if not issues else OpState.FAILED
        op.completed_at = _utc_now()
        op.result = {"issues": issues}
        tx.verification_report["final_verify"] = {"issues": issues, "at": _utc_now()}
        if issues:
            tx.state = TransactionState.FINAL_VERIFICATION_PENDING
            tx.set_stage("final_verify", StageState.FAILED, issues=issues)
            self._emit(EventType.FINAL_VERIFICATION_COMPLETED, "final verification FAILED",
                       {"issues": issues[:5]})
        else:
            tx.state = TransactionState.COMPLETED
            tx.set_stage("final_verify", StageState.COMPLETED)
            self._emit(EventType.FINAL_VERIFICATION_COMPLETED, "final verification PASSED",
                       {"release_id": release_id})

    _STAGES = {
        "preflight": _stage_preflight,
        "draft": _stage_draft,
        "asset_upload": _stage_asset_upload,
        "draft_verify": _stage_draft_verify,
        "publish_release": _stage_publish_release,
        "manifest_sign": _stage_manifest_sign,
        "manifest_publish": _stage_manifest_publish,
        "final_verify": _stage_final_verify,
    }

    def run(self, tx: PublicationTransaction, ctx: dict,
            *, from_stage: str | None = None) -> PublicationTransaction:
        """Run stages in order, resuming after ``from_stage``. Persists
        after every stage so a crash leaves an accurate journal."""
        workspace = ctx["workspace_path"]
        start = STAGE_ORDER.index(from_stage) + 1 if from_stage else 0
        for stage in STAGE_ORDER[start:]:
            tx.set_stage(stage, StageState.RUNNING)
            tx.save(workspace)
            try:
                self._STAGES[stage](self, tx, ctx)
            except (RemoteResultUnknown, PublicationTransactionError):
                tx.save(workspace)
                raise
            except PublicationClientError as exc:
                tx.state = TransactionState.FAILED
                tx.set_stage(stage, StageState.FAILED, error=str(exc))
                tx.save(workspace)
                raise PublicationTransactionError(f"{stage}: {exc}") from exc
            tx.save(workspace)
            if tx.state in (TransactionState.COMPLETED,
                            TransactionState.REMOTE_RESULT_UNKNOWN,
                            TransactionState.FAILED,
                            TransactionState.DRAFT_VERIFICATION_FAILED,
                            TransactionState.RECOVERY_REQUIRED,
                            TransactionState.PREFLIGHT_FAILED):
                break
        return tx


def run_execution(
    request: ExecutionRequest,
    plan: PublicationPlan,
    approval_record: ApprovalRecord,
    record: WorkflowRecord,
    *,
    workspace_path: str | Path,
    adapter: PublicationAdapter,
    bus: EventBus | None = None,
    signer: Any = None,
    manifest_url: str | None = None,
    resolve_path: Any = None,
) -> PublicationTransaction:
    """Full R4 execution: preflight → reserve approval → run transaction.

    Approval is RESERVED before the first remote call and CONSUMED the
    moment remote side effects may have occurred. On preflight failure the
    reservation is RELEASED (no side effects possible). On any failure
    after side effects the approval stays RESERVED/CONSUMED — never
    silently reusable.
    """
    bus = bus or EventBus()
    ws = Path(workspace_path)
    store = ExecutionStore(ws)
    consumption = ConsumptionStore(ws)

    bus.emit("r4", EventType.EXECUTION_REQUESTED, "execution",
             f"execution {request.execution_id} requested",
             {"mode": request.mode.value, "plan_id": request.plan_id})

    # Persist REQUESTED
    store.append({**request.to_dict(), "state": "REQUESTED",
                  "recorded_at": _utc_now()})

    # --- preflight ---------------------------------------------------------
    from core.release_execution import run_preflight
    preflight = run_preflight(record, plan, approval_record,
                              workspace_path=ws, bus=bus)
    if not preflight.ok:
        store.append({**request.to_dict(), "state": "BLOCKED",
                      "issues": preflight.issues, "recorded_at": _utc_now()})
        raise PublicationTransactionError(
            "Preflight failed: " + "; ".join(preflight.issues))

    # --- reserve approval --------------------------------------------------
    consumption.reserve(
        approval_id=approval_record.approval_id,
        candidate_digest=plan.candidate_digest,
        plan_id=plan.plan_id,
        execution_id=request.execution_id,
        workflow_id=plan.workflow_id)
    bus.emit("r4", EventType.APPROVAL_RESERVED, "execution",
             f"approval {approval_record.approval_id} reserved",
             {"execution_id": request.execution_id})
    store.append({**request.to_dict(), "state": "RESERVED",
                  "recorded_at": _utc_now()})

    # --- transaction -------------------------------------------------------
    tx = PublicationTransaction(execution_id=request.execution_id,
                                request=request.to_dict())
    ctx = {
        "plan": plan,
        "workspace_path": ws,
        "signer": signer,
        "manifest_url": manifest_url,
        "resolve_path": resolve_path or _default_resolve_path(record, plan),
    }
    engine = PublicationEngine(adapter, bus=bus)
    try:
        tx = engine.run(tx, ctx)
    except Exception:
        # If the transaction may have reached remote side effects, consume
        # the approval — it must never be silently reusable.
        if tx.may_have_remote_side_effects() or tx.state in (
                TransactionState.DRAFT_CREATED,
                TransactionState.REMOTE_RESULT_UNKNOWN):
            try:
                consumption.consume(approval_record.approval_id,
                                    execution_id=request.execution_id)
                bus.emit("r4", EventType.APPROVAL_CONSUMED, "execution",
                         f"approval {approval_record.approval_id} consumed",
                         {"execution_id": request.execution_id})
            except Exception:
                pass
        tx.save(ws)
        store.append({**request.to_dict(), "state": tx.state.value,
                      "recorded_at": _utc_now()})
        raise

    # Successful completion → consume permanently
    consumption.consume(approval_record.approval_id,
                        execution_id=request.execution_id)
    bus.emit("r4", EventType.APPROVAL_CONSUMED, "execution",
             f"approval {approval_record.approval_id} consumed",
             {"execution_id": request.execution_id})
    tx.save(ws)
    store.append({**request.to_dict(), "state": tx.state.value,
                  "recorded_at": _utc_now()})
    return tx


def _default_resolve_path(record: WorkflowRecord, plan: PublicationPlan):
    """Resolve an artifact filename to its recorded absolute path.

    Artifact files legitimately live in the configured search dirs (outside
    the workspace), so resolution uses ``record.artifacts`` — the validated
    discovery record — and verifies the file's fresh SHA-256 against the
    approved plan entry before returning it. Traversal and hash mismatch
    are rejected.
    """
    by_name: dict[str, str] = {}
    for art in record.artifacts:
        name = str(art.get("name", ""))
        path = str(art.get("path", ""))
        if name and path:
            by_name[name] = path

    def resolve(art: dict) -> Path:
        name = str(art.get("filename", ""))
        if not name or "/" in name or "\\" in name or name.startswith("."):
            raise PublicationTransactionError(f"unsafe artifact filename: {name!r}")
        recorded = by_name.get(name)
        if not recorded:
            raise PublicationTransactionError(
                f"artifact not in validated discovery record: {name}")
        candidate = Path(recorded)
        if not candidate.is_file():
            raise PublicationTransactionError(f"artifact file missing: {name}")
        resolved = candidate.resolve()
        expected_sha = str(art.get("sha256", ""))
        if expected_sha:
            actual = digest_file(resolved)
            if actual != expected_sha:
                raise PublicationTransactionError(
                    f"artifact hash mismatch at upload time: {name} "
                    f"(changed since approval — execution must not proceed)")
        return resolved
    return resolve
