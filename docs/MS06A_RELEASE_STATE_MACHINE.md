# MS-06a — Release State Machine Extension

Change: `core/release_state.py` — appended `ReleasePhase` lifecycle
machine + publish guard. Existing `WorkflowState` machine **untouched**.

## Why a separate enum in the same module

`WorkflowState` deliberately models one local dry-run workflow and is
documented as publication-free (terminal `DRY_RUN_COMPLETED`). The MS-06
spec's 10 states are a coarser release-candidate lifecycle spanning
build→test→review→publication. Adding publication states to
WorkflowState would violate its design contract and break its tests;
duplicating the file would create a parallel engine. A second enum +
transition table in the same module extends the existing state-machine
implementation style without either violation.

## ReleasePhase states (spec §9 mapping)

DRAFT → BUILD_QUEUED → BUILDING → BUILD_SUCCEEDED → TESTS_RUNNING →
TESTS_PASSED → AWAITING_OWNER_REVIEW → APPROVED_FOR_PUBLICATION →
PUBLISHING → PUBLISHED
Failures: BUILD_FAILED, TESTS_FAILED, PUBLICATION_FAILED (retry edges:
failed build→requeue, failed tests→rerun, failed publication→back to
AWAITING_OWNER_REVIEW **only via new approval** — never automatic).

## Guarantees

- `assert_lifecycle_transition` rejects any non-table transition.
- `is_lifecycle_terminal` marks PUBLISHED + 3 failure states.
- **No path from build/test actions to publication**: the table has no
  edges skipping AWAITING_OWNER_REVIEW/APPROVED_FOR_PUBLICATION, and
  entering APPROVED_FOR_PUBLICATION is additionally guarded.

## Publish guard (`assert_publish_allowed` / `publish_blockers`)

Fail-closed checks, in order:
1. Every required gate has recorded evidence — **missing evidence is
   never PASS**.
2. No FAIL/STALE/BLOCKED verdicts.
3. No SKIPPED verdict among required gates.
4. `approval_state == "granted"` — requested/none/rejected/revoked all
   block.
WARNING verdicts do not block (documented non-fatal findings).

`publish_blockers()` returns owner-readable reasons for the Owner
Console Publish dialog.

## Idempotency & TOCTOU

- Transitions are pure table lookups — repeated identical requests are
  deterministic; re-entering a state requires going through failure/
  retry edges explicitly.
- Approval remains bound to the candidate digest by the existing
  `release_approval` machinery; the lifecycle guard consumes
  `approval_state` but does not weaken digest binding.
- No external service is contacted by any of this code — publication
  activation remains unimplemented by design this phase.

## Tests

15 tests covering happy path, skipped-state rejection, terminal edges,
failure retry edges, all publish-guard branches — all PASS.
Existing `test_release_state.py` WorkflowState tests unaffected (PASS).
