# MarwanaOS Release Management — Phase R2

**Follow-up:** Phase R3A+R3B (candidate identity, approval, integrity gates,
passive publication plan — still no publication) is documented in
`RELEASE_MANAGEMENT_R3.md` / `RELEASE_MANAGEMENT_R3_REPORT.md`.

Local release orchestrator, explicit state machine, dry-run preview and
recovery foundations. **R2 cannot publish anything.** The only terminal
success state is `DRY_RUN_COMPLETED`; no publication capability exists in
code, CLI, or event model.

Builds directly on the R1 foundations (`RELEASE_MANAGEMENT_R1.md`):
`ReleaseConfig`, `ReleaseWorkspace`, GET-only `GitHubClient`,
`ArtifactValidator`, `release_manifesting`, `installer_script`.

---

## 1. Architecture

```
tools/release_manager.py          CLI (no Tkinter): dry-run | validate | inspect | recover
        │
        ▼
core/release_orchestrator.py      ReleaseOrchestrator — stage sequencing, DI, locking
        │        uses (never duplicates)
        ├── core/release_state.py      WorkflowState enum, TRANSITIONS table,
        │                              WorkflowRecord, atomic JSON, WorkflowStore,
        │                              per-workflow locks
        ├── core/release_plan.py       ReleasePlan — typed, validated run description
        ├── core/release_events.py     EventBus / ReleaseEvent / EventType (UI-free)
        ├── core/release_preview.py    ReleasePreview — JSON preview model + disclaimer
        ├── core/release_recovery.py   read-only assessment of persisted workflows
        ├── R1: release_config / release_workspace / artifact_validator /
        │       release_manifesting / installer_script / github_client (GET-only)
        └── updater.integrity.sha256_file, updater.package (read-only reuse)
```

Separation of concerns: the orchestrator owns *sequencing and gates*; every
content check stays inside the R1 `ArtifactValidator`; manifest bytes come
from `release_manifesting`; the state machine knows nothing about artifacts.

## 2. State machine

`core/release_state.py` defines `WorkflowState` (19 states) and an explicit
`TRANSITIONS` table. Happy path is linear; every started state may go to
`FAILED` or `CANCELLED`; `BLOCKED` is reachable **only** from work states
(`CONFIG_LOADING`, `CONFIG_VALIDATING`, `WORKSPACE_PREPARING`,
`SOURCE_INSPECTING`, `ARTIFACT_VALIDATING`, `MANIFEST_PREPARING`,
`PREVIEW_GENERATING`) — never from a `*_READY`/`*_VALIDATED`/`*_DISCOVERED`
state, and never into `DRY_RUN_COMPLETED` from any terminal state.

Terminal states (`DRY_RUN_COMPLETED`, `BLOCKED`, `FAILED`, `CANCELLED`) have
no outgoing transitions. `CREATED` may only advance to `CONFIG_LOADING` or
be cancelled — it cannot fail (nothing has started).

Every `WorkflowRecord.transition()` is validated against the table, is
timestamped, and appends a `StateHistoryEntry(state, timestamp, reason)`.
Terminal transitions stamp `finished_at`.

### Transition table (condensed)

| From | To |
|---|---|
| CREATED | CONFIG_LOADING, CANCELLED |
| CONFIG_LOADING | CONFIG_VALIDATING, BLOCKED, FAILED, CANCELLED |
| CONFIG_VALIDATING | CONFIG_VALIDATED, BLOCKED, FAILED, CANCELLED |
| CONFIG_VALIDATED | WORKSPACE_PREPARING, FAILED, CANCELLED |
| WORKSPACE_PREPARING | WORKSPACE_READY, BLOCKED, FAILED, CANCELLED |
| WORKSPACE_READY | SOURCE_INSPECTING, FAILED, CANCELLED |
| SOURCE_INSPECTING | SOURCE_READY, BLOCKED, FAILED, CANCELLED |
| SOURCE_READY | ARTIFACT_DISCOVERY, FAILED, CANCELLED |
| ARTIFACT_DISCOVERY | ARTIFACTS_DISCOVERED, FAILED, CANCELLED |
| ARTIFACTS_DISCOVERED | ARTIFACT_VALIDATING, FAILED, CANCELLED |
| ARTIFACT_VALIDATING | ARTIFACTS_VALIDATED, BLOCKED, FAILED, CANCELLED |
| ARTIFACTS_VALIDATED | MANIFEST_PREPARING, FAILED, CANCELLED |
| MANIFEST_PREPARING | MANIFEST_PREPARED, BLOCKED, FAILED, CANCELLED |
| MANIFEST_PREPARED | PREVIEW_GENERATING, FAILED, CANCELLED |
| PREVIEW_GENERATING | PREVIEW_READY, BLOCKED, FAILED, CANCELLED |
| PREVIEW_READY | DRY_RUN_COMPLETED, FAILED, CANCELLED |
| DRY_RUN_COMPLETED / BLOCKED / FAILED / CANCELLED | — (terminal) |

