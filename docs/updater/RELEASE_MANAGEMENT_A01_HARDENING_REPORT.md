# Release Management A-01 — Single-Read Identity Hardening Report

Follow-up to `RELEASE_MANAGEMENT_R6_INDEPENDENT_AUDIT.md` finding **A-01 (LOW)**.
Scope: exactly one change — `ReleaseManagerService.decide()` must resolve the active
identity once and use that same identity for authorization and record binding.

---

## 1. Executive summary

**A-01 is fixed and verified.** `decide()` now performs exactly one
`current_identity()` provider lookup per decision; the returned immutable
`ReleaseIdentity` feeds `policy.check()` (authorization) and `create_decision`
(`approver_identity` binding) — and is also passed into `load_context` so the
context build does not trigger a second lookup. Six new deterministic tests prove
call-count, authorize/bind identity equality, divergence-impossibility, safe
denial, unchanged policy behavior, and digest enforcement. All release/update
regression suites pass fresh.

**Verdict: PASS.**

## 2. Original A-01 finding

`service.decide()` previously called `self.authorize(permission)` — which
internally calls `self.current_identity()` — and then called
`self.current_identity()` **again** for the `identity=` binding. A session change
between the two reads (concurrent logout/login) could bind a different identity
than the one authorized. Additionally `load_context()` performed a third identity
read for `ctx.identity`.

## 3. Initial repository preservation baseline

- Branch `main`, HEAD `6372ac0` = `origin/main`; ~373 porcelain entries of heavy
  concurrent WIP (parallel streams actively implementing R6A policy modes, R6B
  installer emission, R6C credential broker — all observed mid-session).
- `core/release_manager_service.py`, `core/release_authorization.py`,
  `core/release_identity.py`, `core/release_approval.py`, `tools/release_manager.py`,
  `tools/test_release_r6.py` are all untracked WIP files — reviewed by content.
- No reset/clean/stash/commit/push performed at any point.

## 4. Exact implementation change

**`core/release_manager_service.py`** — two edits, nothing else:

1. `decide()`: replaced `authz = self.authorize(permission)` + later
   `identity = self.current_identity()` with a single upfront
   `identity = self.current_identity()` followed by
   `self.policy.check(identity, permission)`. The same `identity` object is passed
   to `load_context` and `create_decision`. Authorization still precedes all
   persistence; `confirm_digest` handling unchanged.
2. `load_context(workflow_id, *, identity=None)`: new optional keyword. When
   supplied it is used for `ReleaseContext.identity` instead of a fresh
   `current_identity()` call — the only caller that passes it is `decide()`.
   All other callers (`compute_candidate`, `evaluate_gates`, `approval_status`,
   `build_plan`, `simulate_execution`, UI) are unchanged and still resolve their
   own identity for display purposes.

`ReleaseIdentity` is a `frozen` dataclass — the single read is already an
immutable snapshot; no additional copying needed. `authorize()`/`require()`
remain for other call sites (each performs its own single check — correct).

**Before:** provider lookups per `decide()` = 2 mandatory (authorize + bind) +
1 inside `load_context` = up to 3.
**After:** exactly 1 per `decide()`; `load_context` standalone still 1.

## 5. Identity resolution and binding — before/after

| Aspect | Before | After |
|---|---|---|
| Provider calls in decide() | 2–3 (authorize, bind, ctx) | **1** |
| Identity used for `policy.check` | read #1 | the single read |
| Identity bound in `approver_identity` | read #2 (could diverge) | **same object** |
| `ctx.identity` | read #3 | same object (via param) |
| Missing/expired/stale/local-unverified semantics | unchanged | unchanged |
| Digest echo vs fresh candidate | unchanged | unchanged |
| Historical R3 records | untouched | untouched |

## 6. New regression tests (`tools/test_release_r6.py`, class `TestSingleReadIdentity`, 6 tests)

- `test_identity_provider_called_exactly_once` — counting provider; asserts
  `calls == 1` and bound `subject_id` equals the returned identity.
- `test_authorized_identity_is_bound_identity` — sequence provider returns
  VERIFIED then MISSING; strict verified policy approves; asserts `calls == 1`
  and binding carries the verified subject — divergence is impossible.
- `test_missing_identity_denied_and_no_record` — MISSING denied at the single
  read; decision count unchanged.
