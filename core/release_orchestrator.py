"""Release orchestrator — deterministic local dry-run workflow (R2).

Connects the R1 components (config, workspace, validator, manifesting,
installer script) into an explicit state machine. Everything is local:
no builds, no GitHub writes, no signing, no publication. The only terminal
success state is ``DRY_RUN_COMPLETED``.

Stages: config -> workspace -> source -> discovery -> validation ->
manifest candidate -> preview -> dry-run completion.
"""

from __future__ import annotations

import json
import subprocess
import threading
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable

from core.artifact_validator import ArtifactValidator, STATUS_FAIL, STATUS_WARNING, ValidationReport
from core.installer_script import render_installer_script
from core.release_config import PROJECT_ROOT, ReleaseConfig
from core.release_events import EventBus, EventType
from core.release_manifesting import (
    AssetInput, ManifestPipelineError, installer_asset_for_file,
    manifest_for_files)
from core.release_plan import ReleasePlan, build_plan
from core.release_preview import OPERATIONS_NEVER_PERFORMED, PreviewArtifact, PreviewReadiness, ReleasePreview
from core.release_state import (
    StageRecord,
    WorkflowRecord,
    WorkflowState,
    WorkflowStore,
    acquire_workflow,
    atomic_write_json,
    release_workflow,
    utc_now,
)
from core.release_workspace import ReleaseWorkspace, WorkspaceConflictError, WorkspaceError
from updater.integrity import sha256_file

STAGE_NAMES = (
    "config", "workspace", "source", "discovery",
    "validation", "manifest", "preview",
)


class StageBlocked(RuntimeError):
    """A stage hit a validation gate — workflow ends BLOCKED, not FAILED."""

    def __init__(self, message: str, issues: list[str] | None = None):
        super().__init__(message)
        self.issues = list(issues or [message])


class StageFailed(RuntimeError):
    """A stage hit an unexpected error — workflow ends FAILED."""


# ---------------------------------------------------------------------------
# Source inspection (local git, read-only)
# ---------------------------------------------------------------------------

class LocalGitInspector:
    """Read-only source inspection via ``git rev-parse`` / ``git status``.

    Never checks out, fetches, merges or modifies the working tree.
    """

    def __init__(self, repo_root: str | Path = PROJECT_ROOT):
        self._repo = Path(repo_root)

    def _git(self, *args: str) -> str:
        proc = subprocess.run(
            ["git", "-C", str(self._repo), *args],
            capture_output=True, text=True, timeout=30, check=False,
        )
        if proc.returncode != 0:
            raise StageFailed(f"git {' '.join(args)} failed: {proc.stderr.strip()[:200]}")
        return proc.stdout.strip()

    def inspect(self, source_ref: str) -> dict[str, Any]:
        ref = (source_ref or "HEAD").strip() or "HEAD"
        commit = self._git("rev-parse", "--verify", f"{ref}^{{commit}}")
        head = self._git("rev-parse", "HEAD")
        porcelain = self._git("status", "--porcelain")
        dirty = len([line for line in porcelain.splitlines() if line.strip()])
        return {
            "source": "local-git",
            "repository": str(self._repo),
            "source_ref": ref,
            "resolved_commit": commit,
            "head_commit": head,
            "ref_is_head": commit == head,
            "dirty_entries": dirty,
            "inspected_at": utc_now(),
        }


SourceInspector = Callable[[str], dict[str, Any]]


# ---------------------------------------------------------------------------
# Orchestrator
# ---------------------------------------------------------------------------

@dataclass
class DiscoveredArtifact:
    role: str
    path: Path
    name: str
    size: int
    mtime: float
    sha256: str = ""
    architecture: str = ""
    validation_status: str = "not_validated"
    notes: str = ""

    def to_dict(self) -> dict:
        return {
            "role": self.role, "path": str(self.path), "name": self.name,
            "size_bytes": self.size, "mtime": self.mtime,
            "sha256": self.sha256, "architecture": self.architecture,
            "validation_status": self.validation_status, "notes": self.notes,
        }


