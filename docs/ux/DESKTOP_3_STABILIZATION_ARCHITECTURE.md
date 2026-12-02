# Desktop 3.0 Stabilization — Architecture Map

Date: 2026-11-27 · DESKTOP FOUNDATION audit

## Components & responsibilities
- `core/desktop_layout.py` — pure-Python layout engine: WidgetDef contract,
  extension registry, fraction coords, validate_layout (drops unknown/
  duplicate/non-single/out-of-range), atomic persist under `desktop_layout`.
  No code-exec from layout data.
- `ui/desktop_widgets.py` — `DesktopSurface`: WidgetFrame render layer on
  `desktop.frame` (no intermediate layer — CTk transparency cannot see
  siblings), shared 1s tick, debounced 150ms reflow, drag-move via ⠿ header,
  SE resize, per-widget right-click menu (dedup `_wctx`), edit chrome.
- `ui/desktop_editor.py` — edit-mode toolbar (Add/Reset/Cancel/Done),
  categorized library panel, `place()` geometry only.
- `ui/desktop.py` — `Desktop`: wallpaper_label + greeting + taskbar + pins;
  owns `surface`/`editor` (split try/except — editor failure degrades to
  chrome-only); context menu incl. "Bureaublad aanpassen"; `_tick_clock` 15s
  on master; wallpaper resize debounced 120ms.
- `ui/window_overview.py` — lazy overlay listing managed windows; actions
  focus/minimize/restore/close via window_manager.
- `ui/command_palette.py` — `_desktop_actions` routes to `master.desktop`.
- `ui/start_menu.py` — pin/unpin context + taskbar pin buttons.
- `ui/boot_renderer.py` — pygame Signature Boot; funcid-tracked Configure
  bind, unbound in cleanup; `_player_is_valid()` guards.

## Init order
root → Desktop.__init__ → wallpaper → greeting/taskbar → DesktopSurface
(frame children) → DesktopEditor (toolbar hidden) → bindings.

## Stacking (parent-child verified)
frame → wallpaper_label → greeting → surface widget frames → editor
toolbar/panel → taskbar (all siblings on `desktop.frame`; taskbar last).

## Persistence
`core.data_store` atomic save_config: `desktop_layout`, `taskbar_pins`,
wallpaper/personalization keys. Validation on load; corrupt JSON → defaults.

## Event routing
Button-3 binds: wallpaper_label + frame → desktop menu (dedup `_ctx_menu`);
WidgetFrame descendants → `_on_widget_rc` → normal: desktop menu,
edit: `_widget_menu` (dedup `_wctx`). No bind_all; no cross-window leaks
(app windows are separate toplevels).

## Lifecycle invariants
- after() callers: surface tick (frame-scoped, try/except reschedule),
  debounce (now winfo_exists-guarded), desktop master timers (app-lifetime),
  palette refresh (query-scoped, cancelled on hide).
- cleanup(): boot renderer unbinds Configure, stops player, idempotent.
- render_all destroys+recreates WidgetFrames; per-widget try/except.

## Test coverage
`tools/test_desktop_layout.py` 9/9 (engine) ·
`tools/test_boot_renderer_lifecycle.py` 6/6 (player lifecycle) ·
`tools/test_window_manager.py` (suite-order flake documented).

## Identified integration risks (audited)
- Queued Configure/debounce callbacks after destroy → guarded (winfo_exists,
  try/except, unbind).
- Menu stacking on rapid right-click → dedup added for widget menu.
- Editor `_restore_default` AttributeError → fixed earlier.
- `.place(width/height=)` → none remain (grep-verified).
