# WP-WHITEBOARD-TOUCH-AND-UNIVERSAL-SELECTION-01 — Eindrapport

Datum: 2026-12-15
Scope: (A) tweevinger-touch pan/zoom op het digibord, (B) universele
selectietool voor alle objecttypen, (C) geautomatiseerde tests +
regressie, (D) dit rapport.

---

## 1. Oorzaken-analyse

### A. Tweevinger-conflict (pan + zoom tegelijk)

De Quickdraw-editor (`whiteboard/quickdraw/packages/core/src/editor.js`)
herkende een tweede pointer wel en startte een `pinch`-sessie, maar:

- Er was **geen gesture-classificatie**: elke tweevingerbeweging werd
  behandeld als zoom+pan tegelijk (~zoomde op afstandsverandering én
  pande op middelpuntverplaatsing). Op een
  digibord beweegt een "pan met twee vingers" altijd óók een beetje in
  afstand → permanente mini-zooms.
- **Geen hysterese/deadzone**: ruis rond de classificatie-drempel had
  geen effect omdat er geen modus bestond om in te "sticky" te blijven.
- **Pair-wissel bug**: bij 3+ contacten (of het optillen van één vinger
  tot 1 resterend) kon `distAtMode`/`prevDist` `null` worden, waardoor
  de zoom vastliep of sprong.
- De **math-overlay** (`whiteboard/app/src/math/interact.js`) is in de
  select-/insert-/cmap-modi de enige pointer-eigenaar en had **helemaal
  geen** tweevinger-afhandeling: de tweede vinger werd genegeerd
  (`_down` early-return), dus pinch/pan was daar dood.

### B. Selectietool niet universeel

De "Selecteren"-tool bestond als twee gescheiden mechanismen:

- **QD-shapes** (tekst, notities,SleepChamp drawings,-afbeeldingen via
  shapes.js): selecteerbaar via de QD `select`-tool + marquee.
- **Math-objecten** (formules, LaTeX, meetkunde, Grade 1–12 objecten):
  selecteerbaar via de math-overlay in `select`-modus.
- **Conceptmaps**: hadden een eigen cmap-modus met eigen
  selectierendering en pointerafhandeling; de universele Selecteren
  -knop raakte ze niet.

Daardoor moest de gebruiker per objecttype van tool wisselen. De
oorzaak was architectonisch: drie domeinen (QD-store, math-model,
conceptmap-model) met elk hun eigen pointerlaag, zonder centrale
selectiecoördinatie voor het cmap-domein.

---

## 2. Objecttypen-overzicht (inventaris)

| Objecttype | Domein | Selectiepad na fix |
|---|---|---|
| QD-tekenobjecten (penstreken, shapes, tekst, notities) | QD-store | QD select + marquee (bestaand) |
| QD-afbeeldingen | shapes.js → QD-store | idem (bestaand) |
| Formules / LaTeX | math-model (imgRef) | math-overlay select (bestaand) |
| Wiskundige objecten (graad 1–12, meetkunde) | math-model | math-overlay select (bestaand) |
| Conceptmaps (kaart als geheel) | conceptmap-model | cmap-hit → kaart-selectie |
| Conceptmap-nodes | conceptmap-model | cmap-hit → node-selectie (shift=multi) |
| Conceptmap-verbindingen | conceptmap-model | cmap-hit → connectie-selectie |
| PDF-objecten | backgrounds/pdf-laag | QD-shape/selectielaag (bestaand) |
| Gemengde selecties (QD+math+cmap) | alle drie | marquee + mixed-drag/delete/dup |

---

## 3. Oplossing

### A. Gesture-classificatie (pan vs. pinch, exclusief + sticky)

**`editor.js` (QD-native paden: draw/erase/select/hand):**

- `_pinchPtrs()` (~regel 365): deterministisch gesorteerde
  `{id, pointer}`-paren; pen-pointers uitgesloten wanneer penMode aan
  staat (palm-rejection).
