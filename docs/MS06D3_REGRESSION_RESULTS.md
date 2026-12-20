# MS-06d.3 — Regression Results (actually executed)

READ-ONLY audit. All results below are from test runs EXECUTED during
this audit or verifiably re-executed — no derived assumptions.

## Executed in THIS audit

### Combined regression — 11 modules, single process

```
python -m unittest tools.test_data_lock tools.test_distribution_channel
  tools.test_storage tools.test_install_history tools.test_config_persistence
  tools.test_broadcast_drafts tools.test_broadcast_sync tools.test_broadcasts_clean
  tools.test_notification_system tools.test_owner_broadcast
  tools.test_atomic_write_faults
```

**Result: 98 tests, OK, 27.3 s** — third consecutive clean combined run
(previous: 16.9 s, 20.7 s). Install-history isolation holds under
combined import order.

## Coverage map (what the 98 tests actually prove)

| Area | Tests | Evidence |
|---|---|---|
| Cross-process locking | `test_data_lock`: subprocess holder timeout, kill-release, 2-process × 25 increments = exactly 50 | EXECUTED |
| Thread re-entrancy | `test_nested_reentrant_no_deadlock` | EXECUTED |
| Lock release on exception/process death | `test_lock_released_on_process_death` (kill), `test_lock_released_after_write_failure` (fault inside lock) | EXECUTED |
| Atomic-write fault handling | 7/7 `test_atomic_write_faults` (replace/fsync/temp/write/mkdir failures → `False`, target intact, no litter) | EXECUTED |
| Broadcast integration | drafts 12/12, clean 3/3, sync 5/5, owner_broadcast 5/5 — publish/retract/draft/fetch paths | EXECUTED |
| Notification integration | 8/8 — dispatch/dismiss/mark/read persistence under lock | EXECUTED |
| Config persistence | 11/11 — save_config under `data_lock` | EXECUTED |
| Channel detection + marker | `test_distribution_channel` 10/10 + marker tests in `test_data_lock` | EXECUTED |
| Install history | 23/23 standalone + combined (isolation fix) | EXECUTED |
| Storage primitives | 4/4 | EXECUTED |

## NOT directly tested (honest gaps)

- **Concurrent in-process fetchers** (`fetch_and_apply` from two
  threads simultaneously): serialization relies on `self._lock`
  (RLock) — verified by code inspection, NOT by a dedicated
  concurrency test. Broadcast suites call fetch sequentially.
  Severity LOW — RLock semantics are well-defined; recommend a
  targeted test in a future phase.
- **Quota injection test** (`test_4d9_quota_injection` 3/3): executed
  during d.2 (11.1 s, live WebView2 host); NOT re-run in this
  read-only audit — prior executed output + code verified.
- **POSIX `fcntl` path**: never executed (Windows-only env).
- **`test_auto_update_runtime`, `test_release_*`**: not re-run —
  untouched by d.1/d.2 file scope (verified by diff).

## Pre-existing issues

- `test_4d9_storage_safety` tests 03/04 (real quota): still
  environment-limited — superseded by deterministic injection for
  error-path assertions; real IndexedDB-quota exhaustion NOT VERIFIED.
