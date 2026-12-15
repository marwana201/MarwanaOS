# WP-MATH-ANIM-12 — AI Math Animations: User Parameter Tween Integration & Quality Hardening

**Status:** CLOSED WITH LIMITATIONS
**Date:** 2026-02-14
**Base HEAD:** `2637c73` → **Final HEAD:** zie `git log` (4 commits)
**Scope:** `@param:`-tweens, parameter-binding, didactische catalogus/gates,
preview/playback/Whiteboard-overdracht, Share-parity.

---

## 1. Preflight

- Start-HEAD:`2637c73` (na WP-PRESENTATION-01). Bevestigd.
- Git-status: ~302 regels; de math-anim-WIP bestond uit 12 gemodificeerde
  + 8 untracked bestanden (~5.5k regels) — de volledige ANIMATION_01..23B
  gebruikersstroom, waarvan `@user-param-tween` het kernstuk is.
- `@user-param-tween` is **gebruikers-WIP**: integraal behouden,
  niet herschreven. De implementatie bleek al coherent (JS-runtime +
  Python-engine-spiegel + preview-sync + tests).

## 2. Inventarisatie `@user-param-tween`

| Laag | Status voor WP | Integratie |
|---|---|---|
| `animationRuntime.js` | WIP: `@param:`-events:set/morph met `duration_ms`+`interpolation`, `to.value='@user'`→persistente sliderwaarde, tween op scratch-`parameters`-Map | **IN** |
| `animationDynamics.js` | WIP: `evalBindingExpr` export, clamp-stepafronding | **IN** |
| `animationEngine.py` (Python-spiegel) | WIP: identieke tween-logica op local mapping; `self.parameters` onaangeroerd; `@user`→persistente waarde | **IN** |
| `animationPreviewApp.js` | WIP: WP-10 scenes, WP-11 NL/EN chrome, WP-12 slider-sync tijdens tweens, WP-22 interactions-wiring | **IN** |
| Spec-validatie (`math_animation.py`) | WIP: WP-22/23 interactie-/construct-validatie (+515) | **IN** |
| Generator (`math_animation_gen.py`) | WIP: didactische promptregels, `didactic_score`+`outcome_gate` voor AI-specs | **IN** |
| Catalogus (`math_animation_designs.py`) | WIP: +3347 regels didactische ontwerpen | **IN** |
| Tests | WIP: 4 nieuwe JS-suites + 2 uitgebreide Python-suites | **IN** |

## 3. Geïntegreerde architectuur

- **Parametercontract:** `scene.parameters` definieert min/max/step/value;
  `expr`-parameters zijn afgeleid en read-only (`setParameter` weigert).
  `@param:<name>`-timeline-events tweenen continu; `@user` keert terug
  naar de persistente waarde. Afgeleide parameters herberekenen live.
- **Twee runtimes, één semantiek:** JS (`AnimationRuntime.stateAt`) en
  Python (`AnimationEngine.scene_state`) implementeren identieke
  tween-regels — preview en engine kunnen niet divergentie vertonen.
- **Preview-laag:** `AnimationInteractions` (drag/predict/choice/construct)
  + `constructionGeometry` (pure predicaten) — declaratieve JSON, geen
  callbacks/eval; de whiteboard-runtime negeert het `interactions`-veld
  (gedocumenteerde beperking).
- **Didactische gates:** `didactic_score` + `outcome_gate` screenen
  catalogus- én AI-specs; `claimed_level` mag niet hoger dan de spec
  structureel draagt.

## 4. Parameter- en tweenvalidatie

- Begin/midden/eindwaarden, ease-varianten (linear/ease_in/…), clamps op
  min/max/step, afgeleide parameters (`d = k*10` volgt live), meerdere
  parameters, `@user`-return, deterministische seek(0)-reset — alles
  afgedekt in `animation-param-tween-test.js` (7 asserts, PASS).
- Slider-toestand (`runtime.parameters`) wordt door timeline-tweens
  **niet** overschreven — alleen `state()`.
- Ongeldige/ontbrekende parameters: spec-validatie weigert
  `@param:`-targets buiten `scene.parameters`; engine `_clamp`+`continue`
 guards; JS `clampParameter` gooit op non-finite.

## 5. Didactische kwaliteit

- De catalogus (+3347) bevat per design eigen entity-set, timeline-boog,
  parameters en NL-pitch; designs zijn deterministisch en gevalideerd.
- Gen-prompt bevat WP-17 evidence-regels (één leerdoel, Mayer,
  Bruner-stadia, retrieval, variation); `outcome_gate` blokkeert
  overdreven `claimed_level`.
- 140 Python-tests dekken didactic_score/outcome_gate/construct/
  interactions-validatie. Handmatige didactische beoordeling van elk
  design valt buiten deze WP — de gates zijn de geautomatiseerde
  kwaliteitsbodem.

