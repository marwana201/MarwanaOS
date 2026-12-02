# Increment 5 — Taskbar: Pin Overflow

## Problem
Many pinned apps pushed window tabs/tray off-screen — pins could become
inaccessible (violates "never silently hide pins").

## Implementation (ui/desktop.py)
- `pin_capacity(taskbar_w)` — pure: ~620px reserved for fixed chrome,
  ~126px per pin; floor of 2; degenerate width → 8.
- `pin_overflow_split(pins, capacity)` — pure: reserves one slot for ⋯.
- `_render_taskbar_pins` splits visible/overflow; `_render_pin_overflow`
  adds "⋯ N" button (density-aware height, tagged for cleanup);
  `_pin_overflow_menu` opens a Menu with per-app cascade
  (Openen / Losmaken) — every pin stays reachable, stale pins skipped.

## Preserved
Drag reorder, context menus, persistence, density metrics — untouched.
Note: drag-reorder operates on the visible strip; reordering across the
overflow boundary moves pins within the full persisted list (correct —
order is data, not pixels).
