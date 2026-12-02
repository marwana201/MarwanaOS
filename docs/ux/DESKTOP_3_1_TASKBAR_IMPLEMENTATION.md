# Taskbar 2.0 — Implementation (partial)

Date: 2026-11-27

## Shipped
Pinned applications (Part 4.3/4.4 core):
- `config["taskbar_pins"]` — ordered name list, atomic persist.
- `Desktop._render_taskbar_pins()` — rebuilds only
  `_marwana_pin_button` children; window tabs remain owned by
  `window_manager.update_taskbar` (authoritative, untouched).
- Launch via `registry.launch`; stale pins skipped.
- Unpin via pin right-click menu; pin via Start Menu card context.

## Reused, not duplicated
- Window tabs/active/minimized state: existing `update_taskbar`.
- Show-desktop ⌂, notification 🔔+badge, clock/date: existing.
- Search ⌕ → palette; Start ✦ → menu: existing.

## Not shipped
Glass restyle, pin reorder UI, quick-settings button, taskbar
settings page, responsive overflow strategy — documented as
remaining work; no fake controls added.