## 6. Preview → playback → Whiteboard

- Preview (`animationPreviewApp`): spec → `AnimationRuntime` +
  `AnimationPlayback`; sliders/`set_parameter`-commando's;
  `syncPlaybackParams` spiegelt tween-waarden live zonder actieve
  slider te overschrijven.
- Whiteboard: `animationObject.js` (ongewijzigd contract) played specs
  via dezelfde runtime; `interactions` genegeerd (read-only playback).
- Object-ID's en gebruikersinstellingen: tweens werken op parameters,
  niet op entity-identiteit; `extraEntities`-merge is preview-only.
- Fouten: preview toont bridge-status; spec-validatie raise vóór
  plaatsing.

## 7. Testresultaten

| Suite | Resultaat |
|---|---|
| `tools/js_harness.py` (7 suites) | **7/7 PASS** (py_mini_racer) |
| `tools/test_math_animation_designs.py` + `test_math_animation_gen.py` | **140/140 PASS** (pytest) |
| `tools/test_share_snapshot_parity.py` | **9/9 PASS** |

- Mock vs runtime: JS-tests draaien in MiniRacer (geen DOM/canvas) —
  renderer/preview-chrome niet runtime-getest; preview-sliders en
  construct-UI zijn DOM-code zonder browser-validatie.
- Python-kant is volledig offline/deterministisch getest.

## 8. Share-parity

- **Opgelost.** De 4 playback-chain-bestanden (`animationRuntime`,
  `animationDynamics`, `animationRenderer`, `animationObject`) zijn
  gesynchroniseerd naar `shareapp/wb/app/src/math/` (WP-SHARE-02-patroon):
  bindings, afgeleide parameters en `@param:`-tweens renderen correct
  in de viewer; `animationPreviewApp` blijft frozen (preview-only).
- `animationInteractions.js` + `constructionGeometry.js` in
  `ALLOWED_ABSENT` met reden (preview-only; read-only viewer).
- Parity: **9/9 groen** (was 8/9 met 2 missing modules).

## 9. Gewijzigde bestanden & commits

| Commit | Inhoud |
|---|---|
| `7158d22` | Whiteboard JS-stack: runtime-tween, dynamics, renderer WP-13/14, previewApp, interactions+constructionGeometry (nieuw), 4 testsuites, js_harness (**11 files, +1953**) |
| `efd0a6f` | Python-core: engine-tween-spiegel, spec-validatie, gen-gates, designs-catalogus, tests, preview-QA (**7 files, +5243**) |
| `991e9dd` | Share-sync: 4 playback-bestanden + parity-ALLOWED_ABSENT (**5 files**) |
| *(dit rapport + docs)* | Integratierapport, ANIMATION_10..23 rapporten, WP_MATH_01-rapport |

## 10. Bewaren users-WIP / uitgesloten

- `apps/math_toolbox.py` — bevat **alleen** een `_ttag`-tutorials-blok
  → uitgesloten (tutorials deferred).
- `whiteboard/app/src/main.js`, `contextmenu.js`, `backgrounds.js`,
  `conceptmap/model.js` — 100% GeoGebra/conceptmap-wrap-streams →
  onaangeroerd.
- `apps/whiteboard*.py`, `apps/geogebra_*`, `whiteboard/app/src/
  geogebra.js`, geo-tests — WP-05x-stream → onaangeroerd.
- `math_studio_documents.json`, `tools/_anim03*`, `_tmp_validate_anim.js`,
  `mwai_anim_e2e_result.json`, `tools/_tmp_label_probe.py` —
  gebruikersdata/temp-artifacts → niet gecommit.
- Overige streams (broadcast, lifecycle, tutorials, MarwanCraft,
  presentation-restanten) verified intact.

## 11. Beperkingen & aanbevelingen

- **Preview-only interacties:** drag/predict/choice/construct werken in
  de preview, niet op het whiteboard of in de viewer — gedocumenteerde
  ontwerpbeperking; whiteboard-runtime integratie is een aparte WP.
- **Renderer/preview DOM-code** is MiniRacer-getest maar niet in een
  echte browser/WebView2 — handmatige preview-smoke bij WP-REL-02.
- **Share-viewer** synced de playback-chain; `animationPreviewApp` en
  `objects.js`-drift (FORMULA_VERSION) blijven frozen —_ACCEPTED.
- Didactische kwaliteit is gate-gebaseerd; educator-review van de
  catalogus blijft owner-werk.

**Eindoordeel:** CLOSED WITH LIMITATIONS — `@user-param-tween` en de
volledige 2D-animatiestroom coherent geïntegreerd; share-parity
hersteld; interacties zijn preview-only (ontwerp); browser-runtime
validatie blijft voor WP-REL-02.
