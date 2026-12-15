# WP-MARWANAI-ANIMATION-22 — Phase 2: Advanced Mathematical Interactions

**Datum:** 2026-12-14 · **Status:** GO WITH LIMITATIONS
**Scope:** interactiemodel + eerste implementatieset (drag, predict,
choice) + gelijkvormige-driehoeken als referentie-animatie.
Fase 3 (didactische Whiteboard-lesgeneratie) is niet gestart.

---

## 1. Audit van de bestaande runtime

| Laag | Bestand | Bevinding |
|---|---|---|
| Spec-validatie | `core/math_animation.py` | Strikte whitelist-per-laag (entities, events, parameters, expr-probe). Top-level extras (`didactics`, `math`) ongecontroleerd → `interactions` past hier zonder breuk. |
| Python-engine | `core/math_animation_engine.py` | `eval_parameter_expr`, `_apply_derived`, `set_parameter` (weigert afgeleide params), `_bind`. Serves preview + document-export. |
| JS-runtime | `whiteboard/app/src/math/animationRuntime.js` | `assertAnimationSpec` (guard, geen whitelist op top-level), `AnimationRuntime.stateAt(t)` replayt timeline; `@param:`-events overschrijven state-parameters binnen hun venster; `@user` = terug naar gebruikerswaarde. `AnimationPlayback` = RAF + `tick(16)`. |
| JS-dynamics | `animationDynamics.js` | `normalizeParameters`, `clampParameter` (min/max + step-snap), `applyDerivedParameters` (4 passes), `resolveDynamicScene` (bind `{expr}`, `point_refs`, `follow`, locus). `evalBindingExpr` was privaat → nu **geëxporteerd** voor hergebruik. |
| Renderer | `animationRenderer.js` + `advanced2dRenderer.js` | Canvas-2D, twee-pass layout (WP-13/14). Camera: `screen = (world + cam) · z`. |
| Preview-app | `animationPreviewApp.js` | `PreviewDocumentStore` (canvas, `fitBounds`, command-queue), `PreviewBridge` (token-poll), `buildParams` (sliders voor bewerkbare params, read-only voor expr), scene-chips, `window.__mathAnimationPreview` test-hook. |
| Whiteboard | `animationObject.js` | Serialiseerbare animatie-objecten; eigen `AnimationPlayback` per object. **Kenmerkt geen input-laag** — interacties zijn preview-only (documenteerde beperking). |

**Wat ontbrak:** alles außer parametersliders — geen pointer-input,
geen predict/choice, geen didactische metadata voor interacties.

## 2. Interactiemodel en architectuur

Eén gedeeld, **declaratief** model: spec-sleutel `interactions`
(lijst, ≤16 items), gevalideerd door `validate_animation_spec`
(zelfde laag als entities/timeline). Geen callbacks, geen eval,
geen code vanuit specs —/net als de rest van het spec-formaat.

```jsonc
{"id": "drag_apex", "type": "drag", "target": "sml_apex",
 "param": "k", "axis": "y", "mode": "delta", "scale": "1/p",
 "at_ms": 2600,
 "purpose": "...", "student_action": "...",
 "expected_discovery": "...", "feedback_strategy": "...",
 "success_criteria": "...", "common_misconceptions": "..."}
```

| Type | Velden | Werking |
|---|---|---|
| `drag` | `target` (entity), `param` (bewerkbaar, géén expr), `axis` x/y, `mode` `absolute`\|`delta`, `scale` (getal of expr-string), `at_ms` optioneel | Pointer hit-test (24px) op entity-positie in huidige state; `absolute`: param = wereldcoördinaat; `delta`: param = start + Δwereld·scale. Scale-expr evalueert via dezelfde veilige `evalBindingExpr` als parameter-bindings. |
| `predict` | `at_ms` (verplicht), `prompt`, `choices[2..6]` waarvan precies één `correct:true` | Bij `time ≥ at_ms` tijdens **playback**: pause + panel. Elk antwoord toont eigen feedback; optioneel `effect`. |
| `choice` | idem, maar ≤1 correct (strategiekeuze) | idem |

