# MS-06d.1 — Shared Lock Implementation (P1)

## Canonical lockfile

```
<data_root>/.locks/data.lock
```

`data_root()` resolves `%LOCALAPPDATA%\MarwanaOS` (or
`MARWANAOS_DATA_DIR` override) at call time — the lock lives inside the
same canonical user-data map both channels share.

## Mechanism

`core/data_lock.py::data_lock(timeout_ms=3000)` — context manager:

- **Windows:** `msvcrt.locking(fh, LK_NBLCK, 1)` on byte 0, polled every
  50 ms until deadline — identical pattern to the proven
  `core/release_approval_consumption.py` lock.
- **POSIX:** `fcntl.flock(LOCK_EX|LOCK_NB)`; if `fcntl` is unavailable
  the lock **fails closed** with `DataLockTimeout` — never a silent
  unlocked write.
- **Release:** explicit `LK_UNLCK`/`LOCK_UN` on exit; the OS releases
  the byte-range lock automatically on process exit or crash. A stale
  `data.lock` FILE may remain — it never blocks, because the lock is on
  the open handle, not file existence.
- **Timeout:** `DataLockTimeout` (a `TimeoutError`) propagates to the
  caller. No fallback path writes unlocked.
- **Re-entrancy:** thread-local depth counter — nested `with
  data_lock():` in one call stack shares the hold (needed because
  `broadcast_service.fetch_and_apply_new_broadcasts` →
  `notification_service._save_history` nests legitimately).
- **Cross-thread/cross-process:** a second thread or process contends
  on the OS byte lock and either waits (poll) or times out.

## Interaction with atomic writes

`core.storage.atomic_write` (temp file + `fsync` + `os.replace`) is
unchanged. The lock serializes the whole read→modify→write transaction;
atomic rename still guarantees readers never see a torn file. Two
independent mechanisms, one canonical lock — no parallel locking system
was introduced.

## Deadlock analysis

Lock ordering is consistent: callers take `self._lock` (in-process
`threading.RLock`) BEFORE `data_lock()` (OS byte lock). No code path
acquires them in reverse order. `data_lock` is never held while
acquiring another `data_lock` from a DIFFERENT thread; same-thread
nesting is re-entrant by design. External contenders (updater, scripts)
do not take `data_lock` at all — they simply cannot interleave with a
locked RMW.

## Diagnostics

`DataLockTimeout` message names only the lockfile (`data.lock held by
another process`) — no paths beyond the filename, no PIDs, no secrets.
Acquisition itself is silent on success (sub-millisecond); timeouts
surface through the caller's normal error handling
(`record_boot` already swallows-and-logs by contract; `save_config`
propagates to its caller — a 3 s bounded stall worst case, only under
real contention which the single-instance mutex makes rare).
