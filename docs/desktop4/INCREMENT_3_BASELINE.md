# Increment 3 — Baseline (verified in code)

Date: 2026-11-27 · AURORA INTERACTION

## Existing implementations (state at increment start)
- **Start Menu 4.0** (`ui/start_menu.py`): registry-driven, universal
  search w/ 120ms debounce, Up/Down/Enter/Esc on search entry, categories
  nav, favorites+recents sections, ★ favourite toggle, context menu with
  taskbar pin/unpin sync, quick-action footer, slide animation,
  single config read per render.
- **Window Overview** (`ui/window_overview.py`): lazy overlay, live
  OPEN_WINDOWS projection, Focus/Min/Sluit/Herstellen, Escape, empty state.
- **Panels**: StartMenu, NotificationCenter (drawer+filters+detail),
  QuickSettings (real-action rows + taskbar prefs), WindowOverview —
  each with own open/close; outside-click handled per-panel in
  `Desktop.close_menu_on_outside_click`.
- **Taskbar**: pins w/ drag reorder + menus, WM-owned window tabs
  (density-aware), tray battery, clock/date, ⚙ QS button.
- **i18n**: `core/i18n.tr()` + locales/{nl,en}.json (~946 keys each);
  desktop surfaces historically use literal NL strings (convention).

## Gaps found → fixed this increment
1. Start Menu context menu: no dedup → stacked menus (same defect class
   as desktop/widget menus). FIXED `_ctx_menu`.
2. Start Menu Escape only worked from search entry. FIXED menu-level bind.
3. Window Overview: no keyboard navigation. FIXED ↑↓/Enter/Esc + selection
   highlight (`_cards`/`_sel`/`_paint_selection`/`_activate_selected`).
4. Quick Settings: no Escape/focus. FIXED.
5. Panels could overlap (QS + notif center + overview + start menu all
   openable simultaneously). FIXED `_close_sibling_panels` mutual
   exclusion — one desktop panel at a time.
6. Locale parity: `whiteboard.graph` missing in en.json. FIXED + parity
   test prevents regression.

## Known bugs / constraints
- Window Overview window previews: NOT implemented — no reliable
  screen-capture path in CTk/tkinter without native deps; documented
  decision (polished cards instead, no fake thumbnails).
- Desktop surfaces use literal strings, not tr() — full i18n sweep of
  desktop chrome remains open scope (locales themselves are complete).
- Panel "slide" animation exists only for Start Menu; others appear
  instantly (consistent with reduced-motion safety).
