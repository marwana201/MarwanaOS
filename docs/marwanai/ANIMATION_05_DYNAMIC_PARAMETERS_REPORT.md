# WP-MARWANAI-ANIMATION-05 — Dynamic Parameters & Live Mathematical Interaction

**Status:**implemented + tested (unit/integratie/niveau-V8-JS). Geen commit, geen release.
**Datum:** 2026-12-12 · Branch ongewijzigd, HEAD `73a594d`, ~608 WIP-paden (was 594; +nieuwe test/harness/rapportbestanden). Geen bestaande WIP overschreven.

---

## 1. Architectuuranalyse

De JS-runtime (`whiteboard/app/src/math/animationRuntime.js` + `animationDynamics.js`)had al `parameters`, `setParameter`, `{param}`-interpolatie en `resolveDynamicScene` — maar builders emitteerden `parameters: {}` en `bind()` produceerde **altijd strings** (ongeschikt voor coördinaten). De Python-engine (`core/math_animation_engine.py`) had het parameters-concept helemaal niet.

Oplossing binnen bestaande architectuur — geen nieuwe engine/renderer:

- **Binding-syntax uitgebreid** (geen schema-breuk): een string die **exact** `{expr}` is (`{a}`, `{-a}`, `{a+b}`, `{(a+2*b)/2+1}`) evalueert numeriek via de bestaande veilige `parseExpr`; `{name}` in langere strings blijft tekst-interpolatie (`"a = {a}"` → `"a = 5"`).
- **Afgeleide parameters**: parameterdefinitie met `expr` wordt na elke wijziging herberekend (max 4 passes voor ketens). Afgeleide parameters zijn **readonly** voor `set_parameter`.
- Python-engine mirror't hetzelfde gedrag (`set_parameter`, `_apply_derived`, `_bind`) zodat tests en eventuele Python-consumers identieke states zien.

## 2. Parameterimplementatie

| Laag | Gewijzigd |
|---|---|
| `core/math_animation.py` | `_validate_coordinates` accepteert num. **of** binding; `_validate_binding` eist gedeclareerde params; `_validate_parameters` valideert `expr` (self-ref, onbekende refs, syntax-probe via `math_visualizer.parse_expr`, builtin-whitelist = doorsnede JS/Python-parsers) |
| `core/math_animation_engine.py` | `parameters` + `set_parameter` (clamp+step, derived-reject) + `_apply_derived` + `_bind`/`_resolve_entities` in `state_at`; `SceneState.parameters` |
| `whiteboard/app/src/math/animationDynamics.js` | `WHOLE_BINDING`/`evalBindingExpr` in `bind`; nieuwe `applyDerivedParameters`; `clampParameter` afronden (1e6) tegen stap-snap-ruis |
| `whiteboard/app/src/math/animationRuntime.js` | constructor + `stateAt` passen derived toe; `setParameter` rejected `expr`-params en triggert herberekening |

## 3. Pythagoras-builder (`core/math_animation_gen.py`)

`_pythagoras_spec(a,b)` is parametrisch: a,b ∈ [1,20] (stap 0.5), c = `sqrt(a*a+b*b)` afgerond op 2 decimalen. Parameters: `a`, `b` (bewerkbaar) + `c`, `a2`, `b2`, `c2` (afgeleid). Alle entity-coördinaten (driehoek, zijden, drie vierkanten, labelposities) zijn `{expr}`-bindings; labelteksten interpoleert live (`"a = {a}"`, `"a² = {a2}"`, `"a² + b² = c² → {a2} + {b2} = {c2}"`). `coordinate_system` is vast over het volledige sliderbereik ([-24,44]×[-24,50]). `math.c_exact` markeert exacte tripels; niet-gehele combi's zijn nu **eerlijk** (c=13.42 voor 6-12, geen valse exactheid).

Geteste combinaties: 3-4-5, 5-12-13, 6-8-10, 8-15-17, 15-20-25 + niet-geheel (5.5→c=13.2).

