# MS-06D2A — fetch_and_apply Transaction-Safety Audit

READ-ONLY. Highest-priority audit. Verified
`core/broadcast_service.py:428-528` line-by-line + all callers.

## Verdict: **PASS WITH LIMITATIONS**

## Phase-by-phase verification

### Phase 1 — locked read + validation (`:442-486`)

- `data_lock` acquired BEFORE any read ✓
- `get_published_broadcasts()` re-acquires `self._lock` — re-entrant
  (fetch holds it since `:437`) → never blocks ✓
- `processed_ids` snapshot + skip/pending classification consistent
  within the single lock hold — no interleaving possible ✓
- Skip-write (`:482-486`): re-reads `stored` under the SAME lock hold
  and merges `stored |= skips` — cannot drop concurrent ids (impossible
  anyway inside the hold; merge is belt-and-braces) ✓
- Signature verification (`broadcast_keys.verify_message`) inside the
  lock — reads trusted-keys file; bounded, same as before ✓

### Phase 2 — dispatch without OS lock (`:490-516`)

- `self._lock` still held → in-process fetchers serialized ✓
- `data_lock` NOT held → `notify → _save_history → data_lock` is a
  fresh acquisition, consistent with canonical order ✓
- `applied_ids` appended only AFTER `notify` returns → a raising
  `notify` aborts the loop; already-notified ids are NOT in
  `applied_ids`... wait — they ARE appended per iteration, but phase 3
  only runs if the loop completes. An exception mid-loop → phase 3
  skipped → NOTHING marked → next fetch re-notifies all pending.
  **Identical to old behavior** (old code also wrote processed only at
  the end) ✓

### Phase 3 — locked merge-write (`:521-526`)

- Fresh `data_lock` + fresh `read_json` + `stored.update(applied_ids)`
  → ids written by another process between phases are PRESERVED ✓
  (strictly safer than a blind overwrite)

## State-change-between-validation-and-merge-write (key question)

| Scenario | Old (single hold) | New (3-phase) | Assessment |
|---|---|---|---|
| Another process marks a pending id processed between phases | impossible (lock held) | phase-3 merge preserves their id; we still notify → possible duplicate notification | **Tolerated** — requires a second MarwanaOS process, which the N7 mutex makes impossible in production |
| Broadcast retracted between phase 1 and dispatch | impossible | we still notify once + mark processed | Same — mutex-gated; window = dispatch duration |
| `notify` raises mid-loop | abort, nothing marked, next fetch re-notifies all | identical | Equivalent |
| Crash mid-phase-2 | notified-but-unmarked → re-notify next boot | identical | Equivalent |
| Crash after phase-3 | all marked → no re-notify | identical | Equivalent |
| Two in-process fetchers | serialized by data_lock only | serialized by `self._lock` for the WHOLE call — **stronger** | Improvement |

## Duplicate-processing analysis

- In-process: `self._lock` held for the entire call → impossible ✓
- Cross-process: two processes could both pass phase 1 before either
  reaches phase 3 → both dispatch → duplicate notifications. The OLD
  code prevented this via the single `data_lock` hold. **This is a
  real semantic delta** — but it requires two concurrent
  `fetch_and_apply` callers in different processes, which the global
  `MarwanaOS_SingleInstance` mutex (N7, unchanged) makes impossible
  for all canonical entry points. Dev entrypoints don't call this
  function (verified: no callers in `apps/`). Classified
  **PASS WITH LIMITATIONS** — relies on the approved mutex contract,
  which is the documented architecture.

## Lock release on every exit path

- Phase 1/3 `with data_lock():` — context manager, `finally` release ✓
- `self._lock` `with` at `:437` — released on exception ✓
- `DataLockTimeout` in any phase → propagates, locks released, caller
  (`sync_cycle`/`main.py`) wraps in try/except ✓

## Starvation / new behavior

- `self._lock` is now held during notification dispatch (previously
  only during file ops). `notify` is in-memory + one atomic write +
  synchronous listener — bounded, typically <10 ms. `publish_broadcast`
  et al. wait on `self._lock` during that window — acceptable,
  documented.
- `_fetch_and_apply_locked` name is now slightly misleading (it does
  NOT hold the OS lock throughout) — cosmetic only.

## Canonical lock order — re-verified against actual code

`broadcast._lock > notification._lock > data_lock`:

- fetch: `B._lock → D` (phases 1,3); `B._lock → N._lock → D` (phase 2)
- publish/retract/drafts: `B._lock → D`
- notify/dismiss/mark_*: `N._lock → D`
- pull_remote: `sync._lock → D`
- save_config: `_cache_lock → D`
- install_history: `D` only

No `D → service._lock` BLOCKING edge remains (the only such edge,
`get_published_broadcasts` in phase 1, is re-entrant on the already-held
`B._lock`). No `N._lock → B._lock` path exists. **Acyclic — confirmed.**

## Blocking findings: NONE.

Limitations (non-blocking): cross-process duplicate tolerance relies
on the mutex; retract-during-dispatch window; `self._lock` held during
dispatch.
