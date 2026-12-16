# Increment 5.7 — Final Report

## Source revision & provenance

HEAD `6372ac0` + **dirty working tree (461 entries, user WIP
preserved)** → diagnostic exe reports **1.0.0-beta.5**.
PE x64 — both exes run under Prism; "native ARM64" corrected.

## Build outcome

SUCCESS — `dist-diag57/MarwanaOS/MarwanaOS.exe`
(10,972,514 B, PyInstaller 6.22.3, Python 3.13.14 x64).
Isolated from all distribution artifacts.

## Benchmark (warm, n=3, identical 5.6 contract)

| | 5.6 stale | 5.7 current |
|---|---:|---:|
| Median | 14.158s | **11.464s** |
| Min/Max | 12.04/14.88 | 11.40/13.53 |

Runs: 13.532 / 11.464 / 11.400 — all marker-validated beta.5.

## Comparison verdict

Current source starts ~2.7s (~19%) faster warm than the stale
build — likely real but small-n; NOT attributable per-commit.
Dominant cost unchanged: ~9.5s deliberate boot animation
(~83% of measured startup).

## Signature Boot

Animation = the startup. Options documented (preserve /
configurable duration / don't shorten blindly); reduced-motion
effect on boot phases flagged unverified. Product decision.

## Files changed

NEW: dist-diag57/, build-diag57/, tools/test_startup_benchmark_57.py,
docs/ux_audit_1_0/increment_5_7/ (12 docs + JSON).
ZERO product-code changes; dist/ untouched.

## Tests

57 suite 8/8 · 56 suite 10/10 · 3/3 real runs OK.

## Limitations

x64-emulated only (no ARM64 Python on machine); dirty-tree
build; n=3 warm; marker = readiness proxy.

## F-03 status (updated)

- Historical stale-build measurement: DONE (5.6).
- Current-source warm benchmark: **DONE (this increment)**.
- Cold-start: still OPEN.
- Full interaction readiness: proxy-measured, GUI-verified by
  marker contract.

## Recommended next step

F-03 measurement campaign complete for warm current-source.
Remaining gate: **HW-03 classroom acceptance** (user-side).
Optional product decision on boot-animation duration.

**STOP** — no release, no freeze, no 5.8.
