# ROUND 49 — Independent MarwanaOS 1.0.0 Readiness Audit

**Date:** 2026-12-04 · **Type:** read-only audit · **Verdict: NOT READY**
(beta.5 is closed and verified; stable 1.0.0 has no confirmed product
defect blockers, but the release baseline is undefined: ~347 uncommitted
WIP entries span multiple unfinished subsystems that must be triaged,
and several evidence gaps remain.)

This audit builds on — and corrects where stale — the earlier product
audit `docs/roadmap/BETA6_COMPLETE_PRODUCT_AND_STABILITY_AUDIT.md`
(which predates the Connected S1–S5 cycle and the current WIP state)
and the release close-out `docs/release/ROUND_48_BETA5_RELEASE_CLOSEOUT.md`.

---

## 1. Executive summary

- **beta.5 is officially closed** (Round 48): public prerelease, signed
  manifest, verified updater path, intact history. No beta.6 exists;
  stable 1.0.0 is the direct next target.
- **No confirmed CRITICAL/HIGH product defect** was found in the
  committed baseline. The desktop shell, updater, Connected backend,
  and whiteboard are mature, test-covered subsystems.
- **The dominant 1.0.0 risk is not a defect — it is baseline
  definition.** The working tree carries ~347 porcelain entries:
  103 modified tracked files and ~245 untracked paths spanning at
  least nine parallel workstreams (release-orchestration pipeline,
  whiteboard dynamic geometry, marwana_chat refactor, Connected S5
  lifecycle — completed, Math Studio 2.6C, Display Guard, AI/tooling,
  tutorials, UX polish). None of this is in the beta.5 tag. What ships
  in 1.0.0 must be explicitly chosen, integrated, and verified.
- **Connected S5 is verified complete** (this audit re-read the S5
  report and its test evidence; the fixes are present in the working
  tree).
- **Connected S5 residual:** Owner Console GUI paths remain
  unexecuted end-to-end (no owner fixture) — documented, low risk.
- **Evidence gaps that matter for stable:** no active-workload
  performance baseline (idle soak passed; app-cycles/whiteboard-load
  explicitly NOT TESTED), no live updater end-to-end run on a real
  install, Connected backend is dev-grade (SQLite/dev defaults, no
  production deployment), whiteboard LocalStorage quota risk untested,
  multi-monitor Display Guard hardware-blocked.

## 2. Audit scope and methodology

- Read in full: `docs/release/ROUND_48_BETA5_RELEASE_CLOSEOUT.md`,
  `docs/release/ROUND_48_FINAL_BETA5_CLOSEOUT.md`,
  `docs/release/ROUND_38–47` series (via Round 48 consolidation +
  direct reads of R38–R47), `docs/connected/STABILIZATION_AUDIT_1_0.md`,
  `docs/connected/FORENSIC_PROGRESS_AUDIT_BETA6.md`,
  `docs/connected/S5_LIFECYCLE_REMEDIATION_REPORT.md` (authored in the
  immediately preceding work session), `docs/roadmap/
  BETA6_COMPLETE_PRODUCT_AND_STABILITY_AUDIT.md`,
  `docs/PERFORMANCE_PHASE_3_5_FINAL.md` (tail),
  `docs/UNIVERSAL_COMPATIBILITY_PHASE_4D_AUDIT.md` (tail),
  `docs/connected/IMPLEMENTATION_ROADMAP.md` (phase table).
- Inspected: full `git status` (347 entries), modified/untracked file
  inventory, `version.json`, `updater/` package, whiteboard math module
  + test inventory, CI workflows, installer scripts.
- Fresh test evidence reused from the S5 session (same machine, same
  tree state): `tools/test_connected.py` **72/72 OK**,
  `backend pytest` **338 passed**, `run_s2.py` GUI suite **49 PASS /
  0 FAIL / 1 OTHER**. These are current-session runs, not historical.
- Not executed: no new test suites, no GUI sessions, no network calls,
  no builds. All runtime claims cite their source.

## 3. Repository state and preservation baseline

