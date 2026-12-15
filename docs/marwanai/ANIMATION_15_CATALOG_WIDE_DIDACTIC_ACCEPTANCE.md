# ANIMATION_15 — Didactic Animation Quality & Catalog-Wide Acceptance

**Status:** GO WITH LIMITATIONS — awaiting owner review
**Scope:** catalogusbrede evaluatie + gerichte verbetering van
werkelijk aangetoonde tekortkomingen. Geen nieuwe engine,
geen nieuwe interactietypen.

---

## 1. Audit van de animatieketen

| Schakelfase | Bevinding |
|---|---|
| Intent/topic | `extract_topic` + `_TOPIC_RE` → topic_key;ongebruikte requests → eerlijke clarify (`AnimationSpecError`) |
| Topic fidelity | `_designs_for` matcht op geëxtraheerd topic, niet op request-tekst (WP-09) |
| Didactisch ontwerp | 4→**6** designs in `_DESIGNS`; `didactic_check` met errors/warnings |
| Scenes | metadata + klikbare chips (WP-10) |
| Beweging | `@param:`-tweens + entity move/morph (WP-12) |
| Parameterbinding | `{param}` in coordinaten, expressies, curve-expressies |
| Tekstlayout | WP-13/14: twee-pass, ~120 kandidaten, ink-bitmap, stabiliteit |
| Playback/preview | sliders syncen tijdens tweens; scene-seek |
| Conversational editing/undo | ongewijzigd, regressie-dekking |
| Math Studio/Whiteboard | zelfde renderer; overdracht ongewijzigd |

**Resterende architectonische bevinding:** de renderer kon
`curve`-entities(plot via `graphRuns`/`parametricRuns`) al
-renderen, maar `fitBounds()` in `animationPreviewApp.js` las
alleen `points`/`position` — een grafiek-specified zou buiten
de camera vallen. Opgelost (zie §3).

## 2. Catalog-wide evaluatie

Getest via échte WebView2-QA (`tools/animation_preview_qa.py`,
18–30 checks per spec, inclusief per-frame labelscan over
8–10 frames en exacte pixel-diff voor beweging).

