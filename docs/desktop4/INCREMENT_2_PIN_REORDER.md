# Increment 2 — Drag-and-Drop Pin Reordering

## Implementation (ui/desktop.py)
- `_render_taskbar_pins` adds per-button binds: `<Button-1>` press,
  `<B1-Motion>`, `<ButtonRelease-1>`. Tk's implicit pointer grab keeps
  motion/release on the pressed widget — no global binds.
- `_pin_drag_press` records candidate {name, x0, active}.
- `_pin_drag_motion`: past 6px threshold → `btn.configure(state="disabled")`
  (verified in CTk source: `_on_release` skips command when DISABLED → no
  accidental launch), accent indicator frame tracks pointer x.
- `_pin_drag_release`: plain click → nothing (launch already fired);
  drag → `pin_drop_target()` over sibling pin rects →
  `reorder_pin_drop()` → `_set_taskbar_pins()` (atomic persist) → rebuild.
  finally-block always cleans indicator + rebuilds (restores enabled).
- Context-menu ◀▶ reorder preserved as fallback.

## Pure helpers (tested)
- `pin_drop_target(others, x)` — insertion index by pointer x vs pin centers.
- `reorder_pin_drop(pins, name, target)` — remove+insert, clamps, no mutate.

## Edge handling
- Dragged button destroyed mid-drag → winfo_exists guard → cleanup.
- Drop outside taskbar → target clamps to valid range.
- Duplicate/unknown names → unchanged list.
- Rebuild on every release → stale `_marwana_pin_name` rects filtered by
  known-pin check.

## Deferred / limitations
- No live widget-shuffle animation during drag (indicator only) — CTk
  packed layout makes live reorder fragile; documented choice.
- Dragging a pin over window tabs doesn't insert there (pins-only scope).