| Item | Value |
|---|---|
| Branch / HEAD | `main` @ `6372ac0485fa…` |
| Sync | `main` = `origin/main` (no ahead/behind) |
| Porcelain entries | **347** (103 modified tracked, ~244 untracked) |
| beta.5 tag target | `a77732d` (annotated); manifest commit `6372ac0` = current HEAD |
| `version.json` | `1.0.0-beta.5` — no 1.0.0 bump exists yet |
| Stash | not inspected for content; nothing disturbed |

Preservation: this audit modified no file except this report. All WIP —
including the user's concurrent edits observed during the session
(`core/release_events.py`, `core/release_manager_service.py`,
`ui/release_manager_window.py`, `apps/marwana_chat_parts/lesson_flow.py`,
`whiteboard/app/test/geo-construct-test.js`) — is preserved as found.

## 4. Architecture and workstream overview

```
main.py ──► ui/desktop.py ──► app_registry ──► apps/* (25 modules)
   │            │
   │            ├─► core/connected (21 modules) ──► backend/ FastAPI
   │            │      (20 routers, ~20 services, Alembic 0001–0009)
   │            ├─► apps/whiteboard*.py ──► pywebview ──► whiteboard/app (JS)
   │            ├─► core/auto_update + updater/ ──► updater_manifest.json
   │            └─► ui/* (taskbar, palette, notifications, owner_*, lifecycle)
   └─► core/release_* (~25 modules, UNTRACKED WIP) ──► release_manager_window
```

Workstreams assessed: desktop/core, Connected, Math Studio, Whiteboard
(+ geometry WIP), MarwanAI suite, Display Guard, updater/release
engineering (incl. the new release-orchestration pipeline), testing,
UX/performance/reliability/security/compatibility.

## 5. Work-in-progress and integration assessment

Nine distinct WIP streams identified from the porcelain inventory:

| # | Stream | Evidence | State assessment |
|---|---|---|---|
| W-A | **Connected S5 lifecycle** | `core/connected/chat.py`, `ui/chat_window.py`, `ui/workspaces_window.py`, `ui/lifecycle.py` (new), `ui/owner_*.py`, `tools/test_connected.py`, `run_s2.py` | **COMPLETE & VERIFIED** — S5 report; 72/72 + GUI 49 PASS this session. Ready to integrate. |
| W-B | **Release-orchestration pipeline** | ~25 untracked `core/release_*.py`, `ui/release_manager_window.py`, `tools/release_*.py`, `core/{artifact_validator,github_client,install_history,installer_script,presentation_mode}.py` | **ACTIVE, UNVERIFIED** — user editing during audit (`release_events.remove_sink`, `release_manager_service`, RM window). Large subsystem; unknown test status beyond `tools/test_release_*.py` files present. |
| W-C | **Whiteboard dynamic geometry** | untracked `math/deps.js` (402 r), `math/solve.js`, `test/geo-*-test.*`; modified `main.js`, `math/{index,interact,objectRender,objects}.js` | **ACTIVE WIP** — integrated into main.js (`Constructiegeometrie` category, `armConstruct`, `solveConstructObject`, geoStatus rendering); geo tests exist but were not executed this round. Matches the mandated optional-component placement. |
| W-D | **marwana_chat refactor** | `apps/marwana_chat.py` 4.307→**808 lines**; new package `apps/marwana_chat_parts/` (attachments, commands, conversation, dialogs, lesson_flow, memory, providers, quality) | **NEAR-COMPLETE REFACTOR, UNVERIFIED** — dramatic size reduction suggests extraction finished; user actively editing `lesson_flow.py` (queue-based confirm dialog). Needs regression run. |
| W-E | **Math Studio 2.6C visualization** | `apps/math_studio.py`, `core/math_html.py`, `core/math_studio.py`, `core/math_verifier.py`, `tools/test_math_html.py` modified | **WIP** (per forensic audit); status unverified this round. |
| W-F | **Display Guard** | `apps/display_guard.py`, `core/display_guard/*` modified + untracked `core/display_guard/runtime.py` | **WIP**; multi-monitor behavior hardware-blocked (single display). |
| W-G | **AI/tooling + lesson context** | `core/ai_lab.py`, `ai_tools/{executor,policy}.py`, `ai_providers/local_ollama.py`, untracked `core/lesson_context/`, `core/lesson_orchestrator.py`, `tests/ai/` | **WIP**; quality-pipeline tests exist (`tests/quality_pipeline/`). |
| W-H | **Tutorials + UX polish** | untracked `core/tutorials/`, `ui/tutorials/`, `tools/test_tutorial_*.py` (8 files); modified `ui/{design,motion,animation_engine,desktop,start_menu,command_palette,quick_settings,desktop_widgets,boot_controller}.py`, locales | **WIP** — new onboarding feature + glass/motion refinement. |
| W-I | **Release tooling + CI** | modified `tools/{build_installer,release_manifest,run_tests,sign_manifest,conftest}.py`, `.github/workflows/release.yml`; untracked `ai-tests.yml`, `whiteboard-x64-smoke.yml`, `installer/MarwanaOS-arm64.iss` | **WIP** — native ARM64 installer script exists (Inno 6.3+ arm64); CI workflows partially untracked. |

