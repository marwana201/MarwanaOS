# INCREMENT 6 — Panel Design

## Capture evidence (all panels confirmed `is_open()` at grab time)

- `03_start_menu.png` — panel bottom-left above taskbar, app grid visible.
- `04_quick_settings.png` — compact panel bottom-right; control rows render.
- `05_notification_center.png` — panel top-right; largest diff area.
- `06_window_overview.png` — centered panel, small diff (empty state —
  no managed windows open in the harness, which is correct behavior).

## Defect found & fixed during bring-up

Quick Settings crashed on first open (`PANEL_ACTIVE` import missing) —
fixed earlier this session; verified opening in the final captures.

## Consistency

All panels share PANEL/BORDER/radius-16 glass tokens; each keeps its
own layout (menu grid, QS controls, NC list, overview cards) per the
unified-panel policy.