Invariants enforced by construction + tests: one authoritative state, every
transition timestamped with a reason, blocking issues accumulate in
`record.blocking_issues` and are never cleared, a blocked/failed/cancelled
workflow keeps `finished_at` and its stage errors, and no code path can emit
a "published" claim (`DRY_RUN_COMPLETED` is the maximum).

## 3. ReleasePlan (`core/release_plan.py`)

Frozen dataclass derived from `ReleaseConfig` + run arguments. Contains:
release id (`rel-<version>`), version, channel, source ref/commit,
architectures, notes path, workspace root/path, `ExpectedArtifact` rows
(app_package required; installer/checksum/manifest_candidate optional;
notes required), asset specs, download base URL, manifest URL,
minimum_version, remote-inspection flag, build dir, search dirs.

`build_plan()` re-runs `config.validate()` and raises `PlanError` (with the
error list) on any blocking config issue, missing search/build dirs, or
unsafe paths. The orchestrator builds the plan inside the config stage so
plan errors surface as `BLOCKED`, not `FAILED`.

## 4. Orchestrator stages

`ReleaseOrchestrator` takes explicit dependencies: `config` or
`config_path`, `workspace_root` override, `store` (WorkflowStore),
`github_client` (optional, GET-only), `source_inspector` (callable),
`event_sink`/`event_sinks`. `run()` executes:

1. **config** — load + `validate()`; errors → BLOCKED with per-issue
   blocking entries; warnings preserved. Then `build_plan()`.
2. **workspace** — `ReleaseWorkspace.create()` (conflict → BLOCKED, never
   overwrites); records `workspace_path`.
3. **source** — `LocalGitInspector` (`git rev-parse`/`status --porcelain`,
   read-only, never touches the working tree) or injected inspector.
   Optional `remote_inspection` uses only `client.get_ref()` — GET-only.
   Unresolvable refs become warnings, not failures.
4. **discovery** — explicit `config.assets` specs first, then scan
   `artifact_search_dirs` for `MarwanaOS-*.zip` (app_package),
   `MarwanaOS-Setup-*.exe` (installer), `SHA256SUMS*`/`shasums*`
   (checksum), `updater_manifest*.json` (reference-only). Notes always
   tracked. Records path/size/mtime/sha256/architecture per artifact.
5. **validation** — delegates entirely to `ArtifactValidator`:
   release notes, per-artifact zip/installer checks, optional build dir,
   version-consistency across config/version.json/zips/installers. Any
   FAIL → BLOCKED; warnings accumulate; per-artifact `validation_status`
   stamped pass/warning/fail.
6. **manifest** — builds an **unsigned** candidate via
   `manifest_for_files()` using only `validation_status == "pass"`
   app_packages (installers can never enter `assets[]`); writes
   `<workspace>/manifest/updater_manifest.candidate.json` atomically;
   re-validates through `validate_manifest_dict(require_signature=False)`;
   also renders a version-injected `.iss` into `config/` (no build).
   No validated package → BLOCKED.
7. **preview** — `ReleasePreview` → `reports/dry-run-preview.json` +
   `dry-run-report.md`; emits `PREVIEW_READY`.
8. **completion** — `DRY_RUN_COMPLETED` only if zero blocking issues
   remain (guaranteed by stage gates).

Error taxonomy: `StageBlocked` → BLOCKED (validation gate),
`StageFailed`/unexpected → FAILED (sanitized `ExcType: msg[:300]` +
`internal` stage record), `cancel_event` → CANCELLED between stages
(completed stages preserved, workspace untouched).

## 5. Concurrency & idempotency

- `acquire_workflow(workflow_id)` — narrow per-ID `threading.Lock`,
  non-blocking; duplicates raise `WorkflowBusyError`. No global lock.
- Workflow IDs are `wf-<utcstamp>-<rand6>` unless injected.
- Workspaces conflict instead of overwriting (R1 semantics) — a second
  dry-run for the same version BLOCKs at the workspace stage.
- State is persisted after every transition (atomic write), so an
  interrupted run is always inspectable.

## 6. Events (`core/release_events.py`)

`EventBus` fans out immutable `ReleaseEvent`s (unique `evt-NNNNNN` id,
workflow id, ISO timestamp, `EventType`, stage, message, metadata) to
pluggable sinks with a bounded history buffer (500). Broken sinks are
isolated. `EventType` covers the full lifecycle incl. `WORKFLOW_BLOCKED`,
`WORKFLOW_FAILED`, `WORKFLOW_CANCELLED`, `PREVIEW_READY`,
`DRY_RUN_COMPLETED`. No Tkinter anywhere in `core/release_*.py`
(test-enforced).

## 7. Preview (`core/release_preview.py`)