**Integration risks:**
- The tree cannot produce a coherent 1.0.0 RC until each stream is
  marked ship/defer/park. Conflicts are possible (e.g., W-D touches
  `apps/marwana_chat.py` while W-H touches shared UI).
- `version.json` still says beta.5; no 1.0.0 bump, no stable-channel
  manifest decision exists.
- Several streams have no executed verification this round
  (geometry tests are browser-harness; RM pipeline tests not run;
  chat refactor regression not run).

## 6. Desktop and core-system readiness

- Shell: `ui/` 40+ modules — desktop, taskbar, start menu, command
  palette, notifications, quick settings, window overview, auth gate,
  boot sequence, window manager, i18n, event bus. Mature per Phase
  III–V docs and the 49-scenario GUI suite.
- Window lifecycle: S3–S5 hardened Connected windows
  (`<Destroy>` bindings, `_closed` flags, guarded marshaling,
  `ui/lifecycle.py`). Other app windows rely on the same window
  manager; the S4 audit scoped Connected only — **non-Connected app
  windows were not lifecycle-audited** (UNKNOWN, see F-22).
- Persistence: `core/storage.py`, `data_store.py`, `backup.py` exist;
  backup/restore never live-verified (UNKNOWN→HIGH, F-14).
- Monoliths persist: `apps/settings.py` ~2.4k, `apps/display_guard.py`
  ~2.3k, `apps/math_studio.py` ~2k lines — maintainability NORMAL.
- `Backmainup.py`, ~50 `build-*`/`dist-*` dirs, `nul` file — repo
  hygiene NORMAL.

## 7. Connected readiness

**Verified this session (fresh runs):**
- Backend: **338 passed** (`cd backend && pytest tests -q`) — includes
  S1 E2E workflows; 18 test files.
- Client unit: **72/72 OK** (`tools/test_connected.py`).
- GUI E2E: **49 PASS / 0 FAIL / 1 OTHER** (`run_s2.py` all phases,
  incl. 8 new S5 scenarios).

**S5 verification (required by the prompt):**
- F1 SSE cleanup on all destroy paths — **VERIFIED FIXED**
  (`<Destroy>` → idempotent unsubscribe; generation-guarded stream;
  `S5.chat.stream_cleanup`/`stream_reopen` GUI PASS).
- F2 multi-window realtime ownership — **VERIFIED FIXED**
  (per-window subscription tokens; `S5.chat.multi_window_*` PASS).
- F3 Workspaces mutation callbacks — **VERIFIED FIXED**
  (`_deliver` guard; `S5.ws.mutation_teardown` zero Tk errors).
- R1–R3 — notifications `after(300)` guard, account debounce/`_done`
  guards, owner modules converted to `ui/lifecycle.post`; Owner
  Console GUI `UNEXECUTED` (no fixture).

**Remaining Connected risks:**
- Production backend absent: SQLite dev.db default, dev JWT secret
  default (flagged, no hard-fail), no TLS/monitoring/backup strategy,
  single-process SSE registries (documented limitation; polling
  fallback covers reads). Deployment is an operational gap, not a code
  defect — but it gates any real-user Connected rollout.
- Roadmap phases I (Whiteboard/Notes publish-to-workspace, comments)
  and J (full web surface) not started — product-scope decision.
- Feature gaps: user @mentions, group-invitation type, project-level
  overrides — small, deferred-able.
