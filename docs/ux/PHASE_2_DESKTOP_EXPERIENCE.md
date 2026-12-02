# Phase 2 — Desktop Experience

Status: partial pass complete · Verdict: PASSED WITH LIMITATIONS

## Files changed

- `ui/start_menu.py` — config caching per render pass.
- `ui/desktop.py` — wallpaper_mode read once per wallpaper load.
- `ui/design.py` — Phase 1 token/component layer (see PHASE_1 doc).

## What was inspected

- `ui/desktop.py` (506 ln): WallpaperCache (4-entry LRU), greeting
  composited into wallpaper via PIL w/ cached fonts, entrance anim
  (motion-gated), taskbar w/ start button, search button, notification
  bell + badge, live clock/date, outside-click close for menu+panel.
- `ui/taskbar.py` (23 ln): thin `create_taskbar` helper delegating to
  `core.window_manager.set_taskbar` — actual tab rendering lives in the
  window manager, verified intact.
- `ui/start_menu.py` (278 ln): registry-driven, 7 categories, favorites
  + recents, context menu, star toggle, keyboard nav w/ scroll-into-view
  via selection re-render, 120 ms debounced search.
- `ui/command_palette.py` (237 ln): Ctrl+Space, unified actions+results,
  110 ms debounce, incremental selection repaint (`_paint_selection`
  only recolors rows — already efficient), scroll-into-view.

## Changes made

1. **Start menu config IO** — `render()` now loads config once into
   `self._cfg`; `grid()` and `context()` reuse it. Previously each
   debounced keystroke hit `load_config()` up to 3× (render, grid,
   context). Fallback `load_config()` retained for safety.
2. **Wallpaper mode** — `_scale_wallpaper` read `load_config()` on every
   Configure/resize event; now cached in `_wallpaper_mode`, refreshed in
   `reload_wallpaper()` (settings change path).
3. Verified palette already avoids full rebuilds on arrow keys (guard in
   `refresh()`) and uses targeted row recoloring — no change needed.

## Preserved

- All launch/search/category/favorite/context-menu behavior.
- Debounce timings, keyboard bindings, animation paths, taskbar↔window
  manager contract, notification badge events.

## Tests executed

- `python -m compileall ui/start_menu.py ui/desktop.py ui/design.py` → OK.
- Manual code-path review of every edited function.

## Known limitations / remaining (next pass)

- Start menu still rebuilds all card widgets per debounced render —
  acceptable at ≤60 results; incremental row reuse is a Phase 9 candidate.
- Taskbar window-tab visuals live in `core/window_manager.py` — chrome
  polish belongs to Phase 3.
- No screenshots captured yet; visual verification scheduled with Phase 3.
- `ui/taskbar.py` helper may be dead code (desktop builds its own
  taskbar) — left untouched, flagged for cleanup review.

## Verdict

PASSED WITH LIMITATIONS — shell performance wins landed, full visual
verification and remaining polish deferred to Phase 3/9.
