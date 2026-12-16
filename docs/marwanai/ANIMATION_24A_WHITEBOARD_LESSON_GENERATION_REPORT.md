# ANIMATION_24A — Whiteboard Lesson Generation: Architecture & First Vertical Slice

**Status: GO** — fase 3 van start: een gevalideerd, declaratief lesmodel
bestaat, de referentieles (loodrechte middellijn) wordt als bewerkbare
multi-page Whiteboard-les geplaatst, de animatie draait erin, en
opslaan/heropenen over een host-herstart heen is bewezen.

Datum: 2026-12-15 · WP: WP-MARWANAI-ANIMATION-24A
Scope: architectuur-inventaris + capability matrix + eerste vertical
slice. Geen generieke AI-lesgeneratie, geen nieuwe objecttypes, geen
wijzigingen aan de animatie-engine of Teacher-Led Classroom Mode.

---

## 1. Bestaande architectuur (inventaris)

De relevante pipeline is volledig in kaart gebracht door de code te
lezen, niet aanname:

| Laag | Component | Rol |
|---|---|---|
| Verzoek | `apps/marwanai_web/*` + `apps/marwana_chat_parts/lesson_flow.py` | Docent typt lesverzoek; de chat floot het door de les-workflow. |
| Workflow | `core/lesson_workflow.py` | Request → plan → `LessonWorkflow` (status `preview` → `done`). Bevat preview-tekst, spec en placement-pad. Nieuw: `designed`-vlag + `_build`-hook die designed lessen vóór de generieke profiel-/sectie-pipeline kiest. |
| Lesmodel | `core/math_lesson.py` (**nieuw**) | `DesignedLesson`-catalogus: declaratieve, gevalideerde les als reeks didactische pagina's met native whiteboard-items + optionele MarwanaMathAnimation. |
| Validatie | `core/lesson_whiteboard.validate_lesson_spec` | Structurele spec-check (Python-spiegel van de JS-checks): title, pages, item-soorten, background/format, `target_document_id`. Onbekende item-soorten → expliciete problems, nooit stille discard. |
| Plaatsing | `POST /__wb_lesson` → `insertLesson()` in `whiteboard/app/src/main.js` | Maakt een echt document aan met pagina's; items via `insertExternal`/native object-factories (`createAnimationObject` voor `kind:"animation"`). Resultaat via `/__wb_lesson_result`. |
| Rendering | Quickdraw-editor per pagina + math-overlay | Native objecttypes; selecteerbaar en bewerkbaar. |
| Animatie | `MarwanaMathAnimation`-object met volledige fase-2-spec (timeline, entities, interactions, presentation) | Afspelen via `window.__wb.playAnimation/pauseAnimation/seekAnimation/stopAnimation`; position_ms wordt terug in props geschreven. |
| Persistentie | docStore + `/__wb_state_report` read-back | Document overleeft host-herstart; `document_id`/`page_count`/`page_names` zijn live te verifiëren. |

