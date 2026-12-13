# Release Management R6 — Independent Audit

Strictly read-only audit of the completed R6 implementation. Claims audited against actual code,
fresh test runs, and repository evidence — not against the R6 report's confidence.

---

## 1. Executive summary

All material R6 claims **independently verified**:

- **WP-R6-1 is genuinely closed.** Zero `create_decision(` call sites remain in `tools/release_manager.py`;
  every decision command routes through `ReleaseManagerService.decide()` — the identical boundary the
  UI uses. Identity binding, policy enforcement, and the digest echo all work as reported.
- **WP-R6-2 covers every destruction path.** `<Destroy>` binding + idempotent `_cleanup()` handles
  WM close, programmatic `destroy()`, and window-manager close; verified on real CTk windows.
- **WP-R6-3 deferral is evidence-supported.** No consumer of `installer_assets[]` exists; the Inno
  installer ships as a GitHub artifact, not through the signed manifest.
- **All four live-publication barriers remain intact**, including a constructor that unconditionally
  raises even with a valid capability token and authorization callback.

Two non-blocking observations: (a) `service.decide()` reads the identity twice (authorize + bind) —
a microscopic TOCTOU window (LOW); (b) concurrent WIP added an unused `PolicyMode`/`ReleasePolicyConfig`/
`resolve_policy` layer to `release_authorization.py` that nothing calls and whose `policy_digest` is
never populated (LOW/INFO — inert, but incomplete and worth resolving before it confuses future work).

**Verdict: PASS WITH WARNINGS** — core implementation verified; only documented non-blocking issues
remain, none of which affect stable 1.0.0 local release management.

## 2. Audit scope and methodology

Read-only inspection of: `tools/release_manager.py`, `core/release_manager_service.py`,
`core/release_authorization.py`, `core/release_identity.py`, `core/release_approval.py`,
`core/release_credentials.py`, `core/release_publication_client.py`, `core/release_execution.py`,
`core/release_events.py`, `core/window_manager.py`, `core/release_manifesting.py`,
`core/release_publication_plan.py`, `core/release_publication_transaction.py`, `updater/manifest.py`,
`ui/release_manager_window.py`, `ui/lifecycle.py`, `.github/workflows/release.yml`,
`tools/test_release_r6.py`, `tools/test_release_r5.py`, `tools/test_release_approval_cli.py`,
`tools/test_release_approval.py`, `tools/ctk_testutil.py`. Repository-wide grep for decision-writing
paths, `installer_assets` consumers, and policy-mode usage. Fresh execution of 22 test suites.

**Concurrent-change note:** `core/release_authorization.py` was modified by parallel WIP *after* the
R6 implementation (added `PolicyMode`, `ReleasePolicyConfig`, `resolve_policy`, `policy_digest`,
`POLICY_VERSION` bump to `r6-authorization-v1`). This audit evaluates the file **as it currently
exists**, including that WIP.

## 3. Repository preservation baseline

- Branch `main`, HEAD `6372ac0` = `origin/main` at audit start; 368 porcelain entries (parallel WIP,
  fluctuating due to concurrent user activity).
- The Release Management subsystem is entirely untracked WIP — the five R6 files are untracked;
  "diff" review was by content inspection.
- No reset/clean/stash/commit/push/tag performed. The only file created is this report.

## 4. WP-R6-1 authorization findings — CLI boundary

**Verified:**

- `grep create_decision(` across `core/ tools/ ui/ apps/`: only the definition site
  (`core/release_approval.py`), the system INVALIDATED marker (`_append_invalidation`), and tests.
  `tools/release_manager.py` contains **no** direct call — the sole decision path is
  `_run_decision()` → `service.decide()` (line ~280).
- All three mutating commands (`approve` L330, `reject` L348, `revoke` L362) call `_run_decision`.
  Read-only commands (`candidate`, `integrity`, `approval-status`, `publication-plan`,
  `execution-*`) write no approval records — preparation stays separate from approval.
