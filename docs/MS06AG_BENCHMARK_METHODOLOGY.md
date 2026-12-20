# MS-06ag — Benchmark Methodology

Workflow: `.github/workflows/msix-bench.yml` (workflow_dispatch only,
`contents: read`, `windows-latest` — same image family as `msix-ci.yml`).

## Targets (same commit, same runner)

- **Baseline**: `MarwanaOS-Baseline.spec` → `dist/MarwanaOS-Baseline/` —
  plain tkinter window + boot-marker contract, zero MarwanaOS imports.
- **Full app**: `MarwanaOS.spec` → `dist/MarwanaOS/` — production onedir
  build WITH MS-06af lazy-av and MS-06ae tracing. No MSIX, no signing —
  measures unpackaged `dist/` executables (package activation excluded,
  same as the smoke harness design).

## Protocol

Per executable: **2 warmup runs (discarded) + 10 measured runs**, sequential,
no overlap. Harness: `tools/msix_tier3_smoke.py` (window P50/P95, boot
marker, peak RSS, crashes; isolated `MARWANAOS_DATA_DIR` per run).

App runs carry `MARWANAOS_STARTUP_TRACE=1` +
`MARWANAOS_STARTUP_TRACE_FILE=bench-trace.jsonl` (measured) /
`bench-trace-warmup.jsonl` (warmup) — per-pid JSONL phase marks.

## Cold-start definition

GitHub-hosted runners cannot guarantee a cold filesystem cache: the job
image, checkout and builds warm the FS before measurement. "Cold" here =
first launch of each measured sequence after build completion; warmup
runs are reported separately and excluded from statistics, per protocol.
True cold-cache comparison requires on-device measurement (MS-06ad plan).

## Evidence

Artifact `msix-bench-evidence`: `bench-*.json` (raw per-run samples +
summary), `bench-trace*.jsonl` (phase marks), `runner-info.*`,
`exe-sizes.txt`, `trace-summary.txt`. Cleanup step (`if: always()`)
removes `dist/`, `build*/`, all `bench-*` temp dirs and trace files and
verifies zero residue.

## Comparison anchors (MS-06ac, installed MSIX, pre-O1)

Window P50 8.837 s / P95 9.408 s · marker P50 18.862 s · RSS max 239.9 MB ·
0 crashes. Caveat: MS-06ac ran the **signed installed MSIX**; this bench
runs **unpackaged dist exes** — package activation is excluded in both,
but installer-placed files vs build-tree files may differ in AV/FS
posture. Results are compared as directional evidence, not identical
conditions.
