# TASKBAR 7.2 — Floating Wide Glass Taskbar

## Implemented

### 1. Horizontal positioning — DONE, measured

`ui/desktop.py::_layout_taskbar()` now computes a **200 physical-pixel**
margin per side on wide displays:

- `margin_px = min(200, max(24, (w - 320) // 2))` — 200px at ≥1720px
  wide, shrinking responsively on narrow screens, hard floor 24px,
  full-width fallback on degenerate sizes (unchanged).
- `place(x=)` is multiplied by CTk widget scaling, so the physical
  margin is divided by `_get_widget_scaling()` (160 logical px at
  125% DPI). `winfo_width()` is physical — no DPI bug.
- Taskbar height and vertical placement (`_TB_MARGIN` above bottom)
  unchanged.

**Measured in `02_desktop_widgets.png` (1920×1080 @125%):**
taskbar surface spans x≈200 → x≈1720 → **1520px wide, 200px margin
each side, centered** — matches the spec example exactly.

### 2. Window stacking — verified architecturally correct

The taskbar is a `CTkFrame` **inside the desktop toplevel**, not a
separate window. Consequences:

- Desktop + wallpaper = desktop toplevel client area.
- Taskbar renders within it → always above wallpaper, never above apps.
- Every application window is a separate `CTkToplevel` → native z-order
  places it above the desktop window whenever they overlap.
- `popup_window()` (QS/Start/NC/Overview) explicitly sets
  `attributes("-topmost", False)`; nothing in the codebase sets
  topmost on taskbar or panels.
- No click interception possible: overlapping app windows simply cover
  the taskbar region; exposed regions remain normal CTk widgets.

Minimize/restore/maximize/focus switching goes through the existing
Window Manager — untouched. No global click-through added.

**Status: no code change needed — requirement already satisfied by
construction. Verified by architecture review; runtime overlap shot
`10_app_calculator.png` shows app windows compositing over the desktop.**

### 3–4. Translucency ~70% + backdrop blur — honest limitation

Investigated all technically available paths:

| Approach | Verdict |
|---|---|
| `wm attributes -alpha` | Uniform alpha — fades icons/text too. Rejected (spec requires sharp content). |
| `-transparentcolor` | Binary color-key AND click-through — taskbar would be unusable. Rejected. |
| Per-pixel alpha (`UpdateLayeredWindow`) | Requires manual bitmap rendering; cannot host CTk child widgets. Not feasible without replacing the renderer. |
| DWM acrylic/blur (`SetWindowCompositionAttribute`, `DWMWA_SYSTEMBACKDROP_TYPE`) | Applies per top-level window and only where the window does not paint; Tk always paints an opaque client background → blur stays hidden. Dead end for in-window surfaces. |
| PNG-alpha `CTkImage` surface | Tk composites image alpha against the window's own background, not the screen behind → no real see-through on Windows. |

**Conclusion: genuine translucency + backdrop blur is NOT achievable
for a container holding opaque CTk widgets in the current architecture.**
The taskbar would need to become a dedicated compositor-managed surface
(custom-rendered or a layered window), which is a renderer-level change,
not a styling change.

**Best stable approximation shipped:** the 7.1 layered-glass treatment —
elevated surface `#243452`, two-tone rim, soft separation — already reads
as a floating tinted-glass capsule. This is a *simulated* glass, not
translucency; it is not claimed as real blur anywhere.

### 5. Glass surface details

Inherited from 7.1: rounded capsule (radius via `glass_frame`),
top highlight + bottom dark rim strips, elevated tint, existing hover/
active states, pin/overflow/clock/battery untouched.

## Files changed

- `ui/desktop.py` — `_layout_taskbar()` margin math only.

## Evidence

- `docs/taskbar_7_2/screenshots/` — 12 real captures @1920×1080, 125%:
  desktop, widgets, all panels open-verified (sm=1 qs=1 nc=True),
  taskbar densities, editor, 3 app windows.
- Margin measurement: pixel scan of `02_desktop_widgets.png`.

## Tests

- `python -m compileall ui/desktop.py` clean.
- `unittest discover`: 123 tests, 4 errors — all pre-existing
  `ModuleNotFoundError: quality_pipeline` loader errors unrelated to
  this change (module absent from repo); zero test failures.

## Not verified / remaining gaps

- 1366×768 and other DPI captures not taken (single-display env).
- True 70% translucency + blur: blocked by CTk renderer limits — would
  require a dedicated transparent toplevel taskbar with custom surface
  rendering; flagged as a separate architectural increment.
- Human aesthetic review of captures still pending.