- Offline write-queue absent (send/share require manual retry) —
  product decision; `client_key` exists, server dedup unverified.

## 8. Math Studio readiness

- Implemented: expression/verification engines (`math_verifier`,
  `math_step_verifier`, `algebra_engine`, `math_intelligence`),
  HTML/MathLive rendering (`math_html`), visualizer, AI integration,
  document generation WIP (`core/math_document_gen.py`,
  `math_whiteboard_transfer.py` untracked).
- WIP: 2.6C visualization (`gen_spec` blocks) uncommitted; math_html
  + math_studio + math_verifier modified.
- Tests: `tools/test_math_*.py` suite exists (editor, html, storage
  integrity, export flow, whiteboard roundtrip, AI document
  integration); quality-pipeline tests in `tests/quality_pipeline/`
  (the root `tests/` suite has a collection quirk —
  `test_pipeline_scenarios.py` calls `sys.exit` at import; it must be
  run standalone, which is how the suites are actually invoked).
- Classification: functional but monolithic; WIP unverified →
  HIGH PRIORITY to finish/verify or park before RC.

## 9. Whiteboard readiness

- Strongest app: JS app (`main/document/history/selection/snap/
  lesson/persistence/export/sidebar/thumbnails/archive/backgrounds` +
  `math/` 13 modules + `pdf/`), pywebview host with localhost IPC,
  `.mwbd` persistence, undo/redo, PDF import/export, magnetic snap,
  lesson mode.
- Tests: 7+ JS test harnesses (`whiteboard/app/test/*.html`) incl.
  lesson-ipc; quickdraw package tests; `wb_*` stress tools exist
  (`wb_workload.py`, `wb_storage_probe.py`, `wb_crash_recovery.py`)
  with CSV artifacts — but Phase 4D audit records active/burden
  scenarios as largely NOT TESTED.
- **Dynamic geometry: ACTIVE WIP** — `deps.js`/`solve.js` + geo tests
  untracked; construct UI integrated in `main.js` under its own
  `Constructiegeometrie` category (matches the mandated optional
  placement; no permanent lesson-canvas clutter added).
- **Known risk (from 4D audit, still open):** whiteboard document
  storage relies on WebView2 LocalStorage (~5 MB quota) → potential
  silent document data loss on large boards — P1, never tested.
- Large-document performance: unmeasured (UNKNOWN→HIGH).

## 10. Other application and subsystem readiness

- Classic apps (calculator, calendar, notes, terminal, file manager,
  task manager, system monitor, classroom mode/timer, lesson
  assistant/planner, teacher workspace/library, settings): present,
  individually tested via `tools/test_*.py`; settings is a 2.4k-line
  monolith.
- MarwanAI suite (`apps/marwana_ai.py`, `marwana_chat.py` +
  `marwana_chat_parts/`, `core/ai_*`, providers, tools executor with
  policy/confirmation, lesson orchestrator/context — much of it WIP):
  quality pipeline + eval tests exist (`tests/ai/evaluation`,
  `tools/test_ai_*.py`, `test_m61–m64` series). "MarwanAl" as a named
  component does not exist — presumed = MARWANA AI; **flagged for
  owner confirmation** (UNKNOWN).
- Display Guard: modular core package + runtime WIP; multi-monitor
  behavior BLOCKED (single display on test machine).
- Tutorials: new untracked subsystem (core+ui+8 test files) — WIP.
- Release orchestration (`core/release_*`): large untracked pipeline
  with its own UI and ~15 test files — WIP, possibly overlapping the
  proven manual R38–47 release process; scope decision needed.
- AHK center: platform-dependent helper — DEFERRED.
- MarwanaCraft: easter egg — out of scope.

## 11. UX, performance, reliability, security, compatibility

- **UX:** Elegant Floating Glass direction consistent in committed
  code; motion helper respects reduced-motion; W-H UX polish WIP
  unverified. Owner Console vs app-window parity partially audited
  (S5 covered lifecycle, not visual parity).
- **Performance:** idle soak PASS (1.5% CPU, 0 MB private growth over
  60 min — Phase 3.5). Active workloads, app-cycles, large whiteboard
  docs, WebView2 accumulation: **explicitly NOT TESTED** (4D audit).
  `tools/app_cycle_stress.py`, `wb_workload.py`, `ui_latency_probe.py`
  exist for exactly this — results CSVs present but no consolidated
  report found.
