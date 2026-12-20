# MS-06d.2 — Lock-Order Analysis & Fix (Fase 2)

## Verdict: **PASS — inversion eliminated by restructuring**

## Lock inventory

| Lock | Scope | Type |
|---|---|---|
| `data_lock` (`.locks/data.lock`) | cross-process, shared files | OS byte-range, 3 s timeout |
| `broadcast_service._lock` | BroadcastService singleton | `threading.RLock` |
| `broadcast_sync._lock` | module | `threading.Lock` |
| `notification_service._lock` | NotificationService singleton | `threading.RLock` |
| `config._cache_lock` | config cache | `threading.RLock` |

## Lock-order matrix (acquisition order, → = "then acquires")

| Path | Order |
|---|---|
| `save_config` | `_cache_lock` → `data_lock` |
| `record_boot` / `clear_pending_release_range` | `data_lock` only |
| `notification._save_history` (via notify/dismiss/mark_*) | `notif._lock` → `data_lock` |
| `publish/retract/save_draft/delete_draft/publish_draft` | `broadcast._lock` → `data_lock` |
| `pull_remote_broadcasts` | `sync._lock` → `data_lock` |
| `fetch_and_apply` — **BEFORE** | `data_lock` → `broadcast._lock`, `data_lock` → `notif._lock` ❌ inversion |
| `fetch_and_apply` — **AFTER** | `broadcast._lock` → `data_lock` (phases 1,3); `broadcast._lock` → `notif._lock` → `data_lock` (phase 2 via notify) ✅ |

## Cycle analysis

Canonical order is now strictly hierarchical:
`broadcast._lock > notification._lock > data_lock`, with
`sync._lock`/`_cache_lock` as independent → `data_lock` edges.

- `data_lock` is now always the INNERMOST lock. The only remaining
  `data_lock → service._lock` edge is `get_published_broadcasts()`
  inside fetch phase 1 — same thread already holds `broadcast._lock`
  (RLock, re-entrant, never blocks).
- No path acquires `notification._lock` while holding `data_lock`
  anymore (phase 2 dispatch happens after the phase-1 `with
  data_lock()` block exits).
- `notify → _save_history → data_lock` is `notif._lock → data_lock` —
  consistent.
- Cross-thread waits can still occur (e.g. publish waits on a held
  `data_lock`) but every wait is bounded by the 3 s `DataLockTimeout`
  or resolves when the holder finishes — **no cycle exists**, so no
  unbounded deadlock is possible even in theory.

## Partial-operation assessment

Old code held `data_lock` across notify+event dispatch: a timeout
elsewhere could abort mid-loop leaving `client_processed.json`
unwritten → re-notification next fetch (benign). New phased design:

- Phase 1 persists skips (retracted/expired/rejected) immediately —
  strictly MORE durable than before (old code only wrote when ≥1
  broadcast applied).
- Phase 3 merge-writes dispatched ids with a fresh read — ids written
  by another process between phases are preserved (old code could not
  lose them either under the single hold, but the merge is safer).
- Crash between phase 2 and 3 → broadcasts re-notify next fetch —
  identical window to the old code (processed write was always last).

## Semantic delta (documented, intentional)

1. Skip-ids are now persisted even when zero broadcasts apply
   (previously the write was skipped entirely) — correct dedup
   behavior, no user-visible change.
2. `fetch_and_apply` now holds `broadcast_service._lock` for the whole
   call — serializes concurrent fetchers in-process (previously only
   the file write was serialized; two threads could double-dispatch).
   Improvement, not regression.

## Tests

- `test_broadcasts_clean` 3/3, `test_broadcast_drafts` 12/12,
  `test_broadcast_sync` 5/5, `test_owner_broadcast` 5/5,
  `test_notification_system` 8/8 — all PASS post-change.
- Combined 98-test regression run PASS (see REGRESSION_RESULTS).