**Patches:** `_patch_pythagoras_sides` muteert nu **in-place** de parameterwaarden (geen rebuild; entities/timeline/id's identiek), staat decimalen toe ("a naar 6,5") en rejected buiten bereik. `_patch_scale` schaalt parameter-`value`s (min/max/step = slider-bereik blijven vast) en herberekent afgeleiden via `eval_parameter_expr`; camera-bounds schalen alleen bij niet-parametrische specs.

**Preview-sync:** `_animation_edit` en undo roepen `_animation_sync_preview` aan → `update_animation` naar een open preview (fail-silent). Sliders in de preview zijn preview-lokaal en creeren **geen** document (vereiste §6).

## 4. Sliderinterface (`animation-preview.html` + `animationPreviewApp.js`)

Compact paneel onder de transport-controls: per bewerkbare parameter een(range + naam + live waarde); afgeleide parameters als read-only "afgeleid"-rij met live waarde. Events: `input` → `runtime.setParameter` → `render()` direct (geen host-roundtrip, playback-positie behouden, canvas hertekent). Dezelfde pagina bedient MarwanAI-preview én Math-Studio-preview. Compact inline-styling consistent met de bestaande minimale pagina; geen framework toegevoegd.

**Bugfix:** `_camera()` berekent nu echte fit op `scene.coordinate_system` — de oude cam `{x:w/2,y:h/2,z:32}` plaatste alle geometrie buiten beeld (echte defect, nu hersteld).

## 5. Dependency propagation & renderintegratie

Bij `set_parameter`: clamp → params updaten → `applyDerivedParameters` (c,a2,b2,c2) → `stateAt` replay't timeline → `resolveDynamicScene` bind't alle entity-velden → renderer tekent. Playback-positie, timeline-zichtbaarheid en `@param:`-events blijven intact. Whiteboard (`animationObject.js`) en Math-Studio gebruiken dezelfde `AnimationRuntime` → bindings resolven overal identiek.

## 6. Testresultaten

- **Python unit:** `test_math_animation_gen.py` **71 PASS** (waaronder 10 nieuwe ANIMATION_05-tests: declaraties, bindings, param-waarden, propagatie, readonly, non-integer, patch-in-place, range-reject, binding/expr-validatie).
- **Python engine/studio/preview:** `test_math_animation_engine.py`, `test_math_animation_studio.py`, `test_math_animation_preview*.py` — PASS.
- **Regressie:** 203 tests (animatie-stack + marwanai-web + G4.7-les) PASS; 152 tests (studio/r4) PASS; `test_marwanai_web_r4e.py::test_engine_shutdown_cancels_everything` 1× flaky-timing, **isolaat PASS** (geen regressie).
- **JS (V8 via py_mini_racer):** `tools/js_harness.py` (nieuw) laadt de échte ES-modules in een IIFE-shim. **animation-parameters-test.js PASS** (nieuw: init-derived, bindings, setParameter-propagatie, readonly, clamp/stap, rapide reeks, playback-behoud, @param-timeline) + animation-dynamics + animation-runtime **PASS**. `animation-object-test.js` niet runnable (vereist `Page`-app-deps — bestaand, geen regressie).
- **E2E spec→JS:** de echte gegenereerde Pythagoras-spec (5-12-13 → 3-4-5 → 8-15-17 → 5.5/12) door `AnimationRuntime` in V8: alle asserties PASS.

## 7. Visuele verificatie

**Gedeeltelijk:** wiskunde, bindings en runtime zijn in V8 bewezen; canvas-render en slider-DOM zijn **niet** in een echte browser visueel QA'd (geen Node/browser-automatisering locally; WebView2-preview is handmatig). `animation-preview.html` is syntax-geldig geladen in de harness. Recommend: owner opent preview → sliders voor a/b, c read-only, formule live.

## 8. Gewijzigde/nieuwe bestanden

- `core/math_animation.py` — binding/expr-validatie
- `core/math_animation_engine.py` — parameters, derived, binding-resolutie
- `core/math_animation_gen.py` — parametrische Pythagoras-spec, in-place side-patch, param-aware scale
- `apps/marwanai_web/chat_engine.py` — `_animation_sync_preview` (edit+undo)
- `whiteboard/app/src/math/animationDynamics.js` — whole-binding eval + `applyDerivedParameters` + clamp-rande
- `whiteboard/app/src/math/animationRuntime.js` — derived-wiring, readonly-setParameter
- `whiteboard/app/src/math/animationPreviewApp.js` — slider-panel, camera-fit
- `whiteboard/app/animation-preview.html` — `#params`-sectie
- `tools/test_math_animation_gen.py` — bijgewerkte + nieuwe tests
- **Nieuw:** `whiteboard/app/test/animation-parameters-test.js`, `tools/js_harness.py`
- **Rapport:** dit bestand

## 9. Beperkingen & restricties

- Sliderwijzigingen zijn preview-lokaal; ze landen pas in het document na een chat-edit of lesplaatsing (bewuste keuze §6).
- `expr`-builtins beperkt tot de JS∩Python-parity-verzameling (sin…ceil, pi/e/tau, x); `min/max/pow` bewust uitgesloten (arity-verschil tussen parsers).
- Parameternamen in exprs zijn case-gevoelig (`\b`-substitutie); builder gebruikt lowercase.
- `set_parameter`-hostcommando kan afgeleiden niet zetten (JS-runtime reject → ack-error, eerlijk).
- Geen visuele browser-QA (zie §7); LaTeX-modal-blokkade ongewijzigd → geen handmatige preview gestart.
- `py_mini_racer` is in `.venv` geïnstalleerd voor de JS-harness (geen repo-config-wijziging); node blijft afwezig.

## 10. Advies volgende fase

1. Owner-acceptatie: preview openen, a/b-sliders bewegen, c afgeleid, 3-4-5/5-12-13/8-15-17/5.5-12 .
2. Optioneel: sliderposities optioneel in spec persisteren bij "zet in les" (nu preview-lokaal).
3. Providerspecs (AI-fallback) kunnen dezelfde `expr`-mechaniek gaan gebruiken — validatie is al generiek.
4. `js_harness.py` kan in CI/ui-testmatrix worden opgenomen als node-arrays ontbreken.

**Stopcriterium:** implementación + tests afgerond. Geen preview, commit of release. Wacht op owner review.