- `_run_decision` constructs `ReleaseManagerService(root=args.root, bus=bus)`, prints resolved
  identity, forwards `confirm_digest`, and maps `ApprovalError`/authz-denied `ReleaseManagerError`
  to REFUSED/exit 2.
- UI (`ui/release_manager_window.py`) calls the same `service.decide` — **no policy divergence
  possible**: one code path, one policy object.
- `service.decide` order is correct: `authorize(permission)` (policy.check on fresh identity) **before**
  `load_context`/`create_decision`/`store.append` — no persistence precedes authorization.
- Permission mapping is correct: APPROVED→APPROVE_RELEASE, REVOKED→REVOKE_APPROVAL,
  REJECTED→REJECT_RELEASE.

**Policy matrix (verified in `release_authorization.py` + fresh tests):**

| Identity \ Permission | APPROVE/REVOKE (dev) | APPROVE/REVOKE (verified-required) | REJECT | VIEW/etc |
|---|---|---|---|---|
| Verified fresh Connected | allow | allow | allow | allow |
| Verified stale (>freshness) | allow (dev) | **deny** | allow | allow |
| Expired Connected | allow (dev, honest stamp) | **deny** | allow | allow |
| local-unverified | allow (honest `unverified` stamp) | **deny** | allow | allow |
| MISSING / empty subject | **deny (all permissions)** | deny | deny | deny |

REJECT is intentionally `_LOCAL_OK` — rejection is a safety valve, not a production-grade approval;
this is the documented contract, identical for UI and CLI.

## 5. Identity binding findings

- `subject_id` comes from stable account keys (`id`/`sub`/`user_id`/`account_id`), never display
  name — verified by `test_display_name_not_subject` (R5) and fresh R6 test
  `test_display_name_change_keeps_subject_identity` (same `user-123`, different usernames → same
  subject, binding carries subject).
- Signed-out CLI subprocess → `default_identity_provider()` → no Connected session →
  `LocalIdentityProvider` → `local:local-operator`/`unverified` — confirmed end-to-end by
  `test_approve_binds_local_unverified_identity` reading the actual JSONL record.
- `approval_binding()` contains no tokens/secrets (asserted in tests).
- Historical R3 records: `approver_identity` defaults to `{}` on load; append-only store never
  rewrites — `test_old_records_without_identity_still_readable` (R5) re-passed fresh.
- No fallback elevates assurance: `ConnectedAccountProvider` is read-only; `LocalIdentityProvider`
  can never produce VERIFIED; `require_verified_identity()` raises `PermissionError` on local.

## 6. Digest/TOCTOU findings

- `service.decide(confirm_digest=...)`: authorization → `load_context` (fresh candidate) →
  `create_decision(confirm_digest=echo or fresh_digest)` → digest compared inside `create_decision`
  against the fresh candidate **before** `store.append`. Correct ordering.
- CLI retains its explicit `--confirm-digest` (argparse-required) and forwards it — a stale echo is
  refused with ApprovalError→exit 2 (fresh test `test_approve_wrong_digest_refused` in the R3 CLI
  suite re-passed).
- UI `_approve` passes the dialog-echoed digest — enforced server-side against the fresh candidate,
  closing the review-then-change gap.
- `confirm_digest or ctx.candidate.digest`: empty/None falls back to the fresh digest (always
  matches) — cannot weaken the check because the fallback *is* the authoritative value.

**LOW finding A-01:** `service.decide` calls `self.current_identity()` twice — once inside
`authorize()`→`policy.check`, once for `identity=` binding (~lines 260/267). A session change
between the two reads (microsecond window; requires concurrent logout/login) could bind a different
identity than the one authorized. Impact: negligible in practice (same provider, local provider is
deterministic); tightening = reuse the authorized identity object. Does not block 1.0.0.

## 7. WP-R6-2 lifecycle findings

- `<Destroy>` bound on the toplevel (`window.bind`, line 94); `_on_destroy` filters
  `str(event.widget) == str(self.window)` — required because the toplevel sits in every descendant's
  bindtags and the event fires per-child. Correct.
