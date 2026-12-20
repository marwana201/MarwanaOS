# MS-06a — Test Results

Date: implementation phase, executed locally on the authorized host
(Windows 11 Home ARM64, Python 3.13.14 native ARM64).

## New unit tests — all PASS

| Test file | Tests | Result |
|---|---|---|
| tools/test_release_record.py | 16 | PASS |
| tools/test_release_inventory_gate.py | 15 | PASS |
| tools/test_release_lifecycle.py | 15 | PASS |
| tools/test_release_static_checks.py | 31 | PASS |
| tools/test_tier2_probes.py | 7 | PASS |
| **Total new** | **84** | **84 PASS / 0 FAIL** |

Coverage highlights:
- Record: valid creation, schema/field rejection, secret-field
  rejection, finalize sealing, evidence-mutation rejection, lifecycle
  mutability after finalize, tamper detection, round-trip, unsafe ids.
- Static checks: version/channel drift, tag mismatch, semver, repo
  identity, MSIX manifest (real prototype manifest + synthetic
  valid/invalid), payload inventory diffs, checksum verify, metadata,
  inconsistency register, real-repo suite (no errors).
- Inventory gate: 16-count, all violation kinds, duplicates,
  verified-mismatch, github-beta allow/deny.
- Lifecycle: full happy path, illegal skips, terminal/retry edges,
  every publish-guard branch.
- Probes: arch reporting, channel detection env/marker cases incl.
  packaged-host fail-safe, result schema.

## Tier-2 runtime probes — 12/12 PASS

Executed via `python tools/tier2_probes.py` on this host:
arch=ARM64 native, python_arch=64bit. Evidence:
`tools/tier2_probe_results.json`.
Classification: runtime evidence on ARM64-native OS APIs — NOT
packaged, NOT native-x64 proof.

## Regression — existing release tests

30 release-related test files executed (`tools/test_release_*.py` +
`tools/test_manifest_pipeline.py`):

- **26 files PASS** — including test_release_state.py (WorkflowState
  machine unaffected), test_release_gates.py, test_release_approval*.py,
  test_release_orchestrator.py, test_release_config.py,
  test_release_integrity.py, test_release_pipeline.py,
  test_release_publication*.py, test_release_recovery.py.
- **4 files FAIL — pre-existing, unrelated to MS-06a:**
  - `test_release_owner_console.py` — AttributeError `_after_ids` /
    `_Sink` in `ui/release_manager_window.py` (UI controller bug,
    untouched by this phase).
  - `test_release_r5.py` — identity status `expired` vs `unverified`
    (time-dependent fixture).
  - `test_release_r6.py` — same `_Sink` UI subscription issue.
  - `test_manifest_pipeline.py` — installer .iss contains
    `1.0.0-preview.1` while test expects `1.0.0-beta.5` (repo version
    drift predating this phase).

None of the failing tests import or exercise the new modules; all new
code is additive (new files + appended section in release_state.py).
Failures documented, not weakened or skipped.
