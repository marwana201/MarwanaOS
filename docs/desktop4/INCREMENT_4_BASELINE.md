# Increment 4 — Foundation Baseline

Date: 2026-11-27 · Verified in code across increments 1–3 + this pass.

## Architecture (current, authoritative)
- Desktop → wallpaper/greeting/taskbar/surface/editor/panels; WM owns
  window state; registry owns apps; desktop_layout owns widgets;
  taskbar_style owns taskbar metrics; config atomic persistence.
- Panels: StartMenu, NotificationCenter, QuickSettings, WindowOverview —
  mutual exclusion via `_close_sibling_panels`.
- Taskbar: pins (drag reorder + menus), WM window tabs, tray battery,
  clock/date, ⚙ QS.

## User's concurrent changes (integrated, tested)
- desktop_layout: WidgetDef.status/implemented, permissions, empty
  default_layout + starter_layout, set_widget_visible,
  reset_widget_config, clock config_defaults +show_date.
- test_desktop_layout updated to new cfg contract (was stale, fixed).

## Known limitations carried in
- GUI verification impossible headless — all visual claims need the
  manual matrix (INCREMENT_4_GUI_VERIFICATION.md).
- Desktop chrome uses literal strings (locales complete; tr() migration
  open scope).
- CTk place() cannot take pixel width/height → floating bar uses
  computed relwidth.