- `_cleanup()` is idempotent (`_closed` guard), removes the sink via `bus.remove_sink`, narrow
  try/except only around the removal.
- Destruction paths verified: `WM_DELETE_WINDOW`→`_on_close`→cleanup+destroy; programmatic
  `win.destroy()`→`<Destroy>`→cleanup; `close_managed_window`→`window.destroy()` (window_manager.py:866)
  → same path; repeated calls safe.
- `_closed` gates `_post`, `_deliver`, `_bg_done`, `_set_status`, and the sink `emit` — no callback
  reaches a destroyed window; worker threads are daemon and finish naturally (not cancelled — valid
  backend work preserved).
- Reopen creates a fresh `EventBus`+service+controller → exactly one sink per instance; fresh test
  `test_reopen_does_not_accumulate_sinks` (3 cycles) passes.
- Cleanup is O(1) on the Tk thread — no blocking.
- Fresh GUI tests on real CTk windows: programmatic destroy, WM close, repeated destroy, reopen
  cycles, bg-completion-after-destroy, post-destroy event — all pass (24/24 suite).

No lifecycle defects found.

## 8. WP-R6-3 evidence and decision

- `installer_assets` repository-wide (non-test): `updater/manifest.py` (parse/validate),
  `core/release_manifesting.py` (optional emit helper + `installer_asset_for_file`),
  `core/release_publication_plan.py:40` (explicit deferral note). **No emitter, no consumer.**
- `.github/workflows/release.yml`: Inno installer built by ISCC → `installer/output/*.exe` → uploaded
  as workflow artifact with `.sha256`; the updater-facing artifact is `release/*.zip` → `assets[]`.
- Updater (`updater/`) selects only `assets[]` via `asset_for(architecture)`.
- R6 changed no manifest code — contract untouched; parsing/validation intact (28/28 manifest tests
  fresh).

**Deferral verdict: SUPPORTED.** Emitting would add signed-manifest surface with zero consumers.

## 9. Live-publication boundary verification

1. `LivePublicationAdapter.__init__` (release_publication_client.py:135-144) — final statement
   unconditionally `raise PublicationClientError("No live publication adapter is implemented in R4.")`.
   Fresh tests construct it with a **valid** `LiveCapability` token AND `authorize_live=lambda: True`
   → still refused; wrong token refused earlier. Barrier is structural, not a badge.
2. `ReleaseManagerService` — no `publish*`/`live*`/`upload*` methods (asserted); `simulate_execution`
   hardcodes `SimulationPublicationClient`; `live_status()` → DISABLED.
3. `default_credential_provider()` → write-deferred; `GitCredentialManagerWriteProvider.acquire`
   returns None (R5 credential tests re-passed).
4. No config/env/CLI/UI path activates live mode; `ExecutionMode.LIVE` requires a `LiveCapability`
   nothing constructs; `validate_api_path` allowlist is unused dead-safe code.

Simulation cannot reach production: `sim://` URLs, in-memory/dir remote only. No test fixture weakens
the boundary (negative tests exercise the real constructor).

## 10. Fresh test results (all executed this audit)

| Suite | Result |
|---|---|
| test_release_r6 | **24 OK** (incl. 6 real-CTk lifecycle tests) |
| test_release_r5 | 37 OK |
| test_manifest_pipeline | 28 OK |
| test_release_approval / _cli | 20 / 10 OK |
| test_release_state / _workspace / _events / _orchestrator / _candidate / _config / _gates / _preview / _publication_plan / _recovery | 23/12/9/19/16/25/13/9/13/14 — all OK |
| test_release_integrity | 18 OK (1 pre-existing skip) |
| test_release_signing | 47 OK |
| test_release_cli / _execution / _execution_cli | 12 / 22 / 5 OK |
| test_update_engine / _foundation / _status | 59 OK / pass / 5 OK |
| test_auto_update_runtime (`PYTHONPATH=.`) | 23 OK (mock-induced ERROR logs are expected paths inside passing tests) |

