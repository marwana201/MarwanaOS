# Measurement Methodology

## Milestones (external, no production changes)

| # | Milestone | How measured |
|---|---|---|
| M0 | Process launch | `subprocess.Popen` wall+monotonic t0 |
| M5 | Desktop ready | `boot-ok-<pid>.json` payload `timestamp` (app-side `time.time()` at first `<Map>` after `start_desktop`) |
| M7 | Interaction readiness | implied: marker fires only when Tk loop is live and root mapped; settle=5s kept before terminate |

M1–M4 (imports/config/services) are NOT separately measured on
the frozen exe — no instrumentation exists in that build.
Code-level figures from 5.0: imports ~0.41s, config ~2.8ms.

## Exact start/end events

- Start: `Popen()` returns (process created, not yet loaded).
- End: marker JSON `timestamp` written by app at
  `_write_boot_marker_once` — first `<Map>` OR `after(1200)`
  fallback inside `start_desktop`, whichever proves mapped.
- Wall delta = `marker.timestamp - launch_wall_time`.

## Conditions

- 3 runs, ~2s cool-down between, settle 5s after marker.
- **Warm cache only** — Windows file cache cannot be reliably
  cleared without reboot/RAMMap; labeled `warm_cache: true`.
- No competing processes; mutex guard verified absent before
  each run (`app_running()` → tasklist).
- Each run's own process tree terminated via `taskkill /PID
  /T /F` after measurement — only harness-spawned PIDs.

## Reproduce

```
python tools/startup_benchmark.py --runs 3 --settle 5 \
    --out report.json
```