**Keuze-effecten** (per keuze, gevalideerd):
`effect.set_param` — dict param→getal, alleen bewerkbare params;
`effect.seek` — ms binnen `duration_ms`.

**Didactische metadata** (optioneel per interactie, warnings in
de gate): `purpose`, `student_action`, `expected_discovery`,
`feedback_strategy`, `success_criteria`, `common_misconceptions`.

### Runtime-eigenschappen

- **Één event-laag:** pointer-events leven op de preview-canvas;
  `AnimationInteractions` is DOM-vrij testbaar (hooks voor
  state/setParameter/render/pause/seek/world↔screen).
- **Geen dubbele listeners:** één controller per spec-load;
  `dispose()` verwijdert listeners en panel; rebuild bij
  `initialize_preview`/`update_animation`.
- **Playback ↔ interactie:** drag/predict/choice **pauzeren**
  playback bij activering (geen ongecontroleerde
  overschrijving). Param-wijzigingen lopen via
  `runtime.setParameter` — dezelfde clamp/step/derived-keten als
  sliders. Tijdlijn-`@param:`-sweeps behouden voorrang binnen hun
  venster (bestaande, dokumenteerde semantiek).
- ** predict/choice vuren alleen tijdens playback** — seeks en
  gepauzeerde sprongen forceren geen panel (bug gevonden tijdens
  WebView2-QA: scene-chip-seek vurde beide interacties tegelijk
  en achterliet een stale panel).
- **Reset/undo:** parameters zijn gewone runtime-parameters —
  sliders, undo en `@user`-returns blijven consistent. `fired`
  reset bij terugspoelen >50ms vóór `at_ms` (herhaling = herkansing);
  `resolved` reset per spec-load.

## 3. Geselecteerde interactietypen (prioriteitenmatrix)

| Type | Didactische waarde | Complexiteit | Renderer-fit | Besluit |
|---|---|---|---|---|
| A. Direct manipulation (drag) | Hoog — LICHT | Midden | Punt/circleEntities + param-binding | **Gebouwd** |
| C. Prediction | Hoog —Voorspellend denken + feedback | Laag | DOM-panel | **Gebouwd** |
| D. Choice/strategie | Midden-hoog — fout-opties met feedback | Laag | DOM-panel | **Gebouwd** |
| E. Measurement | Midden — live meetwaarden | Midden | Labels/expr-binding al aanwezig | Documented follow-up |
| B. Constructie | Hoog maar Complex | Hoog | Vereist Free-placement/undo-model | Later |
| F. Step-reasoning | Hoog | Hoog | Vereist state-machine per stap | Later |

Meetwaarde-interactie sluitfeitelijk aan op hetzelfde model
(drag op gemeten grootheid + live label) maar is in deze WP niet
apart geïmplementeerd — de gelijkvormig-spec dekt hem feitelijk
al via `miss`/`target`-labels.

## 4. Didactische integratie

- `validate_animation_spec._validate_interactions`: structurele
  regels — id-uniek, drag→bestaande entity + bewerkbare param +
  as/mode/scale-geldig, predict→precies één correct, choice→≤1
  correct, choices 2–6 met label/feedback, effect→alleen
  bewerkbare params + seek ≤ duration.
- `interaction_check(spec)` (nieuw, in `__all__`): didactische
  laag — `purpose` vereist (warning), drag→`expected_discovery`,
  predict/choice→feedback per keuze, choice→referentie-antwoord.
- `outcome_gate`: `ichk["warnings"]` joins de gate-warnings;
  `outcome_gate["interactions"]` samenvatting in resultaat.
- `didactic_score`: gestructureerde interacties tellen als
  "actieve verwerking" (zelfde criterium als denk-labels).
- `preview_text` (pitch): spec-interacties worden samengevat —
  *"Interacties: sleep sml_apex · voorspel · kies strategie"*.

