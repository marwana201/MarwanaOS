# WP-WHITEBOARD-UX-13 — Owner Acceptance & Final Closure Report

**Datum:** 2026-12-15 · **Status:** CLOSED — OWNER ACCEPTED
**Reeks:** WP-WHITEBOARD-UX-01 t/m UX-13 · **Branch:** `main` = `origin/main` @ `9b56b26`

---

## 1. Owner acceptance (2026-12-15)

De eigenaar heeft de functionaliteit daadwerkelijk getest en bevestigt:

- Whiteboard-functionaliteit werkt correct.
- Share-links worden succesvol aangemaakt.
- Publieke Share-links openen direct.
- Bij het openen van een **bestaande** Share-link is geen merkbare
  wachttijd.
- Alleen het **eerste** aanmaken kan vertraging hebben wanneer Render
  moet opstarten (cold-start).

Deze acceptatie geldt als OWNER ACCEPTANCE voor de volledige
Whiteboard-UX-reeks. Geen aanvullende technische claims worden hieraan
toegevoegd; alle beweringen steunen op de WP-rapporten UX-01 t/m UX-12
en deze eigenaarbevestiging.

## 2. Gepubliceerde commits (verified op `origin/main`)

| Commit | Inhoud | WP |
|---|---|---|
| `1cfbced` | `fix(whiteboard): canvas-contextmenu en clipboard-items-plakpad` — contextmenu op canvas-objecten, `onObjectMenu`-hook, Shift-additieve selectie, clipboard `items`-fallback voor `image/*` (+ bestaande `files`-fallback), 2 testfiles | UX-01 t/m UX-07 |
| `5769118` | `build(whiteboard): locales in frozen datas` — `('locales','locales')` in spec + packagingtest | UX-05/06 |
| `9b56b26` | `build(whiteboard): include Share dependencies in frozen build` — `'core'` + `collect_submodules('core.connected')` (30 modules) | UX-08 t/m UX-11 |

Verificatie 2026-12-15: `git ls-remote` → remote `main` = `9b56b26`;
alle drie commits confirmed ancestors (`merge-base --is-ancestor`).

## 3. Bewezen functionaliteit (samenvatting uit UX-rapporten)

- **Contextmenu + clipboard:** canvas-rechtsklikmenu met objectacties;
  plakken van clipboard-afbeeldingen via `items` én `files`-pad.
  Tests: ctxmenu-clipboard 29/29, images 20/20, select-unified 85/85,
  math-integration 39/39 (op gecommitte state).
- **Locales in frozen build:** `locales/{nl,en}.json` in `_internal`;
  frozen exe laadt NL zonder warning; `test_whiteboard_locales_packaging`
  3/3.
- **Share in frozen build:** alle 30 `core.connected.*` modules in PYZ;
  `/__wb_share` dispatch werkt; auth-grens `no_session` correct;
  `check_public` afhandeling (bad_url / reachable+status / offline)
  proven; HTTPS/TLS in frozen context OK; geen subprocessen;
  schoon shutdown. Executable SHA-256 (UX-12 build):
  `993426d307b3c2e51dcb8c2879ab80334d4237de0fea343150c494f3397e11f8`.
- **Echte share-flow:**OWNER ACCEPTANCE (zie §1) — publish, publieke
  viewer en directe opening van bestaande linksconfirmed door de
eigenaar.

## 4. Bekende infrastructuurbeperking (geen defect)

**Render cold-start:** de free-tier backend spinnt na inactiviteit
(~30-60s) weg. Het *eerste* aanmaken/openen van een share-link kan
daarom een wachttijd geven; bestaande links openen direct.
Dit is een hosting-beperking, **geen** Share-viewer-defect.
`check_public` in de frozen app rapporteert dit correct als
`offline:true`/`reachable:false` bij timeout — graceful, geen crash.

## 5. Resterende beperkingen & baseline-fouten (behouden)

- **Pre-existing baseline test fails** (niet door deze commits
  veroorzaakt, documented sinds UX-06 audit):
  - history-keys: Escape in insert-modus keert terug naar select-modus
    i.p.v. de modus te verlaten — 1 fail; fix-voorstel apart WP.
  - conceptmap: 2 resize-gerelateerde fails.
- **Testisolatie-artifact:** hergebruikte CDP-origins gây IndexedDB-state
  leakage (extra conceptmap-fails); frische origin = baseline.
- **Frozen share-configuratie:** frozen whiteboard vereist
  `MARWANA_CONNECTED_BASE_URL` env-var (of `connected.base_url`);
  `core.config` is niet gebundeld — zonder config target share
  `localhost:8000`.
- **UX-12 geauthenticeerde validatie:** geautomatiseerde publish→viewer→
  revoke-cyclus was NOT TESTED (vereiste owner-login); owners
  practical test (§1) dekt deze flow acceptabel.

## 6. Openstaande 1.0.0-werkzaamheden (buiten UX-scope)

De Whiteboard-UX-reeks heeft **geen** openstaande noodzakelijke
werkzaamheden. Bekende-whiteboardrestanten vallen onder andere
workstreams (niet-UX):

- **WP-WHITEBOARD-02** (storage/asset-WIP: IndexedDB-persistence,
  images/assets, main.js-residual) — apart,in
  `docs/WP_1_0_REMAINING_01_RECONCILIATION_REPORT.md`.
- Escape-regressie + conceptmap-resize baseline-fails — apart
  voorgestelde WPs.
- GeoGebra — deferred (licentie/multi-monitor), WIP behouden.

## 7. Conclusie

**WP-WHITEBOARD-UX-01 t/m UX-13: VOLLEDIG GESLOTEN.**
Drie commits gepubliseerd op `origin/main`, functionaliteit door
eigenaar geaccepteerd,limitations gedocumenteerd. Geen verdere
Whiteboard-UX-werkzaamheden nodig voor 1.0.0.
