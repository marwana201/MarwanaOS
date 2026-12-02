# Desktop 3.0 — Audit (condensed)

Date: 2026-11-27 · Full architecture detail in DESKTOP_3_ARCHITECTURE.md

## Pre-existing desktop capabilities (verified)

- Wallpaper pipeline: cached multi-mode scaling + baked greeting +
  entrance animation (`ui/desktop.py`).
- Taskbar: start ✦, search ⌕, window tabs (window_manager), 🔔 badge,
  clock/date, ⌂ show-desktop (added in 4.5).
- Start Menu 4.0: categories, search debounce, favorites/recents,
  footer quick-actions, context menu.
- Command Palette: actions + universal search + window-focus actions.
- Context menu (4.5): start/palette/personalization/notifications.
- Persistence: `core.config` atomic JSON; app data via `data_store`.

## Gaps Desktop 3.0 addressed

- Desktop had **zero user placeable elements** — now a real widget
  layer with layout persistence.
- No customization path — now edit mode + library + restore-default.
- Fraction-coordinate layout → resolution independent.

## Constraints honored

- CustomTkinter: no real transparency/blur → simulated glass
  (solid elevated surfaces + hairline borders + radius).
- One timer for all widget updates; debounced reflows.
- Layout JSON validated as untrusted input; no code loading.
