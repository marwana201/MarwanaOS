# MarwanaOS Release Management — Phase R2 Report

**Phase:** R2 — Release Orchestrator & State Machine (local-only, dry-run mandatory)
**Status:** Complete — awaiting approval before any R3 work.
**Date:** 2026-12-03 · branch `main` @ `6372ac0` (+ uncommitted R2 files; no commits made)

---

## A. Executive summary

R2 delivers the local release workflow engine: a typed 19-state machine with
an explicit transition table, a dependency-injected `ReleaseOrchestrator`
that chains the seven R1 stages (config → workspace → source → discovery →
validation → manifest candidate → preview), a JSON publication preview with a
hard "nothing was published" disclaimer, atomic versioned state persistence,
read-only recovery assessment, structured UI-free events, cancellation, and
a Tkinter-free CLI. A real end-to-end dry-run was executed against fixture
artifacts and reached `DRY_RUN_COMPLETED` / exit 0.

**Nothing can be published by this code.** The terminal success state is
`DRY_RUN_COMPLETED`; the GitHub client remains strictly GET-only; the
manifest candidate is unsigned; no build/install/tag/push path exists.

## B. Architecture — modules delivered

| Module | Responsibility |
|---|---|
| `core/release_state.py` | `WorkflowState` (19 states), `TRANSITIONS` table, `can_transition`/`assert_transition`, `WorkflowRecord` + `StageRecord` + history, `atomic_write_json`, `WorkflowStore` (`<root>/_workflows/`), per-workflow `acquire_workflow`/`release_workflow` locks, `WorkflowBusyError` |
| `core/release_events.py` | `EventType` (12 types), immutable `ReleaseEvent`, `EventBus` (sinks + 500-event history, broken-sink isolation), `NullEventSink`, `event_to_dict_safe` |
| `core/release_plan.py` | frozen `ReleasePlan` + `ExpectedArtifact`, `build_plan()` → `PlanError` on blocking config/path issues |
| `core/release_preview.py` | `ReleasePreview`/`PreviewArtifact`/`PreviewReadiness` (`NOT_READY`/`READY_FOR_REVIEW`/`BLOCKED`), `DRY_RUN_DISCLAIMER`, `OPERATIONS_NEVER_PERFORMED`, JSON write |
| `core/release_orchestrator.py` | `ReleaseOrchestrator` (DI: config/config_path, workspace_root, store, github_client, source_inspector, sinks), `LocalGitInspector` (read-only git), stage methods, `StageBlocked`/`StageFailed`, `_WorkflowFinished` control flow, per-artifact `DiscoveredArtifact` |
| `core/release_recovery.py` | `assess_state_file`, `inspect_workflows`, `find_state_file`; verdicts COMPLETED/INCOMPLETE/BLOCKED/FAILED/CANCELLED/CORRUPT/MISSING/STALE; hash recheck; **no auto-resume** |
| `tools/release_manager.py` | CLI: `dry-run`, `validate`, `inspect`, `recover`; `PrintSink`; documented exit codes |
| `tools/test_release_{state,events,preview,recovery,orchestrator,cli}.py` | 86 new tests |

One integration fix during verification: the `WorkflowStore` root now
follows the *effective* workspace root (override or `config.workspace_root`)
instead of always defaulting to `%LOCALAPPDATA%` — state files live next to
the workspace they describe (found via live dry-run + `recover`).

## C. State machine — actual transition table

See `RELEASE_MANAGEMENT_R2.md` §2 for the full table. Summary:

- **Linear happy path:** CREATED → CONFIG_LOADING → CONFIG_VALIDATING →
  CONFIG_VALIDATED → WORKSPACE_PREPARING → WORKSPACE_READY →
  SOURCE_INSPECTING → SOURCE_READY → ARTIFACT_DISCOVERY →
  ARTIFACTS_DISCOVERED → ARTIFACT_VALIDATING → ARTIFACTS_VALIDATED →
  MANIFEST_PREPARING → MANIFEST_PREPARED → PREVIEW_GENERATING →
  PREVIEW_READY → **DRY_RUN_COMPLETED**
- **BLOCKED** reachable only from the 7 work states listed in §2 — never
  from `*_READY`/`*_VALIDATED`/`*_DISCOVERED`, never into
  `DRY_RUN_COMPLETED`.
- **FAILED / CANCELLED** reachable from every started state; CREATED can
  only advance or be cancelled.
- All four terminal states have **zero** outgoing transitions.
- Every transition is timestamped with a reason and appended to
  `record.history`; terminal states stamp `finished_at`.

Test coverage: every table entry exercised (`test_every_transition_in_table_is_legal`),
invalid transitions rejected incl. `BLOCKED/FAILED/CANCELLED → DRY_RUN_COMPLETED`
and all terminal exits, blockable-state set verified exhaustively.

## D. Orchestration — stage behavior

