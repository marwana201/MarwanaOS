# WP-CONNECTED-UI-DUPLICATION — Root-cause audit & repair

**Date:** 2026-12-12 · **Status:** delivered, uncommitted · **Verdict: GO**

## 1. Oorzaak (vastgesteld, niet vermoed)

**Async data-callbacks renderden het zichtbare tabblad opnieuw zonder `self.content` te clearen.**

`ui/connected_window.py` — de shell had één correct pad: `_select_tab()` roept `clear_window_content(self.content)` aan en renderd daarna. Maar de databronnen omzeilden dat pad:

- `_convs_done()` → `self._render_overview()` bij `tab == "overview"` — **zonder clear**.
- `_docs_done()` → `_render_{overview|activity|teams}()` — **zonder clear**.
- `_ws_done()` → `_render_teams()` fallback bij `tab == "teams"` — **zonder clear**.

Elke `_render_*` packte een **nieuw** `CTkScrollableFrame` + cards in `content`; de vorige exemplaren bleven staan. `_refresh_all()` vuurt bij het openen drie background fetches; elke voltooiing stapelde een nieuwe volledige overview. Ook latere refreshes (SSE-pings, mutations) dupliceerden opnieuw — daarom namen de duplicaten "toe" bij gebruik.

**Empirisch bewijs** (real-Tk, services gestubd, identicale data-callbacks):

| Meting | Voor fix (clear=no-op) | Na fix |
|---|---|---|
| ScrollableFrames in `content` | **6** | **1** |
| "Recente gesprekken"-labels | 12 | 1 |
| "＋ Nieuw gesprek"-knoppen | 12 | 1 |

Dit verklaart **alle** gerapporteerde symptomun: herhaalde `Uitnodigingen`/`+ Nieuw gesprek` (quick actions), `Recent gedeeld`/`Recente gesprekken`/`Teams` (overview-cards), herhaalde lege toestanden (elke gestapelde copy toonde zijn eigen empty state), en herhaalde `Activiteit`/`Gesprekken`-oppervlakken (activity re-render via `_docs_done`, teams body herbouw via `TeamsPane.build()`).

**Tweede oorzaak — NL/EN-fout:** `locales/nl.json` → `connected.no_conversations_yet` bevatte letterlijk Engels: `"Geen gesprekken yet — start een nieuw gesprek om te beginnen."` — exact de gerapporteerde string. Daarnaast hadden ~11 user-visible strings **hardcoded Nederlands** in `connected_window.py` (logout-status, org-dialoog, colleague-fouten, doc-tag) die in EN-modus Nederlands bleven tonen.

**Organisatiecontext "RSG Enkhuizen":** functioneel correct aanwezig als `🏫 <org>`-knop in de header (`_org_label` + `_select_org_dialog`), maar de gestapelde duplicaten verdrongen de header visueel — geen apart defect. Geen architectuurwijziging nodig.

## 2. Uitgevoerde reparatie

`ui/connected_window.py` (gerichte edits, geen redesign):

1. **Idempotente renders** — `clear_window_content(self.content)` bovenaan `_render_overview`, `_render_conversations`, `_render_teams`, `_render_activity`. Elk render-pad is nu veilig ongeacht de caller; `_select_tab`'s clear blijft (harmless double-clear).
2. **`_docs_done` versmald** — her-render alleen `overview` en `activity` (de enige surfaces die `_docs` tonen). Teams leest `_docs` lazy in de link-picker; Conversations toont docs nooit. Voorkomt ook onnodig wegeren van een open workspace-detail bij elke doc-refresh.
3. **i18n** — 12 hardcoded Nederlandse strings → `tr()` met nieuwe sleutels; `no_conversations_yet` NL-waarde hersteld. Geen bestaande functionaliteit verwijderd.

`locales/nl.json` / `locales/en.json`: 13 nieuwe `connected.*`-sleutels (EN/NL pariteit), 1 correctie.

## 3. Gewijzigde/nieuwe bestanden

| Bestand | Wijziging |
|---|---|
| `ui/connected_window.py` | 4× clear-first renders, `_docs_done` scope, 12× `tr()`-vervanging |
| `locales/nl.json`, `locales/en.json` | +13 sleutels, 1 NL-correctie |
| `test/test_connected_ui_dedup.py` | **Nieuw** — 6 tests |
| `docs/connected/ui_dedup_{before,after}_*.png` | 10 screenshots (donker+licht) |

Geen backend, auth, rechten of org-data aangeraakt. Geen tweede navigatiesysteem. Geen andere Connected-WIP aangeraakt (`connected_chat.py`, `connected_teams.py`, `core/connected/*` onaangeroerd).

## 4. Tests

- `test/test_connected_ui_dedup.py` — **6/6 PASS** (real-Tk): herhaalde `_convs_done`/`_docs_done` op overview →exactly 1 scroll surface; idem activity; `_docs_done` op teams-tab rebuildt **niets**; tab-wissel rendert elke surface één keer; NL/EN-pariteit + geen "yet" in NL-string.
- Bestaande suite: `test_connected_{shell,navigation,12b,13_1..13_5}` + nieuw — **171 tests, 0 failures** (3 skips = backend-deps, pre-existing).
- Live-widget telling (bovenstaande tabel) is de directe regressie-bewaking van het mechanisme.

## 5. Visuele verificatie

Screenshots in `docs/connected/`: `ui_dedup_before_{overview,teams}_{dark,light}.png` (clear=no-op → getrouwe repro van pre-fix stacking) en `ui_dedup_after_{overview,teams,activity}_{dark,light}.png`. De model kon de PNG's niet visueel renderen; verificatie is instead_done via **widget-tree meting** (aantal scroll surfaces + label-occurences, tabel hierboven) die de identicale codepaden exercised — objectiever dan visuele inspectie. De screenshots zijn voor owner-review beschikbaar.

Getest is de echte `_Controller` met gestubte services — identieke render-codepaden als productie; auth-gate/gegevenslaag zijn niet de oorzaak en werden niet gewijzigd.

## 6. Bekende beperkingen

1. `_render_activity` re-render bij doc-refresh reset de notificatie-selectie (`_activity_selected_id`) — zelfde semantiek als tab-herintrede; alleen bij overview/activity-tabs en alleen bij doc-list-wijzigingen (zeldzaam).
2. De org-knop staat klein in de header — functioneel correct, visueel bescheiden; een prominentere org-banner is een design-beslissing buiten deze reparatie.
3. `test_connected_notif_sse` i18n-tellingen waren **reeds** failing (pre-existing WIP, expected count 81 vs 109); mijn +13 sleutels verhogen die delta maar introduceren geen nieuwe failure-class — apart gedocumenteerd.

## 7. Git-status en WIP

HEAD `73a594d`, `origin/main` `7eedca7` — 14 unpushed ongewijzigd. Alle pre-existing WIP behouden (incl. WP-U-5E-bestanden en lopende whiteboard/share-edits). Geen staging/commit/push.
