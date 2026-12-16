# Benchmark Results — diagnostic exe (current working tree)

Raw: `benchmark_diag_warm3.json`

| Run | pid | launch→marker | version |
|---|---|---|---|
| 1 | 2004 | **13.532s** | 1.0.0-beta.5 |
| 2 | 48944 | **11.464s** | 1.0.0-beta.5 |
| 3 | 48072 | **11.400s** | 1.0.0-beta.5 |

## Summary

- n=3 · median **11.464s** · min 11.400s · max 13.532s ·
  mean 12.132s
- Run 1 slower (first launch of the new exe — AV/on-access
  scan of fresh `_internal` likely; classic cold-ish effect
  on a brand-new binary). Runs 2–3 tight (11.4–11.5s).

## Comparison with 5.6 (stale beta.2.1)

| Metric | 5.6 (beta.2.1) | 5.7 (current tree) |
|---|---:|---:|
| Median | 14.158s | **11.464s** |
| Min | 12.040s | 11.400s |
| Max | 14.876s | 13.532s |
| Mean | 13.691s | 12.132s |

Delta median ≈ **−2.7s (~19% faster)**. Ranges overlap at the
edges but medians differ beyond run-3-vs-run-1 variance seen
within each set. Cannot attribute to specific commits
(dirty tree mixes beta.5 + user WIP); honest statement:
current source starts meaningfully faster warm than the
stale beta.2.1 build did, on identical methodology.
