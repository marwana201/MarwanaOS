# INCREMENT 6 — Taskbar

## Capture evidence

- `07_taskbar_compact.png` vs `07_taskbar_spacious.png`: diff bboxes
  differ at the bottom edge (y≤1010 vs y≤1031) — density presets
  measurably change taskbar height in the real render.
- Taskbar renders as a floating capsule with margin above the screen
  bottom; bottom vignette keeps it legible.

## Changes

None required — the 4.0 floating capsule + density system verified
working end-to-end in the real GUI for the first time.

## Notes

- Narrow-width overflow (`⋯ N`) was not exercised in captures (window
  is maximized at 1920px logical); unit tests cover the split logic.
- Battery glyph / clock toggles unchanged.