- `test_failed_authorization_writes_nothing` — local-unverified under
  verified-required policy denied for REVOKE; zero records appended.
- `test_reject_still_local_scope_single_read` — REJECT remains `_LOCAL_OK`,
  single read, honestly `unverified` stamp.
- `test_digest_echo_still_enforced` — wrong `confirm_digest` still raises
  `ApprovalError`.

All deterministic (call-count/sequence doubles — no timing races). No existing
test removed or weakened.

## 7. Fresh test results (all executed this session)

| Suite | Result |
|---|---|
| `tools/test_release_r6.py` | **56 tests OK** (incl. 6 new A-01 + user's parallel R6A/B/C/D classes) |
| `tools/test_release_r5.py` | 37 OK |
| `tools/test_manifest_pipeline.py` | 28 OK |
| `test_release_approval` / `_cli` | 20 / 10 OK |
| `test_release_candidate` / `_orchestrator` / `_gates` / `_integrity` / `_preview` / `_publication_plan` / `_recovery` / `_state` / `_workspace` / `_events` / `_config` / `_signing` | 16/19/13/18(1 skip)/9/13/14/23/12/9/25/47 — all OK |
| `test_release_cli` / `_execution` / `_execution_cli` | 12 / 22 / 5 OK |
| `test_update_engine` / `_foundation` / `_status` | 59 OK / pass / 5 OK |
| `test_auto_update_runtime` (`PYTHONPATH=.`) | 23 OK |

Note: an earlier run raced concurrent user edits to `test_release_r6.py`
(they were adding R6A–D test classes mid-run) and showed 3 transient errors
(`EventBus` import added by user, one duplicate-approval in a since-revised
test). The clean re-run is 56/56 OK. Commands:
`.venv/Scripts/python.exe tools/<suite>.py`;
`PYTHONPATH=. .venv/Scripts/python.exe tools/test_auto_update_runtime.py`.

## 8. A-02 preservation statement

The parallel WIP in `core/release_authorization.py` (`PolicyMode`,
`ReleasePolicyConfig`, `resolve_policy`, `policy_digest`,
`authorization_binding`, `production_readiness_policy`,
`identity_provider_for_policy`) — which has since been **wired** into the
service by the parallel stream (`policy_mode` ctor arg, `require()` boundary,
`authorization=` record field) — was **not modified, renamed, reformatted, or
touched** by this task. `git status`/content confirms only
`release_manager_service.py` and `test_release_r6.py` changed under A-01.
It remains an owner-managed follow-up item, now partially activated by the
parallel work itself.

## 9. Live-publication boundary confirmation

Unchanged and re-verified by the fresh suite: `LivePublicationAdapter` still
unconditionally raises (negative tests pass), service exposes no live methods,
default credential provider stays write-deferred, `test_env_vars_cannot_enable_live`
(parallel WIP test) passes. No live path added or weakened.

## 10. Exact files changed

| File | Change |
|---|---|
| `core/release_manager_service.py` | `decide()` single-read identity; `load_context` optional `identity` kwarg |
| `tools/test_release_r6.py` | +`TestSingleReadIdentity` (6 tests) + `_SequenceIdentityProvider`/`_local_ident` helpers |
| `docs/updater/RELEASE_MANAGEMENT_A01_HARDENING_REPORT.md` | this report (new) |

Nothing else. No manifests, signatures, packages, credentials, artifacts, or
user data touched. No commits/pushes/tags/releases.

## 11. Remaining limitations

- Other service methods (`compute_candidate`, `build_plan`, etc.) still resolve
  identity independently for their own checks — correct by design (each is a
  separate operation); only `decide()` required single-read semantics.
- `ctx.identity` inside `decide()` now reflects the decision identity rather
  than an independent read — display-consistent, not a behavior change.
- A-02/policy-mode work remains owner-managed parallel WIP (now partially wired
  by that stream, not by this task).
- Verified approval still not default-enforced (intentional).

## 12. Final verdict

**PASS** — one identity resolution, one authorization decision, one
consistently bound approver identity. All policy behavior, digest enforcement,
signed-out operation, and the live-publication boundary are preserved; ~370
fresh tests pass. A-02 untouched. Repository WIP fully preserved.
