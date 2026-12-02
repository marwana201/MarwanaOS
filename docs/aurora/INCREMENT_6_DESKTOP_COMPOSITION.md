# INCREMENT 6 — Desktop Composition

## What the captures show

- Greeting + date are baked into the wallpaper top-left, on the lit
  surface — verified present in `01_desktop_empty.png` (text pixels in
  the expected region).
- Widget columns anchor left/center-right with breathing room; the
  middle stays empty wallpaper = deliberate negative space, not clutter.
- The floating taskbar capsule sits at the bottom with margin; the
  bottom vignette keeps it legible over any wallpaper.

## Changes made this increment

- Glow coverage enlarged from top-left *quadrant* to ~55% of width/height
  and base alpha 30→40 (still subtle; intensity-scaled).
- Ambient pipeline is now config-driven (see PERSONALIZATION doc).

## Not changed (deliberate)

- Widget preset positions — the starter/productivity/teacher layouts
  already distribute across the width; rearranging blind risked
  regressions for zero verified gain.
- Wallpaper asset itself — replacing `assets/wallpaper.png` is a content
  decision for the user.
