# MS-06D2A — Lock-Order Audit

READ-ONLY. Independently reconstructed the acquisition order from code,
not from the implementation report.

## Verdict: **PASS**

## Actual acquisition order (verified in code)

| # | Path | File:line | Order |
|---|---|---|---|
| 1 | `save_config` | `core/config.py:356` | `_cache_lock` → `data_lock` |
| 2 | `record_boot` | `core/install_history.py:473-475` | `data_lock` only |
| 3 | `clear_pending_release_range` | `core/install_history.py:419-420` | `data_lock` only |
| 4 | `notification._save_history` | `core/notification_service.py:446-447` | called under `self._lock` → `data_lock` |
| 5 | `notification._load_history` | `core/notification_service.py:455-456` | `data_lock` (read), then `self._lock` (assign) — sequential, NOT nested |
| 6 | `publish/retract/save_draft/delete_draft/publish_draft` | `core/broadcast_service.py:197,261,321,364,385` | `self._lock` → `data_lock` |
| 7 | `pull_remote_broadcasts` | `core/broadcast_sync.py:75` | `sync._lock` → `data_lock` |
| 8 | `fetch_and_apply` phase 1 | `core/broadcast_service.py:437,442` | `self._lock` → `data_lock` |
| 9 | `fetch_and_apply` phase 2 | `:490-516` | `self._lock` → `notification._lock` → `data_lock` (via notify) |
| 10 | `fetch_and_apply` phase 3 | `:521-526` | `self._lock` → `data_lock` |
| 11 | TOFU key pin | `core/broadcast_keys.py:218-220` | `data_lock` only |

## Cycle check

Edges: `B→D`, `B→N`, `N→D`, `SYNC→D`, `CFG→D`, `D` (alone).

- Is there `D→B`? Only `get_published_broadcasts` inside phase 1 —
  `B._lock` is ALREADY held by the same thread (RLock) → re-entrant,
  cannot block, cannot form a cycle.
- Is there `N→B` or `D→N` blocking? No path acquires `B._lock` or
  `N._lock` while holding `data_lock` outside re-entrancy.
- Is there `N→B`? notification_service never calls broadcast_service.

**Graph is acyclic.** Every cross-lock wait is either re-entrant
(same thread) or bounded by the 3 s `DataLockTimeout` / normal lock
release. No unbounded deadlock possible.

## Timeout behavior

- `data_lock` timeout (3 s) → `DataLockTimeout` propagates; all
  `with` blocks release. Callers: `record_boot` catches-all (by
  contract), `sync_cycle`/`main.py` wrap in try/except, UI paths
  propagate to their callers — no silent swallow of lock failures
  except `record_boot`'s documented never-break-startup contract.
- `self._lock`/`N._lock` are untimed `RLock`s — a thread holding them
  indefinitely would block peers, but all critical sections are
  in-memory + one atomic write (ms-scale). No new starvation path:
  fetch holds `B._lock` longest (dispatch loop), bounded by
  notification count × ~ms.

## Documented vs actual

The report's claim "`data_lock` is now always the INNERMOST lock"
holds for BLOCKING acquisitions. The re-entrant `B._lock` acquisition
inside phase 1 is technically `D→B` but non-blocking by construction.
Accurate with the caveat documented in the transaction audit.

## Blocking findings: NONE.
