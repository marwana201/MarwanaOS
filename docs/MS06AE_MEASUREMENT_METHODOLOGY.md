# MS-06ae — Performance Measurement Methodology

## Metrics (unchanged definitions)

- **Window P50/P95**: `Popen → first visible top-level window with title`,
  via `tools/msix_tier3_smoke.py` (EnumWindows, 250 ms poll). Process-to-
  window; excludes MSIX activation (package already installed).
- **Boot-marker P50/P95**: `Popen → boot-ok-<pid>.json` in isolated
  `MARWANAOS_DATA_DIR`. Desktop-ready proxy; includes the fixed ~10.5 s
  boot animation — NOT comparable to the window gate.
- **Peak RSS**: psutil sampling during 12 s dwell.
- **Crashes**: process exit before window/marker.
- **Startup trace** (new): JSONL phase marks via
  `MARWANAOS_STARTUP_TRACE=1` + `MARWANAOS_STARTUP_TRACE_FILE=<path>` —
  decomposes window time into python_entry→imports_done→mutex→construct→
  window_shown.

## Conditions

- **Cold vs warm**: define cold = first launch after runner job start /
  post-reboot on device; warm = subsequent launches (FS cache hot). Report
  both separately; the 5 s criterion applies to the standard harness
  (10 back-to-back launches = mostly warm-ish, first run coldest).
- **Sample size**: current N=10 per run; recommend N≥30 for acceptance
  decisions (P95 stability). Baseline control: same N.
- **Repeatability**: same runner image (`windows-2025-vs2026`), same
  workflow, same SHA; interleave app/baseline launches to share cache
  conditions.

## Runner vs device caveats

- GitHub-hosted runner: shared vCPU, VM storage, Defender active, no
  exclusions. Numbers are runner-specific.
- Galaxy Book4 Edge (ARM64): separate gate; never extrapolate x64 runner
  results. On-device: cold (post-reboot) and warm interleaved, ≥30 runs,
  optional xperf/ETW trace if >5 s persists.

## Acceptance criteria (unchanged)

- Window P50 < 5.0 s · Peak RSS < 1536 MB · 0 crashes.
- Additionally reported: P95, boot-marker times, launch stability.
- Threshold is NOT lowered to fit runner results.

## Decomposition formula (once trace + baseline land)

```
8.837 s total
 = baseline_window (bootloader+python+tk floor on same runner)
 + (imports_done - python_entry)         [app import block, traced]
 + (window_shown - imports_done)         [mutex/config/CTk/boot-screen init, traced]
 + measurement quantization (~0-0.25 s)
```

Residual unattributed = bootloader internals before `python_entry`
(captured only via baseline comparison).