**Gapanalyse:** er was géén component die een *les* (meerdere
didactische pagina's met eigen doel) beschreef — alleen losse
animatie-specs en generieke sectie-profielen. `lesson_workflow` had
wél alle hooks (preview → approval → placement) die hergebruikt
konden worden. Geen tweede animatie-engine nodig: de fase-2-spec
wordt ongewijzigd ingepakt als `animation`-item.

## 2. Capability matrix

| Capability | Existing support | Generation support | Required work |
|---|---|---|---|
| Text and headings | ✅ native `text`-items (size/color) | ✅ `_t()`-helper in math_lesson | — |
| Mathematical formulas | ✅ native `formula`-items (LaTeX) | ✅ `_f()`-helper | — |
| Geometry | ✅ `segment`, `point` (+circle/triangle/polygon/ellipse in contract) | ✅ `_seg()`/`_pt()` met labels | — |
| Graphs | ✅ `function`-item + math-config | niet gebruikt in slice (ontwerpkeuze) | toekomst: functie-les |
| Concept maps | ✅ conceptmap-module bestaat | niet gebruikt in slice | toekomst |
| Animations | ✅ `MarwanaMathAnimation` + playback-API | ✅ spec uit fase-2-catalogus, `validate_or_raise` | — |
| Multi-page lessons | ✅ `pages[]` in les-spec + insertLesson | ✅ `DesignedLesson.pages` met `purpose` | — |
| Books/chapters | ⚠️ document/pagina's wel; expliciete book/chapter-hiërarchie als zodanig niet apart gevalideerd | niet gebruikt | latere WP |
| Images/visual explanations | ✅ images/pdf-import in whiteboard | niet gebruikt in slice | — |

Geen objecttype is "verzonnen": de slice gebruikt alleen
`text`, `formula`, `segment`, `point` en `animation` — allemaal
bevestigd in `validate_lesson_spec`'s `allowed`-set en in de
delivery-test (`native + bewerkbaar`).

## 3. Lesmodelspec (ontwerp)

`DesignedLesson` (`core/math_lesson.py`):

- `key`, `title`, `topic`, `objective`, `duration_min`,
  `education_level`, `year_group`, `difficulty_level`.
- `pages`: `[{name, purpose, items}]` — `purpose` is didactische
  metadata (preview + validatie), wordt NIET naar de whiteboard
  gestuurd; alleen `name` + `items` gaan in de payload.
- `animation`: `{key, spec, page_index}` — optioneel; de spec is de
  gevalideerde fase-2 MarwanaMathAnimation (interactions +
  presentation blijven intact).
- `warnings`: niet-lege tuple → visible in preview.

Item-helpers produceren neutrale whiteboard-items in
page-coördinaten (`x`,`y`,`width`,`height`): `_t` (text),
`_f` (formula/LaTeX), `_seg` (segment), `_pt` (point+label),
`_animation_item` (animation-spec).

Validatie (`validate_lesson`): titel/topic/objective aanwezig,
≥1 pagina, items gekende `kind`s, animatie-pad wijst naar een
bestaande pagina, spec door `validate_or_raise`. Onbekende
objecttypes → expliciete foutregel, geen silent skip.

`for_request(message)` matched lessen op trefwoorden
(`_DESIGNS`-catalogus; presently alleen `middellijn`) en valt
anders terug op `None` → bestaande generieke pipeline. Catalogus is
bewust klein: alleengeverifieerde classroom-ontwerpen.

## 4. Whiteboard-integratie-ontwerp

```
docent: "les over de loodrechte middellijn"
  → lesson_workflow._build
      → math_lesson.for_request() → DesignedLesson
      → to_payload() → validate_lesson_spec() → LessonWorkflow(designed=True)
  → preview (preview_text: paginanamen, doel, animatie-pagina)
  → docent keurt goed (bestaand placement-pad)
  → wb.deliver_lesson(payload) → /__wb_lesson
  → insertLesson() → echt document, 5 pagina's, native items
  → animatie object met volledige spec → play/pause/seek/stop
```

`apply_edit` weigert structurele chat-bewerkingen voor designed
lessen met een duidelijke melding: het ontwerp is vast;
nascholing gebeurt in het Whiteboard-document zelf. Bestaande
lesflow (preview → approve → place) is ongewijzigd hergebruikt —
geen parallel approval-systeem.

## 5. Vertical slice (geïmplementeerd)

Referentie: **loodrechte middellijn**, 5 pagina's:

1. **01 — Introductie** — titel, doel, vraagstuk, segment AB + punten A/B.
2. **02 — Verkenning** — midden M, `MA = MB`-formule, klassikale vraag.
3. **03 — Animatie** — docentinstructie + `MarwanaMathAnimation`-object
   (560×340) met de volledige fase-2-spec: construct, class_question,
   predict, presentation-moments.
4. **04 — Redenering** — `PA = PB`, `d(P,A) = d(P,B)`, R-tegenvoorbeeld.
5. **05 — Conclusie** — definitie als verzameling + opdrag.

Alles Teacher-Led: beknopte digibord-tekst, formules als dragende
wiskunde, animatie als één instrument met expliciete
"de docent bepaalt het tempo"-instructie.

## 6. Editing & persistence

- Objecten zijn native math-objecten: `type` + `pts` aanwezig,
  `locked !== true` → selecteerbaar/bewerkbaar (GUI-check).
- Pagina's actief te wisselen via `activatePage`; puppetspeed:
  `playAnimation` → `position_ms` loopt op; `pause/seek/stop`
  crash-vrij (GUI-check, pos 0 na stop).
- **Host-herstart:** na `/__wb_shutdown` + respawn herlaadt de
  webapp hetzelfde document (`document_id` + `page_count=5` via
  `/__wb_state`), en `window.__wb.doc.pages[2]` bevat nog steeds
  het animation-object met `format: MarwanaMathAnimation` —
  spec, interacties en presentation volledig intact.
- Onbekende items worden door `validate_lesson`/`validate_lesson_spec`
  gerapporteerd; de delivery rapporteert `skipped_items`/`errors`
  (leeg in de test).

## 7. Wiskundige validatie

De ingepakte animatie-spec is de fase-2-gevalideerde
`loodrechte_middellijn`-design (`validate_or_raise` in
`_animation_spec_for`): M exact midpoint, constructloodrecht,
PA=PB=10.0 exact (WP-23D `snap_exact`), class_question op 7000ms,
predictinteractie. Lesformules `MA = MB`, `PA = PB`,
`d(P,A) = d(P,B)` consistent met de animatie-inhoud. Geen
nieuwe wiskunde geïntroduceerd — de les omlijst de
gevalideerde animatie.

## 8. Geautomatiseerde testresultaten

| Suite | Resultaat |
|---|---|
| `pytest tools/test_math_animation*.py tools/test_math_lesson_24a.py tools/test_lesson_workflow*.py tools/test_lesson_whiteboard*.py` | **320 PASS** |
| `tools/test_math_lesson_24a.py` (nieuw) | 19/19 — model, payload, validatie-fouten, matching, preview |
| `tools/js_harness.py` (7 modules) | 7/7 PASS — fase-2 ongewijzigd |
| `tools/math_lesson_24a_gui.py` (WebView2, echt venster) | **21/21 PASS** |

GUI-dekking: deliver_lesson ok, document_id, page_count=5, geen
skipped items, 5 pagina's met correcte namen, objecten per pagina,
animation-object met alle 3 interactietypes, native+bewerkbaar,
play/pause/seek/stop, 3 canvas-screenshots, host-herstart +
document-herlading + animatie-persistentie.

Losse observatie: `tools/test_4d9_storage_safety.py::test_02`
flakerde één keer (`save_state` 'saving' i.p.v. 'saved' — race in
wachtlogica, unrelated aan dit WP; niet aangepast binnen scope).

## 9. WebView2-bewijs

Echte pywebview-host (poort 47832), echte DOM-eval via
`/__wb_eval`, canvas-composite screenshots:

- `tools/qa_artifacts/lesson24a/p1_introductie.png` (93 KB)
- `tools/qa_artifacts/lesson24a/p3_animatie.png` (94 KB)
- `tools/qa_artifacts/lesson24a/p5_conclusie.png` (85 KB)

Alle drie uniek per pagina (md5 0dd583…, 681565…, 5493fc…) —
vd. voorheen identiek door verborgen venster (rAF stil → canvas
behield laatste frame). Fix in de test: `/__wb_show` +
`visibilityState==='visible'` + active-page-poll + render-marge.
Per-laag-debug (`debug/p*_l*.png`) toonde: `qd-canvas` bevat de
pagina-content, `qd-overlay`/`math-overlay`/`instrument-layer`
transparent.

## 10. Bekende beperkingen

- **Catalogus = 1 ontwerp.** Alleen `loodrechte_middellijn` is een
  DesignedLesson; andere animatie-designs (pythagoras,
  gelijkvormig, functies) hebben nog geen lesontwerp → die vallen
  terug op de generieke pipeline. Dat is bewust (only verified
  designs).
- **Geen chat-editing** voor designed lessen (guard in
  `apply_edit`); docent past pagina's in het Whiteboard aan.
- **`purpose` is metadata** — de whiteboard toont alleen
  naam/items; het didactische doel wordt niet als sidebar-context
  getoond. Eventueel later: purpose in page-notities.
- **Geen teacher-preview van de les** als aparte stap: de bestaande
  lesson-flow preview (tekstsamenvatting) is de goedkeuring; er is
  geen visuele pagina-preview vóór plaatsing. Mogelijke WP-24B.
- **Boeken/hoofdstuk-hiërarchie** is niet apart gevalideerd;
  de slice produceert één document met 5 pagina's.
- ** interacting in les**: de animatie-interacties (construct,
  predict, class_question) werken in de whiteboard-context via de
  bestaande animation-object runtime; er is geen les-specifieke
  gating (bv. "alleen docent mag construct starten").

## 11. Aanbevolen volgende stap

**WP-24B — lescatalogus uitbreiden + visuele les-preview:**
ontwerpen voor pythagoras_klassiek, gelijkvormig en één
functie-les; plus een whiteboard-les-preview (read-only render van
de spec-pagina's) tussen approval en placement. Daarna: teacher-
flow in MarwanAI chat end-to-end vanaf tekstanvraag tot
geopende whiteboard-les.

---

## Owner acceptance

1. Open MarwanAI → vraag: **"les over de loodrechte middellijn"**.
2. Controleer de preview: 5 pagina's, animatie op pagina 3.
3. Bevestig plaatsing → Whiteboard opent met "Les: de
   loodrechte middellijn".
4. Blader door de pagina's; speel de animatie af op pagina 3
   (construct → class_question → predict;-docent tempo).
5. Herstart de Whiteboard-host → heropen het document: les en
   animatie moeten intact zijn.
6. Probeer een chat-edit ("maak er 3 pagina's van"): wordt 
   geweigerd met uitleg.

Artefacten: `tools/qa_artifacts/lesson24a/*.png`,
`tools/test_math_lesson_24a.py`, `tools/math_lesson_24a_gui.py`,
`core/math_lesson.py`.
