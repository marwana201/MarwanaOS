# WP-MARWANAI-ANIMATION-12 — Echte Didactische Animatie, geen Bewegende Presentatie

Datum: 2026-02-14. Scope: kwaliteit van gegenereerde animaties —
echte visuele beweging, tekstminimalisatie, uitbreidbare
didactische kwaliteitspoort. Geen nieuwe engine, geen nieuwe
interactietypes, geen renderer-vervanging.

---

## 1. Audit van de renderer

**Bevinding: de runtime kon het al — de designs gebruikten het
niet.** `whiteboard/app/src/math/animationRuntime.js` ondersteunt
van meet af aan:

- `move`/`morph`/`set`/`camera`-events met `duration_ms` +
  `interpolation` (`linear`, `ease_in`, `ease_out`,
  `ease_in_out`, `step`) — `blend()` interpoleert getallen en
  objecten recursief.
- `@param:<naam>`-targets — timeline-events op parameters.
- `resolveDynamicScene` herberekent `{expr}`-bindings in élk
  entity-veld elke frame → parameter-gedreven geometrie.
- `point_refs`, `follow` (punt op curve), `locus`/`trace`.

**Twee echte gaten:**

1. `@param:`-events waren absoluut én momentaan — geen
   interpolatie over `duration_ms`, en het eindresultaat
   overschreef de gebruiker-ingestelde parameterwaarde.
2. De Python-engine (`core/math_animation_engine.py`, autoritatief
   voor Math Studio) kende `@param:`-targets helemaal niet →
   `KeyError` bij elke spec met parameter-tweens.

**Slideshow-oorzaak:** álle vier catalogus-builders emitteerden
uitsluitend `show`/`hide`/`highlight` — nul bewegings-events in
alle specs.

## 2. Didactische tekortkomingen (vastgesteld)

- Geen enkele spec had een `duration_ms > 0`-event: de
  "animatie" was een steppedioreeks.
- Tekstdruk: 17+ label/formula-entities in gelijkvormig,
  dubbele denk-labels, herhaalde uitleg.
- `didactic_check` mat alleen metadata — niet of er daadwerkelijk
  iets bewoog of hoeveel tekst er was.

## 3. Architectuurwijzigingen

**`animationRuntime.js`** — `@param:`-events tweenen nu over
`duration_ms` met easing; `to.value = "@user"` keert terug naar
de persistent ingestelde waarde (slider/definitie), zodat
playback de gebruiker-parameter nooit overschrijft.

**`core/math_animation_engine.py`** — gespiegelde `@param:`-
ondersteuning (zelfde tween + `"@user"`), parameters werken op
een lokale mapping per `state_at`-call; `_bind`/`_apply_derived`/
`_resolve_entities` parametrisabel gemaakt. `self.parameters`
(slider-toestand) blijft onaangeroerd.

**`animationPreviewApp.js`** — `state()` levert de geanimeerde
`parameters` mee; sliders en afgeleide-waarden syncen live tijdens
playback (behalve het input-element dat de gebruiker vastheeft).

**`didactic_check`** — twee nieuwe warningsdimensies:
- *beweging*: spec zonder enige getweenede motion →
  "geen doorlopende beweging — alleen een
  zichtbaarheidstijdlijn (slideshow-achtig)".
- *tekst*: >20 tekstobjecten, >600 tekens, of labels >120 tekens
  → waarschuwingen.

**`_AI_SPEC_PROMPT`** — documenteert nu `@param:`-tweens,
`duration_ms`/`interpolation` en `"@user"` zodat AI-specs echte
beweging kunnen maken.

## 4. Nieuwe mogelijkheden voor echte beweging

| Mechanisme | Effect |
|---|---|
| `@param:` + `duration_ms` + easing | Parameter continu tweenen → álle `{expr}`-bindings herberekenen live (geometry, labels, afgeleiden) |
| `"@user"`-sentinel | Tween terug naar de ingestelde waarde — parameterpersistente playback |
| Entity `move/morph/set` + duration | Bestaat al; bruikbaar voor labels/posities |
| didactic_check motion-metriek | Objectieve slideshow-detectie |

## 5. Voor/na — gelijkvormige driehoeken

**Voor (WP-11):** 43 entities, 17+ tekstobjecten, twee
tekst-denklabels, nul bewegings-events; alles appeared sequentieel.

