# Instrumentation

## What was used (existing, zero changes)

`core/boot_marker.py::write_boot_marker` — already fires on
first `<Map>` after `start_desktop`; payload has
`timestamp`/`version`/`pid`. Perfect external milestone probe.

## Harness (new, benchmark-only)

`tools/startup_benchmark.py`:
- `app_running()` — tasklist guard; refuses if MarwanaOS.exe
  already exists (mutex safety, no competing instance).
- `snapshot_markers`/`read_marker` — new-or-changed
  `boot-ok-*.json` detection @50ms poll.
- `single_run` — Popen → measure → settle → `taskkill /T /F`
  ONLY the spawned pid tree.
- `summarize` — n/median/min/max/mean.
- `--allow-running` escape hatch documented but unused.

No production-code changes were needed. No opt-in env
instrumentation was added: the frozen exe cannot contain new
code anyway (stale build), and external milestone measurement
answered F-03's question. If per-milestone M1–M4 breakdown is
wanted on a FUTURE build, add a tiny `MARWANAOS_STARTUP_TRACE`
env-gated JSONL tracer in main.py — deferred, not implemented
(spec: only if necessary; external measurement sufficed).
