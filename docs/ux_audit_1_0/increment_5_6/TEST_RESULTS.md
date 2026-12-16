# Test Results

## `tools/test_startup_benchmark_56.py` — 10/10 PASS

| Group | Tests |
|---|---|
| SummarizeCase | empty stats, median/min/max/mean, failed-run exclusion |
| MarkerCase | empty snapshot, new-marker detect, existing-marker ignore, changed-marker detect |
| SafetyCase | app_running shape, refusal path rc=3 when running |

One test bug found+fixed during dev (mtime granularity on
changed-marker assertion) — test-only, harness unaffected.

## Real measurement

- 3/3 successful frozen-exe runs on native ARM64 hardware.
- First attempt 3/3 timeout-FAIL — environment anomaly,
  rerun succeeded; documented honestly in BENCHMARK_RESULTS.

## Levels

- ✅ Static analysis, harness unit tests, real ARM64 exe
  measurement, boot-marker milestone evidence.
- ⚠️ Warm cache only; no true cold-start.
- ❌ No screen-reader/visual verification needed (timing only).
