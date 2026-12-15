# GeoGebra ↔ Whiteboard integratie

**Status: GEÏMPLEMENTEERD (WP-MARWANAOS-GEOGEBRA-02) + PORTABLE
DOCUMENTEN & LIVE-MODUS (WP-MARWANAOS-GEOGEBRA-03) + DESKTOP-
HARDENING (WP-04) EN FINALE AFSLUITING (WP-05A).** Dit document
beschrijft de Gerealiseerde architectuur, sync-semantiek,
.mwbd-portabiliteit en de optionele live-modus.

## Gerealiseerde architectuur

Een GeoGebra-object op het whiteboard is een **gewoon Quickdraw
`image`-shape** (preview-PNG als asset) plus metadata in
`page.extensions.geogebra`:

```
extensions.geogebra = {
  version: 1,
  objects: { <shapeId>: { v:1, fileId, name, title, missing, created, _mtime } },
  stash:   { <shapeId>: {…} }   //onthouden koppelingen (zie undo)
}
```

- De **canonieke constructie** is altijd het `.ggb`-bestand in
  `%LOCALAPPDATA%/MarwanaOS/geogebra/files/<fileId>.ggb`. Het
  whiteboard-document bevat ALLEEN de `fileId`-verwijzing + preview.
  Er wordt geen absolute pad opgeslagen.
- Selectie, verplaatsen, resizen, dupliceren (QD), undo/redo en
  archivering komen grotendeels gratis van de bestaande
  Quickdraw/DocumentStore-laag. Deze module levert de koppeling,
  synchronisatie, badges en de invoeg-flow.

### Componenten

| Laag | Bestand |
|---|---|
| Objectmodel + host-brug + rendering | `whiteboard/app/src/geogebra.js` |
| Pagina-bind (store-listener, dblclick) | `main.js` → `geoBindPage()` |
| Achtergrond-hook (titel + badge) | `backgrounds.js` → `renderGeoOverlay` |
| Contextmenu "Openen in GeoGebra Studio" | `contextmenu.js` |
| Invoegen-menu (Bestaande/Nieuwe concept) | `main.js` → `geoPickExisting`/`geoNewInStudio` |
| Whiteboard-host proxy + notify-queue | `apps/whiteboard_window.py` |
| GeoGebra-host (bestanden, clone, studio_open) | `apps/geogebra_window.py` |
| Studio-webapp (load/new-hooks) | `geogebra/app.js` |

### Communicatie (geen WebView2-instanties in de canvas)

```
Whiteboard-webapp ──fetch──> whiteboard-host (47832)
   /__wb_geogebra/{files,thumb,status}  ──proxy──> geogebra-host (47833)
   /__wb_geogebra/{open,clone}          ──proxy──> geogebra-host
GeoGebra-host ──POST /__wb_geogebra_notify──> whiteboard-host
   → {__geogebra__:true, fileId, name, thumb_b64?, prevId?}
   → pending-queue → drainQueue → geoPendingInsert()
```

De GeoGebra-host wordt **lazily gespawned** door de whiteboard-host
(eigen proces, eigen WebView2) — zelfde patroon als de
whiteboard-host zelf. De webapp praat nooit direct met een tweede
origin; alles loopt via de whiteboard-host.

## Gedrag per scenario

- **Invoegen → Bestaande GeoGebra-concept…**: picker-overlay
  (`.geo-pick`) met alle `.ggb`-bestanden uit de GeoGebra-opslag.
  Bestaat `fileId` al op de pagina → bestaande selecteren, geen
  duplicaat.
- **Invoegen → Nieuwe GeoGebra-concept…**: opent GeoGebra Studio met
  een lege constructie én zet een *pending-insert* (10 min) op de
  whiteboard. De eerste geslaagde **Opslaan** in Studio plaatst
  automatisch een object; volgende saves in dezelfde sessie
  updaten fileId + preview (de "Opslaan-als-keten" blijft aan één
  object gekoppeld).
- **Dubbelklik / contextmenu**: opent de gekoppelde constructie in
  GeoGebra Studio (`/__ggb_studio_open` → venster hergebruikt,
  `__ggbLoadFile(fileId)`).
- **Opslaan in Studio**: `/__ggb_save` → `_notify_whiteboard` →
  whiteboard:
  - pending actief → object plaatsen/updaten;
  - `fileId` al gekoppeld → preview-thumb verversen;
  - `prevId`-match (Opslaan-als) → object herleid naar het nieuwe
    bestand, naam + thumb bijgewerkt.
- **Thumbnail-verversing**: niet `asset.src` muteren (de
  Quickdraw-imagecache is keyed op `assetId`) maar een **nieuwe
  asset** + `props.assetId`-wissel in een `transact(…, 'remote')` —
  géén undo-vervuiling.
- **Dupliceren** (Ctrl+D / plak): de QD-copy deelt `assetId`; de
  store-listener detecteert dat, cloned het `.ggb` via
  `/__ggb_clone` (pure byte-kopie → onafhankelijk bestand) en geeft
  de copy een eigen asset. Offline/clone-fout → géén koppeling
  (liever geen stille bestandsdeling).