class ReleaseOrchestrator:
    """Executes one local release dry-run through the R2 state machine."""

    def __init__(
        self,
        *,
        config_path: str | Path | None = None,
        config: ReleaseConfig | None = None,
        workspace_root: str | Path | None = None,
        store: WorkflowStore | None = None,
        github_client: Any | None = None,
        source_inspector: SourceInspector | None = None,
        event_sink: Any | None = None,
        event_sinks: list | None = None,
    ):
        self._config_path = Path(config_path) if config_path else None
        self._config = config
        self._workspace_root_override = Path(workspace_root) if workspace_root else None
        self._github = github_client
        self._inspector = source_inspector or LocalGitInspector()
        self._bus = EventBus(list(event_sinks or []) + ([event_sink] if event_sink else []))
        # Store binding is deferred: an injected store always wins; otherwise the
        # store root follows the *effective* workspace root (override or the
        # config's resolved_workspace_root), so state files live next to the
        # version workspace they describe. Before the config is known there is
        # no meaningful state to persist, so _persist() simply skips.
        self._store = store
        self._store_cache: WorkflowStore | None = None
        self._store_cache_root: Path | None = None
        # per-run state
        self._record: WorkflowRecord | None = None
        self._plan: ReleasePlan | None = None
        self._workspace: ReleaseWorkspace | None = None
        self._config_obj: ReleaseConfig | None = None
        self._artifacts: list[DiscoveredArtifact] = []
        self._reports: dict[str, ValidationReport] = {}
        self._manifest_candidate: dict | None = None
        self._source_info: dict = {}

    # -- public API ---------------------------------------------------------

    @property
    def events(self) -> EventBus:
        return self._bus

    def run(
        self,
        *,
        artifact_search_dirs: list[str | Path] | tuple[str | Path, ...] = (),
        build_dir: str | Path | None = None,
        remote_inspection: bool = False,
        cancel_event: threading.Event | None = None,
        workflow_id: str | None = None,
    ) -> WorkflowRecord:
        """Execute the full local dry-run. Returns the final WorkflowRecord."""
        cancel = cancel_event or threading.Event()
        record = WorkflowRecord(workflow_id=workflow_id or self._new_workflow_id(), version="")
        self._record = record
        self._run_args = {
            "artifact_search_dirs": tuple(artifact_search_dirs or ()),
            "build_dir": build_dir,
            "remote_inspection": remote_inspection,
        }

        lock = acquire_workflow(record.workflow_id)  # raises WorkflowBusyError
        try:
            self._bus.emit(record.workflow_id, EventType.WORKFLOW_STARTED, "workflow",
                           f"Release dry-run started for {record.version or 'pending version'}")
            self._persist()

            try:
                self._stage_config(record)
                self._check_cancel(record, cancel, "config")
                self._stage_workspace(record)
                self._check_cancel(record, cancel, "workspace")
                self._stage_source(record, self._run_args["remote_inspection"])
                self._check_cancel(record, cancel, "source")
                self._stage_discovery(record, self._run_args["artifact_search_dirs"])
                self._check_cancel(record, cancel, "discovery")
                self._stage_validation(record, self._run_args["build_dir"])
                self._check_cancel(record, cancel, "validation")
                self._stage_manifest(record)
                self._check_cancel(record, cancel, "manifest")
                self._stage_preview(record)
            except _WorkflowFinished as finished:
                return finished.record
            except Exception as exc:
                # Unexpected failure — preserve diagnostics, sanitize message.
                message = f"{exc.__class__.__name__}: {str(exc)[:300]}"
                try:
                    record.transition(WorkflowState.FAILED, message)
                except Exception:
                    pass
                record.record_stage(StageRecord(
                    name="internal", status="failed", started_at=utc_now(), finished_at=utc_now(),
                    error=message))
                self._bus.emit(record.workflow_id, EventType.WORKFLOW_FAILED, "workflow",
                               f"Workflow failed: {message}")
                self._persist()
                return record

            # happy path completion
            record.transition(WorkflowState.DRY_RUN_COMPLETED, "dry-run finished: preview ready, no blocking issues")
            self._emit_state(record, "dry-run completed")
            self._bus.emit(record.workflow_id, EventType.DRY_RUN_COMPLETED, "workflow",
                           "Dry-run completed — nothing was published.",
                           {"preview_path": record.preview_path})
            self._persist()
            return record
        finally:
            release_workflow(record.workflow_id, lock)

    # -- helpers --------------------------------------------------------------

    @staticmethod
    def _new_workflow_id() -> str:
        stamp = datetime.now(timezone.utc).strftime("%Y%m%d%H%M%S")
        import uuid
        return f"wf-{stamp}-{uuid.uuid4().hex[:6]}"

    def _effective_store(self) -> WorkflowStore | None:
        """Return the store to persist into, or None while the root is unknown."""
        if self._store is not None:
            return self._store
        root = self._workspace_root_override
        if root is None:
            if self._config_obj is None:
                return None
            root = self._config_obj.resolved_workspace_root
        root = Path(root)
        if self._store_cache is None or self._store_cache_root != root:
            self._store_cache = WorkflowStore(root)
            self._store_cache_root = root
        return self._store_cache

    def _persist(self) -> None:
        if self._record is None:
            return
        store = self._effective_store()
        if store is not None:
            store.save(self._record)

    def _emit_state(self, record: WorkflowRecord, message: str) -> None:
        self._bus.emit(record.workflow_id, EventType.STATE_CHANGED, "workflow", message,
                       {"state": record.state.value})

    def _transition(self, record: WorkflowRecord, target: WorkflowState, reason: str) -> None:
        record.transition(target, reason)
        self._emit_state(record, f"{target.value}: {reason}")
        self._persist()

    def _check_cancel(self, record: WorkflowRecord, cancel: threading.Event, stage: str) -> None:
        if cancel.is_set():
            record.cancel_requested = True
            self._transition(record, WorkflowState.CANCELLED, f"cancelled by user before stage '{stage}'")
            self._bus.emit(record.workflow_id, EventType.WORKFLOW_CANCELLED, stage,
                           "Workflow cancelled; completed stages preserved.")
            self._persist()
            raise _WorkflowFinished(record)

    # -- stages -----------------------------------------------------------------

    def _stage_config(self, record: WorkflowRecord) -> None:
        self._transition(record, WorkflowState.CONFIG_LOADING, "loading release configuration")
        try:
            if self._config is not None:
                config = self._config
            elif self._config_path is not None:
                config = ReleaseConfig.load(self._config_path)
            else:
                raise StageBlocked("No release configuration provided (config_path or config required).")
        except StageBlocked:
            raise
        except Exception as exc:
            raise StageBlocked(f"Configuration could not be loaded: {exc.__class__.__name__}: {exc}") from exc

        self._config_obj = config
        record.version = config.version.strip() or record.version
        record.channel = config.channel
        self._bus.emit(record.workflow_id, EventType.STAGE_STARTED, "config",
                       f"Validating configuration for {config.version or '?'}")

        self._transition(record, WorkflowState.CONFIG_VALIDATING, "running configuration validation")
        issues = config.validate()
        errors = [str(i) for i in issues if i.severity == "error"]
        warnings = [str(i) for i in issues if i.severity == "warning"]
        record.warnings.extend(warnings)
        for warning in warnings:
            self._bus.emit(record.workflow_id, EventType.VALIDATION_WARNING, "config", warning)

        stage = StageRecord(name="config", status="completed", started_at=utc_now(),
                            finished_at=utc_now(), summary=f"{len(issues)} issue(s): {len(errors)} error(s)",
                            data={"issues": [i.to_dict() if hasattr(i, 'to_dict') else str(i) for i in issues]})
        if errors:
            stage.status = "blocked"
            stage.error = "; ".join(errors[:5])
            record.blocking_issues.extend(f"config: {e}" for e in errors)
            record.record_stage(stage)
            self._transition(record, WorkflowState.BLOCKED, f"configuration invalid: {errors[0]}")
            self._bus.emit(record.workflow_id, EventType.WORKFLOW_BLOCKED, "config",
                           f"Blocked: {len(errors)} configuration error(s).", {"issues": errors})
            self._persist()
            raise _WorkflowFinished(record)

        # Build the typed plan while still in a blockable state — plan errors
        # are configuration-class problems and must end BLOCKED, not FAILED.
        try:
            self._plan = build_plan(
                config,
                build_dir=self._run_args.get("build_dir"),
                artifact_search_dirs=self._run_args.get("artifact_search_dirs", ()),
                remote_inspection=self._run_args.get("remote_inspection", False),
            )
        except Exception as exc:
            issues = [str(i) for i in getattr(exc, "issues", [str(exc)])]
            stage.status = "blocked"
            stage.error = "; ".join(issues[:5])
            record.blocking_issues.extend(f"plan: {i}" for i in issues)
            record.record_stage(stage)
            self._transition(record, WorkflowState.BLOCKED, f"release plan invalid: {issues[0]}")
            self._bus.emit(record.workflow_id, EventType.WORKFLOW_BLOCKED, "plan",
                           "Blocked: release plan could not be built.", {"issues": issues})
            self._persist()
            raise _WorkflowFinished(record)

        record.record_stage(stage)
        self._transition(record, WorkflowState.CONFIG_VALIDATED, "configuration valid")

    def _stage_workspace(self, record: WorkflowRecord) -> None:
        self._transition(record, WorkflowState.WORKSPACE_PREPARING, "creating isolated release workspace")
        config = self._config_obj
        root = self._workspace_root_override or config.resolved_workspace_root
        try:
            ws = ReleaseWorkspace.create(
                config.version.strip(), root=root,
                metadata={"channel": config.channel, "source_ref": config.source_ref,
                          "workflow_id": record.workflow_id},
            )
        except WorkspaceConflictError as exc:
            record.blocking_issues.append(f"workspace: {exc}")
            record.record_stage(StageRecord(name="workspace", status="blocked", started_at=utc_now(),
                                            finished_at=utc_now(), error=str(exc)))
            self._transition(record, WorkflowState.BLOCKED, f"workspace conflict: {exc}")
            self._bus.emit(record.workflow_id, EventType.WORKFLOW_BLOCKED, "workspace", str(exc))
            self._persist()
            raise _WorkflowFinished(record)
        except Exception as exc:
            raise StageFailed(f"Workspace creation failed: {exc}") from exc

        self._workspace = ws
        # R3: snapshot the exact config that produced this workspace so the
        # candidate identity can bind to a config digest later.
        try:
            atomic_write_json(ws.subdir("config") / "release-config.snapshot.json",
                              config.to_dict())
        except OSError as exc:
            record.warnings.append(f"config snapshot write failed: {exc.__class__.__name__}")
        record.record_stage(StageRecord(
            name="workspace", status="completed", started_at=utc_now(), finished_at=utc_now(),
            summary=str(ws.path), data={"workspace_path": str(ws.path)}))
        self._transition(record, WorkflowState.WORKSPACE_READY, f"workspace ready at {ws.path}")

    def _stage_source(self, record: WorkflowRecord, remote: bool) -> None:
        self._transition(record, WorkflowState.SOURCE_INSPECTING, "inspecting source reference (read-only)")
        config = self._config_obj
        info: dict[str, Any] = {}
        try:
            info = dict(self._inspector.inspect(config.source_ref))
        except Exception as exc:
            info = {"source": "local-git", "error": f"{exc.__class__.__name__}: {exc}",
                    "source_ref": config.source_ref, "resolved_commit": ""}
            record.warnings.append(f"source: could not resolve '{config.source_ref}' locally ({info['error']})")
            self._bus.emit(record.workflow_id, EventType.VALIDATION_WARNING, "source",
                           record.warnings[-1])

        if remote:
            client = self._github
            if client is None:
                # Lazy anonymous GET-only client — the repo is public; no token needed.
                from core.github_client import GitHubClient
                client = GitHubClient(config.repository_owner, config.repository_name)
            try:
                remote_info = client.get_ref(f"heads/{config.source_ref}")
                info["remote_head"] = remote_info.get("object", {}).get("sha", "")
                info["remote_inspection"] = "github-get-only"
            except Exception as exc:
                record.warnings.append(f"source: remote inspection failed ({exc.__class__.__name__})")
        info["repository"] = f"{config.repository_owner}/{config.repository_name}"
        self._source_info = info

        record.record_stage(StageRecord(
            name="source", status="completed", started_at=utc_now(), finished_at=utc_now(),
            summary=f"{config.source_ref} -> {info.get('resolved_commit', '?')[:12]}",
            data=info))
        self._transition(record, WorkflowState.SOURCE_READY, "source reference inspected")

    # -- artifact discovery -----------------------------------------------------

    def _stage_discovery(self, record: WorkflowRecord, search_dirs) -> None:
        self._transition(record, WorkflowState.ARTIFACT_DISCOVERY, "discovering local release artifacts")
        config = self._config_obj
        self._artifacts = []
        seen: set[str] = set()

        def add_file(path: Path, role: str, notes: str = "") -> None:
            try:
                resolved = path.resolve()
            except OSError:
                return
            key = str(resolved).lower()
            if key in seen or not resolved.is_file():
                return
            seen.add(key)
            try:
                size = resolved.stat().st_size
                mtime = resolved.stat().st_mtime
            except OSError:
                size, mtime = 0, 0.0
            arch = ""
            if role == "app_package":
                arch = "arm64" if "arm64" in resolved.name.lower() else "x64"
            digest = ""
            try:
                digest = sha256_file(resolved)
            except OSError:
                pass
            self._artifacts.append(DiscoveredArtifact(
                role=role, path=resolved, name=resolved.name,
                size=size, mtime=mtime, sha256=digest, architecture=arch, notes=notes))

        # 1. Explicit asset specs from config (paths relative to repo root or absolute)
        for spec in config.assets:
            candidate = Path(spec.path)
            if not candidate.is_absolute():
                candidate = PROJECT_ROOT / candidate
            role = {"app": "app_package", "installer": "installer", "checksum": "checksum"}.get(spec.role, spec.role)
            add_file(candidate, role, notes=f"from config asset spec ({spec.architecture})")

        # 2. Search directories
        for directory in search_dirs:
            root = Path(directory)
            if not root.is_dir():
                record.warnings.append(f"discovery: search dir not found: {root}")
                continue
            for path in sorted(root.iterdir()):
                if not path.is_file():
                    continue
                name = path.name
                lname = name.lower()
                if lname.startswith("marwanaos-setup-") and lname.endswith(".exe"):
                    add_file(path, "installer")
                elif lname.endswith(".zip") and lname.startswith("marwanaos"):
                    add_file(path, "app_package")
                elif lname.startswith("shasums") or lname == "sha256sums.txt":
                    add_file(path, "checksum")
                elif lname.startswith("updater_manifest") and lname.endswith(".json"):
                    add_file(path, "manifest_candidate")

        # 3. Release notes (always tracked, even though not an "asset")
        notes_candidate = Path(config.release_notes_path)
        if not notes_candidate.is_absolute():
            notes_candidate = PROJECT_ROOT / notes_candidate
        add_file(notes_candidate, "notes")

        record.artifacts = [a.to_dict() for a in self._artifacts]
        counts: dict[str, int] = {}
        for a in self._artifacts:
            counts[a.role] = counts.get(a.role, 0) + 1
        record.record_stage(StageRecord(
            name="discovery", status="completed", started_at=utc_now(), finished_at=utc_now(),
            summary=f"{len(self._artifacts)} artifact(s): {counts}",
            data={"counts": counts,
                  "search_dirs": [str(d) for d in search_dirs]}))
        self._transition(record, WorkflowState.ARTIFACTS_DISCOVERED, f"discovered {counts}")

    # -- validation ----------------------------------------------------------------

    def _stage_validation(self, record: WorkflowRecord, build_dir) -> None:
        self._transition(record, WorkflowState.ARTIFACT_VALIDATING, "validating discovered artifacts")
        config = self._config_obj
        validator = ArtifactValidator(expected_version=config.version.strip(),
                                      expected_architecture="x64")
        reports: list[ValidationReport] = []

        # release notes
        notes_path = Path(config.release_notes_path)
        if not notes_path.is_absolute():
            notes_path = PROJECT_ROOT / notes_path
        reports.append(validator.validate_release_notes(notes_path, expected_version=config.version.strip()))

        # per-artifact validation
        for artifact in self._artifacts:
            if artifact.role == "app_package":
                rep = validator.validate_zip(
                    artifact.path,
                    expected_version=config.version.strip(),
                    expected_sha256=artifact.sha256 or None,
                )
                reports.append(rep)
            elif artifact.role == "installer":
                rep = validator.validate_installer(artifact.path, expected_version=config.version.strip())
                reports.append(rep)
            elif artifact.role == "checksum":
                pass  # informational only in R2 — not a validation gate
            elif artifact.role == "notes":
                pass  # already covered
            elif artifact.role == "manifest_candidate":
                pass  # discovered manifests are reference-only in R2

        # optional build-dir validation
        if build_dir:
            reports.append(validator.validate_build_dir(build_dir))

        # version consistency across known sources
        sources: dict[str, str | None] = {
            "release_config": config.version.strip(),
            "version.json": self._read_repo_version(),
        }
        zip_versions = []
        for artifact in self._artifacts:
            if artifact.role == "app_package":
                v = self._zip_version(artifact.path)
                zip_versions.append(v)
                sources[f"zip:{artifact.name}"] = v
        for artifact in self._artifacts:
            if artifact.role == "installer":
                sources[f"installer:{artifact.name}"] = config.version.strip() if config.version.strip() in artifact.name else None
        reports.append(validator.validate_version_consistency(sources))

        # aggregate
        all_failures: list[str] = []
        all_warnings: list[str] = []
        total = {"PASS": 0, "WARNING": 0, "FAIL": 0, "SKIPPED": 0}
        for rep in reports:
            for r in rep.results:
                total[r.status] = total.get(r.status, 0) + 1
                if r.status == STATUS_FAIL:
                    all_failures.append(f"{rep.subject}:{r.check_id}: {r.message}")
                elif r.status == STATUS_WARNING:
                    all_warnings.append(f"{rep.subject}:{r.check_id}: {r.message}")
        record.warnings.extend(all_warnings[:50])
        self._reports = {rep.subject: rep for rep in reports}
        for artifact in self._artifacts:
            # mark per-artifact status from its dedicated report
            for rep in reports:
                if rep.subject.endswith(artifact.name) or artifact.name in rep.subject:
                    artifact.validation_status = "fail" if not rep.ok else ("warning" if rep.warnings else "pass")

        stage = StageRecord(
            name="validation", status="completed", started_at=utc_now(), finished_at=utc_now(),
            summary=f"{total['PASS']} pass / {total['WARNING']} warn / {total['FAIL']} fail",
            data={"totals": total, "reports": {s: r.to_dict() for s, r in self._reports.items()}})
        if all_failures:
            stage.status = "blocked"
            stage.error = f"{len(all_failures)} blocking validation failure(s)"
            record.blocking_issues.extend(f"validation: {f}" for f in all_failures[:50])
            record.artifacts = [a.to_dict() for a in self._artifacts]
            record.record_stage(stage)
            self._transition(record, WorkflowState.BLOCKED,
                             f"artifact validation failed: {all_failures[0]}")
            self._bus.emit(record.workflow_id, EventType.WORKFLOW_BLOCKED, "validation",
                           f"Blocked by {len(all_failures)} validation failure(s).",
                           {"failures": all_failures[:20]})
            self._persist()
            raise _WorkflowFinished(record)

        record.artifacts = [a.to_dict() for a in self._artifacts]
        record.record_stage(stage)
        self._transition(record, WorkflowState.ARTIFACTS_VALIDATED,
                         f"validation passed ({total['WARNING']} warning(s))")

    @staticmethod
    def _read_repo_version() -> str | None:
        try:
            data = json.loads((PROJECT_ROOT / "version.json").read_text(encoding="utf-8"))
            return str(data.get("version"))
        except Exception:
            return None

    @staticmethod
    def _zip_version(package: Path) -> str | None:
        import tempfile
        from updater.package import extract_package, package_version
        try:
            with tempfile.TemporaryDirectory(prefix="marwanaos-ver-") as tmp:
                return package_version(extract_package(package, Path(tmp) / "s"))
        except Exception:
            return None

    # -- manifest candidate ---------------------------------------------------------

    def _stage_manifest(self, record: WorkflowRecord) -> None:
        self._transition(record, WorkflowState.MANIFEST_PREPARING, "preparing unsigned manifest candidate")
        config = self._config_obj

        # select validated app packages only
        candidates = [
            a for a in self._artifacts
            if a.role == "app_package" and a.validation_status == "pass"
        ]
        if not candidates:
            record.blocking_issues.append("manifest: no validated updater-installable package found")
            record.record_stage(StageRecord(name="manifest", status="blocked", started_at=utc_now(),
                                            finished_at=utc_now(), error="no validated app package"))
            self._transition(record, WorkflowState.BLOCKED,
                             "no validated app package for manifest candidate")
            self._bus.emit(record.workflow_id, EventType.WORKFLOW_BLOCKED, "manifest",
                           "Blocked: no validated app package.")
            self._persist()
            raise _WorkflowFinished(record)

        notes_text = ""
        notes_path = Path(config.release_notes_path)
        if not notes_path.is_absolute():
            notes_path = PROJECT_ROOT / notes_path
        try:
            notes_text = notes_path.read_text(encoding="utf-8")
        except OSError:
            pass

        asset_files = []
        for artifact in candidates:
            arch = artifact.architecture or "x64"
            # honor explicit config asset-spec architecture when path matches
            for spec in config.assets:
                if Path(spec.path).name == artifact.name:
                    arch = spec.architecture or arch
            asset_files.append(AssetInput(artifact.path, arch))

        # R6B: validated installers become installer_assets[] entries —
        # downloadable setup installers, NEVER updater packages.
        installer_assets = []
        for artifact in self._artifacts:
            if artifact.role == "installer" \
                    and artifact.validation_status == "pass":
                try:
                    installer_assets.append(installer_asset_for_file(
                        artifact.path,
                        download_base_url=config.release_download_url,
                        architecture=artifact.architecture or None,
                        version=config.version.strip()))
                except ManifestPipelineError as exc:
                    record.warnings.append(
                        f"installer asset skipped ({artifact.name}): {exc}")

        try:
            candidate = manifest_for_files(
                version=config.version.strip(),
                channel=config.channel,
                asset_files=asset_files,
                download_base_url=config.release_download_url,
                release_notes=notes_text,
                minimum_version=config.minimum_version,
                installer_assets=installer_assets or None,
            )
        except ManifestPipelineError as exc:
            record.record_stage(StageRecord(name="manifest", status="failed", started_at=utc_now(),
                                            finished_at=utc_now(), error=str(exc)))
            raise StageFailed(f"Manifest candidate build failed: {exc}") from exc

        # write candidate into workspace (never the live manifest)
        ws = self._workspace
        candidate_path = ws.subdir("manifest") / "updater_manifest.candidate.json"
        atomic_write_json(candidate_path, candidate)
        self._manifest_candidate = candidate

        # validate candidate through strict schema (unsigned ok at this stage)
        validator = ArtifactValidator(expected_version=config.version.strip())
        rep = validator.validate_manifest_dict(candidate, require_signature=False)
        if not rep.ok:
            issues = [r.message for r in rep.failures]
            record.blocking_issues.extend(f"manifest: {i}" for i in issues)
            record.record_stage(StageRecord(name="manifest", status="blocked", started_at=utc_now(),
                                            finished_at=utc_now(), error="; ".join(issues)))
            self._transition(record, WorkflowState.BLOCKED, f"manifest candidate invalid: {issues[0]}")
            self._bus.emit(record.workflow_id, EventType.WORKFLOW_BLOCKED, "manifest",
                           "Blocked: manifest candidate failed schema validation.", {"issues": issues})
            self._persist()
            raise _WorkflowFinished(record)

        # informational: generate version-injected installer script (no build)
        iss_path = ""
        try:
            generated = render_installer_script(config.version.strip(),
                                                output_path=ws.subdir("config") / "MarwanaOS.generated.iss")
            iss_path = str(generated)
        except Exception as exc:
            record.warnings.append(f"installer script generation skipped: {exc.__class__.__name__}")

        record.record_stage(StageRecord(
            name="manifest", status="completed", started_at=utc_now(), finished_at=utc_now(),
            summary=f"candidate with {len(candidate['assets'])} asset(s), unsigned",
            data={"candidate_path": str(candidate_path), "assets": len(candidate["assets"]),
                  "generated_iss": iss_path}))
        self._transition(record, WorkflowState.MANIFEST_PREPARED,
                         f"unsigned manifest candidate written ({len(candidate['assets'])} assets)")

    # -- preview ---------------------------------------------------------------------

    def _stage_preview(self, record: WorkflowRecord) -> None:
        self._transition(record, WorkflowState.PREVIEW_GENERATING, "generating publication preview")
        config = self._config_obj
        ws = self._workspace

        preview_artifacts: list[PreviewArtifact] = []
        installer_entry: PreviewArtifact | None = None
        installer_entries: list[PreviewArtifact] = []
        for artifact in self._artifacts:
            entry = PreviewArtifact(
                role=artifact.role, filename=artifact.name, path=str(artifact.path),
                size_bytes=artifact.size, sha256=artifact.sha256,
                architecture=artifact.architecture,
                validation_status=artifact.validation_status, notes=artifact.notes)
            if artifact.role == "installer":
                installer_entries.append(entry)
                if installer_entry is None:
                    installer_entry = entry
            elif artifact.role != "manifest_candidate":
                preview_artifacts.append(entry)

        # fill sha256 for artifacts discovered before hashing (compute now if empty)
        for entry in preview_artifacts:
            if not entry.sha256:
                try:
                    entry.sha256 = sha256_file(Path(entry.path))
                except OSError:
                    entry.sha256 = ""

        totals = {"PASS": 0, "WARNING": 0, "FAIL": 0, "SKIPPED": 0}
        for rep in self._reports.values():
            for r in rep.results:
                totals[r.status] = totals.get(r.status, 0) + 1

        blocking = list(record.blocking_issues)
        readiness = PreviewReadiness.BLOCKED if blocking else PreviewReadiness.READY_FOR_REVIEW

        notes_summary = ""
        notes_path = Path(config.release_notes_path)
        if not notes_path.is_absolute():
            notes_path = PROJECT_ROOT / notes_path
        try:
            notes_summary = notes_path.read_text(encoding="utf-8")[:500]
        except OSError:
            notes_summary = ""

        preview = ReleasePreview(
            workflow_id=record.workflow_id,
            version=config.version.strip(),
            channel=config.channel,
            repository=f"{config.repository_owner}/{config.repository_name}",
            source_ref=config.source_ref,
            source_commit=self._source_info.get("resolved_commit", config.source_commit),
            architectures=list(config.architectures),
            release_notes_summary=notes_summary,
            minimum_version=config.minimum_version,
            download_base_url=config.release_download_url,
            manifest_url=config.resolved_manifest_url,
            artifacts=preview_artifacts,
            installer=installer_entry,
            installers=installer_entries,
            manifest_candidate=self._manifest_candidate,
            validation_summary=totals,
            blocking_issues=blocking,
            warnings=list(record.warnings),
            operations_not_performed=list(OPERATIONS_NEVER_PERFORMED),
            readiness=readiness,
            generated_at=utc_now(),
        )

        preview_path = ws.subdir("reports") / "dry-run-preview.json"
        preview.write(preview_path)
        # human-readable report
        report_path = ws.subdir("reports") / "dry-run-report.md"
        report_path.write_text(self._render_markdown_report(preview, record), encoding="utf-8")

        record.preview_path = str(preview_path)
        record.record_stage(StageRecord(
            name="preview", status="completed", started_at=utc_now(), finished_at=utc_now(),
            summary=f"preview written; readiness={readiness.value}",
            data={"preview_path": str(preview_path), "report_path": str(report_path),
                  "readiness": readiness.value}))
        self._transition(record, WorkflowState.PREVIEW_READY, f"preview ready ({readiness.value})")
        self._bus.emit(record.workflow_id, EventType.PREVIEW_READY, "preview",
                       f"Publication preview written to {preview_path}",
                       {"readiness": readiness.value})

    @staticmethod
    def _render_markdown_report(preview: ReleasePreview, record: WorkflowRecord) -> str:
        lines = [
            "# MarwanaOS Release Dry-Run Report",
            "",
            f"**DRY-RUN ONLY — NOTHING HAS BEEN PUBLISHED.**",
            "",
            f"- Workflow: `{record.workflow_id}`",
            f"- Version: **{preview.version}** ({preview.channel})",
            f"- Repository: {preview.repository}",
            f"- Source: `{preview.source_ref}` @ `{preview.source_commit[:12] if preview.source_commit else '?'}`",
            f"- Readiness: **{preview.readiness.value}**",
            f"- Minimum version: {preview.minimum_version or '(none)'}",
            "",
            "## Artifacts",
        ]
        for a in preview.artifacts:
            lines.append(f"- `{a.filename}` — {a.role}, {a.size_bytes} bytes, sha256 `{a.sha256[:16]}…`, validation: {a.validation_status}")
        if preview.installer:
            i = preview.installer
            lines.append(f"- `{i.filename}` — installer (NOT updater-installable), {i.size_bytes} bytes, sha256 `{i.sha256[:16]}…`, validation: {i.validation_status}")
        lines += [
            "",
            "## Validation summary",
            f"- PASS: {preview.validation_summary.get('PASS', 0)} · WARNING: {preview.validation_summary.get('WARNING', 0)} · FAIL: {preview.validation_summary.get('FAIL', 0)} · SKIPPED: {preview.validation_summary.get('SKIPPED', 0)}",
            "",
            "## Blocking issues",
        ]
        lines += [f"- {issue}" for issue in preview.blocking_issues] or ["- none"]
        lines += ["", "## Warnings", *([f"- {w}" for w in preview.warnings[:50]] or ["- none"]), ""]
        lines += ["## Operations explicitly NOT performed", *[f"- {op}" for op in preview.operations_not_performed], ""]
        return "\n".join(lines)


class _WorkflowFinished(Exception):
    """Internal control-flow: workflow reached a terminal state."""

    def __init__(self, record: WorkflowRecord):
        super().__init__(record.state.value)
        self.record = record
