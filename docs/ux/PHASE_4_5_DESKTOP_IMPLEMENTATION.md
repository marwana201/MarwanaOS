# Phase 4.5 — Desktop Implementation

Date: 2026-11-27 · Files: `ui/desktop.py`, `ui/start_menu.py`,
`ui/command_palette.py`.

## Changes

### Desktop surface (`ui/desktop.py`)
- **Context menu**: right-click on wallpaper/frame opens a tk.Menu with
  Start Menu, Command Palette (Ctrl+Space), Personalization (Settings),
  Notifications. Bound only on bare desktop — taskbar children and app
  windows unaffected.
- **Show-desktop button**: ⌂ at the far-right taskbar corner →
  `window_manager.go_home()` (minimizes all windows). Reuses existing
  public API; no new window logic.

### Start Menu 4.0 (`ui/start_menu.py`)
- **Footer bar** (new): quick actions ⌘ Palette, ⚙ Settings,
  ◉ Account (`ui.account_window.open_account_window`), ⌂ Desktop —
  all reuse existing entry points, no new systems.
- **Keyboard hints** right-aligned: "↑↓ navigeren · Enter openen ·
  Esc sluiten" — mirrors palette's existing hint pattern.
- Packed `side="bottom"` before the scroll body so the fixed-height
  menu layout stays intact; debounce/config-read behavior untouched.

### Command Palette (`ui/command_palette.py`)
- **Open-window actions**: `_window_actions()` lists up to 10 entries
  from `core.window_manager.OPEN_WINDOWS` — icon ◱, window title,
  subtitle shows open/minimized state, keywords include title +
  "venster/window" so they're searchable.
- `_focus_window()` destroys the palette and calls the existing
  `_activate_window()` (restores minimized, lifts+focuses otherwise).
- No new command system; window entries ride the existing action
  pipeline, debounce and selection logic unchanged.

## Preserved

- Palette hotkey rebind (`rebind_palette_hotkey`), Ctrl+N, Ctrl+,
  F11, easter egg — untouched.
- Start-menu debounce (120ms), single config read per render,
  scroll-into-view, favorites/recents, context menu on cards.
- Taskbar window tabs, notification badge flow, clock tick.
- Wallpaper cache/scale/greeting pipeline — untouched.

## Deliberately not changed

- Bell emoji 🔔 kept (clearest at 13px).
- Window tabs remain text-only (icon mapping title→registry is
  unreliable; titles are display strings, not IDs).
- No desktop icon layer / widgets — spec: calm starting point,
  no filler widgets.
- Signature Boot untouched.
