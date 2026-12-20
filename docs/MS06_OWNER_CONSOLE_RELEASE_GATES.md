# MS-06 — Owner Console Release Gates

Design only. Critical finding: **most of this already exists** in
`core/release_*.py` — this document maps requirements onto it and
defines the gaps.

## Existing machinery (verified)

| Requirement | Existing implementation |
|---|---|
| Typed workflow states + persistence | `core/release_state.py` (atomic JSON, `_workflows/`) |
| Deterministic dry-run orchestrator | `core/release_orchestrator.py` — terminal state `DRY_RUN_COMPLETED`, no publication concepts |
| Integrity gates, fresh re-verify | `core/release_gates.py` — FAIL/STALE/SKIPPED all block; no cached PASS trusted |
| Approval bound to candidate digest | `core/release_approval.py` — append-only, TOCTOU-safe consumption, `local-unverified` approver honestly labelled |
| Authorization policy | `core/release_authorization.py` |
| Publication transaction | `core/release_publication_transaction.py` — idempotent ops, `REMOTE_RESULT_UNKNOWN` reconciliation, never auto-publishes on recovery |
| Simulation vs live clients | `release_simulation_client.py` / `release_live_client.py` |
| Service façade for UI | `core/release_manager_service.py` — UI calls service, never internals |
| Owner Console tests | `tools/test_release_*.py` (~25 test files) |

## Required status model vs existing

Spec requires: Draft → Build queued → Building → Build succeeded/
failed → Tests running → Tests passed/failed → Awaiting owner review →
Approved for publication → Publishing → Published/failed.

Existing state machine covers the local/dry-run portion (config →
workspace → source → discovery → validation → manifest → preview →
dry-run). **Gap:** no CI-build states (queued/building/test-running)
and no Store-channel publication states. Proposal: extend the state
machine with a `ci_build` substates group and a `publication` group
per channel (github / store), keeping `DRY_RUN_COMPLETED` semantics —
a workflow still can never claim "published" without transaction
confirmation.

## Publish action requirements → design

1. **Explicit owner start:** Publish button lives in Owner Console,
   calls `release_manager_service` only — never triggers from build
   or test completion. Builds/tests transition to
   `AWAITING_OWNER_REVIEW`, full stop.
2. **Confirmation dialog:** must display exact version, arch,
   channel(s), test verdicts incl. BLOCKED items, open blockers.
3. **Gate check:** publish disabled unless all REQUIRED gates PASS;
   SKIPPED required gates (e.g. Tier-3 packaged tests) → publish
   blocked or requires explicit owner override flag recorded in
   audit (decision needed — recommend: hard block for Store channel,
   override-with-acknowledgement for GitHub channel).
4. **Audit record:** `release_events` already provides event log;
   publish action writes approval consumption + transaction ops.
5. **No accidental publish:** plain build/test actions have no code
   path to publication — enforced architecturally (publication client
   only reachable via approval consumption).

## Channel-aware gates

| Gate | GitHub Stable | GitHub Beta | Store Stable |
|---|---|---|---|
| Tier-1 static | required | required | required |
| Tier-2 probes | required | required | required |
| Tier-3 packaged | required before v1.0 Store claim; GitHub: recommended | recommended | **required — hard block** |
| Tier-4 distribution | post-release checklist | post-release | post-first-submission |
| App-inventory audit (no beta in package) | n/a | must show beta labelled | **required** |
| Store listing completeness | n/a | n/a | required before submission |
| Offline Ed25519 signing | required | required | n/a (Store signs) |

## Gaps to implement (MS-06 implementation phase)

- CI status ingestion: workflow run results → gate evaluator inputs
  (new adapter; gates already re-verify fresh).
- Store submission client adapter (wraps msstore CLI output) behind
  the publication-transaction interface.
- Release record authority (fix version/channel drift — audit #3).
- UI: Publish dialog with required disclosures.

## Status

**CONDITIONAL GO** — foundation is strong and security-minded; needs
channel extension + CI ingestion + Store adapter. No rebuild needed.
