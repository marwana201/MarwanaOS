# EXISTING INFRASTRUCTURE — Increment 3.3

**Fase A — dependency en interaction map.**

## Bestaande componenten (geverifieerd)

### Desktop (`ui/desktop.py`, 2176 regels)
- `Desktop` class — wallpaper, greeting, widgets, taskbar
- `self.surface = DesktopSurface(self)` — widget surface
- `self.surface.instances` — widget instances met `visible` flags
- `self.surface.render_all()` — re-render
- `self.taskbar` — packed taskbar widget
- `_taskbar_menu(event)` — right-click menu (Tk Menu)
- `_show_desktop()` → `go_home()` — minimize all windows
- `toggle_notification_center()`, `toggle_window_overview()`,
  `toggle_start_menu()`
- `raise_taskbar()`, `_layout_taskbar()`, `panel_bounds()`

### Window Manager (`core/window_manager.py`)
- `OPEN_WINDOWS` dict — {window: {minimized, maximized,
  previous_geometry, snap_position, title, ...}}
- `register_window(window, title)` — lifecycle tracking
- `minimize_window(window)`, `restore_window(window)`
- `maximize_window(window)` — work-area maximize
- `restore_window_geometry(window)` — pre-maximize restore
- `close_managed_window(window)`, `toggle_window(window)`
- `snap_window(window, SnapPosition)` — 9-position snap
- `maximize_or_snap_top(window)`, `restore_or_minimize(window)`
- `_active_window()` — focused or first non-minimized
- `_activate_window(window)` — bring to front + restore
- `go_home()` — minimize ALL windows (show-desktop)
- `update_taskbar()`, `set_taskbar(widget)`
- `_window_alive(window)` — TclError-safe check
- Window chrome: drag, min/max/close buttons, resize handles

### Taskbar (`ui/taskbar.py` + desktop integration)
- `create_taskbar(parent)` — packed widget
- Acrylic twin window (`_taskbar_win`) — always-on-top layer
- `_layout_taskbar()` — reposition on resize
- Pin drag/drop, overflow menu, context menu
- `update_taskbar()` — refresh from window_manager

### Notifications (`core/notification_service.py` + `ui/toast.py`)
- `NotificationService` singleton — `notify()` → persist +
  toast listener + event publish
- Filters: `enabled`, `app_filters`, `min_priority`,
  `quiet_hours`, `keep_history`, `max_history`
- `NotificationPriority`: LOW(0)/NORMAL(1)/HIGH(2)/CRITICAL(3)
- Quiet hours keep HIGH+CRITICAL
- `ToastManager`/`ToastCard` — toast UI, priority-colored
- `NotificationCenter` — persistent notification surface

### Lesson infrastructure (Increment 3.1+3.2)
- `core/lesson_context` — facade (snapshot, subscribe)
- `core/lesson_orchestrator` — session coordination
- `core/lesson_controller` — lifecycle state machine
- `LessonEvents` — lifecycle + context events

### Desktop widgets (`ui/desktop_widgets.py` + `core/desktop_layout.py`)
- `DesktopSurface` — widget layer over wallpaper
- `instances` list — {iid, wid, x, y, w, h, visible, cfg}
- `set_widget_visible(instances, iid, visible)` — flag toggle
- `render_all()` — re-render visible widgets
- Widget types: clock, quick-access, classroom_timer, etc.

### Design system (`ui/design.py` post-Increment-2)
- Dynamic accent (`accent_soft()` live derivation)
- Tokens: PANEL_ACTIVE_HOVER, DANGER_HOVER, SUCCESS_SOFT, etc.
- Component factories accent-compliant

## Interaction map

```
PresentationController (core/presentation_mode.py)
  ├─→ window_manager: OPEN_WINDOWS, minimize/restore/maximize
  ├─→ notification_service: notification_floor() hook
  ├─→ desktop.surface: hide_all_widgets/show_all_widgets
  └─→ desktop.taskbar: hide/show (opt-in, default off)

Desktop._taskbar_menu → toggle_presentation_mode/
  toggle_focus_mode/exit_presentation_mode
```

## Wat hergebruikt is (geen wijziging)

- Window manager — authoritative, alleen consumes
- Notification service — één smalle floor-check toegevoegd
- Desktop widgets — `visible` flags + `render_all()`
- Taskbar menu — entries toegevoegd
- Lesson context — niet direct gekoppeld (mode is
  desktop-level, lesson is session-level; they're orthogonal)

## Wat NIET hergebruikt is

- `go_home()` — minimize-ALL is wrong for presentation
  (we need selective minimize of non-targets)
- `ui/focus.py` — widget focus helpers, niet mode
- ShortcutManager — global hotkeys, niet nodig voor menu-trigger
