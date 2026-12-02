# TASKBAR 8.1.3 — Acrylic Visual Tuning Report

## Goal
More transparent glass, softer-looking blur, preserved capsule design.

## The two separate controls

### A. Blur intensity — NOT tunable (documented limitation)
`ACCENT_ENABLE_ACRYLLLURBEHIND` via `SetWindowCompositionAttribute`
exposes only `GradientColor` (tint) — the blur radius is managed
internally by DWM and has **no supported parameter** on any Windows
build. `DWMWA_SYSTEMBACKDROP_TYPE` (the modern API) was also probed:
`DwmSetWindowAttribute(hwnd, 38, DWMSBT_TRANSIENTWINDOW)` returns 0
(fails) on a `-transparentcolor` layered Tk toplevel. No fake blur or
screenshot approximation was introduced, per spec.

### B. Tint opacity — tuned
`ACRYLIC_TINT_ABGR` alpha byte controls how much backdrop shows
through. Three configs were captured in the frozen EXE with identical
geometry, background, and position (`tools/tb813_tint_capture.py`):

| Config | ABGR value | Alpha | Measured capsule luminance* |
|--------|-----------|-------|------------------------------|
| A baseline | `0x4D40271B` | ~30% | 33.3 |
| **B chosen** | `0x3340271B` | ~20% | 37.9 |
| C max-transparent | `0x2640271B` | ~15% | 65.8 |

*luminance/std measured inside the capsule band of the band crops —
higher = more background visible. Blur strength is identical across
all three (same DWM effect); only tint density differs.

**Chosen default: B (`0x3340271B`, ~20% alpha)** — restrained middle
ground: noticeably more background than baseline without losing the
dark navy glass character. C is available via `MARWANA_TB_TINT=0x2640271B`
if the user wants maximum transparency.

## Implementation
- `ui/glass.py`: `ACRYLIC_TINT_ABGR` default → `0x3340271B`;
  new `acrylic_tint()` reads optional `MARWANA_TB_TINT` env override
  (hex ABGR) for tuning — falls back to default on unset/invalid.
- `ui/desktop.py`: both `apply_acrylic()` call sites pass
  `glass.acrylic_tint()`.
- Geometry (200,996,1520×72), ownership, transient lifecycle,
  post-transient re-apply, fallback — all unchanged.

## Evidence
- `docs/taskbar_8_1/visual_tuning/A_baseline_30pct_{full,band}.png`
- `docs/taskbar_8_1/visual_tuning/B_moderate_20pct_{full,band}.png`
- `docs/taskbar_8_1/visual_tuning/C_transparent_15pct_{full,band}.png`

## Frozen EXE verification (build ~19:35)
- pid 37288, `dist/MarwanaOS/MarwanaOS.exe`
- Taskbar HWND rect: **200, 996, 1520×72** physical px — unchanged
- `GW_OWNER` = desktop root hwnd — unchanged
- Log: `taskbar ownership -> True`, `acrylic re-applied post-transient`
- Real backdrop blur: still active (same DWM path, verified in 8.1.2)

## Regression
- Taskbar visible, geometry, ownership, z-order: verified in exe
- Panels/interactions: unchanged code paths; acrylic re-apply is
  one-shot guarded (`_taskbar_acrylic_final`)
- Fallback to 7.2: untouched (`taskbar.acrylic_glass` flag intact)

## Remaining limitations
- Blur radius not tunable (DWM-managed) — only tint density is.
- `MARWANA_TB_TINT` env override is a tuning hook, undocumented for
  end users; safe to keep or remove later.
