# WP-U-2 — Unified Launcher & Overview — Implementation Report

**Date:** 2026-12-12 · **Status:** implemented in working tree,
**uncommitted** (commit requires separate authorization).
The existing Start Menu popup is the unified Launcher/Overview — it is
already the shell's integrated launch surface; WP-U-2 deepens it rather
than adding a parallel shell.

## 1. Overview architecture

```
main.py shell ── ui/desktop.py ── StartMenu (ui/start_menu.py)
                                  │  header: ✦ MarwanaOS + date
                                  │  search entry (tr placeholder)
                                  │  chips: All · Connected · Create & Teach
                                  │         · Classroom · System · Settings
                                  │  content: Favorites → Recently used →
                                  │           grouped app sections
                                  │  footer: Palette · Connected · Settings ·
                                  │          Account · Desktop + kbd hints
```

- Groups come from **`core/nav_groups.py`** (new, Tk-free): the WP-U-1
  navigation structure as data — `group_for()`, `apps_by_group()`,
  `group_for_result()` — shared by the launcher and any future nav UI.
- No new data sources: `recent_apps`/`recent_apps_ts`/`favorites` config
  keys (already used by `AppRegistry.launch` and the menu) are reused.
- Favorites stay in `config["favorites"]` (app names) — star button on
  every app card + right-click "Add/Remove from favorites". No second
  store.

## 2. Navigation & search

- **All launcher activation goes through `activate_app`**
  (`core/app_navigation.py`): app cards, favorites, recents, group
  sections, footer quick actions, command-palette named launches, and
  every app-bound universal-search result. Window reuse/focus, `_app_id`
  tagging, auth pending-nav and deep-link kwargs are now uniform.
- `ui/search_actions.py` rewritten: `note`/`lesson`/`math_document`/
  `whiteboard`/`event`/`material` results dispatch via `activate_app`
  with kind+target (or `destination={"path": ...}` for board files,
  which cannot fit the target-id shape regex). Direct `open_*` calls
  remain only as failure fallbacks — no behavior regression.
- New `AppRoute`s: Notes, Lesson Planner, Math Studio, Digital
  Whiteboard — `multi_instance` semantics refined: **targeted**
  activation always opens a fresh window carrying its payload (same as
  the old direct dispatch); **untargeted** activation reuses the live
  window. The WP-U-1a test was updated to the refined contract.
- `AppRegistry.launch` now tags `_app_id` even when `open_*` returns
  `None` (tags the window it newly registered) — reuse works for every
  registry app, not just window-returning ones. `activate_app._launch`
  resolves the newest tagged window so its "returns the window" contract
  holds either way.
- Search itself is unchanged (`core.search_engine` universal search,
  per-provider caching, dedupe) — extended, not replaced. App names are
  proper nouns; EN/NL coverage comes from localized chrome, groups,
  empty states and toasts (no per-app name catalog exists — documented).

## 3. Favorites & recents

- Favorites: existing `config["favorites"]` — toggle via star or
  context menu; shown as the first Overview section.
- Recents: existing `recent_apps` + `recent_apps_ts` (real ISO
  timestamps written by `AppRegistry.launch`), sorted by timestamp,
  localized relative labels (`launcher.time.*`).
- Empty states: Favorites/Recent sections simply hide when empty; the
  filtered view keeps the existing localized empty state.

## 4. Visual design (WP-DS-01 base)

- `ui/start_menu.py` colors now resolve through `theme_palette()` /
  `resolve()` — every card, chip, section, empty state and chrome
  control is theme-aware; `_signature()` includes `theme_name()` so a
  theme switch rebuilds on next open.
- Shared factories in `ui/design.py` (`card`, `panel`, `list_row`,
  `section_label`, `empty_state`, `status_badge`, `style_button`,
  `icon_button`, `style_entry`, `style_segmented`, `style_scroll`) now
  resolve tokens **at call time** — dark output is byte-identical
  (theme dark entry references the same constants), light mode works
  for every consumer automatically.