## 5. Referentie-animatie: gelijkvormige driehoeken

De bestaande `_gelijkvormig`-spec is uitgebreid (niet herbouwd):

- **Nieuwe entities:** `sml_apex` (point op `{q+5},{k*p}`) +
  `sml_apex_ring` (circle radius 0.55) — zichtbaar vanaf 2600ms,
 Functioneel als sleep-handvat van vertex A′.
- **`drag_apex`:** `param:k`, `axis:y`, `mode:delta`,
  `scale:"1/p"` → Δ(k·p) = Δy: de vertex **volgt de pointer
  exact**; clamp via parameter-bounds voorkomt ongeldige
  constructies (k ∈ [0.3, 1.0]). p/q-sliders blijven werken.
- **`predict_ratios` (9300ms):** "de kleine driehoek krimpt — wat
  gebeurt er met a′/a, b′/b, c′/c?" Drie keuzes; correct = "alle
  drie kleiner maar onderling gelijk". Feedback benoemt de
  misconceptie ('verhoudingen blijven constant' ≠ 'verhoudingen
  zijn gelijk').
- **`choice_strategy` (10350ms):** "maak 'afwijking' 0 — welke
  aanpak?" Correct = "Sleep A′ tot miss = 0"; foute opties
  ("sleep p", "wacht") krijgen explanatory feedback.
- Didactische metadata volledig gevuld op alle drie.

## 6. Implementatie

| Bestand | Wijziging |
|---|---|
| `core/math_animation.py` | `INTERACTION_TYPES/MODES/AXES`, `_INTERACTION_DIDACTIC_FIELDS`, `_validate_interactions`, `_validate_interaction_effect` |
| `core/math_animation_designs.py` | `interaction_check()` + `__all__`, outcome_gate-integratie, didactic_score-credit, `_gelijkvormig` entities/timeline/interactions/didactics |
| `whiteboard/app/src/math/animationDynamics.js` | `evalBindingExpr` geëxporteerd |
| `whiteboard/app/src/math/animationInteractions.js` | **Nieuw** — `AnimationInteractions` (drag-hit-test, delta/absolute mapping, predict/choice-panel, effects, dispose) |
| `whiteboard/app/src/math/animationPreviewApp.js` | import + `buildInteractions` met preview-hooks, `update(t, playing)` in onState, dispose/beforeunload, `getInteractions()` test-hook |
| `tools/js_harness.py` | module + `evalBindingExpr` in bundle |
| `tools/animation_preview_qa.py` | interactie-sectie: echte PointerEvents op canvas, predict/choice-panelen via playback, feedback-assert |
| `tools/test_math_animation_designs.py` | 10 WP-22 regressietests |
| `whiteboard/app/test/animation-interactions-test.js` | **Nieuw** — drag delta/absolute/clamp/mis-hit, at_ms-gating, predict-vuur/ Pauze/ re-arm, effects |

## 7. Testresultaten

**Python:** `tools/test_math_*` — **164/164 PASS** (waarvan 10
nieuwe WP-22-tests: types/metadata, editable-param-eis,
unknown-entity, predict correct-count, derived-param-weigering,
purpose/feedback-warnings, effect-validatie, gates, catalogus-
onafhankelijkheid). Brede math-suite: **632 passed, 2 skipped**
(6m55s). Repo-wide `tools/`-run: 1 flop in
`test_4d9_storage_safety` (quota-simulatie, pre-existing flaky —
ongeveer animationen).

**JS (MiniRacer-harness):** `animation-interactions` **PASS** +
runtime/dynamics/parameters/param-tween **4/4 PASS**.
(`animation-object-test`/`preview-bridge-test` falen al
vóór WP-22 — Node-`assert`/`Page`-afhankelijkheden, geen
MiniRacer-compatibel; niet aangeraakt.)

**WebView2 (echte preview, `animation_preview_qa.py`,
gelijkvormig):** **23/23 PASS** —
- `drag interaction moves parameter k: 1→0.79` (echte
  PointerEvents, delta-mapping live)
- `predict panel appears at at_ms` → pauze op t=9304,
  `fired=["predict_ratios"]`
- `predict choice clickable` → eerste (correcte) keuze →
  `predict answer gives feedback` ("Klopt — …")
- `choice panel appears at at_ms` + klik
- 0 JS-fouten, sliders/labels/scenes ongewijzigd

## 8. WebView2-bewijs

Screenshots in `tools/qa_artifacts/animation_preview/`:
`06_drag_apex.png`, `07_predict_panel.png`, `08_choice_panel.png`.
Owner-preview: MarwanAI WebView2 draait met de
'gelijkvormige driehoeken'-preview — alle accept_driver-stappen
PASS, screenshot `tools/qa_artifacts/owner_preview.png`.

## 9. Regressies

- Alle 6 catalogus-designs: `outcome_gate` ok; alleen
  gelijkvormig heeft `interactions` (test asserting de rest
  interactions-vrij).
- Slider-pad onaangeroerd: `setParameter` zelf is niet
  gewijzigd; interacties gebruiken dezelfde clamp/derived-keten.
- Whiteboard-playback: `animationObject.js` onaangeroerd —
  `interactions`-veld wordt genegeerd (documenteerde beperking;
  whiteboard-objecten zijn playback-only).
- MarwanAI-chat, Math Studio, preview-bridge: ongewijzigd;
  632 math-tests groen.

## 10. Bekende beperkingen

1. **Whiteboard-objecten** rendereren interacties niet — de spec
   wordt keurig opgeslagen en af-speeld, maar drag/predict/choice
   leven alleen in de preview-laag. Expliciete follow-up als
   whiteboard-interactie gewenst is.
2. **Tijdlijn-sweeps hebben voorrang** tijdens hun venster:
   slepen op `k` terwijl een `@param:k`-tween loopt wordt
   visueel overstemd tot de tween `@user` terugzet (bestaande
   semantiek, identiek aan sliders).
3. **Predict/choice zijn single-select**; `multiple` is in de
   validator toegestaan maar heeft geen UI-semantiek.
4. **Geen ongedaan-maken voor parameter-effecten** van keuzes —
   `set_param`-effecten zijn directe writes (zoals sliders).
5. **Measurement** is niet als eigen typegebouwd; slate aan op
   drag+live-labels.
6. Predict/choice-paneel is functioneel styled (inline CSS) —
   geen design-system-integratie.
7. `fired`/`resolved` leven per pagina-load; herladen de preview
   reset alle interactietoestanden (consistent met parameters).

## 11. Advies voor de volgende fase-2-stap

1. **Meting-interactie** (`type:"measure"`): sleep een meetlat /
   hoekboog; live `a′/a`-achtige ratio's uit param-bindingen —
   directe uitbreiding van het bestaande model.
2. **Whiteboard-pariteit** (alleen als owner dat wil):
   pointer-events in `animationObject`-rendering; zelfde
   `AnimationInteractions`-controller hergebruiken met
   page-coördinaten i.p.v. canvas-cam.
3. **Construction/step-reasoning** pas nabruik--evaluatie van
   drag/predict/choice in lespraktijk —Grotere state-machine,
   apart WP.
4. AI-spec-laag: `_AI_SPEC_PROMPT` uitbreiden met optionele
   `interactions`-generatie (nu alleen catalogus-designs hebben
   ze; de validator+gates staan al klaar).

## 12. Eindoordeel

**GO WITH LIMITATIONS.** De interactielaag is één gedeeld,
declaratief, py/js-gevalideerd model; drag/predict/choice werken
in echte WebView2 met pauze-semantiek, feedback en didactische
metadata; de gates erkennen interacties zonder didactische
leerfunctie. Beperkingen zijn expliciet (whiteboard-only
playback, sweep-vensters, single-select) en follow-up is
beschreven.