- **Reliability:** S3–S5 lifecycle hardening is the strongest recent
  evidence; non-Connected windows not similarly audited; backup/
  restore unverified; crash-recovery for whiteboard has a tool
  (`wb_crash_recovery.py`) — results not consolidated.
- **Security:** Connected auth/session/revocation/rate-limit verified
  by backend tests; Ed25519 update signing verified through beta.5;
  DPAPI credential storage; dev-secret defaults flagged for production;
  no secrets in tracked files (R44 scan). Release private key lives
  outside repo. VERIFIED properties are solid; live pentest out of
  scope.
- **Compatibility:** Windows 11 ARM64 host (Book4 Edge) is the only
  physical target; builds are x64-under-Prism (PE `0x8664`); updater
  does real PE-header arch detection (`0xAA64→arm64`) but manifest
  serves the same ZIP for both arches; native ARM64 installer script
  (`MarwanaOS-arm64.iss`) is untracked WIP. Windows 10 1903+ claimed,
  not retested.

## 12. Updater and release engineering readiness

- Updater package (`updater/`: manifest, integrity/Ed25519, checker,
  download, installer, orchestrator, rollback) + `core/auto_update.py`
  staging hardening — verified through R36–R47; 23 runtime tests +
  signing suites green (re-run during R43/R44; code unchanged since).
- Minimum-version gate proven (`beta.4` floor); tamper rejection
  proven; arch detection via PE header implemented.
- **For stable 1.0.0 the following must be re-verified** (none done
  yet): version bump to `1.0.0`, stable-channel decision (manifest
  `channel` is `beta` today), new signed manifest, RC build through
  the same R38–47 protocol, live updater run on a real beta.5 install
  (the first true end-to-end update ever exercised), installer + ZIP
  hash chain, independent post-release audit.
- Release-orchestration pipeline (W-B) could automate parts of this —
  but it is unverified WIP; do not let it replace the proven manual
  protocol without validation.
- `docs/release_pipeline.md` exists documenting the manual flow.

## 13. Testing and evidence assessment

| Layer | State |
|---|---|
| Backend API/DB | 338 pytest — strong, current (this session) |
| Connected client | 72 unittest — current (this session) |
| Connected GUI E2E | 49-scenario Tk harness — current (this session) |
| tools/test_*.py | ~158 files — broad but fragmented; ad-hoc `_tmp/_accept` scripts mixed in |
| Whiteboard JS | HTML test harnesses + quickdraw tests — exist, not recently run |
| Release/updater | dedicated suites — green historically, unchanged code |
| Quality pipeline / AI eval | `tests/quality_pipeline`, `tests/ai` — present; root `tests/` needs per-file invocation (sys.exit quirk) |
| CI | `.github/workflows/release.yml` tracked; `ai-tests.yml` + `whiteboard-x64-smoke.yml` untracked WIP |
| Performance/stress | soak PASS idle-only; active scenarios scripted but unreported |
| Independent verification | R38–R47 pattern proven for releases; S4 audit pattern proven for lifecycle |

Gap: no single command runs "everything"; results live across
`tools/`, `tests/`, `backend/tests`, JS harnesses, and docs. A 1.0.0
release gate needs a defined, repeatable verification suite.

## 14. Consolidated findings and classification

Format: ID · workstream · description · evidence · impact · class ·
next action · verification · deps · affects-1.0.

### BLOCKER

- **F-01 · Release baseline** — 1.0.0 scope/baseline is undefined:
  347 porcelain entries across ≥9 WIP streams; `version.json`=beta.5;
  no decision on what ships. Evidence: §3/§5. Impact: cannot cut an RC
  from an undefined tree; WIP may conflict or rot. Class: **BLOCKER**.
  Next: triage every stream → ship/defer/park; commit or shelve;
  define 1.0.0 scope doc. Verify: clean, intentional tree + written
  scope. Deps: all streams. Affects 1.0.0: yes.