- `ui/glass.py` `glass_frame`/`popup_window` gained a light glass
  palette resolved per call — the launcher popup itself is correct in
  both themes.
- Accent `#568DD1` unchanged; motion untouched (existing slide_rise/
  slide_drop, chunked card pump, scroll-glide guard).

## 5. Localization

- 26 new `launcher.*` keys in `locales/en.json` + `locales/nl.json`
  (groups, sections, footer actions, context menu, relative time,
  error toast). Parity test enforced.
- All previously hardcoded English chrome ("Favorites", "Recently
  used", "Search results", "Applications", footer labels, context menu,
  Dutch-only `_relative_time`) is now `tr()`-localized.

## 6. Changed files

| File | Change |
|---|---|
| `core/nav_groups.py` | **NEW** — WP-U-1 group model + app mapping |
| `core/app_navigation.py` | deep-link routes (Notes/LessonPlanner/MathStudio/Whiteboard); multi_instance targeted semantics; newest-window resolution |
| `core/app_registry.py` | `_app_id` tagging fallback for `None`-returning `open_*` |
| `ui/start_menu.py` | grouped overview, i18n, activate_app launches, theme palette, keyboard-highlight dedupe |
| `ui/search_actions.py` | all app activation via `activate_app` |
| `ui/command_palette.py` | `_launch_named` via `activate_app` |
| `ui/design.py` | shared factories resolve theme tokens at call time (+2 tokens) |
| `ui/glass.py` | light glass palette, call-time resolution |
| `locales/en.json`, `locales/nl.json` | +26 `launcher.*` keys each |
| `test/test_unified_launcher.py` | **NEW** — 17 tests |
| `test/test_app_navigation.py` | multi-instance test updated to refined contract + route restore fix |
| `docs/wp_u2/overview_{dark,light}.png` | screenshots (real Tk render) |

## 7. Test results

- `test/test_unified_launcher.py` — **17/17 PASS** (groups, filtering,
  favorites, activate_app routing, deep-link kwargs, locale parity,
  theme tokens, multi-instance semantics).
- `test/` full dir — **258 passed, 2 failed**: only the two known
  WIP-attributable `test_connected_notif_sse` i18n failures
  (109≠81 locale count, `connected.doc_fallback`) — unchanged.
- tools regression (app_registry, design_tokens, i18n_foundation,
  desktop4_i18n, desktop_layout, config_persistence) — **all pass**;
  `test_shared_menu_skin_511` Tk errors = pre-existing Tcl env issue.
- Real-Tk render verified via screenshot capture (dark + light).

## 8. Deviations & limitations

- **MarwanAI**: no registry entry exists (old lab app removed; web
  MarwanAI awaits R4H acceptance) — "MARWANA CHAT" fills the Create &
  Teach slot, documented in `nav_groups`.
- Connected suite (Chat/Workspaces/Notifications/Invitations/Share)
  grouped under Connected; My Account under Settings (central account
  provision, WP-0 D6).
- Desktop context menus (`ui/desktop.py`) and `main.py` quick launches
  still call `registry.launch` directly — they get recents + `_app_id`
  tagging but not activate_app reuse; migrating them is a follow-up,
  not a regression (unchanged behavior).
- Whole-shell light mode: desktop/taskbar/widgets that read `GLASS_*`/
  `COLORS` constants directly remain dark until their migration WPs —
  the Launcher/Overview surface itself is fully dual-theme.
- Per-app localized names don't exist; search matches registry
  names/descriptions (EN) — acceptable per "where available".

## 9. Git status

- HEAD `73a594d`, `origin/main` `7eedca7` — 14 unpushed commits,
  remote untouched; **no commit made**.
- ~605 WIP entries preserved (incl. MarwanAI ANIMATION_03, Connected
  WIP, backend share WIP). No push/fetch/deploy/config changes.