JSON-serializable `ReleasePreview`: disclaimer
(`DRY-RUN ONLY — NOTHING HAS BEEN PUBLISHED.`), version/channel/repo/
source ref+commit/architectures, notes summary, minimum version, download
+ manifest URLs, per-artifact entries (role, filename, path, size, sha256,
arch, validation_status), separate `installer` entry, unsigned
`manifest_candidate`, validation totals, blocking issues, warnings,
`operations_not_performed` list, `readiness`
(`NOT_READY`/`READY_FOR_REVIEW`/`BLOCKED` — never PUBLISHED/RELEASED).
No token/key/credential fields exist in the schema (test-enforced).

## 8. Persistence & recovery

- State file: `<effective workspace root>/_workflows/<workflow_id>.json`,
  schema_version 1. The store root follows the *effective* workspace root
  (CLI `--workspace-root` override or `config.workspace_root`) — state
  lives next to the workspace it describes. An explicitly injected
  `WorkflowStore` always wins (tests).
- `WorkflowRecord` persists: ids, version/channel, state, full history,
  per-stage `StageRecord`s (status/summary/data/error), artifact metadata
  incl. sha256, preview path, blocking issues, warnings, cancel flag,
  timestamps. **Never** tokens, keys, credential output, or env values.
- Atomicity: `atomic_write_json` → `mkstemp` in same dir → write+fsync →
  `os.replace`; temp file removed on failure; previous valid file survives
  (test-covered via injected `os.replace` failure).
- `core/release_recovery.py`: `assess_state_file()` / `inspect_workflows()`
  are strictly read-only. Verdicts: COMPLETED, INCOMPLETE, BLOCKED, FAILED,
  CANCELLED, CORRUPT (bad JSON/schema), MISSING (workspace or artifact
  gone), STALE (artifact hash changed since recording). Recovery never
  auto-resumes; it returns a recommendation only. Hash recheck uses
  `updater.integrity.sha256_file`.

## 9. CLI — `tools/release_manager.py`

```
python tools/release_manager.py dry-run --config <release-config.json>
        [--artifacts-dir DIR ...] [--build-dir DIR] [--workspace-root DIR] [--remote]
python tools/release_manager.py validate --config <file>
python tools/release_manager.py inspect [--state FILE | --workflow-id ID --root DIR]
python tools/release_manager.py recover [--root DIR]
```

Exit codes: `0` success · `1` usage/I/O · `2` BLOCKED · `3` FAILED ·
`4` CANCELLED · `5` recovery problem (corrupt/missing state). `--remote`
performs GET-only `get_ref` inspection via the anonymous-capable
`GitHubClient`; it cannot write. There is deliberately no
publish/upload/release/deploy/push/tag command (test-enforced).

## 10. Security boundaries

- GitHub: only `get_ref` is ever called, and only under `--remote`;
  `GitHubClient` remains strictly GET-only (R1 test contract unchanged).
- Signing: manifest candidate is unsigned; production key path is resolved
  by config but never read; tests use no keys at all.
- Filesystem: workspace subdir allow-list + traversal rejection (R1);
  discovery only *reads* artifact dirs; nothing is copied, moved, built,
  installed, or executed.
- State/preview JSON contain no secrets (schema + tests).

## 11. Test commands

```
.venv/Scripts/python.exe tools/test_release_state.py        # 23
.venv/Scripts/python.exe tools/test_release_events.py       # 9
.venv/Scripts/python.exe tools/test_release_preview.py      # 9
.venv/Scripts/python.exe tools/test_release_recovery.py     # 14
.venv/Scripts/python.exe tools/test_release_orchestrator.py # 19
.venv/Scripts/python.exe tools/test_release_cli.py          # 12
```

R1 regressions: `test_release_config` 25, `test_release_workspace` 12,
`test_github_client` 24, `test_artifact_validator` 31,
`test_manifest_pipeline` 27, `test_release_signing` 47,
`test_update_engine` 59, `test_auto_update_runtime` 23 — all green.

## 12. Known limitations

- `--remote` inspection is a single `get_ref`; no release/asset listing
  is wired into the orchestrator yet (client supports it, unused).
- Checksum files (`SHA256SUMS`) are discovered but not yet cross-verified
  against artifact hashes — informational only in R2.
- `installer_assets[]` schema migration remains deferred (R1 D3 finding);
  installer metadata lives only in the preview.
- Recovery recommends but cannot resume; an explicit resume action is a
  future-phase decision.
- No progress *within* a stage (`STAGE_PROGRESS` exists but stages are
  atomic today).
- State store root follows the effective workspace root; workflows for
  different workspace roots are inspected independently.

## 13. R3 recommendations

1. **Approval-gated publication planning** — only after explicit approval:
   extend preview → publish-plan diff, still without write calls.
2. **Checksum verification stage** — cross-check SHA256SUMS against
   artifact hashes as a validation gate.
3. **`installer_assets[]` manifest schema** (R1 D3) with client-side
   backward compatibility, signed coverage included.
4. **Recovery → explicit resume** for INCOMPLETE workflows (re-validate
   first; never trust stale hashes).
5. **Release Manager UI** consuming `EventBus` from a worker thread.
