# TASKBAR 8.0 — Native Translucent Surface Architecture

Feasibility investigation + prototype. Production taskbar (7.2 baseline)
is **unchanged**. Prototype: `tools/taskbar_8_0_proto.py` — standalone,
does not touch `ui/desktop.py`.

## 1. What was experimentally verified

Prototype run on this machine (Windows build **26300**, Win11 25H2,
125% DPI):

| Check | Result |
|---|---|
| `SetWindowCompositionAttribute` `ACCENT_ENABLE_ACRYLICBLURBEHIND` | **applied: True** (ctypes, no pywin32 needed) |
| `SetWindowRgn` rounded capsule via existing `apply_round_region()` | **applied** |
| `-transparentcolor` key on toplevel | window bg truly transparent; acrylic shows blurred desktop + ABGR tint |
| CTk widgets on top (labels/buttons) | render sharp, normal colors, clickable |
| Geometry | 200px margins, bottom-centered capsule — matches 7.2 spec |
| Click-through | `-transparentcolor` pixels pass clicks to windows below — glass gaps never steal app clicks; widget pixels receive clicks normally |
| Stacking | `overrideredirect` toplevel, `-topmost False` → apps above on overlap, taskbar exposed regions clickable |

Capture: `docs/taskbar_8_0_proto_full.png` (full screen),
`docs/taskbar_8_0_proto.png` (bottom crop). Pixel scan confirms a dark
tinted band at y≈1020–1065 with distinct widget-chip pixels — i.e. real
composited surface, not a flat fill.

**Honest caveat:** luminance alone can't prove blur radius; acrylic blur
is a DWM-composited effect verified by API success + the documented
behavior of `ACCENT_ENABLE_ACRYLICBLURBEHIND` (same mechanism Firefox/
Electron use for acrylic). Human visual check of the PNG recommended.

## 2. Architecture comparison

### A. Dedicated transparent taskbar toplevel (RECOMMENDED)

One `CTkToplevel`, `overrideredirect`, `-transparentcolor` bg,
acrylic accent policy, rounded region, existing taskbar widgets
re-parented inside.

- Transparency: **real** (~tunable via ABGR alpha)
- Blur: **real** DWM acrylic
- Sharp content: yes — widgets are normal CTk
- Clicks: transparent gaps click-through (spec-compliant); controls work
- Stacking: toplevel above desktop, below apps (`-topmost False`)
- Focus: `overrideredirect` windows don't take keyboard focus — good,
  taskbar shouldn't steal focus; clicks still reach widgets
- DPI/multi-monitor: geometry computed like `popup_window()` already does
- Complexity: **medium** — taskbar construction moves from frame-in-
  desktop to toplevel; needs reposition on resize/DPI/move events,
  cleanup on shutdown, panel-open coordination (panels anchor to it)

### B. Native composition on existing desktop window

Apply acrylic to the whole desktop toplevel.

- Rejected: blur applies to the entire window backdrop; the opaque
  wallpaper label covers the client area so nothing shows. Cannot be
  region-limited. Dead end (same finding as 7.2).

### C. Hybrid: custom-rendered glass bitmap + CTk controls

Render capsule+blur via layered window (`UpdateLayeredWindow`) and
float CTk controls above.

- Rejected for v1: layered windows bypass DWM blur (per-pixel alpha ≠
  backdrop blur), two surfaces must stay pixel-aligned under DPI/
  drag, double the input-routing complexity. Strictly worse than A
  which gets blur for free from DWM.

## 3. Tunable parameters (map to GradientColor ABGR + geometry)

| Param | Mechanism |
|---|---|
| Surface opacity (~70% transparent) | ABGR alpha byte in `GradientColor` |
| Tint color | ABGR color bytes (dark #1B2740 family) |
| Blur strength | acrylic is system-managed; `AccentFlags` border only — radius not directly tunable (limitation) |
| Edge/reflection | separate 1–2px CTk strips on top (7.1 rim) |
| Shadow | existing rim/shadow treatment or DWM drop shadow |

## 4. Risks

- `SetWindowCompositionAttribute` is **undocumented** — stable in
  practice since Win10 1803, used by major apps, but no API guarantee.
  Guard with try/except + fallback to 7.2 solid taskbar.
- Acrylic on some Win11 builds ignores custom tint (system tint) —
  verify on target machine; fallback keeps 7.2 look.
- `overrideredirect` toplevel: no native move/resize (fine — fixed
  position), must handle display change/DPI events manually.
- Panels (QS/Start/NC) currently anchor relative to taskbar widget —
  must re-anchor to the toplevel or keep working via screen coords
  (they're already toplevels with absolute geometry).
- Multi-monitor: taskbar must track the monitor containing the
  desktop window; `popup_window` positioning helpers already solve
  absolute placement.

## 5. Migration strategy (on approval)

1. Add `ui/taskbar_surface.py`: builds the acrylic toplevel, exposes
   the same widget tree contract the current `Desktop._build_taskbar`
   produces (start button, pins, running indicators, overflow, QS/NC
   buttons, clock, battery).
2. `Desktop` keeps a thin adapter: creates surface, re-parents existing
   section builders, forwards `_layout_taskbar` → toplevel geometry
   (200px margins preserved).
3. Re-position hooks: `<Configure>` on root, DPI change, monitor move.
4. Fallback flag in config (`taskbar_surface: "acrylic"|"solid"`).

## 6. Rollback

Config flag → instant revert to the untouched 7.2 in-window taskbar.
All 7.2 code stays in place; migration is additive.

## 7. Complexity estimate

~1 focused increment: surface module (~150 lines), desktop adapter
(~80), reposition/DPI handling (~60), tests for geometry + fallback.
No new dependencies (ctypes only). Medium risk, high visual payoff.

## Recommendation

**Architecture A.** It is the only option delivering *real* translucency
+ blur + sharp widgets + correct clicks/stacking simultaneously, it
reuses `popup_window`/`apply_round_region` infrastructure already proven
in this codebase, and it is fully reversible via config flag.

Awaiting approval before production migration.