- **Undo/redo**: insert is één undo-stap (shape+asset). Orphans
  gaan naar `extensions.geogebra.stash` i.p.v. definitief gewist —
  een redo van dezelfde shapeId herstelt de koppeling. Het `.ggb`
  wordt nooit aangeraakt door whiteboard-undo.
- **Verwijderen**: shape verdwijnt; `.ggb` blijft in de
  GeoGebra-opslag (expliciete delete is een Studio-actie).
  Herinvoegen kan via "Bestaande GeoGebra-concept…".
- **Ontbrekend/beschadigd bestand**: `geoRefreshPage` vergelijkt
  `fileId` met `/__ggb_files`; `missing:true` → rode badge +
  waaslaag + gestippelde rand. Files-herstel → flag automatisch
  gecleard bij eerstvolgende refresh (pagina-activatie of
  venster-focus).

## Export & archivering

- **`.mwbd` (archiefversie 2, WP-GEOGEBRA-03)**: `document.json`
  bevat `extensions.geogebra`; daaraan worden voor élke
  gebruikte `fileId` (objects én stash) de bijbehorende
  `.ggb`-bestanden toegevoegd als `geogebra/<fileId>.ggb` in de
  zip, met sha256+size in `manifest.files` en weergavenamen in
  `manifest.geogebra`. Ongebruikte files en dubbele fileId's
  worden overgeslagen; een corrupt of ontbrekend .ggb blokkeert
  de export niet maar wordt als expliciete waarschuwing gemeld.
- **Import**: `readMwbdArchive` valideert alle geo-entries
  (pad, sha256, .ggb-magic); `geoImportFiles` zet ze daarna
  additief terug in de lokale GeoGebra-opslag mét behoud van de
  fileId — objecten heropenen direct in Studio. Een
  mislukte of afwezige file resulteert alleen in een warning;
  het document
  opent altijd.
- **Compatibiliteit**: archiefversie 1 (zonder geo) blijft
  leesbaar; documenten die fileId's refereren zonder meegeleverd
  .ggb krijgen een reconstructie-waarschuwing en missing-badges
  tot het bestand lokale hersteld is. Geen destructieve migratie.
- **PNG/PDF-export**: de image-shape wordt regulier mee
  geëxporteerd; de `_drawGrid`-hook tekent titel + badge ook in
  exports. De `.ggb` blijft een externe verwijzing.
- **Document dupliceren**: `extensions` deep-copy → beide
  documenten verwijzen (bewust) naar hetzelfde `.ggb`; bewerken in
  het ene document is zichtbaar in het andere (gedeelde bron).

## Bekende beperkingen

1. `.ggb`-bestanden reizen mee in `.mwbd` **vanaf export met deze
   versie**; oudere archieven (v1) en archieven waarin een file
   ontbrak tonen missing-badges tot het bestand lokale
   hersteld is (handmatig via GeoGebra Studio of herimport van een
   completere .mwbd).
2. Studio moet **online** zijn (GeoGebra-engine laadt via
   geogebra.org). Offline → nette foutkaart; whiteboard-objecten
   blijven zichtbaar met bestaande preview; .mwbd-export kan dan
   geen .ggb's ophalen (expliciete waarschuwing).
3. "Opslaan-als" in Studio herleidt de whiteboard-koppeling naar
   het nieuwe bestand (prevId-match). Het oude bestand blijft
   onaangeroerd in de opslag — in een .mwbd-reist alleen het
  -actuele fileId mee als het object ernaar verwijst.
4. Live-modus is **venster-docking**, geen ingesloten engine:
   de constructie bewerken gebeurt in het echte Studio-venster
   naast het bord. Een échte canvas-ingesloten applet blijft
   een latere, zwaardere optie (zie research-notitie hieronder).

## Toekomstige volledig-ingesloten live-modus (research-notitie)

De WP-03 live-modus dockt het echte Studio-venster — de
betrouwbaarste route zonder extra processen. Een échte
ingesloten applet ín het canvas blijft bewust uitgesteld:

- **Optie A — zwevend Studio-venster** = GEÏMPLEMENTEERD
  (WP-GEOGEBRA-03): contextmenu "Live-modus (naast bord)".
- **Optie B — ingesloten applet**: `deployggb.js` in een
  whiteboard-DOM-overlay (geen shape, wel page-ankoring). Vereist
  object-lifecycle-management (één applet per constructie,
  session-swap bij paginawissel) en verdubbelt geheugengebruik.
  Alleen haalbaar als Optie A tekortschiet.
- In beide gevallen blijft de `.ggb` de canonieke bron; het
  whiteboard-objectenmodel (`fileId` + preview) is er al op
  voorbereid (`mode`-veld kan later 'live' worden).

## Tests

