# Phase 4.5 — Desktop Audit

Date: 2026-11-27 · Scope: full desktop shell.

## Component map (verified)

| Component | File | Notes |
|---|---|---|
| Desktop surface | `ui/desktop.py` (506) | Wallpaper+greeting (PIL), taskbar, outside-click close |
| Taskbar | `ui/desktop.py` + `core/window_manager.update_taskbar` | Start ✦, Search ⌕, window tabs (150px, truncated), 🔔+badge, clock/date |
| Start Menu | `ui/start_menu.py` (278) | 840×580, search+7 categories, favs+recents, context menu, 120ms debounce |
| Command Palette | `ui/command_palette.py` (237) | Ctrl+Space (configurable), actions+search results, 110ms debounce |
| Window chrome | `core/window_manager.py` | 34px bar, drag/resize/min/max/close, switcher bar |
| Notifications | `ui/notification_center.py` (602) + `ui/toast.py` (529) | Panel + toasts |
| Global keys | `main.py` | F11, palette hotkey (config), Ctrl+N notif, Ctrl+, settings, easter egg |

## Top-10 UX problems (by impact)

1. **No desktop context menu** — right-click on wallpaper does nothing;
   personalization/start/palette undiscoverable from desktop.
2. **Start Menu lacks quick-actions footer** — Settings/Account/Palette
   require leaving the menu or knowing shortcuts.
3. **Command Palette can't reach open windows** — no window-switch
   commands; multi-window users must use taskbar/switcher bars.
4. **No "show desktop" affordance on taskbar** — `go_home()` exists but
   only inside per-window switcher bars.
5. **Window tabs lack icons** — text-only 150px tabs; apps hard to
   distinguish at a glance (titles truncated at 18 chars).
6. **Notification bell uses emoji "🔔"** — inconsistent with glyph
   language (✦ ◈ ⌘ ⌕) used elsewhere.
7. **Start Menu no keyboard hints** — footer absent; users must guess
   ↑↓/Enter/Esc (palette has hints, menu doesn't).
8. **Clock+date split into two labels** — could be one cleaner unit;
   minor.
9. **Search button opens palette but isn't labeled as such** — "⌕
   Search" fine, but no hint it equals Ctrl+Space.
10. **Desktop feels empty mid-screen** — greeting is baked into
    wallpaper; acceptable per "calm starting point" but no widget
    layer exists for future info (documented, not filled artificially).

## Implemented this phase

- Desktop right-click context menu (wallpaper/personalization,
  start menu, palette, settings).
- Start Menu footer: quick actions (Settings, My Account, Palette)
  + keyboard hints.
- Command Palette: open-window focus actions (dynamic, from
  `OPEN_WINDOWS`).
- Taskbar "show desktop" ⌂ button wired to `go_home()`.
- Notification bell 🔔 intentionally kept — clearest affordance;
  glyph alternatives (◔/◉) read worse at 13px.
