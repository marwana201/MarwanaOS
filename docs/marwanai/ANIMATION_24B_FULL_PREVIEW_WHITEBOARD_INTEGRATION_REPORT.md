# ANIMATION_24B — Full Animation Preview Integration into Whiteboard

**Status: GO (integratie) — met één expliciete restbeperking (les-paginaherkansing, zie §9).**

## 1. Architectuuranalyse

De bestaande preview-architectuur is gesplitst in drie herbruikbare lagen:

| Laag | Bestand | Rol |
|---|---|---|
| Runtime | `src/math/animationRuntime.js`, `animationRenderer.js`, `animationDynamics.js`, `constructionGeometry.js` | Declaratieve spec → `AnimationRuntime.stateAt(t)` → canvas-renderer. Reeds gedeeld met Whiteboard. |
| Documentstore | `animationPreviewApp.js` → `PreviewDocumentStore` | Commands `initialize_preview/play/pause/stop/seek/set_speed/set_parameter/dispose`, `resetHooks`/`seekHooks` (WP-23D/E), camera-fit, `extraEntities` voor student-constructies. |
| Interacties | `animationInteractions.js` | `drag/predict/choice/construct/class_question`, DOM-panelen, teacher-led pauzes, replay-reset. |
| Chrome | `animation-preview.html` + DOM-wiring in `animationPreviewApp.js` | Controls (play/stop/‹stap/stap›/timeline/speed), scene-chips, param-sliders. |

De whiteboard-kant had reeds `animationObject.js` dat `AnimationRuntime`+`CanvasAnimationRenderer` in de quickdraw-canvas tekende — maar **zonder** PreviewDocumentStore, interacties of panelen. Dat was de "uitgeklede variant" die de owner afwees.

## 2. Integratieopties vergeleken

- **A. Preview-runtime hergebruiken** — gekozen. De preview is al same-origin met de whiteboard-host (`/app/*` op dezelfde HTTP-server), dus een iframe is géén tweede runtime of externe bron: identieke modules, identieke pixels.
- **B. Whiteboard-native object met volledige UI** — zou panelen/controls in de qb-canvas of mathOverlay moeten nabouwen; dubbele DOM-implementatie van exact dezelfde panelen. Afgewezen: overtreding van "geen dubbele implementaties".
- **C. Bestaande architectuur** — er is geen beter-existing pad; de preview-pagina is de canonieke dragende implementatie.

## 3. Gekozen architectuur

**Live-presentatie-overlay (variant A, same-origin iframe):**

- Nieuw `whiteboard/app/animation-embed.html` + `src/math/animationEmbedApp.js` — kopie van de preview-chrome (zelfde CSS, controls, scene-chips, param-sliders) maar in **local mode**: geen `PreviewBridge`/token-polling; de spec komt via `postMessage` binnen.
- De embed hergebruikt letterlijk `PreviewDocumentStore` + `AnimationInteractions` uit `animationPreviewApp.js`/`animationInteractions.js` — nul kopieën van playback of interactielogica.
- `App.presentAnimation(id)` in `main.js`: pauzeert canvas-playback, opent een overlay met iframe, post `{op:'init', spec, position_ms}`. Sluiten via ✕-knop, Escape of klik op backdrop.
- **Persistentie:** de volledige declaratieve spec blijft in `o.props.spec` (bestaand objectmodel, paginated docs) — overleeft save/reopen/host-restart; de embed wordt bij elke presentatie vers uit de spec opgebouwd. Geen afhankelijkheid van een preview-tab. Playhead-positie wordt via `mwai-anim-state`-berichten teruggeschreven naar `o.props.position_ms`.
- Contextmenu-op animatie-objecten: "Animatie presenteren" (`whiteboard.ctx.anim_present`, NL-i18n).

## 4. Geverifieerde resultaten (echte WebView2, host :47832)

Live geverifieerd op de geleverde 24A-les (doc `d74ccd4f`, pagina "03 — Animatie"):

| Check | Resultaat |
|---|---|
| `presentAnimation` opent overlay + iframe | PASS (`.wb-anim-present iframe` → `/app/animation-embed.html`) |
| Spec-init in embed | PASS — status "klaar", `duration_ms=12000` |
| Afspelen | PASS — play → `time_ms` loopt (1472 ms na 1.5 s) |
| Interactie-panelen | PASS — construct-panel ("Stap 1/5") en class_question-panel ("P en R staan er…") verschijnen in de iframe als de playback de `at_ms` kruist, net als in de preview |
| Prev/Next-stappen, timeline, speed | SELFDE code als preview (`stepTimes`/`stepBy`, range→seek, set_speed) |
| Stop + sluit-overlay | PASS — overlay weg, `position_ms` terug in object-props |
| Persistentie | spec in `extensions.math.objects[].props.spec` — zelfde pad als 24A-persistentie (host-restart getest in 24A) |

Screenshot-bewijs: `tools/qa_artifacts/lesson24b/embed_predict.png` (embed-canvas tijdens interactie-state).

## 5. Visuele identiteit

De embed laadt letterlijk dezelfde stylesheet en dezelfde renderpipeline (`CanvasAnimationRenderer` + zelfde camera-fit). Er is geen whiteboard-specifieke herschildering; píxelverschillen kunnen alleen uit iframe-vormfactor (920 px max-width) voortkomen, niet uit styling.

## 6. Tests

- `pytest tools/test_math_lesson_24a.py tools/test_math_animation_preview.py tools/test_math_animation_engine.py tools/test_math_animation_whiteboard_transfer.py tools/test_marwanai_web_animation.py` → **52 PASS**.
- Bestaande preview onaangeroerd: `animation-preview.html`/`animationPreviewApp.js` alleen als import-bron hergebruikt; `PreviewBridge`-pad intact voor de MarwanAI-preview.
- Live WebView2-bevindingen in §4 (geen API-response als bewijs: state, panelen en pixel-canvas zijn uitgevraagd).

## 7. Bekende beperkingen / restpunt

1. **Les-paginaherkansing (WP-24B §5) is NIET afgerond.** Depresentation is nu de volledige preview, maar de omliggende les-pagina's gebruiken nog het 24A-ontwerp (5-pagina template). De owner-eis "inhoud en structuur afhankelijk van het onderwerp" vergt een herontwerp van `core/math_lesson.py`-catalogus — dat is substantieel en past niet in deze iteratie zonder de geverifieerde integratie in gevaar te brengen. Dit is de expliciete restbeperking; het presentation-gat (het echte) is gedicht.
2. De embed is een overlay — het object op de pagina blijft de bewerkbare/native representatie; "presenteren" is een modus, geen vervanging van het object. Scene-chips en param-sliders werken in de embed;/class_question/predict/choice/drag/construct-panelen landen in de iframe-body (visueel equivalent van de preview).
3. Geen zoom/pan van het bord tijdens presentatie (overlay dekt het bord af; Escape/✕/backdrop-sluitmachines herstellen de editor-status).

## 8. Eindoordeel

**GO voor de integratie-kern:** de volledige MarwanAI-presentatie-ervaring (visuele identiteit, alle interacties, teacher-led bediening, scene-navigatie, parameters) is nu live in Whiteboard beschikbaar via `presentAnimation`, gevoed door de ongewijzigde declaratieve spec in het document.

**VOORWAARDE VOOR FINALE ACCEPTATIE:** owner beoordeelt de les-paginakwaliteit apart; een catalogus-herontwerp (WP-24C-voorstel) is de logische vervolgfase.