`whiteboard/app/test/geogebra.html` — **84/84 PASS** (WP-02: 54 +
WP-03: 22 portable-.mwbd-scenario's + WP-04: 8 multi-fileId-sync): export-payload, dedupe,
onreferenced/missing-filter, manifest-dekking, herimport,
geoImportFiles ok/fail, corrupt-.ggb-weigering, v1-compat,
ongeldige-entry, geo-loos-document). Host-brug ge_mockt via
`window.fetch` — de echte proxy wordt afgedekt door
`test/test_geogebra_studio.py` (**19/19**, o.a. `_import_ggb`:
fileId-behoud, no-overwrite, id/payload-validatie, roundtrip)
plus handmatige end-to-end-verificatie in de desktop.

Regressie (WP-05A, herhaald): geogebra 84/84, studio-python 19/19,
history-unified 56/56, archive 33/33, math-integration 39/39 —
allemaal PASS. Conceptmap-suite is rood door een **aparte,
ongetrackte WIP-workstream** (`#tb-cmap` listener ontbreekt) —
buiten geo-scope, niet gerepareerd.

QA-artifacts: `docs/geogebra/screenshots/geo-overlay-qa.png`
(deterministische overlay-render; pixel-verified paars badge
(132,113,210)=rgba(105,82,200,.82) over wit, rode missing-badge,
titeltekst) en `whiteboard-app-geo.png` (app-screenshotAttempt;
headless-beperkingen — objecten overlays largely verified via
de test-suite i.p.v. beeld).

## WP-04 — desktop-hardening (dec 2026)

Echte-machine-validatie + fixes (details: `REAL_WORLD_TESTS.md`,
`QA_REPORT.md`):

- **Sync_meerdere objecten op één fileId**: `geoFindAllByFile` —
  elke save/opslaan-als updatet nu álle matches (thumb-swap +
  fileId-relink), niet alleen de eerste.
- **Exclusieve hostpoorten**: `allow_reuse_address=False` op
  47832/47833 — voorkomt stille dubbele hosts met eigen storage
  (Windows SO_REUSEADDR-hazard, live gereproduceerd en hersteld).
- **Geo-proxy whitelist**: `/__wb_geogebra` GET alleen
  `files|thumb|download`, POST alleen `open|clone|import` —
  `/eval` e.d. niet meer proxied (JS-injectie-route gesloten).
- **Dock-clamps**: `_clamp_dock` + `_virtual_screen()`
  (GetSystemMetrics 76–79) houdt het Studio-venster binnen het
  virtuele desktop; JS gebruikt `availLeft/availTop` voor
  multi-monitor-correcte merges.
- **Diagnostische hooks** in `geogebra/app.js`:
  `__ggbEvalCommand`/`__ggbObjectNames` (E2E/QA, localhost-only).

## WP-05A — finale hardening (dec 2026)

Kleine, afgebakende afrontring; geen nieuwe functionaliteit.

- **`/__ggb_eval` begrensd**: `evaluate_js` kan oneindig blokkeren
  zolang de WebView2-renderer busy is (hidden venster tijdens
  engine-load). `_eval_js_bounded()` draait de eval in een
  worker-thread met een configureerbare timeout (`?timeout=`,
  default 15s, clamp 1–60s) en retourneert een gestructureerd
  resultaat `{ok, result, state, window_state}`:
  - `state`: `no_window | empty_expr | timeout | eval_error | ok`.
  - `window_state`: `shown | hidden` (eigen `_win_shown`-tracking;
    pywebview heeft geen `is_shown`).
  - Een timeout is **nooit** een succes-resultaat (`ok:false`).
  - De Studio-UI en andere HTTP-requests worden niet geblokkeerd
    (alleen de eval-worker kan "vastzitten"; die is daemon).
  - `/__ggb_load` (POST) gebruikt dezelfde bounded helper — het had
    hetzelfde synchronische `evaluate_js`-patroon.
  - `_autosave_on_close` gebruikt bounded eval (8s/5s) — sluiten
    tijdens engine-load blokkeert de renderer-hang niet.
  - Proxy-whitelist ongewijzigd: `/eval` blijft **niet** proxied via
    `/__wb_geogebra` (alleen directe localhost-toegang).
- **`/__ggb_shutdown` functioneert nu**: `destroy()` vanaf een
  HTTP-thread kon evenzeer blokkeren; de handler start een daemon
  die `destroy()` probeert en een **onafhankelijke** fallback-thread
  die na 5s `os._exit(0)` doet als het proces nog leeft. Live
  geverifieerd: proces terminateert <8s na de POST.
- **Multi-monitor**: code onveranderd (`_clamp_dock`,
  `_virtual_screen`, `availLeft/Top`); opnieuw hardware-gecheckt —
  machine heeft nog steeds **1 monitor** → dual-monitor-validatie
  blijft open (documented, niet gesimuleerd).
- **i18n**: `whiteboard.geo.*`-keys (15) + `whiteboard.ctx.geo`
  zijn pariteit-geverifieerd tussen `locales/nl.json` en
  `locales/en.json`; de webapp-fallback `i18n-nl.js` is NL-only by
  design (host-bridge levert EN). Geen defecten gevonden.

Details en testresultaten: `REAL_WORLD_TESTS.md` (WP-05A-sectie),
`QA_REPORT.md`.
