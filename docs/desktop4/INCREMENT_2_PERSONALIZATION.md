# Increment 2 — Personalization 2.0 (implemented slice)

## New module: core/taskbar_style.py
Single config reader for the ``taskbar`` section — desktop, window-manager
tab renderer and Quick Settings share one model. All values fall back to
balanced defaults on missing/invalid/corrupt data.

Config keys (all real, all live-applied):
- ``taskbar.density``: compact|balanced|spacious → taskbar height
  (48/58/68), button height (32/38/44), vertical padding (8/11/13).
  Applied to: taskbar frame, 5 tray buttons, pin buttons, AND window tabs
  (update_taskbar reads same metrics).
- ``taskbar.clock_24h``: bool → "%H:%M" vs "%I:%M %p" in _tick_clock.
- ``taskbar.show_date``: bool → date_label pack/forget.
- ``taskbar.show_battery``: bool → battery_label + _tick_battery guard.

## Write path (single authority)
`Desktop.set_taskbar_option(key, value)` → save_config + apply_taskbar_style.
Quick Settings delegates to it — no bypass writes.

## Live apply
`apply_taskbar_style()` reconfigures heights, re-renders pins, calls
`update_taskbar()`, reapplies tray visibility, refreshes clock — no restart,
no full desktop rebuild.

## Quick Settings 2.0 additions
- TAAKBALK section: density segmented control (3 modes, active highlighted),
  Datum/Batterij switches, Klok 24u/12u toggle button.
- Existing: edit desktop, window overview, notifications, personalization,
  Verminder animaties (motion.enabled).

## Deferred
- Taskbar position/size beyond density, icon-size independent of density,
  hover-behavior options, presets spanning non-taskbar settings — open scope.