- **F-02 · Connected production backend (conditional)** — if Connected
  ships in 1.0.0, the backend needs a real deployment decision
  (PostgreSQL, TLS, secrets, hosting) — currently dev.db/SQLite only.
  Evidence: STABILIZATION_AUDIT §9. Impact: Connected unusable for
  real users without it. Class: **BLOCKER if Connected in scope;
  otherwise DEFERRED** — needs owner decision (see F-30).
  Verify: staging deploy + E2E + backup/restore drill.

### HIGH PRIORITY

- **F-03 · WIP integration & regression** — W-B..W-I unverified;
  marwana_chat refactor (4.3k→808 lines) and geometry need test runs;
  RM pipeline needs validation or parking. Verify: per-stream test
  evidence before inclusion.
- **F-04 · Active-workload performance baseline** — idle soak PASS but
  app-cycles/whiteboard-load/WebView2-accumulation NOT TESTED (4D
  audit §15–17). Verify: run `app_cycle_stress`, `wb_workload`,
  `ui_latency_probe`; publish thresholds.
- **F-05 · Live updater end-to-end** — no real install→update run has
  ever executed; first opportunity is the stable cycle. Verify: beta.5
  install updates to RC on isolated machine + rollback demo.
- **F-06 · Whiteboard storage quota** — LocalStorage ~5 MB → silent
  doc loss risk on large boards (4D P1). Verify: T-B2 test with large
  doc; implement/quota-check or document limit.
- **F-07 · Backup/restore verification** — `core/backup.py` exists,
  never live-tested. Verify: backup→restore drill on isolated profile.
- **F-08 · Math Studio 2.6C + chat refactor** — substantial WIP;
  include only after green targeted suites.
- **F-09 · Stable release protocol re-run** — version bump, stable
  channel, signing, RC build, independent audit (R38–47 pattern).

### NORMAL

- **F-10 · Test infrastructure fragmentation** — ~158 tools tests +
  ad-hoc scripts; define release-gate suite.
- **F-11 · Monolith decomposition** — settings/display_guard/
  math_studio/marwana_chat (post-refactor much improved).
- **F-12 · Repo hygiene** — build-*/dist-* dirs, `nul`,
  `Backmainup.py`, `__pycache__`, backend logs/db in tree.
- **F-13 · UX consistency validation** — scripted interaction suite;
  owner vs app window parity.
- **F-14 · Offline write-queue** — product decision; document manual
  retry UX or implement queue.
- **F-15 · ARM64 native build** — `MarwanaOS-arm64.iss` WIP; evaluate
  vs x64-Prism adequacy.
- **F-16 · CI completion** — finish/track ai-tests + wb-smoke
  workflows; define what blocks release.
- **F-17 · Non-Connected window lifecycle audit** — S4 scoped
  Connected; other windows un-audited (UNKNOWN severity until checked).
- **F-18 · Docs index** — ~70 docs; Round-48-style index for 1.0.0.

### DEFERRED

- **F-19 · Whiteboard dynamic geometry** — optional component per
  product rule; WIP may ship in 1.0.0 only if verified, else defer.
- **F-20 · Connected roadmap I/J** — publish-to-workspace, comments,
  web-surface expansion — product decision, not required for core.
- **F-21 · Feature gaps** — user @mentions, group invitations, project
  overrides, offline queue (if F-14 deferred), AHK center, native ARM64
  if F-15 deferred.
- **F-22 · Multi-monitor Display Guard** — hardware-blocked; document
  limitation.

### RESOLVED (do not reopen)

- **F-23 · beta.5 release cycle** — closed, verified (R38–R48).
- **F-24 · Connected S5 F1/F2/F3 + R1–R3** — verified this session.
- **F-25 · Updater hardening** — staging, signatures, gates, rollback
  code — verified R36–R47.
- **F-26 · Connected backend feature-completeness** — phases A–H done;
  338 tests green.
- **F-27 · Idle performance soak** — PASS (Phase 3.5).
- **F-28 · Lesson-assistant / updater-pinning historic defects** —
  fixed pre-RC15.
- **F-29 · Manifest/signature/tamper chain** — verified through R47.

### UNKNOWN

- **F-30 · "MarwanAl" identity** — presumed MARWANA AI; confirm.
- **F-31 · 1.0.0 product scope** — which WIP streams ship (geometry?
  tutorials? RM pipeline? chat refactor? math 2.6C? display-guard
  runtime? ARM64 installer?) — owner decision required.