**Na (WP-12):** 39 entities, ~15 tekstobjecten (vertex-labels,
6 lengtes, ratio, 1 denkprikkel, opdracht, miss, conclusie),
**3 `@param:k`-tweens**:

- `k: →0.35` (1.1s, krimpen) → `→0.92` (2.6s, groeien) →
  `→"@user"` (1.4s, terug) — de kleine driehoek krimpt en
  groeit continu terwijl álle 12 hoekmarkeringen, vertex-labels,
  lengtes en de ratio live herberekenen.
- Denkprikkel één keer, kort: "Denk na: welke zijden schalen
  mee?" vóór de sweep.
- Opdracht ongewijzigd didactisch: `k → b′ = target`,
  `miss` live.

**Pythagoras** (beide varianten): `@param:a`-sweeps — driehoek
en alle vierkanten groeien/krimpen continu, formules live.
**Oppervlakte vs omtrek**: `@param:h`-sweens — rechthoek groeit
terwijl area (kwadratisch) en perimeter (lineair) meetellen.

## 6. Tekstminimalisatie en metingen

- Verwijderd: `eq_ang`-formule, `think2`, `lab_big`,
  `lab_small`, lange denkzinnen → alle tekst is nu korte
  labels/formules of één opdracht.
- didactic_check tekstdichtheid: catalogus-specs ~250-400
  tekens, geen warnings.

## 7. Testresultaten

| Suite | Resultaat |
|---|---|
| `test_math_animation_designs.py` | **18/18** (+3 WP-12) |
| Brede batch (gen/engine/studio/preview/transfer/marwanai_*) | **269/269** |
| `js_harness.py` | **4/4** (+`animation-param-tween-test.js`: tween, easing, `@user`, param-persistentie) |
| WebView2 QA gelijkvormig | **14/14** (+"real motion during tween": canvas-signature verschilt mid-sweep) |
| WebView2 QA Pythagoras | **26/26** (+motion-check) |
| `test_math_studio_editor.py` (GUI) | **53/53** in 2:10 |
| Python-engine tween (handmatig) | k: 0.7→0.35→0.92→**0.7** (@user hersteld), geometrie volgt, bp live |

## 8. Screenshots/QA-bewijzen

- `tools/qa_artifacts/`: `04c_motion_mid.png` (mid-sweep),
  `04b_scene_bar.png`, `05_labels_endstate.png`,
  `owner_preview.png` — echte WebView2-frames.
- Canvas-hash-check in QA bewijst pixelverschil tijdens tween
  (gelijkvormig sig 2324325911→2934848008; Pythagoras
  712210399→1977818626).

## 9. Resterende beperkingen

- Entity-`points`-arrays interpoleren niet via `blend()` —
  beweging loopt via parameters, niet via directe punt-tweens.
  Voldoende voor alle huidige designs; een `morph`-op-punten
  zou phase-2 kunnen zijn.
- Overlappende tweens op dezelfde parameter zijn gedefinieerd
  (laatste wint per frame) maar catalogs tween niet overlappend.
- `"@user"` is spec-formaat-uitbreiding (additief, gevalideerd
  als generieke `to`-data); AI-prompt documenteert hem.
- Tekst-ime i18n van spec-content blijft NL (ongewijzigd).
- Ontoereikende onderwerpen (sinus, kwadratisch, …) geven nog
  steeds eerlijke clarify — geen grafiek-renderer.

## 10. Eerlijk advies

De animaties zijn nu **echte animaties**: een wiskundig
verschuijnsel (schalen, area's, verhoudingen) ontwikkelt zich
continu voor het oog, met live herberekende labels en
interactieve sliders die dezelfde constructie-besturen. De
sliders syncen nu mee tijdens playback. Tekst is teruggebracht
tot labels/formules/korte aanwijzingen. De didactische poort
herkent slideshow-specs objectief.

**Voor owner acceptance:** de preview staat live open
(gelijkvormige driehoeken) — de k-sweeps op ~3.6s en ~4.8s zijn
de beslissende visuele test: de kleine driehoek moet zichtbaar
krimpen en groeien terwijl de marks meebewegen.

**Eindoordeel: GO WITH LIMITATIONS** —(awaiting owner review van
de nieuwe bewegingslaag).
