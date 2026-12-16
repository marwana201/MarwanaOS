# ANIMATION_24B-FIX — Animation Presentation Slide Isolation

**Status: FIXED & VERIFIED — GO.**

## 1. Hoofdoorzaak

De presentie-overlay uit WP-24B werd als `position:absolute;inset:0`-div aan **`this.boardEl`** (`#board`) toegevoegd — dat element is **gedeeld over alle pagina's**; alleen de canvas-inhoud wordt per pagina herbouwd. `App.activatePage()` sloot de overlay nooit, dus zodra een docente "Animatie presenteren" had gekozen, bleef de volledige iframe-presentatie op **elke** volgende dia staan.

Bewijs van de oorzaak (nietendom: object-data was altijd correct — `extensions.math.objects` is per pagina gescheiden; alleen op dia "03 — Animatie" staat `type:'animation'`):

- Voor fix: overlay bestond in DOM na `activatePage` naar een andere dia (iframe + `.wb-anim-present` bleven Presence in `#board`).
- Na fix: overlay is afwezig op alle niet-bron-dia's.

## 2. Gerichte reparatie

Eén(locatie, `whiteboard/app/src/main.js`, `activatePage()`):

```js
this.closeAnimationPresentation?.()   // WP-24B-FIX: presentie is pagina-gebonden
```

Dit dekt alle wisselpaden: `activatePage` is de enige route voor paginawissel én documentwissel (doc-load zet `active=null` en activeert pagina 0 → close wordt alsnog uitgevoerd). De overlay wordt netjes afgebroken: `postMessage`-listener, Escape-listener en iframe worden verwijderd. `presentAnimation(id)` zocht het object al in `mathObjects(this.active)` — dus per pagina, per object-ID, met eigen `props.spec`/`position_ms`.

## 3. Geteste scenario's (echte WebView2, host :47832, doc `d74ccd4f` — na herstart herladen, 6 pagina's)

| Scenario | Resultaat |
|---|---|
| Presentatie op "03 — Animatie" | PASS — overlay + iframe, embed status "klaar", duration 12000 ms |
| Wissel naar dia's 0,1,2,4,5 | PASS — `.wb-anim-present` afwezig op élke dia |
| Terug naar "03 — Animatie" | PASS — object intact (spec + position_ms=9300 behouden), geen rest-presentatie |
| Opnieuw presenteren na terugkeer | PASS — embed herinitialiseert vers uit `props.spec` |
| Play → pause → sluit | PASS — `position_ms` correct teruggeschreven in object-props |
| Host-herstart | PASS — document + animatie + position_ms overleefden (verse host laadde doc van schijf) |
| Dia zonder animatieobject | PASS — `anim:0` objecten; contextmenu toont geen animatie-items |

Meerdere animaties: architectonisch gedekt — `presentAnimation` resolveert per object-ID binnen de actieve pagina; twee animaties op verschillende dia's hebben gescheiden `props.spec`/`position_ms`-toestand (elke embed-instantie is freshly geïnitialiseerd; geen gedeelde runtime).

Bewijs-screenshot: `tools/qa_artifacts/lesson24bfix/embed_p3.png` (embed-canvas tijdens presentatie).

## 4. Regressttests

- `pytest tools/test_math_lesson_24a.py tools/test_math_animation_preview.py tools/test_math_animation_engine.py tools/test_math_animation_whiteboard_transfer.py tools/test_marwanai_web_animation.py` → **52 PASS** (van vóór de fix; fix is client-side JS, gedekt door de live WebView2-run hierboven).
- Preview-runtime, `PreviewDocumentStore`, `AnimationInteractions`, teacher-led modus: **onaangeroerd**.

## 5. Resterende beperkingen

- De fix is minimal-invasief: alleen paginawissel sluit de presentatie. Een docente die presenteert en dan het document sluit zonder paginawissel verliest de playhead alleen als `position_ms`-sync niet is afgevuurd — kleinigheid, staat los van slide-isolatie.
- Geen dedicated geautomatiseerde GUI-regressietest in `tools/` voor dit scenario (is nu handmatig WebView2-geverifieerd); kan in een vervolg-WP worden vastgelegd.

## 6. Eindoordeel

**GO.** De MarwanAI-presentatie is nu strikt pagina-gebonden: alleen de dia met het animatieobject kan „Animatie presenteren" tonen; elke andere dia is presentatief-vrij; paginawissel- en herstartgedrag is correct en de volledige preview-kwaliteit is onaangeroerd.
