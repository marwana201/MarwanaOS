# Increment 5.6 — Final Report

## Executable provenance

`dist/MarwanaOS/MarwanaOS.exe` — onedir PyInstaller, built
2026-12-02 14:33, self-reports **1.0.0-beta.2.1**. STALE vs
HEAD (beta.5 + all Vloeiendheid increments + user WIP).
Not rebuilt/replaced per spec.

## Methodology

External milestone measurement reusing the existing
boot-marker handshake: Popen t0 → poll for new
`boot-ok-<pid>.json` → app-side `timestamp` = desktop-ready.
Warm cache, n=3, ~2s cool-down, own-process-only termination,
mutex guard enforced.

## Results (native ARM64, real GUI launches — user approved)

| Run | launch→desktop-ready |
|---|---|
| 1 | 14.158s |
| 2 | 14.876s |
| 3 | 12.040s |

**Median 14.16s · min 12.04s · max 14.88s · mean 13.69s**

## Bottleneck

Deliberate Signature Boot animation ≈ **9.5s planned (65-79%)**
— brand UX by design. Residual ~2.5-5.4s = spawn + imports
(~0.41s) + init + desktop construction. No code defect found;
no optimization attempted.

## Files changed

- NEW `tools/startup_benchmark.py` (harness)
- NEW `tools/test_startup_benchmark_56.py` (10 tests)
- NEW `docs/ux_audit_1_0/increment_5_6/` (12 docs +
  `benchmark_warm3.json`)
- Register updated. **Zero product-code changes.**

## Tests

10/10 new suite green. Real exe measurement: 3/3 OK.

## GUI benchmarking possible?

**YES** — executed with user approval; fullscreen takeover
~15s×3. First attempt had transient marker timeouts (env
anomaly), rerun clean.

## User intervention needed?

Only for: true cold-start measurement (post-reboot) and any
future rebuild benchmark. None required now.

## F-03 status

**MEASURED** on frozen exe — evidence recorded. Not "resolved"
in the optimization sense: no defect to fix; dominant cost is
a product design choice. Register updated accordingly.

## Recommended next step

HW-03 classroom acceptance remains the only true gate.
Optional product decision: boot-animation duration vs
perceived-startup goals — needs YOUR call, not an audit fix.

**STOP** — no release, no freeze, no 5.7.
