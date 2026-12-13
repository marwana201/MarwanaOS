# WP-U-5E — Lesson Planner Focus Pane Integration

**Date:** 2026-12-12 · **Status:** delivered, uncommitted · **Verdict: GO**

Lesson Planner is now a fully integrated second Focus Pane app. The standalone window path is unchanged; every pane behaviour goes through the existing `activate_app(..., surface="pane")` contract and the proven `ui/focus_pane.py` host. No new pane host, registry, or navigation system was introduced.

## 1. Gewijzigde bestanden

| Bestand | Wijziging |
|---|---|
| `core/app_navigation.py` | `pane_supported=True` op de `"Lesson Planner"`-route (1 regel). |
| `ui/focus_pane.py` | `_build_lesson_planner` builder (`container=host, sidebar_width=140, **nav_kwargs`) + `_TITLES`-entry `lesson_planner.title`. |
| `apps/lesson_planner.py` | Window-mode "open in pane" ⧉-knop in een nieuwe header-regel (zelfde patroon als Notes); `icon_button`-import. |
| `test/test_focus_pane_notes.py` | 2 assertions bijgewerkt naar de nieuwe twee-app-pane-contract. |
| `test/test_lesson_planner_pane_foundation.py` | +5 `PaneIntegrationCase`-tests (route, builder, kwargs-mapping, activatie, fallback). |

## 2. Navigatie

- **Launcher/Overview/taskbar** — `activate_app(app, "Lesson Planner", surface="pane")` disperseert via de pane-tak van `activate_app`; de taskbar-⧉ (`toggle_focus_pane`) gebruikt `last_app_id`, dat na een Lesson Planner-pane-sessie correct overschakelt.
- **Deep links** — `kind="lesson", target_id=<index>` → `_lesson_launch_kwargs` → `{"lesson_index": N}` → container-builder laadt die les. Bekende limitation: index-gebaseerde links driften bij insert/delete (documented sinds WP-U-5C; stabiele IDs = optionele fase 3).
- **Pane → window** — FocusPane-header ↗ (`_open_in_window`) is app-generiek; geverifieerd voor Lesson Planner.
- **Window → pane** — nieuwe ⧉-knop in de window-header-regel, alleen zichtbaar als `app.desktop.focus_pane` bestaat (identiek aan Notes).
- **Fallback** — geen pane-host of mislukte builder → normale window-path; `pane.show`-falen resett `_open` en valt terug (WP-U-5B-hardening).

## 3. Dataveiligheid en levenscyclus

Alle WP-U-5D-garanties.commanderen ongewijzigd:

- `_pane_flush` bij pane-close persist dirty formulierekst via `save()` (reload-before-write + conflict-guards).
- `_surface_reload` weigert bij dirty state — typing wordt nooit clobbered bij rebuild-on-focus of window-reuse.
- `_on_close` (window) flusht ook — onopgeslagen tekst verdwijnt niet stilzwijgend.
- Pane↔window delen `lessons.json`; elke write herleest disk en guarded op index+content-baseline — geen stille cross-surface-verliezen; `LessonConflict` → gecontroleerde abort met_WARNING + vormbehoud.
- Geen autosave toegevoegd; handmatig Save-semantiek ongewijzigd.

## 4. UX

- Pane-header toont `lesson_planner.title` (NL/EN via `tr()`); close ✕ en open-in-window ↗ identical aan Notes.
- Compacte layout: sidebar 140px (pane) / 250px (window), scrollbare formuliervolgorde (bestaande WIP) — alle functies behouden.
- Dark/light: `resolve()`-shadowing uit WP-U-5D dekt beide surfaces; pane-chrome is theme-aware via `glass_frame`.
- i18n: geen nieuwe sleutels nodig — `focus_pane.open_pane`/`open_window`/`close` + `lesson_planner.*` bestonden al met EN/NL-pariteit.

## 5. Tests en verificatie

- **Headless:** `test_lesson_planner_pane_foundation` 18/18 + `test_focus_pane_notes` 18/18 + `test_app_navigation` + `test_unified_launcher` — **89/89 PASS**.
- **Real-Tk E2E** (`u5e_smoke.py`, temporary): **12/12 PASS** — activate_app pane-route, deep link `lesson_index=1` laadt "Les B", dirty+close→flush persist, reopen rebuilds fresh, pane→window opent register-window met `_surface_reload`, window-activatie hergebruikt.
- **Window→pane knop:** apart geverifieerd — ⧉ aanwezig in window-mode (met `desktop.focus_pane`), klik opent pane met `active_app_id="Lesson Planner"`.
- **Volledige discover:** 317 tests — alleen de gekende pre-existing failures (`test_hosting_prep` env ×4, `test_connected_notif_sse` i18n-WIP ×2). **Zero nieuwe regressies.**

## 6. Bekende beperkingen

1. Index-gebaseerde `lesson_index`-deep links driften bij insert/delete — pre-existing, detecteerbaar via conflict-guard; stabiele IDs optioneel (fase 3).
2. `_surface_reload` kan na externe insert/delete de selectie op een andere les laten wijzen (consistente rebuild-on-focus-semantiek, geen dataverlies).
3. Conflict-dialogen kunnen zelden tijdens close-flush verschijnen — gecontroleerd, Abort is veilig.

## 7. Git-status en WIP

HEAD `73a594d`, `origin/main` `7eedca7` — 14 unpushed ongewijzigd. Working tree ~640 WIP-items; alle pre-existing WIP (incl. gebruiker-edits aan whiteboard/share, file_manager, Connected) behouden. Geen staging/commit/push.
