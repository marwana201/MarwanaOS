# Regression Report

## Product code changed: NONE

Benchmark-only increment — `tools/startup_benchmark.py` +
`tools/test_startup_benchmark_56.py` + docs. Zero regression
surface on the application.

## Suites run

- `test_startup_benchmark_56.py`: 10/10 OK (new)
- Prior dialog/escape suites untouched this increment
  (5.1–5.5 suites remain green per their last runs; no
  product code changed since).

## Pre-existing failures (unchanged)

- `test_config_persistence.py` quarantine case (HW-02).

## Safety verification

- `app_running()` guard prevented any competing instance.
- Only harness-spawned PIDs terminated (verified via pid
  tracking in each run record).
- No user config/layout/notification state modified by
  harness (app's own normal writes only).