| Stage | Behavior |
|---|---|
| config | Load (`ReleaseConfig` object or `config_path`), `validate()`; errors → BLOCKED with `config:`-prefixed blocking issues; warnings → events + record. `build_plan()` errors also → BLOCKED. |
| workspace | `ReleaseWorkspace.create()` under effective root; `WorkspaceConflictError` → BLOCKED (never overwrites); other errors → FAILED via `StageFailed`. |
| source | `LocalGitInspector.inspect(source_ref)` → commit, HEAD, dirty count, `ref_is_head`, timestamp — pure `git rev-parse`/`status`, no fetch/checkout. `--remote` adds `client.get_ref("heads/<ref>")` only. Unresolvable ref → warning, stage still completes. |
| discovery | config `assets[]` specs (role-mapped) → search-dir scan (`MarwanaOS-*.zip`→app_package, `MarwanaOS-Setup-*.exe`→installer, `SHA256SUMS*`→checksum, `updater_manifest*.json`→reference) → notes. Dedup by resolved path; records size/mtime/sha256/arch. |
| validation | `ArtifactValidator` only: notes, `validate_zip` per app_package, `validate_installer` per installer, optional `validate_build_dir`, `validate_version_consistency` (config vs version.json vs zip vs installer). Any FAIL → BLOCKED; per-artifact status stamped. |
| manifest | Only `validation_status=="pass"` app_packages → `manifest_for_files()` (unsigned) → atomic write to `<ws>/manifest/updater_manifest.candidate.json` → `validate_manifest_dict(require_signature=False)` gate → informational `.iss` render into `config/`. |
| preview | `ReleasePreview` → `reports/dry-run-preview.json` + `dry-run-report.md`; readiness `READY_FOR_REVIEW` iff zero blocking issues. |

Cancellation is checked between stages (`cancel_event`); a cancelled run
keeps completed stage records and never deletes workspace content.

## E. Preview example (real output, sanitized paths trimmed)

```json
{
  "disclaimer": "DRY-RUN ONLY — NOTHING HAS BEEN PUBLISHED.",
  "workflow_id": "wf-20261203193126-6c877a",
  "version": "1.0.0-beta.5",
  "channel": "beta",
  "repository": "marwana201/MarwanaOS",
  "source_ref": "main",
  "source_commit": "6372ac0485fa0b1f2b8379c560f56a248dfa0957",
  "architectures": ["x64"],
  "minimum_version": "0.9.0",
  "readiness": "READY_FOR_REVIEW",
  "generated_at": "2026-12-03T19:31:26+00:00",
  "artifacts": [{
    "role": "app_package",
    "filename": "MarwanaOS-1.0.0-beta.5-win-x64.zip",
    "size_bytes": 1017,
    "sha256": "b835f7382c63bde9f564afb67d031151364836d7819b325e749a4b86cce94454",
    "architecture": "x64",
    "validation_status": "pass"
  }],
  "installer": {
    "role": "installer",
    "filename": "MarwanaOS-Setup-1.0.0-beta.5-win-x64.exe",
    "size_bytes": 2304,
    "sha256": "03a35457b406eb7907a61f2420f93333fcf292296a979496e8437ed9b2ad92db",
    "validation_status": "pass"
  },
  "manifest_candidate": {"version": "1.0.0-beta.5", "channel": "beta",
                         "asset_count": 1, "signed": false},
  "validation_summary": {"PASS": 20, "WARNING": 0, "FAIL": 0, "SKIPPED": 0},
  "operations_not_performed": [
    "No GitHub release was created, edited, published or deleted.",
    "No assets were uploaded anywhere.", "…"]
}
```

(Full artifact path, notes summary, warnings and the complete
`operations_not_performed` list are present in the real file.)

## F. Persistence & recovery

- **Location:** `<effective workspace root>/_workflows/<workflow_id>.json`;
  schema_version 1. Effective root = `--workspace-root` override else
  `config.workspace_root` (verified live: `recover --root <ws>` finds it).
- **Contents:** workflow/version ids, channel, state, `history[]`
  (state+timestamp+reason), `stages{}` (`StageRecord`: status, summary,
  data, error), `artifacts[]` (path/size/sha256/validation_status),
  `preview_path`, `blocking_issues`, `warnings`, `cancel_requested`,
  timestamps. No secrets of any kind.
- **Atomicity:** `mkstemp` (same dir) → write → `fsync` → `os.replace`;
  temp cleaned on failure; previous valid file proven to survive an
  injected replace failure (test).
- **Recovery:** verdicts per §B; stale detection rehashes every recorded
  artifact (`sha256_file`) and flips INCOMPLETE/COMPLETED → STALE;
  missing workspace → MISSING; corrupt JSON/schema → CORRUPT. Assessment
  is byte-for-byte read-only (test asserts file unchanged). **No code
  path resumes a workflow** — recommendation text only.

