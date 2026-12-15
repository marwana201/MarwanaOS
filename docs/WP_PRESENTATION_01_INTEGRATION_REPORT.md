# WP-PRESENTATION-01 — Presentation Mode & Notification Integration Report

**Status:** CLOSED WITH LIMITATIONS
**Date:** 2026-02-14
**Base HEAD:** `c1c5252` → **Final HEAD:** report-commit (zie `git log`)
**Scope:** Presentation Mode, Focus Mode, notification floors, `classroom_quiet`,
volume control, virtual-desktop indicator, classroom widget preset, i18n.

---

## 1. Preflight

- Start-HEAD:`c1c5252` (na WP-WHITEBOARD-02). Bevestigd via `git log`.
- Git-status: ~314 regels WIP;PROMPT eiste protectie van ~10 streams
  (whiteboard-storage, math-anim-12, lifecycle/registry, GeoGebra,
  tutorials, MarwanCraft, broadcast/owner-notifications, conceptmap-wrap).
- Gebruikte techniek: selectieve staging + crafted blobs
  (`git hash-object -w` + `git update-index --cacheinfo`) voor gemengde
  bestanden; staged én unstaged diffs gecontroleerd vóór elke commit.

## 2. Gevonden WIP

| Bestand | Inhoud | Besluit |
|---|---|---|
| `core/presentation_mode.py` (nieuw, 427 r) | Headless `DesktopMode` NORMAL/PRESENTATION/FOCUS, `PresentationController` singleton, snapshot/restore vensters+widgets, `notification_floor()`, `ModeResult` | **IN** |
| `core/notification_service.py` | Presentation/focus-floor gecombineerd met les-floor; meest restrictieve wint; `_prio_order`-vergelijking | **IN** |
| `core/config.py` | `notifications.classroom_quiet: True` default | **IN** |
| `core/volume.py` (nieuw, 72 r) | pycaw master-volume probe, guarded | **IN** |
| `core/windows_desktops.py` (nieuw, 139 r) | `IVirtualDesktopManagerInternal` COM-probe, guarded → `None` bij fout | **IN** |
| `requirements.txt` | `+pycaw>=2023` | **IN** |
| `ui/desktop.py` (13 hunks) | Mode-menu's, `_pm`/`_pm_wire_hooks`, workspace-indicator, les-banner, tr(), a11y | **IN** (crafted: `_ttag`-tutorials-blok uitgesloten) |
| `ui/desktop_widgets.py` (17 hunks) | `rename_widget`/`label`, `lesson_status`-widget, agenda Δ-times, tr() | **IN** (heel bestand) |
| `core/desktop_layout.py` | `classroom`-preset, `label`-serialisatie, `lesson_status` WidgetDef, tr()-defs | **IN** (crafted: `ai_access` WidgetDef hersteld) |
| `ui/quick_settings.py` | Volume-sectie via `core.volume`, tr(), a11y | **IN** |
| `ui/window_overview.py` | a11y + presentation-aware gedrag | **IN** |
| `ui/recommendation_panel.py` | Escape→toplevel-bind fix | **IN** |
| `apps/settings.py` (9 hunks) | `classroom_quiet`-switch (3 hunks) + tutorials-categorie/panelen (6 hunks) | **IN-crafted**: alleen classroom_quiet |
| `tools/test_presentation_mode.py` (nieuw) | 23 tests | **IN** |
| `tools/test_classroom_notifications_36.py` (nieuw) | 15 tests | **IN** |
| `test/test_unified_launcher.py`, `tools/test_app_registry.py` | Stale naamverwachtingen (`MARWANA CHAT`→`MarwanAI`, `Connected`) | **IN** |
| `locales/en.json`, `locales/nl.json` | Worktree-diff = ~67 `owner.*` broadcast-keys (aparte stream) | **IN-crafted**: alleen `dl.ai_access`/`dl.ai_access_desc` |

### Bewust uitgesloten
- `apps/marwanai_web/launcher.py`, `ui/app_loader.py` —
  WP-UNIFIED-APP-EXPERIENCE-01 single-instance-stream.
