# MS-06d.2 — Regression Results

## Verdict: **PASS**

## Production changes made (3 files, all bounded)

| File | Change |
|---|---|
| `core/storage.py` | `atomic_write`: `mkdir` moved inside `try` — all failures now return `False` per contract (defect fix) |
| `core/broadcast_service.py` | `fetch_and_apply_new_broadcasts` → 3-phase structure; `data_lock` no longer held during notification dispatch (lock-order fix) |
| `tools/test_install_history.py` | `setUpModule`/`tearDownModule` env save/restore (test isolation) |

New test files: `tools/test_atomic_write_faults.py` (7 tests),
`tools/test_4d9_quota_injection.py` (3 tests).

## Executed test evidence

| Suite | Result | When |
|---|---|---|
| `test_atomic_write_faults` | 7/7 PASS | after storage fix |
| `test_storage` | 4/4 PASS | after storage fix |
| `test_broadcasts_clean` | 3/3 PASS | after broadcast change |
| `test_broadcast_drafts` | 12/12 PASS | after broadcast change |
| `test_broadcast_sync` | 5/5 PASS | after broadcast change |
| `test_owner_broadcast` | 5/5 PASS | after broadcast change |
| `test_notification_system` | 8/8 PASS | after broadcast change |
| **Combined run** (data_lock, distribution_channel, storage, install_history, config_persistence, broadcast_drafts, broadcast_sync, broadcasts_clean, notification_system, owner_broadcast, atomic_write_faults) | **98/98 PASS in 16.9 s** | final state — install_history now passes combined |
| `test_4d9_quota_injection` | 3/3 PASS in 11.1 s | live WebView2 host, temp storage |

## Pre-existing issues status

- install_history multi-module collision: **FIXED** (was 16F+1E, now 0).
- `test_4d9_storage_safety` tests 03/04 (real quota): still
  environment-limited — superseded deterministically by
  `test_4d9_quota_injection` for the error-path assertions; real
  IndexedDB-quota exhaustion remains NOT VERIFIED (needs constrained
  environment, same G3 gate).
- `test_auto_update_runtime` / `test_release_*` suites: not re-run —
  untouched by MS-06d.2 changes (verified by file scope: only
  storage.atomic_write + broadcast fetch path changed; auto_update
  does not call fetch_and_apply; storage change is failure-path only
  — success path byte-identical).

## Static inspection

- `atomic_write` success path unchanged (mkdir relocated into try —
  identical calls, identical order otherwise).
- `fetch_and_apply` callers: `sync_cycle` (broadcast_sync) and any UI
  callers — signature/return contract unchanged (`-> int`).
