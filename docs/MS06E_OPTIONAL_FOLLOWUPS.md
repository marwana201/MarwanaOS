# MS-06e — Optional Follow-ups Assessment (Workstream G)

READ-ONLY assessment of L8, L9, L10 from MS06D3_LIMITATIONS_REGISTER.

## L8 — `_fetch_and_apply_locked` naming/docstring

- **Problem**: name implies full `data_lock` coverage; only phases 1+3
  hold it. No docstring warns maintainers.
- **Priority**: LOW-MEDIUM — pure maintenance hazard; a future editor
  could "fix" the locking and reintroduce the inversion.
- **Effort**: ~5 min (rename to `_fetch_and_apply_phased` or add
  docstring).
- **Risk reduction**: prevents accidental reintroduction of MS06D1A F1.
- **Timing**: **BEFORE hard gates** — cheapest insurance; do it in the
  next code-touching phase (not worth a dedicated phase alone).

## L9 — Dedicated concurrent-fetcher test

- **Problem**: `self._lock` serialization verified by inspection only;
  no test fires two threads at `fetch_and_apply` simultaneously.
- **Priority**: LOW-MEDIUM — RLock semantics are solid, but a
  regression test locks in the guarantee.
- **Effort**: ~30-60 min (two threads, barrier-synced entry, assert
  single dispatch / no duplicates / no deadlock within timeout).
- **Risk reduction**: covers the one untested concurrency claim in
  the accepted d.2 design.
- **Timing**: **BEFORE Tier-3** (alongside other test hardening); not
  a hard-gate blocker.

## L10 — Centralized documentation index

- **Problem**: d.1/d.2/d.3 status scattered across 20+ docs; no single
  `MS06D_STATUS.md`.
- **Priority**: LOW — traceability cost only; MS06D3_LIMITATIONS_REGISTER
  already centralizes limitations.
- **Effort**: ~30 min (one index doc linking all MS-06d reports +
  status + gates).
- **Risk reduction**: onboarding/audit efficiency; prevents stale-doc
  drift.
- **Timing**: **AFTER hard gates** — documentation hygiene, not
  release-critical. Can ride along with the next doc phase.

## Summary recommendation

| Item | Priority | Effort | Before/After gates |
|---|---|---|---|
| L8 docstring/rename | MEDIUM | trivial | **Before** (next code phase) |
| L9 concurrency test | MEDIUM | small | **Before Tier-3** |
| L10 status index | LOW | small | **After** (any doc phase) |

None are hard-gate blockers. L8+L9 are worth folding into the first
code phase that runs anyway (e.g., when store config lands post-G1).
