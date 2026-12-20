# MS-06d.1 — Performance Results

Measured on the development machine (Windows 11, Python 3.13),
uncontended `MARWANAOS_DATA_DIR` temp profile, 300–200 samples.

## Lock overhead (the only new cost)

| Metric | Value |
|---|---|
| Acquire + release, uncontended | **P50 = 0.38 ms, P95 = 0.74 ms, max = 2.0 ms** |
| Full small-file RMW under lock (JSON read + write) | P50 = 8.7 ms, P95 = 10.8 ms — dominated by disk I/O, not the lock |
| Contended wait behind a 250 ms hold | 203 ms — poll granularity ~50 ms, accurate |
| Timeout bound | 3000 ms default (`DataLockTimeout`) |

## Contention behavior

- In production the global single-instance mutex means at most ONE app
  instance performs these RMWs — cross-process contention is rare by
  design. The lock is defense-in-depth, so expected contention ≈ 0.
- Worst case for a UI-thread call (`save_config`): bounded 3 s stall,
  only if another process holds the lock that long. No migrated call
  site performs network or user interaction inside the lock
  (`fetch_and_apply_new_broadcasts` is the longest — signature
  verification + notification dispatch; still bounded, background path).

## What was NOT measured (honest scope)

- **G5 packaged thresholds (cold start P50 <5 s, memory <1.5 GB, 0
  crashes)** — require Tier-3 packaged runtime; still gated. This change
  adds ≤ ~1 ms to startup paths (`record_boot` once per boot,
  `save_config` on writes) — orders of magnitude below any threshold,
  but packaged validation remains NOT TESTED.
- No MSIX build/install performed (out of scope).
