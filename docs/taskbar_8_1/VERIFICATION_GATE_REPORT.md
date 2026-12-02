# TASKBAR 8.1 — VERIFICATION GATE REPORT

Verdict: **FAIL — geometry defect in the frozen EXE** (root cause
identified). Blur/translucency: partially evidenced, not conclusively
proven. No production code was changed during this gate.

## Environment

- EXE: `dist\MarwanaOS\MarwanaOS.exe`, built Nov 29 14:29 (newest build,
  contains all 8.1 code). PID 49372 during tests, isolated profile
  `C:/tmp/mw_verify_profile` — user config untouched.
- No competing MarwanaOS instances during captures.
- Verification tooling (not production): `tools/verify_tb81.py`,
  `tools/tb81_blur_test.py`.

## Test A — Acrylic rendering: PARTIAL / INCONCLUSIVE

- Acrylic toplevel **exists and is visible** in the exe: HWND
  `0x1581384`, `IsWindowVisible=1`, style `0x56000008` (popup).
- `%TEMP%/marwana_tb8.log` — **empty/absent** → the fallback branch was
  never taken → `apply_acrylic()` returned True inside the frozen build
  (API call accepted on the GA_ROOT hwnd).
- `applied=True` proves API acceptance only — see Test B.
- NOTE: `GetAncestor(GA_ROOT)` fix IS in this build (14:29 > fix time).

## Test B — Real backdrop blur: INCONCLUSIVE

- Controlled test window (`tools/tb81_blur_test.py`, high-contrast
  text + red/blue fields) was parked behind the taskbar via
  `SetWindowPos(insertAfter=taskbar)` — z-order desktop < test < taskbar
  achieved.
- The taskbar band shows **high luminance variance** (stdev ≈ 23, mean
  ≈ 24 over the dark wallpaper) with bright content pixels visible
  inside the band — consistent with real translucency, NOT a flat fill.
- However, reliably distinguishing DWM blur from plain alpha-blend was
  not achieved: the test window's sharp edges could not be measured
  cleanly through the broken taskbar geometry (see Test C), and tk/Win32
  coordinate spaces complicated placement. **Blur is plausible but NOT
  proven.** Per instructions: reported as unconfirmed.

## Test C — Geometry & z-order: **FAIL**

Measured via DPI-aware `GetWindowRect` (true physical pixels):

| Spec | Expected | Actual (exe) |
|---|---|---|
| Width | 1520 px | **2000 px** |
| Left margin | 200 px | **160 px** |
| Vertical | bottom capsule | y=1012, h=72 (partially plausible) |
| Centered | yes | **no — extends ~240px past right screen edge** |

**Root cause (identified, NOT fixed per scope):** the exe calls
`enable_per_monitor_dpi_awareness()` (`main.py:24`), so
`winfo_screenwidth/height` report **physical** pixels (1920×1080)
while `_get_widget_scaling()` still returns 1.25 and `geometry()`
units differ from the source-run environment. `_layout_taskbar()`'s
acrylic branch mixes these spaces → `w = 1920 − 2·160 = 1600` logical
→ rendered 2000 physical px wide. In `aurora_capture` source runs the
process is NOT DPI-aware (screen reported 1536×864 logical) so the same
code produced correct 1520px geometry — **the bug only manifests in the
real exe**, which is exactly what this gate exists to catch.

- Z-order: taskbar toplevel is above the desktop (transient mechanism
  present); app-window stacking could not be fully exercised due to the
  geometry defect.
- `root.lift()` coverage: transient fix is in the build; not
  independently re-verified.

## Test D — Existing interactions: NOT TESTED

Panel opening (Start/QS/NC/Overview), pinning, clicks — not exercised;
verification time was consumed isolating the geometry defect, which
blocks meaningful interaction testing (taskbar is partially
off-screen).

## Answers to the gate questions

1. Does DWM Acrylic visibly work in the frozen EXE? **INCONCLUSIVE** —
   API accepted, translucency-consistent pixels observed, blur unproven.
2. Real backdrop-blur shown, or only transparency? **Only
   translucency-consistent evidence; blur unconfirmed.**
3. Live blur on changing background? **NOT PROVEN.**
4. Sharp taskbar content? **NOT VERIFIED** (content pixels sparse in
   captures; geometry defect interferes).
5. Z-order & mouse interactions correct? **FAIL on geometry**; z-order
   mechanism present but unverified end-to-end.
6. All existing panels work? **NOT TESTED.**
7. Visual quality sufficient to accept 8.1? **NO.**

## Evidence

- `verification/01_exe_desktop.png` — exe desktop (taskbar partially
  off-screen right)
- `verification/02_taskbar_actual.png` — taskbar band close-up
- `verification/02_acrylic_text_background.png` — blur-test attempt
- Window enumeration logs inline above (HWND rects, DPI-aware)

## Remaining verification points for the next increment

1. **Fix `_layout_taskbar` acrylic branch for DPI-aware processes** —
   use `primary_monitor_geometry()`/physical-px math consistently
   (the 7.2 `place()` path already handles this correctly via
   `_get_widget_scaling`; the toplevel `geometry()` path does not).
2. Re-run this gate after the fix: blur proof, panel interactions,
   1366×768, app-overlap z-order.
3. Consider whether `winfo_screenwidth` should be replaced by
   `primary_monitor_geometry()` everywhere in the acrylic path.
