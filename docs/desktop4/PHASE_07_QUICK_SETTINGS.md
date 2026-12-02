# Phase 7 — Quick Settings Center (implemented slice)

`ui/quick_settings.py` — single-instance panel anchored above the taskbar
right edge (relx=1.0, y=-64). Lazy-created via `Desktop.toggle_quick_settings`.

## Controls — all real
| Control | Action |
|---|---|
| Bureaublad aanpassen | `Desktop._toggle_edit_mode` |
| Open vensters | `Desktop.toggle_window_overview` |
| Meldingen | `Desktop.toggle_notification_center` |
| Personalization | `master._open_settings` |
| Verminder animaties | `motion.enabled` config switch (real key, read by ui/motion.py) |

## Behavior
- Outside-click dismissal wired into `Desktop.close_menu_on_outside_click`
  (same contract as Start Menu / Notification Center).
- No duplicate instances (`is_open()` guard + lift).
- No polling; panel rebuilt only on open.
- Deferred: display/audio/network/power controls — no reliable in-app OS
  integration; would be fake controls, so omitted per spec.
