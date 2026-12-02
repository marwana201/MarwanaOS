# Desktop Design — what changed

## Composition
- Wallpaper remains the canvas; greeting + date baked into pixels
  (CTk labels can't be transparent — established constraint).
- NEW `_aurora_ambient()`: soft radial accent glow top-left + bottom
  vignette, composited ONCE per wallpaper scale into the cached image —
  zero per-frame cost, no opaque layers (wallpaper bug cannot return:
  it's pixel data inside the same label).
- Widgets float on the lit wallpaper; floating taskbar capsule anchors
  bottom; vignette guarantees legibility over bright images.

## Preserved
Wallpaper cache/token system, greeting entrance animation, resize
debounce, widget area = frame − footprint().
