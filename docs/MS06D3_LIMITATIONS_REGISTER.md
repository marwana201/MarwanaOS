# MS-06d.3 — Limitations Register (central)

READ-ONLY consolidation of ALL accepted limitations from MS-06d.1,
MS-06d.1A, MS-06d.2, MS-06d.2A plus items surfaced by this audit.
Severity: H/M/L. Status: OPEN / ACCEPTED / CLOSED.

## Accepted product limitations (from owner-accepted audits)

| # | Limitation | Severity | Status | Evidence |
|---|---|---|---|---|
| L1 | Cross-process duplicate notifications possible if two processes run `fetch_and_apply` concurrently; prevented in production by the N7 single-instance mutex | L | ACCEPTED (architecture) | MS06D2A_TRANSACTION_SAFETY_AUDIT |
| L2 | Real IndexedDB-quota exhaustion NOT VERIFIED; error-handling path verified via deterministic injection only | M | OPEN — needs constrained env (G3) | MS06D2_QUOTA_TEST_RESULTS, MS06D2A_QUOTA_EVIDENCE_AUDIT |
| L3 | ENOSPC/ACL/read-only-attribute faults not individually executed; same `OSError` path as injected faults | L | ACCEPTED | MS06D2A_ATOMIC_WRITE_AUDIT |
| L4 | Lockfile-deletion creates a second lock domain (`.locks/data.lock` replaced → two inodes); requires same-user profile write access; impact = lost updates only, atomic writes still prevent corruption | M | OPEN — post-release hardening | MS06D1A_SECURITY_FINDINGS F2 |
| L5 | `.channel` marker microsecond stale-window between mutex acquisition and marker write → possible wrong channel suffix; cosmetic only | L | ACCEPTED | MS06D1A_CHANNEL_MARKER_AUDIT |
| L6 | `release_state.WorkflowStore` per-workflow locks are in-process only; CLI + in-app release managers could interleave on `release-work/` | M | OPEN — separate release workstream | MS06D2A_CALLSITE... (MS06D1A_CALLSITE_COVERAGE_AUDIT) |
| L7 | POSIX `fcntl.flock` path never executed at runtime (Windows-only environment) | L | ACCEPTED — code-reviewed, platform-gated | MS06D1A_LOCK_CORRECTNESS_AUDIT |

## New findings from this audit

| # | Limitation | Severity | Status | Follow-up |
|---|---|---|---|---|
| L8 | `_fetch_and_apply_locked` name implies full-lock coverage; only phases 1+3 hold `data_lock`; no docstring warns maintainers | L | OPEN — rename or docstring in future phase | MS06D3_INTEGRATION_AUDIT |
| L9 | No dedicated concurrent-fetcher test (two threads calling `fetch_and_apply`) — serialization verified by inspection only | L | OPEN — targeted test recommended | MS06D3_REGRESSION_RESULTS |
| L10 | Documentation fragmentation: d.1/d.2 status across 20+ docs, no single index | L | PARTIALLY ADDRESSED by this register; dedicated `MS06D_STATUS.md` recommended | MS06D3_INTEGRATION_AUDIT |
| L11 | Other env-binding test modules could hit the same import-time collision if they ever use call-time `data_root()` resolution | L | ACCEPTED — pattern documented in test_install_history | MS06D2A_TEST_ISOLATION_AUDIT |
| L12 | `fetch_and_apply` holds `broadcast._lock` during dispatch — bounded starvation for publish paths (ms-scale) | L | ACCEPTED | MS06D2A_TRANSACTION_SAFETY_AUDIT |

## Closed items (for traceability)

- Atomic-write mkdir-outside-try defect — FIXED (d.2).
- Lock-order inversion — FIXED (d.2 phased fetch).
- Atomic-write failure path untested — FIXED (7 fault tests).
- install_history combined-run collision — FIXED (env guards).
- 4D.9 error path unverified — FIXED for error-handling (injection).

## Hard gates — ALL OPEN, none closed by d.1/d.2/d.3

Publisher identity · Store configuration · Isolated test
environment · Test-signing authorization · Performance thresholds.
See MS06D3_HARD_GATE_STATUS.md.
