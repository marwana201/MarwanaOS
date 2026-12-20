# MS-06d.1 — Concurrency Test Results

All tests use synthetic `MARWANAOS_DATA_DIR` temp trees — never real
`%LOCALAPPDATA%\MarwanaOS` data.

## New suite: `tools/test_data_lock.py` — 10/10 PASS (4.7 s)

| Test | Result | Proves |
|---|---|---|
| `test_lock_path_under_data_root` | PASS | lockfile at `<root>/.locks/data.lock` |
| `test_sequential_acquire_release` | PASS | acquire/release/re-acquire |
| `test_nested_reentrant_no_deadlock` | PASS | same-thread nesting shares hold |
| `test_lockfile_created_under_locks_dir` | PASS | `.locks/` auto-created |
| `test_timeout_when_held_by_thread` (subprocess holder) | PASS | `DataLockTimeout` raised in <3 s against 4 s hold; bounded wait |
| `test_lock_released_on_process_death` (`holder.kill()`) | PASS | OS releases byte lock on kill; re-acquire <2 s |
| `test_concurrent_increment_no_lost_update` | PASS | 2 processes × 25 locked RMW increments → exactly 50 (serialization proven cross-process) |
| `test_write_and_read_marker` | PASS | `.channel` write/read github+store |
| `test_marker_sanitized` | PASS | bogus/path-traversal content → `""` |
| `test_marker_missing_returns_empty` | PASS | absent marker → `""` |

Spec coverage: sequential RMW ✓ · concurrent cross-process writes ✓ ·
acquisition timeout ✓ · release on normal exit ✓ (context manager) ·
release on process kill ✓ · atomic-write failure — covered by existing
`tools/test_storage.py` atomic-write tests (unchanged primitive) ✓ ·
malformed JSON — covered by `test_storage` + `test_install_history`
quarantine tests ✓ · backward compat — install_history 23/23 ✓ ·
app-private behavior unchanged — non-migrated sites untouched ✓ ·
migrated call-site regression — suites below ✓.

## Regression suites (standalone runs)

| Suite | Result |
|---|---|
| `tools/test_install_history.py` | **23/23 PASS** |
| `tools/test_config_persistence.py` | 11/11 PASS |
| `tools/test_distribution_channel.py` | 10/10 PASS |
| `tools/test_broadcast_drafts.py` | 12/12 PASS |
| `tools/test_broadcast_sync.py` | 5/5 PASS |
| `tools/test_broadcasts_clean.py` | 3/3 PASS |
| `tools/test_notification_system.py` | 8/8 PASS |
| `tools/test_owner_broadcast.py` | 5/5 PASS |
| `tools/test_storage.py` | 4/4 PASS |
| `tools/test_data_lock.py` | 10/10 PASS |

## Pre-existing / unrelated failures (NOT caused by this change)

1. **`tools/test_install_history.py` inside a multi-module unittest
   run** — fails with cross-test contamination: every test module binds
   `MARWANAOS_DATA_DIR` at import time and the last import wins for the
   whole process, so install-history tests read another module's temp
   profile. Verified: standalone run = 23/23 PASS. Pre-existing test
   isolation weakness, unrelated to the lock (path resolution
   unchanged).
2. **`tools/test_4d9_storage_safety.py` tests 03/04** — live-WebView
   disk-quota simulation; expects `save_state=="error"` when the disk
   fills. Failed standalone after ~10 min (`saved`/`dirty` instead of
   `error`) — environment-dependent quota behavior; the suite's own
   docstring notes QuotaExceededError "is not controllably removable in
   this runtime". No file in its code path was modified by MS-06d.1.
   Classified PRE-EXISTING/environmental; flagged for owner awareness.
