# Increment 4 — Taskbar 2.0 Modern Glass Architecture

## Layout (unchanged authority)
LEFT→RIGHT pack order: Start ✦ → Search ⌕ → pins → window tabs →
(tray right side:) battery → clock/date → 🔔 → ⚙ → ⌂.

## Floating capsule (NEW)
- `Desktop._layout_taskbar()`: place(relx=0, x=MARGIN, rely=1, y=-MARGIN,
  relwidth=(w-2M)/w, anchor="sw") — computed relwidth because CTk place()
  rejects pixel dims. Flush fallback when w ≤ 2M+120.
- Re-laid on every frame `<Configure>` (add="+", preserves surface bind)
  and inside `apply_taskbar_style()`.
- `core/taskbar_style.MARGIN=10`, `footprint()=taskbar_h+MARGIN` —
  single authority consumed by desktop_widgets.area_size() (was
  hardcoded 58) and notification_center bottom padding (was 70).

## Visual
- corner_radius 0→16, border_width 1 BORDER — capsule over wallpaper.
- Window tabs: active=ACCENT+bold; running=TEXT; minimized="◦ "-prefix
  +MUTED (previously indistinguishable from running-inactive).
- Pin drag indicator y now density-aware (was fixed 14).

## Preserved
Pin persistence/drag/menus, WM authority, tray battery, clock formats,
density presets, panel exclusivity, all context menus.