- `apps/lesson_assistant.py` restdiff — worktree bevat nog de
  pre-fix broken import-volgorde; de gecommitte versie (WP-I18N-02)
  is correct. Residual WIP blijft onaangeroerd.
- `core/app_registry.py` — GeoGebra-Studio-entry (WP-05x-stream).
- `core/broadcast_*`, `core/owner_*`, owner-locale-keys — broadcast-stream.
- `core/app_lifecycle.py`, `core/install_history.py`, `main.py`,
  `core/tutorials/`, `ui/tutorials/`, settings-tutorials — deferred/lifecycle.
- Alle GeoGebra-, math-anim-12-, MarwanCraft-, conceptmap-WIP.

## 3. Geïntegreerde architectuur

- **`PresentationController`** (headless, `core/presentation_mode.py`):
  `DesktopMode` NORMAL/PRESENTATION/FOCUS; `get_controller()`-singleton;
  enter/exit snapshot+restore van vensters en widgets; hide-hooks voor
  widgets/taskbar; `ModeResult`-rapportage; `notification_floor()`.
- **Desktop-koppeling** (`ui/desktop.py`): contextmenu-ingang,
  `_pm_wire_hooks()` op venster-events; `_tick_workspace` (windows_desktops)
  en `_tick_lesson_banner` (calendar-lescontext) — beide guarded, falen
  silent uit.
- **Widgets**: `lesson_status`-widget (les-context + controller +
  presentation-state), `rename_widget`/`label`-persistentie,
  `classroom`-preset in `desktop_layout`.
- **Volume**: `core/volume.py` pycaw-probe; quick_settings-sectie;
  guarded op niet-Windows/geen-apparaat.

## 4. Notification-integratie

- `notification_service.notify`: `mode_floor = presentation_controller.
  notification_floor()` (try/except → "low"), gecombineerd met
  `_lesson_floor(config)` — **meest restrictieve wint** via
  `_prio_order`-vergelijking. Critical-priority valt nooit onder de floor.
- `classroom_quiet` (config default `True`): lesson-floor-component;
  settings-switch persistenteert in `notifications.classroom_quiet`;
  backwards compatible (`.get(..., True)`).
- Geen tweede watcher, geen dubbele suppressie: floors zijn pure
  prioriteitsvergelijkingen; history + events blijven altijd intact.

## 5. Display Guard-koppeling

- Geen nieuwe watcher geïntroduceerd. Presentation/lesson-context
  gebruikt de bestaande gedeelde `DisplayWatcher` via
  `core.display_guard.runtime.acquire/release` (WP-DISPLAY-GUARD-01).
- `lesson_status`-widget en les-banner lezen state; acquire/release zit
  in `core/lesson_controller` (reeds gecommit). Geen thread-leak-risico
  toegevoegd; zijn UI-ticks op de Tk-loop.

## 6. Configuratie & migratie

- `DEFAULT_CONFIG["notifications"]["classroom_quiet"] = True` —
  bestaand config-bestand zonder de key krijgt de default via
  `config.get`; geen migratie nodig, geen dataverlies.
- `requirements.txt`: `pycaw>=2023` (alleen Windows; import guarded).

## 7. Tests

| Suite | Resultaat |
|---|---|
| `tools/test_presentation_mode.py` | **23/23 OK** |
| `tools/test_classroom_notifications_36.py` | **15/15 OK** |
| `tools/test_notification_system.py` | **16/16 OK** |
| `test/test_classroom_timer.py` | **5/5 OK** |
| `tools/test_app_registry.py` | **13/13 OK** |
| `tools/test_desktop_layout.py` | **10/10 OK** |

- **Mock vs runtime:** alle tests headless/mock-gebaseerd (geen echte
  Tk-desktop, geen echte monitoren, geen echte COM-virtual-desktops).
  `windows_desktops` en `volume` falen guarded uit zonder hardware.
- `py_compile`/AST op alle crafted blobs: OK; locale-JSON parse: OK.