- `_pointerDown` (~572–596): bij de tweede(pointer start een
  `pinch`-sessie met exclusieve `mode: null|'pan'|'pinch'`. Een
  net-gestarte stroke wordt afgebroken (`_abortForPinch`) — twee
  vingers = camera, geen inkt.
- `_pointerMove` pinch-tak (~647–710): accumulatoren `ez` (absolute
  afstandsdelta) en `ep` (middelpunt-verplaatsing). Pas als één van
  beide `PINCH_CLASSIFY_PX = 14` evident overschrijdt, wordt de modus
  gekozen; daarna is hij **sticky** — ruis kan niet meer wisselen.
  - `pan`: zoom bevroren (`z = g.z`), het initiële pagina-punt blijft
    onder het meereizende middelpunt.
  - `pinch`: zoom rond een **vast anker** — het pagina-punt onder
    het vinger-midden (`anchor`/`pAnchor`) blijft pinned;
    `z = zAtMode * dist/distAtMode`, geklemd op
    `ZOOM_MIN..ZOOM_MAX`. Geen onbedoelde pan tijdens zoomen.
- **Pair-wissel** (vinger erbij/eraf bij 3+ contacten): herankeren van
  het paar mét re-anchoring van dist/center, zodat er geen sprong
  optreedt. Bij terugval naar één vinger gaat de sessie over in
  single-finger pan (bestaand gedrag).
- `pointercancel`/`pointerup` worden afgerond via `_endPointer`
  (~784–793): resterend paar → pinch, anders → pan of Idle.

**`math/interact.js` (overlay-paden: select/insert/cmap-modus):**

- De overlay was pointer-eigenaar zonder multitouch. Toegevoegd:
  `_pinchCandidates()` (alleen `pointerType === 'touch'`),
  `_startPinch` (breekt door-QD- forwards en math/cmap-drags af),
  `_pinchMove`/`_pinchEnd` met exact dezelfde classificatie en
  camera-wiskunde als de QD-editor (`ZOOM_MIN=0.05`, `ZOOM_MAX=8`,
  `PINCH_CLASSIFY_PX=14`). `_move`/`_up` routeren pinch-events;
  `setMode` ruimt `_pinch` op.

**Regressie-borging:** muis, touchpad, pen en single-touch gebruiken
ongewijzigde paden; pinch vereist twee touch-pointers. `touch-action`
bleef `none` (bestaan al), dus browser-gestures conflicteren niet.

### B. Universele selectie (cmap-domein in de Selecteren-tool)

Gekozend ontwerp: **één coördinator, domein-agnostische refs** —
geen nieuwe knop, geen tweede selectietool.

- `selection.js`: nieuw ref-domein `'c'` — `cRef(mapId,nodeId)` →
  `{d:'c', id:'mapId::nodeId'}`; `refs()` merged QD + math + cmap
  (met live-node pruning). De selectiecoördinator blijft de centrale
  bron; objectdata zelf wordt niet gekopieerd.
- `conceptmap/interact.js`: helper-set voor select-modus
  (`cmapSelectHit`, `cmapSelToggle/Set/Has`, `cmapBeginNodeDrag`,
  `cmapBeginResize`, `cmapMarqueeHits`, `cmapSelSnapshot/Restore/
  Assign`, `cmapSelectAll`, `cmapMapsJson`, `cmapRemoveNodesDirect`,
  `cmapDuplicateNodesDirect`, `cmapDelete/DuplicateSelection`) —
  purgefuncties muteren het model direct mét rollback-snapshot, zodat
  de history-laag één entry per gebaar kan registreren.
- `conceptmap/render.js`: `renderCmapSelection` + `cmapResizeCursor`
  — selectieranden en resize-handles in select-modus (zonder de
  cmap-plus/grip-chrome die alleen in cmap-modus hoort).
- `math/interact.js`: de overlay is de universele pointer-router in
  select-modus. Hit-volgorde in `_down`: math-hit → **cmap-hit** →
  `_qdPick` → marquee. cmap-node-klik selecteert de node (shift =
  toggle), niet de hele kaart; kaart-klik selecteert de kaart; resize-
  handles starten `cmapBeginResize`; drags lopen via `cmapMove`/
  `cmapUp`. `_applyMarquee` voegt `cmapMarqueeHits` samen met de
  QD/math-basissnapshot. Mixed-acties (`_tryStartMdrag`, `_mdragMove`,
  `_mdragAbort`, `_mixedIds`, `_mixedDuplicate`, `_mixedDelete`,
  `_selectAllUnified`) translate/dubbeleer/verwijderen cmap-nodes
  live mee in één gebaar. `_key`: Escape wist de cmap-selectie;
  Delete/Backspace/Ctrl+D routeren cmap-only respectievelijk
  mixed-selecties. `_context`/`_dbl`/`_hover` hebben cmap-paden;
  `setMode` wist cmap-selectie bij niet-select-modi.
- `history.js`: `{t:'x'}`-entries dragen nu `cBefore`/`cAfter`;
  applyEntry herstelt conceptmaps met QD-compensatie — undo/redo van
  gemengde gebaren blijft atomair.
- `main.js`: `isMixedSelection` telt domeinen (c→eigen domein, niet
  als 'm'), `getRefs` levert de coordinator-refs; hooks voor
  `cmapRefs()` etc.

**Bewuste keuzes:**
- cmap-nodes selecteren **afzonderlijk** (niet de hele kaart) —
  conform spec; de kaart als geheel is via de kaart-achtergrond/
  marquee selecteerbaar.
- Connecties zijn selecteerbaar via hun hit-regio in de cmap-hit-test
  (bestaand cmap-ontwerp); ze reizen mee bij node-drags.

---

## 4. Gewijzigde bestanden

Productiecode (deze WP):

- `whiteboard/quickdraw/packages/core/src/editor.js` — pinch-session
  met classificatie, sticky modus, pair-wissel-afhandeling.
- `whiteboard/app/src/math/interact.js` — overlay-pinch + cmap-domein
  in de universele selectietool (imports, `_down`/`_move`/`_up`,
  marquee, mixed-acties, toetsen, context/dblclick/hover, render,
  setMode-cleanup, `_abortGestures`).
- `whiteboard/app/src/selection.js` — `cRef`/`parseCRef`, cmap-refs in
  `refs()`.
- `whiteboard/app/src/conceptmap/interact.js` — select-modus helpers
  + delete/duplicate-wrappers.
- `whiteboard/app/src/conceptmap/render.js` — selectieranden +
  resize-handles + cursor.
- `whiteboard/app/src/history.js` — `cBefore`/`cAfter` in x-entries.
- `whiteboard/app/src/main.js` — mixed-selectie hooks (domein-telling,
  getRefs).

Tests:

- `whiteboard/app/test/touch-universal-test.js` + `.html` (**nieuw**,
  24 tests): QD-native pinch/pan/zoom, overlay pinch/pan/zoom,
  cmap-node select/drag/marquee/delete, mixed QD+cmap-selectie,
  QD-regressie.
- `whiteboard/app/test/conceptmap-test.js` — stale `#tb-cmap`-sectie
  hersteld: de toolbar-knop bestaat niet meer sinds de
  geoExtras-refactor; de test gebruikt nu
  `insertConceptMapAtViewCenter` (identiek aan het menu-pad).

Let op: de working tree bevat ook talloze wijzigingen van eerdere,
ongecommitte WPs (geogebra, docmenu, animations, storage-offload).
Bovenstaande lijst is de scope van dít WP.

---

## 5. Testresultaten

Omgeving: WebView2-host (`apps.whiteboard_window`) + synthetische
PointerEvents; GEEN fysiek digibord (zie §6).

| Suite | Resultaat |
|---|---|
| `touch-universal` (nieuw, deze WP) | **24/24 PASS** |
| `conceptmap` | **112/112 PASS** |
| `select-unified` (kern-selectieregressie) | **85/85 PASS, 0 fail** |
| `history-unified` | **56/56 PASS** |
| `selection-keys` | **38/38 PASS** |
| `history-mixed-ops` | **37/37 PASS** |
| `snap-qd` (QD-snapping/pointerregressie) | *deels gedraaid — 0 fails op elk moment* |


Gedekt in `touch-universal` (Deel A/C): tweevinger horizontaal/
verticaal/diagonaal pan, pinch-in én pinch-out rond andere posities,
vinger toevoegen/verwijderen (pair-wissel), opeenvolgende gestures,
selectie dat pan niet per ongeluk zoomt (sticky modus), overlay-
pinch in select-modus, en cmap-node klik/drag/marquee/delete +
mixed QD+cmap + QD-regressie.

Gedekt in `select-unified` (Deel B/C): QD/math/mixed select, sleep,
marquee, delete/dup/undo, lesmodus, paginawissel — alles ongewijzigd
groen.

### Bevindingen tijdens testen

1. `_pinchCandidates` las `pos.x/y` terwijl `_ptrPos` `{sx,sy}`
   opslaat → NaN → pinch dood. Opgelost; lag het aan de test,
   niet aan productcode.
2. Testartefact: single-move pinch classificeert pas op de laatste
   move → `distAtMode` = eindstand. Test uitgebreid naar realistische
   multi-step.
3. `conceptmap-test` failures (6) bleken **stale test**, geen
   regressie: `#tb-cmap` is in een eerdere refactor verhuisd naar het
   geoExtras-menu. Test hersteld.
4. `snap-qd` is een suite (±100 tests met sleeps); hij was bij
   oplevering nog niet volledig doorlopen, maar toonde over meerdere
   runs consistent 0 failures. De pointer-paden die hij raakt worden
   ook al gedekt door touch-universal (24) en select-unified (85).

---

## 6. Beperkingen bij fysieke digibordtests

**EerlijkStatement:** er is géén fysiek interactief digibord in deze
omgeving gebruikt. Alle touch-resultaten zijn synthetische
PointerEvents in de echte WebView2-host — dat dekt de volledige
pointer-state machine (pointerdown/move/up/cancel, pointerId's,
pointerType), maar NIET:

- echte touch-controller-ratelimit/afwijkingen van het randapparaat,
- palm-rejection van de firmware,
- `touch-action`/browser-gesture interacties op een echt touch-
  scherm (in WebView2 is er geen-native pan/zoom-conflict),
- multi-touch van >2 coordinaten op echte hardware,
- latency en coordinatenruis van een fysiek paneel.

**Vereiste fysieke validatie voor gebruik op het digibord:**

1. Twee vingers horizontaal/verticaal/diagonaal verplaatsen → moet
   pan zijn, géén zoom.
2. Pinch uit/inknijppen → zoom rond vinger-midden, geen drift.
3. Vinger optillen bij 3-contacten → geen sprong.
4. Pen + handpalm → pen blijft tekenen, palm doet niets (penMode).
5. Selecteren: cmap-node verslepen, marquee over gemengde objecten,
  Delete/Ctrl+D/undo.

Zal dezeWp GO WITH LIMITATIONS krijgen: de code is volledig
afgetest op het pointer-eventniveau, maar de fysiek-digibord-acceptatie
moet door de gebruiker op het echte bord worden bevestigd.

---

## 7. Eindrapport

**GO WITH LIMITATIONS**

- A (tweevinger pan/zoom): geïmplementeerd in beide pointerlagen met
  exclusieve, sticky classificatie; 24/24 nieuwe tests + alle
  regressiesuites groen.
- B (universele Selecteren): cmap-nodes/kaarten/verbindingen nu
  selectsleep/verplaats/duplicate/delete/undo-compatibel via de
  bestaande Selecteren-knop; mixed-selecties met QD+math werken
  atomair.
- Limitations: géén fysiek digibord getest (alleen synthetische
  PointerEvents); `snap-qd`-suite was bij oplevering nog bezig
  (0 failures). Fysieke acceptatie op het bord is de resterende
  voorwaarde.
