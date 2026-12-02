# Phase 0 — Architecture Baseline (Desktop Experience 4.0)

Date: 2026-11-27 · Codename: AURORA DESKTOP

## Current architecture (verified in code, not just reports)

- `ui/desktop.py` — `Desktop`: wallpaper (WallpaperCache, debounced resize,
  greeting baked into pixels), taskbar (height 58, BG_ALT), start button,
  search button, pin buttons (`_marwana_pin_button`), window tabs owned by
  `core.window_manager.update_taskbar` (`_marwana_window_button`), home
  button, notif bell + badge, clock/date, NEW: quick-settings button +
  battery glyph. Owns `surface`/`editor`/`quick_settings`/`_window_overview`
  lazily; split try/except init.
- `core/desktop_layout.py` — widget engine. USER CHANGE: `default_layout()`
  now returns `[]` (fresh installs empty); `starter_layout()` holds the
  curated 6; new `permissions` field on WidgetDef; `set_widget_visible()` +
  `reset_widget_config()`; 4 new `*_access` app-launch widgets.
- `ui/desktop_widgets.py` — DesktopSurface on `desktop.frame` (no layer);
  shared 1s tick; `visible` flag honored in render_all/refresh_widget;
  widget ctx menu with Verbergen/Tonen + Standaardinstellingen.
- `ui/desktop_editor.py` — edit toolbar + library; place()-only geometry.
- `ui/window_overview.py` — lazy overlay; actions via window_manager.
- `ui/notification_center.py` — slide-out panel, event-bus subscribed.
- `ui/start_menu.py` — StartMenu controller + pin/unpin context.
- `ui/quick_settings.py` — NEW: real-action panel (edit/overview/notif/
  personalization + motion.enabled switch).
- `ui/motion.py` — `motion.enabled`/`motion.speed` config — real keys.
- `core/window_manager.py` — OPEN_WINDOWS authority; `update_taskbar`
  renders tabs; NEW `_window_tab_menu` right-click actions.
- `core/config.py` — load_config/save_config atomic; keys: desktop_layout,
  taskbar_pins, personalization, motion, favorites, recent_apps.

## Design tokens (ui/design.py)
BG/BG_ALT/BG_DEEPEST, PANEL/PANEL_HOVER/PANEL_ACTIVE, BORDER, TEXT, MUTED,
ACCENT/DANGER; `font()`, `primary()`, `section_label()`, `style_scroll()`,
`animated_hover()`. "Glass" = simulated (no real blur in CTk).

## Test baseline
- tools/test_desktop_layout.py — 10/10 PASS (user-updated for empty default)
- tools/test_boot_renderer_lifecycle.py — 6/6 PASS
- tools/test_desktop4_taskbar.py — 7/7 PASS (NEW)
- tools/test_window_manager.py — known suite-order flake (pre-existing)

## Known limitations carried in
- GUI verification impossible headless; all visuals manual-checklist only.
- Window Overview Esc-close depends on frame focus.
- Multi-monitor/DPI edge cases untested.
