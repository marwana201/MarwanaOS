# Increment 4 — Taskbar Visual Spec (implemented)

## Surface
Floating rounded capsule: BG_ALT fill, 1px BORDER stroke, 16px radius,
10px margin bottom+sides. Hairline top edge retained inside.

## States
- Start: PANEL fill, accent ✦, hover PANEL_HOVER.
- Pins: PANEL fill + BORDER, hover PANEL_HOVER, drag=disabled+accent
  indicator line (density-centered).
- Tabs: active PANEL_ACTIVE+ACCENT border+bold; running PANEL+TEXT;
  minimized PANEL+MUTED+"◦ ".
- Tray: battery glyph only when psutil reports one; 🔔 badge count;
  ⚙ QS; ⌂ show-desktop.

## Deliberately NOT done
- Real translucency/blur: CTk cannot alpha-blend over sibling wallpaper
  (proven in wallpaper recovery) — simulated glass via color/border only.
- Centered dock layout: pack-order architecture makes true centering
  fragile; left-align kept (Windows-style, coherent).
- Live pin-shuffle animation: packed layout + launch-suppression
  complexity outweighs value; indicator-only feedback kept.
