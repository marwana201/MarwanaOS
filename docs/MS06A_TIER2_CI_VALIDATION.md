# MS-06a — Tier-2 CI Validation

Implementation: `tools/tier2_probes.py` + `.github/workflows/tier2-probes.yml`.
Probes ported from the proven `ms04-prototype/tier1_tests.py`; channel
probe logic vendored (ms03-prototype is a prototype, not a dependency).

## Probe suite (12 checks)

| ID | Probe | Boundary compliance |
|---|---|---|
| B1 | DPAPI protect/unprotect round-trip (fresh `secrets` payload) | no real user secrets |
| C1 | Job Object kill-on-close tree termination | only harness-spawned child assigned |
| D1 | Loopback IPC: 3 listeners × 20 GETs on dedicated ports 48211–13 | 127.0.0.1 only, listeners verified closed |
| E1–E6 | Channel detection: no-env, env=github/store/bogus, marker=github/store | synthetic marker in temp dir only |
| F1–F3 | Migration copy+SHA256 verify, induced-failure rollback, interrupted-copy detection | synthetic data only; real `%LOCALAPPDATA%\MarwanaOS` untouched |

## Evidence classification (honest)

Each result records `arch` (platform.machine + `+PRISM-EMU` marker when
detected) and `python_arch`. Non-Windows hosts report **BLOCKED**, not
FAIL. The suite exits non-zero on any FAIL; BLOCKED is reported but does
not fail the run (documented: mandatory probes must not silently pass —
CI treats absent results file as failure via `if-no-files-found` and the
job itself).

## Local execution (this host, ARM64-native Python 3.13)

**12/12 PASS, 0 FAIL, 0 BLOCKED** — `tools/tier2_probe_results.json`.
Note: host Python is itself MSIX-packaged (WindowsApps), so package-
identity detection correctly reports `packaged=True` with a non-
MarwanaOS family → channel `unknown` (fail-safe). On GitHub-hosted
windows-latest (unpackaged Python) marker cases resolve to github.

## CI wiring

`.github/workflows/tier2-probes.yml`: push/PR/dispatch on
`windows-latest` x64, Python 3.13 x64, `contents: read` only, results
JSON uploaded as artifact (30-day retention). BLOCKED counts are printed
in the job summary line (`TOTAL/PASS/FAIL/BLOCKED`).

## What this does NOT prove

Unpackaged runtime probes ≠ packaged MSIX runtime, ≠ native x64
validation when run under emulation. Tier-3 packaged tests remain
BLOCKED pending an authorized isolated environment.
