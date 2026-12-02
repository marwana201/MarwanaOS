# IMPLEMENTATION 5.1

## Files changed

- `core/desktop_layout.py` — `starter_layout()` rewritten as zone
  composition (left/right info columns, open center). Still 6 widgets
  (test contract preserved); all through `make_instance()`.
- `ui/desktop_widgets.py` — `GLASS_HIGHLIGHT` top-edge strip on every
  WidgetFrame; clock time/date centered (`anchor="center"`).
- `ui/design.py` — `GLASS_HIGHLIGHT = "#22334D"` token.
- `ui/desktop.py` — taskbar `corner_radius` 16→18.

## What was NOT changed (deliberate)

- Layout engine, persistence, presets mechanism, drag/resize — the
  zone positions are ordinary fractional instances; users can move
  everything afterward.
- Panel internals (QS/NC/Start Menu/Window Overview) — structure kept;
  proportions were already adjusted in Blueprint 5.0.
- Taskbar internals — pack-order retained; only capsule radius.

## Functional preservation

- `test_starter_layout_curated` still passes (6 instances, all keys).
- Single-instance rules, overflow, pins, editor snapshot/cancel,
  wallpaper cache — untouched.
- 65/65 unittest PASS; compileall clean.