- **F-32 · Whiteboard JS test freshness** — harnesses exist; last green
  run unverified this round.
- **F-33 · Release-pipeline (W-B) correctness** — unverified subsystem.
- **F-34 · Multi-monitor / non-Book4 hardware** — untestable here.

## 15. Proposed 1.0.0 work packages

Ordered by the mandated priority logic. Each is a proposal — this round
authorizes no implementation.

- **WP-1 · Baseline & scope freeze** (F-01, F-31): triage all WIP →
  ship/defer/park per stream; write `docs/release/V1_SCOPE.md`;
  commit or shelve accordingly; bump strategy decided. Acceptance:
  clean intentional tree + approved scope doc. Deps: owner decisions.
- **WP-2 · WIP integration & regression** (F-03, F-08): run targeted
  suites for chat refactor, geometry, math 2.6C, RM pipeline, display
  guard, tutorials, AI/tooling; fix or park failures. Acceptance:
  per-stream evidence; no silent inclusion.
- **WP-3 · Reliability & data integrity** (F-06, F-07, F-17): whiteboard
  quota test + mitigation decision; backup/restore drill; lifecycle
  spot-audit of non-Connected windows. Acceptance: documented results.
- **WP-4 · Performance baseline** (F-04): run stress tools on Book4
  Edge; publish thresholds; fix only if a measured blocker appears.
- **WP-5 · Connected production decision** (F-02, F-30-adjacent):
  owner decides Connected-in-1.0.0; if yes → staging deployment +
  E2E + ops runbook; if no → document Connected as beta-feature or
  defer cleanly.
- **WP-6 · Updater stable-cycle validation** (F-05, F-09): live
  beta.5→RC update + rollback on isolated install; stable-channel
  manifest; full R38–47-style protocol for the RC.
- **WP-7 · Test gate & CI** (F-10, F-16): define release-gate suite,
  wire CI workflows, document how to run everything.
- **WP-8 · UX/security/hygiene pass** (F-11–F-15, F-18): targeted
  consistency check, secrets review for production defaults,
  repo/docs cleanup. Acceptance: checklist sign-off.
- **WP-9 · Independent 1.0.0 audit** — same alternating
  execute/audit protocol as beta.5; no shortcuts.

## 16. Deferred scope and explicit non-goals

- No beta.6 — confirmed again; stable 1.0.0 is the only next release.
- Dynamic geometry ships only if W-C verifies in time; otherwise it is
  cleanly deferred (it is already architecturally optional).
- Connected roadmap I/J, feature gaps (mentions, group invites,
  overrides), offline write-queue, native ARM64, multi-monitor support:
  deferred unless the owner pulls them into WP-1 scope.
- This round authorizes nothing; every WP needs explicit approval.

## 17. Outstanding decisions (owner)

1. **F-31 scope freeze** — the single gating decision.
2. **F-02 Connected in 1.0.0?** — determines whether a production
   backend deployment becomes a blocker.
3. **F-30 "MarwanAl"** — confirm identity.
4. W-B release-orchestration pipeline — adopt for 1.0.0 or keep the
   proven manual protocol?
5. Whiteboard geometry — ship-if-verified vs defer.

## 18. Final readiness verdict

**NOT READY** — not because of a confirmed product defect, but because
the release baseline is undefined (F-01 BLOCKER) and, conditionally,
the Connected production question (F-02) is unanswered. All technical
subsystems audited are mature; the path to READY is the WP sequence in
§15, front-loaded on scope freeze and WIP triage.

### Files created

- `docs/release/ROUND_49_V1_READINESS_AUDIT.md` (this file) — the only
  change. No code, tests, manifests, artifacts, tags, or WIP modified;
  no commits or pushes.

### Audit limitations

- No new test execution this round; fresh evidence reused from the S5
  session (same tree). Whiteboard JS harnesses, RM pipeline, geometry,
  and chat-refactor regressions remain unexecuted → UNKNOWN where
  noted.
- GUI/runtime behavior of WIP streams assessed statically.
- Single-machine (Book4 Edge ARM64) evidence only; multi-monitor and
  native-x64 claims remain untestable here.
