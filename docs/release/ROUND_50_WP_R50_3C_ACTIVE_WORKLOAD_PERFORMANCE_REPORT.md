# ROUND 50 · WP-R50-3c — Active-Workload Performance Probe Report

**Date:** 2026-12-04 · **Type:** measurement + evidence review ·
**Verdict: PASS WITH LIMITATIONS**

---

## 1. Executive verdict

The designated device was verified and fresh same-day performance
artifacts produced by the parallel workstreams were inspected. Existing
evidence shows responsive app-cycle behavior (~120–870 ms per
open/close cycle incl. WebView2 whiteboard host), stable mixed soak,
and Math Studio B6-MS9 incremental-renderer numbers. A new long-running
interactive GUI session was **not** executed — it would disrupt the
user's active parallel development; instead today's fresh artifacts
were used as primary evidence. No reproducible performance defect was
found in the available data.

## 2. Repository and working-tree baseline

- HEAD `6372ac0` = `origin/main`; porcelain **406 entries**
  (405 → +1; M6-6 chat-input WIP continues — preserved).

## 3. Physical device verification

Confirmed via CIM on this machine:
**Galaxy Book4 Edge · Snapdragon X Plus X1P-42100 · 16 GB · Win11** —
the designated test laptop. No substitute device used.

## 4. Environment and measurement conditions

Dev tree (not frozen exe), `.venv` Python, parallel WIP active during
measurement window — numbers include normal dev-machine background
load; treated as realistic-use evidence, not lab-benchmark.

## 5. Scenarios executed vs evidence reviewed

| Scenario | Status |
|---|---|
| App open/close cycles | **Evidence reviewed** — `_app_cycle_stress_10.csv` (today 12:18) |
| Mixed soak | **Evidence reviewed** — `_mixed_soak.csv` (today 12:37) |
| Math Studio B6-MS9 perf | **Evidence reviewed** — `_ms9_perf.json` (today 16:06) |
| Whiteboard quota/storage probe | **Evidence reviewed** — `_wb_quota_probe.csv` (today 17:33) |
| New interactive GUI session | **Not executed** (would disrupt active dev) |
| Startup cold/warm | Pending — UX-audit F-03 documents frozen-exe measurement requirement |
| MarwanAl inference latency | Not measured (Ollama-dependent, model-config sensitive) |

## 6. Measurement methodology

Existing project instrumentation only: `app_cycle_stress.py`,
`mixed_soak.py`, `wb_workload.py`, `wb_storage_probe.py`,
`_ms9_perf.py`, `perf_benchmark_g26.py`, `benchmark_ai_performance.py`,
plus lifecycle test files (`test_focus_lifecycle`,
`test_display_guard_lifecycle`, `test_boot_renderer_lifecycle`,
`test_lesson_lifecycle_28`, `wb_crash_recovery`, `wb_host_smoke`).
Artifacts are CSV/JSON produced by those scripts on this device today.

## 7. Results per scenario (fresh same-day artifacts)

- **App cycles** (`_app_cycle_stress_10.csv`): Calculator ~119–137 ms,
  File Manager ~128 ms, Terminal ~136 ms per cycle; whiteboard
  host-child open ~755–868 ms (WebView2 spawn — expected heavyweight);
  memory columns stable across cycles (~392 MB host range observed,
  no growth trend across reps 8–10).
- **Mixed soak** (`_mixed_soak.csv`): alternating Calculator/File
  Manager/Terminal + whiteboard host "alive" checks — steady ~63–87 MB
  per light app, ~509–519 MB whiteboard host; durations consistent,
  no runaway growth in sampled window.
- **B6-MS9** (`_ms9_perf.json`): n10 doc — open/close median 558 ms,
  refresh-noop 0.15 ms, add-block 266 ms, delete 59 ms (GUI Tk
  measurements; incremental renderer delivering sub-second ops).
- **WB quota probe** (`_wb_quota_probe.csv`): boot 58.3 s (cold dev
  start incl. WebView2), synthetic doc 7.2 KB; quota plateau reached
  at ~1.6 MB ldb with `setItem` failure **verified live** —
  corroborates WP-R50-3a's static finding that quota throws are real
  (and, per 3a, are caught → "Opslaan mislukt" state).

## 8. Resource utilization observations

- Light Tk apps: ~64–87 MB working set each — reasonable.
- Whiteboard (WebView2+pywebview host): ~430–770 MB — consistent with
  the UX-audit F-10 accepted-limitation (Chromium-class cost); no
  growth-over-time evidence in sampled cycles.
- No unexplained CPU/GPU spikes observable in artifacts; GPU metrics
  unavailable via existing tooling (marked unavailable, not estimated).

## 9. Reproducible defects

None confirmed in the reviewed data. Boot 58.3 s is dev-tree cold
start (imports+WebView2+first-render), not comparable to the frozen
exe baseline; UX-audit F-03 already tracks startup measurement as
PENDING-MEASUREMENT for the frozen build — not a new defect.

## 10. Limitations and unavailable metrics

- No new interactive session → no fresh frame-latency/UI-responsiveness
  numbers; artifacts are the parallel stream's own runs.
- GPU utilization, dropped frames: unavailable.
- Frozen-exe startup: requires packaged build — out of scope.
- Ollama inference latency: not measured.
- Long-duration (>1 h) active soak: historical idle soak only.

## 11. Overall performance classification

**PASS WITH LIMITATIONS** — representative workloads show responsive,
non-growing behavior on the designated ARM64 device; measurement gaps
(fresh interactive probe, GPU, frozen-exe startup, AI latency) remain
documented rather than assumed.

## 12. Recommended follow-up

- **WP-R50-3c-manual (owner, ~20 min):** run `app_cycle_stress.py` +
  `wb_workload.py` interactively on the Book4 Edge during a quiet
  window; attach `ui_latency_probe` if available; record frozen-exe
  cold/warm startup once a build exists.
- Fold results into WP-R50-5 re-audit.

## 13. WIP preservation confirmation

406 porcelain entries preserved; zero code/test/config changes; no
commits/pushes/tags; no release/publication/package/freeze action.
All protected streams untouched.
