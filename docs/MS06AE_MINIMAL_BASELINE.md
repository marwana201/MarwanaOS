# MS-06ae — Minimal Baseline Executable

## What was built

- `tools/minimal_baseline.py` — diagnostic-only app: plain `tkinter` window
  ("MarwanaOS Baseline", 320x120), writes the same
  `boot-ok-<pid>.json` marker contract under `MARWANAOS_DATA_DIR` so
  `tools/msix_tier3_smoke.py` measures it unchanged. No MarwanaOS imports.
- `MarwanaOS-Baseline.spec` — separate PyInstaller spec, same settings as
  production (`onedir`, `upx=False`, `console=False`), output
  `dist-baseline/MarwanaOS-Baseline/`. **Never** used for production or
  MSIX; `MarwanaOS.spec` is untouched.

## Local validation (dev machine, warm cache)

Built successfully (PyInstaller 6.22.3). Smoke harness, 3 runs:

| Metric | Baseline | Full app (CI runner) |
|---|---|---|
| Window P50 | **0.517 s** (P95 2.03 s — first-run cold outlier) | 8.837 s |
| Boot marker P50 | 1.02 s | 18.862 s |
| Peak RSS max | 49.8 MB | 239.9 MB |
| Crashes | 0 | 0 |

## Interpretation

- On this dev machine the PyInstaller+Python+Tk floor is ~0.5 s warm.
- On the shared CI runner the same baseline will be higher (cold FS +
  Defender) — that delta IS the packaging/runner overhead to subtract.
- If baseline-on-runner ≈ 2-4 s, then app-specific cost ≈ 5-7 s of the
  8.8 s — consistent with the `av`-dominated import census.
- If baseline-on-runner ≈ 7-8 s, the bottleneck is packaging/runner, not
  app code — which would redirect Phase B toward collection size/AV
  rather than lazy imports.

## Limitations

- Baseline uses `tkinter`, not `customtkinter` — it bounds the floor
  below the app's UI framework; the ctk+PIL share (~0.4 s venv) sits in
  the unexplained middle and can be bounded by a second variant if needed.
- Not yet run on the CI runner — requires either a workflow addition
  (not authorized) or a manual dispatch of a diagnostic workflow
  (needs owner approval). The exe is built and ready.
