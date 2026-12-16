# Increment 5.6 — README

F-03 startup benchmark on the frozen ARM64 exe — **MEASURED**.

- Harness: `tools/startup_benchmark.py` (launch → boot-marker
  detection → terminate own process only).
- Marker: `boot-ok-<pid>.json` written on first root `<Map>` =
  desktop event-loop live + rendered (existing instrumentation,
  reused — zero production changes).
- Result (3 warm runs, native ARM64): **12.04 / 14.16 / 14.88s**
  launch→desktop-ready; median **14.16s**, mean 13.69s.
- Exe provenance: `dist/MarwanaOS/MarwanaOS.exe`, built
  2026-12-02 14:33, reports **1.0.0-beta.2.1** — STALE vs
  current source (beta.5+). Numbers describe that build only.
- Boot animation alone is planned ~9.5s (`BootController`
  constants) → dominant cost is deliberate brand sequence +
  init, not Python imports (~0.41s measured in 5.0).
- Tests: `test_startup_benchmark_56.py` 10/10.
- F-03: measured on frozen exe → update register with
  evidence; cold-start still unmeasured (documented limit).
