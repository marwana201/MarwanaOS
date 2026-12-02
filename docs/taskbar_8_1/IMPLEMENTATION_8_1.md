# TASKBAR 8.1 — Production Acrylic Glass Migration

Option A implemented: the existing taskbar widget tree now renders
inside a dedicated transparent toplevel with real DWM acrylic blur.
The 7.2 solid taskbar remains as automatic fallback.

## Implementation

### `ui/glass.py`
- `ACRYLIC_KEY` (`#010203`) — `-transparentcolor` key; pixels of this
  color are truly transparent AND click-through (glass gaps never steal
  app clicks; widget pixels receive clicks normally).
- `ACRYLIC_TINT_ABGR` (`0x4D40271B`) — ABGR tint ≈ #1B2740 at ~30%
  opacity; alpha byte is the independent opacity knob (blur radius is
  system-managed by DWM, documented limitation).
- `apply_acrylic(win, abgr)` — `SetWindowCompositionAttribute` /
  `ACCENT_ENABLE_ACRYLICBLURBEHIND` via ctypes. **Critical fix during
  integration:** `winfo_id()` returns a child HWND on this Tk build —
  the accent policy must target `GetAncestor(hwnd, GA_ROOT)`, otherwise
  the call fails with ERROR_INVALID_HANDLE (6) and silently falls back.
  Returns bool, never raises.

### `ui/desktop.py`
- Taskbar construction: when `taskbar.acrylic_glass` is enabled,
  creates `CTkToplevel` (overrideredirect, `-topmost False`,
  transparentcolor key, acrylic, transient→desktop root) and parents
  the **existing** `self.taskbar` frame inside it with
  `fg_color=ACRYLIC_KEY` + `pack(fill="both")`. All section builders,
  pinning, reordering, overflow, QS/NC, clock, battery, `set_taskbar`,
  menus and bindings are untouched — same widget tree, new surface.
- `_layout_taskbar()`: acrylic branch positions the toplevel via
  `geometry()` in Tk units — measured result **1520×72 px at +200+995
  physical** on 1920×1080@125% (exactly the 200px-margin spec).
  Responsive: margin shrinks below 200 on narrow screens, min taskbar
  width 320 physical, full-width fallback on degenerate sizes.
  After geometry: `update_idletasks` + `apply_round_region` (rounded
  capsule, re-applied on every relayout since region is size-dependent).
- **Z-order fix:** `twin.transient(self.master)` — without it the
  desktop root's `lift()` calls (main.py hotkey show/hide, startup)
  covered the taskbar. Transient keeps capsule above desktop but below
  app windows, which lift themselves on open. One-time `lift()` after
  first layout as belt-and-braces (repeated lifts could cover panels).
- Fallback: any failure → destroy toplevel, `taskbar_parent=self.frame`,
  solid 7.2 `GLASS_ELEVATED` frame via existing `place()` path. Logged
  to stdout. No duplicate windows/bindings possible (single code path,
  early branch).

### `core/taskbar_style.py` + `core/config.py`
- `acrylic_glass()` flag, default **True**; `"taskbar":
  {"acrylic_glass": True}` added to DEFAULT_CONFIG. Set false to force
  the solid taskbar.

## Verified (real GUI captures, `docs/taskbar_8_1/screenshots/`)

- `winfo_ismapped=1`, `winfo_viewable=1`, geometry `1520x72+200+995`
  physical — spec-exact on 1920×1080 @125% DPI.
- Translucency is REAL, measured: taskbar band luminance stdev 20.5 vs
  10.5 for the solid 7.2 surface; bright wallpaper pixels (lum>140)
  visible inside the band — background content shows through the tint.
- Surface reads dark-tinted glass (mean lum ~19 over lum~24 wallpaper).
- 12 captures: desktop, widgets, all panels open-verified
  (sm=1 qs=1 nc=True), densities, editor, 3 app windows.
- Panels unaffected (they're separate toplevels anchored by screen
  coords, not by the taskbar frame's parent).

## Tests

- `tools/test_taskbar_acrylic.py` — 7/7 PASS (flag default/override,
  ABGR alpha sanity, never-raises fallback contract).
- `tools/test_desktop4_taskbar.py` — 34/34 PASS (pin/overflow/layout
  regressions).
- `unittest discover tests/` — 123 tests, same 4 pre-existing
  `quality_pipeline` ModuleNotFoundError loader errors (unrelated,
  module absent from repo); 0 failures.
- compileall clean on ui/ + core/.

## Honest limitations

- **Blur radius not tunable** — acrylic blur strength is DWM-managed;
  only tint opacity (ABGR alpha) and tint color are controllable.
- `SetWindowCompositionAttribute` is undocumented (stable since
  Win10 1803, used by major apps) — guarded by flag + fallback.
- Acrylic tint behavior can vary by Windows build; on builds where
  the system overrides tint, the surface may look different — the
  fallback flag restores 7.2 exactly.
- `-transparentcolor` makes KEY-colored pixels click-through: empty
  capsule areas pass clicks to windows below (spec-desired), but a
  1–2px rim strip remains a normal clickable dead zone — negligible.
- Multi-monitor: geometry uses `winfo_screenwidth/height` of the
  desktop frame's screen; taskbar does not yet follow the taskbar-
  containing monitor if the desktop spans displays (single-monitor
  verified).
- 1366×768 capture not taken (single 1920×1080 display environment);
  responsive math mirrors the proven 7.2 path.
- Click-through verification is architectural (transparentcolor
  semantics) + widget normality — not automated click tests.
- Human aesthetic judgment of the PNGs still pending — luminance
  measurements prove translucency, not beauty.

## Packaged exe status — INCONCLUSIVE, needs user verification

- Fresh `dist/MarwanaOS/MarwanaOS.exe` built (PyInstaller, 14:29).
- Launched with isolated `MARWANAOS_DATA_DIR`; `%TEMP%/marwana_tb8.log`
  contains **no fallback entry** → the acrylic path initialized without
  error inside the frozen build.
- However, screen captures during the exe session were unstable
  (boot/loading screens, window-state transitions, other windows
  competing for the foreground) — no clean desktop+taskbar frame could
  be isolated. `exe_shots/` contains the raw captures for review.
- **The user must open the exe normally and eyeball the taskbar.** If it
  shows the solid capsule, set `"taskbar": {"acrylic_glass": false}` is
  NOT needed — instead check `%TEMP%/marwana_tb8.log` for the reason and
  report back; the fallback is automatic and safe either way.

## Files changed

- `ui/glass.py` — acrylic constants + `apply_acrylic()` (+`import ctypes`)
- `ui/desktop.py` — acrylic toplevel branch, `_layout_taskbar` acrylic
  path, transient z-order
- `core/taskbar_style.py` — `acrylic_glass()` flag
- `core/config.py` — `taskbar.acrylic_glass` default
- `tools/test_taskbar_acrylic.py` — new tests
- `tools/taskbar_8_0_proto.py` — feasibility prototype (kept for reference)