## 8. EN/NL-pariteit

- Gecommitte `en.json`/`nl.json`: **2899 = 2899 keys** (parity).
- Worktree blijft 2962/2962 (broadcast/owner-keys + resterende WIP).
- Alle `dl.*`, `dw.*`, `desktop.*`, `a11y.*` keys geverifieerd aanwezig;
  `settings.classroom_quiet` reeds aanwezig; `dl.ai_access{,_desc}`
  toegevoegd in beide talen.
- Let op: `WidgetDef`-titels evalueren `tr()` op **import-tijd** —
  consistente bestaande conventie; runtime-taalwisseling voor widget-
  titels was reeds zo (geen regressie).

## 9. Gewijzigde bestanden & commits

| Commit | Inhoud |
|---|---|
| `bc27649` | Core: presentation_mode, volume, windows_desktops, notification floors, config, requirements (**6 files, +656**) |
| `e75ad2d` | Desktop/UI-shell: desktop, widgets, layout, quick_settings, window_overview, recommendation_panel, settings-crafted, locales-crafted (**9 files, +801/-110**) |
| `acb1315` | Tests: 2 nieuwe suites + 2 stale-naamfixes (**4 files, +470**) |
| *(dit rapport)* | Integratierapport |

Crafted blobs: `ui/desktop.py` (−`_ttag`-block), `apps/settings.py`
(alleen classroom_quiet-hunks), `core/desktop_layout.py` (+`ai_access`),
`locales/en.json` + `locales/nl.json` (alleen `dl.ai_access*`).

## 10. Beslissingen & risico's

- **`ai_access` WidgetDef hersteld**: de WIP verwijderde de WidgetDef uit
  de catalogus maar `ui/desktop_widgets.py` bevat nog de
  `_build_app_launch`-builder. Verwijdering had een committed widget
  stil doen verdwijnen; hersteld met `tr()`-keys. Als de verwijdering
  bewust was, is dit een owner-besluit om te reviseren.
- **`lesson_assistant.py`-residual**: worktree heeft de broken
  import-volgorde (pre-WP-I18N-02-fix); gecommitte versie is correct.
  Residual is identiek aan reeds gecommitte functionaliteit — bij een
  toekomstige WP kan de worktree-file op HEAD worden gotten.
- **`_ttag`-registratie ontbreekt** op desktop-widgets (tutorials
  deferred) — geen functioneel gat voor 1.0.0.
- **Volume**: pycaw niet runtime-getest (geen/audio-onafhankelijke
  mock); guarded import voorkomt crash.
- **`windows_desktops`**: COM-probe ongetest op multi-monitor; guarded.

## 11. Behouden WIP

301 statusregels na integratie. Verified intact: broadcast/owner-notifications
(incl. ~67 locale-keys), lifecycle/registry-rider (`app_lifecycle`,
`install_history`, `main.py`, `marwanai_web/launcher`, `app_loader`),
GeoGebra (`apps/geogebra_*`, `core/app_registry` entry, `whiteboard/app`
geo-modules), math-anim-12 (`animationInteractions.js`,
`constructionGeometry.js`, param-tween-test), tutorials (`core/tutorials`,
`ui/tutorials`, settings-panelen, `_ttag`-calls), MarwanCraft,
conceptmap-wrap-fix, alle whiteboard-storage restanten.

## 12. Beperkingen & aanbevelingen

- Geen echte desktop-runtime-validatie (Tk/Win32/COM) — alle validatie
  headless. WP-REL-02 moet een smoke-pass op echte desktop doen.
- `ai_access`-WidgetDef: bevestig of verwijdering de bedoeling was.
- `lesson_assistant.py`-residual WIP opruimen in een latere cleanup-WP.
- Volume/virtual-desktop-features verdient een handmatige smoke-test
  op de target-machine.

**Eindoordeel:** CLOSED WITH LIMITATIONS — scope volledig geïntegreerd;
beperkingen zijn mock-only validatie en twee documented WIP-residualen.
