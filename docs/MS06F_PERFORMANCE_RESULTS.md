# MS-06f — Performance Results (Phase 5)

## Approved thresholds (owner-confirmed, binding)

| Metric | Threshold |
|---|---|
| Cold start | P50 < 5 s |
| Memory | < 1.5 GB |
| Crashes | 0 in acceptance tests |
| P95 + stability | measure and report |
| Architecture | native ARM64 vs x64-emulation measured separately |

## Measurement definitions (implemented in `msix_tier3_smoke.py`)

- **Cold start**: process spawn → first visible top-level window owned
  by the pid (`t_window_s`). N=10 sequential launches, each with a fresh
  synthetic `MARWANAOS_DATA_DIR`.
- **Desktop-ready proxy**: spawn → `boot-ok-<pid>.json` marker
  (`t_boot_marker_s`) — the app's own boot handshake.
- **Memory**: peak RSS of the main process sampled every ~0.5s during a
  12s dwell (`peak_rss_mb`). Children not separately accounted — noted
  limitation.
- **Time-to-interactive**: approximated by `t_window_s`; no finer
  UI-readiness signal exists without instrumentation.
- **Stability**: crash = no window within 90s; repeated start/stop =
  the 10-run loop plus the uninstall/reinstall cycle.

## Results

**PENDING CI EXECUTION.** No packaged performance numbers exist yet.
The harness emits `cold_start_window_p50_s/p95_s`,
`boot_marker_p50_s/p95_s`, `peak_rss_mb_max/p50`, `crashes`,
`channel_markers` into `msix-smoke-results.json` (uploaded as artifact).

Pass/fail logic in the harness: exit 0 iff crashes==0 AND
window-P50 < 5.0s AND peak-RSS-max < 1536 MB. A non-zero exit marks the
step warning, not failure, so evidence is always collected.

## Architecture honesty

- This pipeline measures **x64 native packaged** only.
- ARM64 packaged: NOT TESTED (no ARM64 runner path; x64-emulation is
  not equivalent and is not claimed).
- Prior ARM64-native UNPACKAGED runtime baselines (E04R series) remain
  valid context but do NOT satisfy this gate.
- x64-emulation packaged: NOT TESTED.

## Local unpackaged pre-verification (NOT G5 evidence)

`smoke-local2.json` — local PyInstaller onedir build, unpackaged,
unsigned, 3 runs, synthetic data dirs:

| Metric | Value |
|---|---|
| Window P50 / P95 | 3.83 s / 3.91 s |
| Boot-marker P50 / P95 | 16.06 s / 16.19 s |
| Peak RSS max / P50 | 347 MB / 346 MB |
| Crashes | 0 |
| Channel marker | `github` (correct for unpackaged) |
| Data isolation | all runs isolated, all boot markers present |

Interpretation: harness mechanics verified end-to-end (window
detection, marker detection, RSS sampling, kill, channel read). These
are **unpackaged dev-machine numbers** — Defender, OneDrive sync and
interactive-session differences mean CI packaged numbers will differ.
They do NOT satisfy G5 but de-risk the harness: window detection works,
marker timing works, thresholds are in a plausible range (window P50
3.8s is uncomfortably close to the 5s gate — packaged+CI may exceed it;
that would be a real finding, not a harness bug).
