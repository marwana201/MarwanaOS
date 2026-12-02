# GLASS SURFACES 6.0 — Stage A Audit

## CTk rendering reality (verified, not assumed)

- **No backdrop blur.** CTk frames are solid-color tk widgets; there is
  no API for translucent surfaces over the wallpaper.
- **No per-side borders.** `border_color` applies to all four sides;
  a "top highlight" must be a separate 1px child frame.
- **No real shadows.** Elevation must be faked via tonal layering.
- **HiDPI:** `place()`/ctor dimensions are multiplied by widget
  scaling (fixed in Increment 6) — all glass geometry must respect it.
- **Accent was import-frozen.** `ACCENT`/`ACCENT_SOFT` constants are
  read once at import; Personalization changes never reached chrome.

## Chosen rendering approach (honest glass)

Layered surface treatment, no blur pretense:

1. **Surface hierarchy** — three levels with distinct tones:
   `GLASS_BASE` (PANEL #111B28) for widgets,
   `GLASS_ELEVATED` (BG_ALT #0D1520) for floating panels/taskbar —
   wait, elevated is DARKER than base; panels read as deeper surfaces.
   Verified in pixels: QS panel = 70k px of #0D1520 vs widget #111B28.
2. **Edge definition** — `GLASS_EDGE` hairline border on every surface.
3. **Top reflection** — `GLASS_HIGHLIGHT` (#22334D) 1px strip packed at
   the top of `glass_frame()` surfaces (the only reliable "glass" cue
   CTk allows).
4. **Live accent** — `glass.current_accent()` / `accent_soft()` read
   `core.config.accent_color()` at call time; panels are lazy-built so
   they pick up Personalization changes on next open.

## Files

- NEW `ui/glass.py` — tokens + `glass_frame()` primitive + live accent.
- Applied: `ui/desktop_widgets.py` (WidgetFrame → GLASS_BASE/r18/edge),
  `ui/desktop.py` (taskbar → GLASS_ELEVATED/r18/edge),
  `ui/quick_settings.py`, `ui/start_menu.py`,
  `ui/window_overview.py` (→ `glass_frame(level="elevated")`),
  `ui/notification_center.py` (panel → elevated/edge/r18).

## Latent bugs found via app-window capture

- `apps/calculator.py`, `apps/classroom_timer.py` used `PANEL_ACTIVE`
  without importing it → NameError on launch. Fixed.
- `tools/aurora_capture.py`: `ImageGrab.grab()` returned different
  monitor sizes mid-run → panel shots landed on black regions;
  window could be parked at (-32000,-32000). Added cached scale,
  deiconify guard, black-frame skip, and `grab_win()` for app toplevels.
