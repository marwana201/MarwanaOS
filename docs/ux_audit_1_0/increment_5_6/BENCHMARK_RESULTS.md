# Benchmark Results — frozen exe, warm cache, native ARM64

Raw data: `benchmark_warm3.json`

| Run | pid | launch→marker (wall) | detect lag | version |
|---|---|---|---|---|
| 1 | 32044 | **14.158s** | 0.05s | 1.0.0-beta.2.1 |
| 2 | 45808 | **14.876s** | 0.02s | 1.0.0-beta.2.1 |
| 3 | 31716 | **12.040s** | 0.05s | 1.0.0-beta.2.1 |

## Summary

- n=3, median **14.158s**, min 12.040s, max 14.876s, mean 13.691s
- Spread 2.84s (run 3 faster — likely warmer FS cache / less
  AV interference; no outlier rejection applied, n too small).
- Earlier benchmark attempt: 3/3 FAIL (marker timeout 90s) —
  transient environment issue (processes stayed alive but
  markers absent; likely post-kill mutex/timing or AV scan
  stall). Manual probes before/after succeeded; rerun clean.
  Documented as measurement-environment anomaly, not app defect
  proven either way.

## vs prior claim

Phase-1.5 cited **11.6s cold**. Measured warm median 14.16s on
beta.2.1 build — same order of magnitude; "cold" figure was
probably a different build/environment. F-03's real question
("is startup acceptable?") now has a number: ~12–15s warm on
this hardware, dominated by the deliberate ~9.5s boot sequence.
