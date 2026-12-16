# Regression Report

## Product code changed: NONE

Build + benchmark + tests + docs only. Working tree untouched
by this increment (461 pre-existing dirty entries are user
WIP, preserved exactly).

## Artifacts created (isolated)

- `dist-diag57/` — diagnostic build output (~100+ MB)
- `build-diag57/` — PyInstaller work dir
- `tools/test_startup_benchmark_57.py`
- `docs/ux_audit_1_0/increment_5_7/` (12 docs + JSON)

## Untouched (verified)

- `dist/MarwanaOS/MarwanaOS.exe` — mtime still Dec 2.
- `dist-diag/` (Nov 25 diag artifact), `build/` — untouched.
- No release config, spec, version.json, or tags modified.
- No processes terminated except harness-spawned pids.

## Suites

- test_startup_benchmark_57.py: 8/8 OK
- test_startup_benchmark_56.py: 10/10 OK
- Pre-existing failure unchanged: test_config_persistence.py
  quarantine case (HW-02).
