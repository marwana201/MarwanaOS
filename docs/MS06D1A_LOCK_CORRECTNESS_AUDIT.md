# MS-06d.1A — Lock Correctness Audit (P1)

Independent verification of `core/data_lock.py` — READ-ONLY audit.

## Verdict: **PASS WITH LIMITATIONS**

## Verified correct

| Requirement | Evidence | Result |
|---|---|---|
| Windows `msvcrt.locking` pattern | `data_lock.py:73-86` — `LK_NBLCK` on byte 0 after `fh.seek(0)`, polled every 50 ms to deadline. Identical mechanism to proven `release_approval_consumption.py:146-164` (which uses `os.open`+`os.lseek`; equivalent semantics via `fh.fileno()`). | PASS |
| POSIX `fcntl.flock` | `data_lock.py:101-113` — `LOCK_EX|LOCK_NB` poll loop; `fcntl` import failure → `DataLockTimeout` (fail-closed, no unlocked write). | PASS |
| Platform isolation | `os.name == "nt"` branch at `data_lock.py:156-166`; POSIX path unreachable on Windows. | PASS |
| Thread re-entrancy | Thread-local depth counter `data_lock.py:62-70,140-147`; nested same-thread `with` shares hold. Required by `fetch_and_apply_new_broadcasts → notify → _save_history` nesting. | PASS |
| Cross-process exclusivity | Byte-range lock on shared file; proven by test: 2 processes × 25 locked increments = exactly 50 (`test_concurrent_increment_no_lost_update`). | PASS |
| Timeout | `DEFAULT_TIMEOUT_MS=3000`; deadline check inside poll loop; `DataLockTimeout` (TimeoutError subclass) propagates — no fallback. | PASS |
| Release on process death | OS releases byte-range lock on handle close/process termination; verified by `test_lock_released_on_process_death` (kill → re-acquire <2 s). | PASS |
| Exception-safe release | `finally` block `data_lock.py:170-180` always unlocks+closes; release errors logged at debug, never mask primary exception. | PASS |
| Lockfile lifecycle | `open(path,"a+b")` never truncates; `.locks/` auto-created; file persists forever — intentional (lock lives on handle, not file existence; stale file harmless). | PASS |
| No silent unlocked fallback | Every failure path raises `DataLockTimeout` or propagates; POSIX-without-fcntl refuses. | PASS |
| Diagnostics | Timeout message names only `data.lock` — no paths/PIIs/secrets. | PASS |

## Limitations / findings

1. **Lock-order inversion is possible but bounded** — `broadcast_service.fetch_and_apply_new_broadcasts` holds `data_lock` then acquires `broadcast_service._lock`/`notification_service._lock` (via `get_published_broadcasts`/`notify`); the reverse order exists in `publish_broadcast`/`_save_history` (`self._lock` → `data_lock`). Two threads in those exact states would wait on each other — BUT the OS lock has a 3 s timeout, so the waiter fails with `DataLockTimeout` rather than deadlocking permanently. Worst case: a concurrent publish/notify fails with an exception under rare timing. No corruption possible (atomic writes preserved). **PASS WITH LIMITATIONS.**
2. **Broad `except OSError` in acquire loop** (`data_lock.py:81`) retries ANY OSError until deadline — non-contention errors (e.g. bad fd) surface as timeout rather than their true cause. Fail-closed, mildly misleading diagnostics. Minor.
3. **Lockfile-deletion lock-domain split** (already disclosed in MS06D1_SECURITY_REVIEW): a same-user process could delete/replace `data.lock`, creating a second lock domain. Requires profile write access; impact limited to lost updates (atomic writes still prevent torn files). Post-release hardening note — unchanged by this audit.
4. **`"a+b"` append-mode handle**: position is explicitly `seek(0)` before every lock/unlock attempt, so byte-0 targeting is correct on both acquire paths. Verified by code inspection; no write ever targets the lockfile.

## Not verified

- POSIX `fcntl` path — never executed (Windows-only environment); code-reviewed only. **NOT VERIFIED** at runtime, low risk (fallback path, platform-gated).
- Behavior under >2 concurrent processes — inferred from byte-lock semantics + 2-process test; not exhaustively tested.
