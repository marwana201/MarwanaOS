# Benchmark Methodology (5.7)

Identical contract to 5.6 — same harness
(`tools/startup_benchmark.py`), same milestone:

- Start: `Popen()` wall-clock t0.
- End: `boot-ok-<pid>.json` `timestamp` (first `<Map>` after
  `start_desktop`; Tk loop live + root mapped).
- Warm cache, n=3, ~2s cool-down, settle 5s, own-pid-only
  termination, mutex guard.

Command:

```
python tools/startup_benchmark.py \
  --exe "dist-diag57\MarwanaOS\MarwanaOS.exe" \
  --runs 3 --settle 5 --out benchmark_diag_warm3.json
```

Note: `--out` failed on first attempt because the docs dir did
not yet exist (harness doesn't create parents) — stdout JSON
was captured verbatim into `benchmark_diag_warm3.json`.
Harness limitation noted, not a measurement defect.

Milestone caveat (unchanged): first `<Map>` proves event loop
+ mapped root — the established contract, not proof every
widget is interactive.