| # | Onderwerp | Design | Wiskunde | Beweging | Didactiek | Layout | Oordeel |
|---|---|---|---|---|---|---|---|
| 1 | Gelijkvormige driehoeken | `gelijkvormig_driehoeken` | correct (k-sweeps, afgeleiden) | 3× `@param:k` | Scenes A–F,.didact_check schoon | 17 labels, 0 overlap/covers | **PASS** |
| 2 | Stelling van Pythagoras | `pythagoras_areas` + `pythagoras_klassiek` | correct (a,b→c afgeleid) | 2× `@param:a` | surface-bewijs vs. klassiek | 7 labels, 0/0 | **PASS** |
| 3 | Oppervlakte vs. omtrek | `oppervlakte_vs_omtrek` | correct (kwadratisch vs. lineair) | 2× `@param:h` | kerninzicht meetbaar | 5 labels, 0/0 | **PASS** |
| 4 | Lineaire functies | `functie_lineair` **(nieuw)** | y=ax+b correct | 7 tweens (xs/a/b) | ricoef+startpunt | 3 labels, 0/0 | **PASS** |
| 5 | Kwadratische functies | `functie_kwadratisch` **(nieuw)** | y=ax²+b correct | 7 tweens | opening+verschuiving | 3 labels, 0/0 | **PASS** |
| 6 | Vergroten en verkleinen | → `gelijkvormig_driehoeken` | scale-factor k | idem | idem | idem | **PASS WITH LIMITATIONS** — thematischweldegelijk scale-factor, maar 'vergroten' alsStandalone-topic (bijv./photo's centimeter→meter) is breder dan twee driehoeken |
| 7 | Zelfgekozen | self-pool (nu 5 entries) | per design | per design | per design | per design | **PASS** — `bedenk zelf een animatie` leverde `functie_lineair` |

**Bewust niet ondersteund (eerlijk):** cirkel, sinus, breuken,
differentiaalvergelijkingen e.d. → `AnimationSpecError` met
heldere clarify-vraag. Geen nepsupport — de generator fantaseert
geen grafieken of formules.

## 3. Uitgevoerde verbeteringen (alleen uit evaluatie)bvloeiend

1. **`core/math_animation_designs.py`** — twee nieuwe designs:
   - `_functie_spec('lineair')` → `y = {a}·x + {b``, domein [-8,8],
     params a (−3..3), b (−8..8), **xs** (punt-op-grafiek via
     `data.follow.kind='curve'`); 7 tweens: punt-MSweep →
     a-sweep (rotatie/helling) → b-sweep (verticaal).
   - `_functie_spec('kwadratisch')` → `y = {a}·x² + {b`, domein
     [-3.5,3.5], a (−1.5..1.5); zelfde boog, didactiek gericht op
     opening/spitsheid/verschuiving.
   - Registratie in `_DESIGNS` + `_SELF_IDEA_POOL` (nu 5).
   - Topic-regex's met `ax(?!\^)`-guard zodat 'y=ax²' niet als
     lineair matcht.
2. **`whiteboard/app/src/math/animationPreviewApp.js`** —
   `fitBounds()` sample nu `curve`-expressies (param-gebonden,
   `parseExpr`, 48 punten) en `axes`-pijl-lengte → grafieken
   blijven in beeld tijdens sweeps; camera stabiel (geen
   sprongen).
3. **`tools/animation_preview_qa.py`** —
   - `IS_PYTH` detecteert nu `spec.math.topic==='pythagoras'`
     (was: presence van param 'a' → foute positieven op
     functie-specs met a/b).
   - Beweging-check gebruikt **exacte pixel-diff** i.p.v.
     gesamplede hash — een kleine stip (pt op grafiek) werd
     eerder tussen de samples gemist.
4. **`tools/test_math_animation_designs.py`** — topic-fidelity-
   test geüpdatet: 'lineaire functies' is nu wél ondersteund;
   unknown-topic coverage ipv 'differentiaalvergelijkingen'.
5. **Tekstfixes** — te lange conclusie-labels ingekort
   (kwadra-concl ~110 tekens → ~75; lineair ~45) na een echte
   `labels inside canvas`-FAIL op 800×480.

## 4. Testresultaten

| Suite | Resultaat |
|---|---|
| WebView2 QA gelijkvormig | **18/18** |
| WebView2 QA pythagoras (areas) | **30/30** |
| WebView2 QA pythagoras (klassiek) | **30/30** |
| WebView2 QA opp/omtrek | **18/18** |
| WebView2 QA lineair **(nieuw)** | **18/18** |
| WebView2 QA kwadratisch **(nieuw)** | **18/18** |
| Python animatie-tests (9 bestanden) | **152/152** |
| js_harness | **4/4** |
| Render-prestatie (live meting) | **3.4 ms/frame** (~290 fps capacidad) |
| Label-stabiliteit (40 seeks tijdens tween) | **0 sprong-frames** |

Per-frame scans (WP-14-checks) op alle 6 specs: **0
label-label-overlaps, 0 labels buiten canvas**; max ink-cover
0.07 (Pythagoras-randpixel), 0.00–0.04 elders.

## 6. Visuele bewijzen

`tools/qa_artifacts/animation_preview/`:
- Meetkundig: `05_labels_endstate.png` (gelijkvormig),
  `04d_label_layout.png` (pythagoras).
- Continue verandering: `04c_motion_mid.png` + `04e_mid_animation.png`
  per spec — bij de functie-specs is de curve-tussentijdse
  hertekening zichtbaar.
- Beperking: clarify-antwoord is tekstueel (geen canvas);
  geverifieerd via `AnimationSpecError`-tests.

Live owner-preview: herstart met `animatie over lineaire
functies` (de nieuwe capable-topic) — alle driver-stappen PASS,
screenshot `tools/qa_artifacts/owner_preview.png`.

## 7. Resterende beperkingen

- **EN-labels**: entity-tekst is NL-only literals in specs
  (preview-chrome is i18n). Didactische inhoud is NL — consistent
  met het product, maar geen EN-content.
- **'Vergroten en verkleinen'** mapped op de driehoek-schaal-
  factor; bredere scale-concepten (plattegronden, patronen) hebben
  geen eigen design.
- **Camera**: fitBounds samplet 5 tijdstippen; extreme
  parametercombinaties buiten die frames kunnen net buiten
  beeld (--randgeval).
- **curve**: geen assen-labels/grid—functionele grafiek, geen
  VOLLEDIGE analitische weergave (geen asymptoot-labels e.d.).
- **Whiteboard-playback** gebruikt een eigen camera-route
  (`animationBounds`); fitBounds-fix geldt voor de preview —
  whiteboard-er-ervaar words niet uitdrukkelijk getest voor
  curve-specs.

## 8. Advies over afsluiting fase 1

Fase 1 (didactisch sterke animaties) is **inhoudelijk gereed**:
6 catalogus-ontwerpen, echte continue beweging, gevalideerde
tekstlayout op frame-niveau, ehrlijke topic-fidelity, en een
QA-harness die visuele acceptatie objectief meet. De
beperkingen in §7 zijn bewuste scope-keuzes (NL-content,
geen grid-af geography), geen blokkerende deficiënties.

**Aanbeveling: GO voor owner acceptance van fase 1.** Fase 2
(interacties) en fase 3 (whiteboard-lessen) worden niet
gestart — conform roadmap awaits expliciete opdracht.