Total: **~370 tests, 0 failures.** Commands: `.venv/Scripts/python.exe tools/<suite>.py`;
`PYTHONPATH=. .venv/Scripts/python.exe tools/test_auto_update_runtime.py`.

## 11. Security findings by severity

| ID | Severity | Finding | Evidence | 1.0.0-blocking? |
|---|---|---|---|---|
| A-01 | LOW | `decide()` reads identity twice (authorize vs bind) — microscopic binding/authorization skew window | `release_manager_service.py:~260,267` | No |
| A-02 | LOW | Concurrent WIP: `PolicyMode`/`ReleasePolicyConfig`/`resolve_policy`/`policy_digest` in `release_authorization.py` are **defined but never called**; `check()` never populates `policy_digest` (always `""`); `default_policy()` bypasses `resolve_policy`. Inert dead code — but docstrings promise policy-digest binding that doesn't exist. POLICY_VERSION bumped to `r6-authorization-v1` (cosmetic). | `release_authorization.py:29-173`; repo-wide grep: zero usages outside the module | No — but recommend completing or removing before 1.0 to avoid a false sense of policy binding |
| A-03 | INFO | GUI teardown emits a benign Tk bgerror (CTk-internal `after` callback vs destroyed root) during test teardown | observed in `test_release_r6` run | No |
| A-04 | INFO | `_run_decision` exit-code mapping: non-authz `ReleaseManagerError` → exit 1 (usage/IO), authz/ApprovalError → exit 2 — reasonable, documented | `tools/release_manager.py:_run_decision` | No |

No CRITICAL/HIGH/MEDIUM findings. No new risks introduced by R6 beyond A-01/A-02.

## 12. Stable 1.0.0 readiness assessment

Within intended scope — local preparation, validation, planning, simulation, approval history,
recovery, policy-enforced local decisions, honest unverified identity, optional Connected identity,
safe lifecycle — the local Release Manager is **ready for stable 1.0.0**:

- Single authorization boundary for UI+CLI; decisions are digest-bound and identity-stamped.
- Signed-out operation fully functional; sensitive actions fail closed.
- Lifecycle cleanup matches the S5 standard.
- Live publication is structurally impossible — safe to ship disabled.

Explicitly NOT assessed as ready: production publishing, write credentials, operational verified
approval, two-person rule, `installer_assets[]` emission — all correctly deferred.

## 13. Remaining limitations

- `require_verified_approval=False` by default (intentional; no production identity infra).
- `PolicyMode`/`resolve_policy` WIP is unwired (A-02) — nothing enforces or records policy digest yet.
- Two-person approval absent; no write credentials; installer emission deferred.
- `--approver` remains a display label (authoritative binding is `approver_identity`).

## 14. Recommended follow-up (narrow, optional)

1. **WP-R7a (hygiene):** either wire `resolve_policy`/`policy_digest` into `default_policy()` +
   `service.decide` record binding, or remove the dead R6A additions — before they drift further.
   ~Small; touches `release_authorization.py`, `release_manager_service.py`, tests.
2. **WP-R7b (micro):** pass the already-fetched identity from `authorize()` into the binding call in
   `decide()` to eliminate A-01. One-line refactor + test.

Neither blocks 1.0.0.

## 15. Files inspected and changed

Inspected: listed in §2 (20+ files across core/, ui/, tools/, updater/, .github/workflows/).
**Changed by this audit: only `docs/updater/RELEASE_MANAGEMENT_R6_INDEPENDENT_AUDIT.md` (new).**
No product code, tests, manifests, artifacts, credentials, or unrelated docs modified.

## 16. Final verdict

**PASS WITH WARNINGS.**

WP-R6-1 genuinely closed (no bypass path exists); identity binding and digest confirmation are safe;
WP-R6-2 covers every destruction path; WP-R6-3 deferral is evidence-based; all four
live-publication barriers intact; ~370 fresh tests pass. Warnings: the identity double-read (LOW)
and the unwired policy-mode WIP in `release_authorization.py` (LOW — recommend hygiene WP before it
becomes load-bearing). Local Release Management is ready for stable 1.0.0 within its defined scope.