## G. CLI & exit codes

`python tools/release_manager.py <cmd>` — no Tkinter (test-enforced).

| Command | Purpose |
|---|---|
| `dry-run --config F [--artifacts-dir D]… [--build-dir D] [--workspace-root D] [--remote]` | full local dry-run |
| `validate --config F` | config-only validation |
| `inspect --state F` or `--workflow-id ID --root D` | assess one persisted workflow |
| `recover --root D` | assess all persisted workflows |

Exit codes: **0** success · **1** usage/I/O · **2** BLOCKED · **3** FAILED ·
**4** CANCELLED · **5** corrupt/missing state on inspection. Verified live:
dry-run → 0, blocked fixture → 2, invalid config → 2, recover empty → 0,
corrupt inspect → 5. `publish|release|upload|deploy|push|tag` all rejected
by argparse (tested).

## H. Security confirmations

- **GitHub read-only:** orchestrator calls only `client.get_ref()` under
  `--remote`; `GitHubClient` has no write methods (R1 contract, 24 tests
  still green). No POST/PATCH/PUT/DELETE anywhere in R2 code.
- **No remote writes occurred** — the only network-capable path is an
  anonymous GET; the live dry-run ran fully offline (`--remote` off).
- **Production Ed25519 key never accessed** — candidate is unsigned;
  `default_signing_key_path()` is only resolved as a string default.
- **No builds, no installs, no commits, no tags, no pushes** — verified by
  code review and the CLI surface test.
- **No user WIP discarded** — `git status` shows only additions of new
  R2 files; no existing file was reset, stashed, or rewritten (the only
  edits to pre-existing files this phase: none — all R2 files are new).
- Stray state files accidentally written to the default root by the
  pre-fix store binding were identified and removed; nothing else outside
  the repo was touched.

## I. Test results (exact)

| Suite | Result |
|---|---|
| `tools/test_release_state.py` | **23 tests — OK** |
| `tools/test_release_events.py` | **9 tests — OK** |
| `tools/test_release_preview.py` | **9 tests — OK** |
| `tools/test_release_recovery.py` | **14 tests — OK** |
| `tools/test_release_orchestrator.py` | **19 tests — OK** |
| `tools/test_release_cli.py` | **12 tests — OK** |
| **R2 total** | **86 tests — all pass, 0 skipped** |
| R1 regressions: release_config 25, release_workspace 12, github_client 24, artifact_validator 31, manifest_pipeline 27, release_signing 47 | **166 — all OK** |
| `test_update_engine` | **59 — OK** |
| `test_auto_update_runtime` (`-m unittest`) | **23 — OK** |

New-test highlights: full transition table legality, all invalid
transitions, terminal-state isolation, atomic-write failure preservation,
workspace conflict → BLOCKED, zip version mismatch → BLOCKED, unsafe zip →
BLOCKED, no-app-package → BLOCKED, cancel-before-run and cancel-mid-run,
`WorkflowBusyError` on duplicate id, unique ids across runs, no publish
methods on orchestrator, GET-only remote path, preview JSON/disclaimer/
installer separation/no-secret-fields, corrupt/stale/missing/incomplete
recovery verdicts, no-auto-resume byte check, CLI exit codes 0/1/2/5,
absence of publish commands and Tkinter.

## J. Existing failures — baseline comparison

1. **`tools/test_config_persistence.py`** — still **1 failure / 11**
   (`test_corrupt_json_returns_defaults_without_overwrite`): corrupt-JSON
   contract in `core/config.py` (user WIP area). Identical to the R1
   baseline — **unchanged, unrelated to R2** (R2 touches no config-persistence code).
2. **`tools/test_math_studio_editor.py`** — R1 reported a tkinter timeout
   under the full suite. Standalone pytest run this phase: **48/48 PASSED
   in ~140 s**. The failure is environment/timing-dependent (full-suite
   load), not a code regression; **R2 introduces no tkinter dependency**
   (enforced by test). No action taken on either component.

## K. Known limitations

- Remote inspection is a single `get_ref`; release/asset listing exists in
  the client but is not wired into the orchestrator.
- `SHA256SUMS` files are discovered but not cross-verified (informational).
- `installer_assets[]` manifest schema migration still deferred (R1 D3).
- Recovery recommends; it cannot resume (deliberate).
- No intra-stage `STAGE_PROGRESS` events (stages are atomic).
- Workflows under different workspace roots are inspected independently.

## L. R3 recommendation

Next logical step — **Phase R3: approval-gated publish planning (still no
writes)**: checksum cross-verification as a gate, `installer_assets[]`
schema with backward compatibility, recovery→explicit-resume design, and
the Release Manager UI consuming `EventBus` from a worker. Any actual
GitHub write capability requires separate explicit approval and is
explicitly out of scope for R3 as well.

**R2 is complete. Waiting for explicit approval before R3.**
