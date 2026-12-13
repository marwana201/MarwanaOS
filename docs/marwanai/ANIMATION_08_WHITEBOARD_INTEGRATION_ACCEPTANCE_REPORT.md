# WP-MARWANAI-ANIMATION-08 — Whiteboard Integration & End-to-End Acceptance

**Datum:** 2026-12-13 · **Status:** technisch PASS / owner-acceptatie OPEN (bewust gedeferd — zie §8)

## 1. Preflight & Git

- Branch `main`, HEAD `aff8f6e`; ~680 WIP-paden onaangeroerd.
- Geen commit/push/tag/reset — alle animatie-/GeoGebra-WIP behouden.
- Bestudeerd: ANIMATION_01 t/m 07-rapporten, `insertLesson`,
  `_validateLessonPayload`, `_convertExternalItems`,
  `deliver_lesson`, `whiteboard.add_lesson`, G4.7-lesflow.

## 2. Kernbevinding: echte defecten gevonden én opgelost

### 2.1 P0 — animatie-les_placeering kon nooit landen

`_validateLessonPayload` in `whiteboard/app/src/main.js` had een
`KINDS`-whitelist zónder `'animation'`. Elke lespayload met een
`kind:"animation"`-item faalde met `p0i1_onbekend_kind` — de
animatie zelf werd als "overgeslagen item" geteld. Python-kant
(`validate_lesson_spec`, `math_whiteboard_transfer`) stond het wél
toe, dus de defect zat exact op de JS-grens.

**Bewijs:** de gevalideerde functie los gedraaid in V8
(`tools/_tmp_validate_anim.js`): `OK=false ERR=p0i1_onbekend_kind`.
Echte WebView2-host: `{"ok": false, "error": "p0i1_onbekend_kind"}`.

**Fix:** `'animation'` toegevoegd aan `KINDS` + structurele
payload-eis (`it.spec` moet object zijn). Na fix, echte
WebView2-host (pywebview, `apps.whiteboard_window`):
`{"ok": true, "document_id": "c5728468-…", "object_count": 2}` —
intro-tekst + animatie-object worden echt gecommit.

### 2.2 Bestaande-les ondersteuning (nieuw)

`whiteboard.add_lesson` kon alleen NIEUWE documenten maken.
End-to-end `target_document_id` toegevoegd:

- **JS** (`main.js`): `_validateLessonPayload` parseert
  `target_document_id` (string ≤80); `insertLesson` opent het
  bestaande document via `docStore.openDocument`, voegt de
  payload-pagina's daaraan toe, spaart Theme/wijzigt niet
  ongevraagd. Onbekende id → `document_bestaat_niet`.
  `page_count` in het resultaat rapporteert nu `doc.pages.length`
  (was: aantal toegevoegde pagina's — fout bij target-mode).
- **Python** (`lesson_whiteboard.validate_lesson_spec`): optionele
  `target_document_id` gevalideerd (str, ≤80).
- **`math_animation_gen`**: `animation_lesson_payload(build,
  target_document_id=…)` + `lesson_placement_request(…,
  target_document_id=…)`.
- **`chat_engine`**: `_ANIM_EXISTING_LESSON_RE` ('bestaande/huidige/
  dezelfde lopende les', 'aan de les') →Resolution van het open
  document via `whiteboard.state` (dep-hook `whiteboard_state`
  voor tests) → target in de placement-request. Geen open doc →
  eerlijke melding `anim_no_open_lesson` (nl/en locales).

**Echte WebView2-verificatie** (host `apps.whiteboard_window`):
- nieuwe les: `ok:true, object_count:2`
- bestaande les (zelfde document_id): `ok:true` — pagina toegevoegd
- onbestaande target: `{"ok": false, "error": "document_bestaat_niet"}`

## 3. Wat behouden blijft (contract)

Object-id's, entity-set, parameters (`a`/`b` bewerkbaar, `c`/`a²`/
`b²`/`c²` afgeleid read-only), timeline, duur/loop, formules en
superscripts, playback — spec gaat ongewijzigd door
`createAnimationObject`; opslaan/heropenen is regulier
document-persistentie (localStorage-docstore). Undo/redo van het
toegevoegde object is regulier whiteboard-object-undo.

## 4. Tests

| Laag | Resultaat |
|---|---|
| Python animatie/marwanai/les-suites | **162 PASS** (`test_math_animation*`, `test_marwanai_web_animation` 20, `test_lesson_whiteboard_g474`) |
| Nieuw: `test_math_animation_whiteboard_transfer` | 3 PASS (target_document_id-payload + validatie) |
| Nieuw: chat-engine existing-lesson | 2 PASS (target-routing + geen-open-doc-melding) |
| V8-geëxtraheerde validator | animation geaccepteerd, target geparsed, foute targets geweigerd |
| Echte WebView2 `insertLesson` | nieuw doc + bestaande les + ongeldige target — alle PASS |
| JS-harness (V8) | 3/3 PASS |

## 5. Gewijzigde bestanden

- `whiteboard/app/src/main.js` — KINDS+'animation', spec-eis,
  `target_document_id` validatie + insertLesson-target-pad,
  `page_count`-fix.
- `core/lesson_whiteboard.py` — target_document_id-validatie.
- `core/math_animation_gen.py` — payload/request target-param.
- `apps/marwanai_web/chat_engine.py` — existing-lesson regex,
  `_whiteboard_current_document_id`, bare-preview guard (08A).
- `locales/nl.json`, `locales/en.json` — `anim_no_open_lesson`,
  `anim_no_proposal` (08A).
- `tools/test_math_animation_whiteboard_transfer.py`,
  `tools/test_marwanai_web_animation.py` — nieuwe tests.
- `tools/animation_preview_qa.py` — unicode-stdout-fix +
  generiek (niet-Pythagoras) pad + `ANIM_QA_SPEC_MSG`.

## 6. Visuele QA

Ongewijzigd t.o.v. WP-07 (goedgekeurde styling). Preview-QA:
Pythagoras **22/22 PASS**, gelijkvormig design **10/10 PASS**
(generiek pad) — echte WebView2, screenshots in
`tools/qa_artifacts/animation_preview*/`.

## 7. Bekende beperkingen

- "Bestaande les" = het áctueel open whiteboard-document; er is
  (bewust) geen les-kiezer — de docstate levert één document_id.
- Whiteboard-object-undo is het generieke editor-undo-pad;
  dedicated animatie-undo in whiteboard is niet.
- GeoGebra blijft aparte engine (geen coupling) — ongewijzigd.

## 8. Acceptatiecriteria & statussen

| Criterium | Status |
|---|---|
| Animatie als echt whiteboard-object | ✅ echt WebView2-bewezen |
| Parameters/afgeleiden behouden | ✅ spec ongewijzigd |
| Formules/labels/geometrie | ✅ preview-QA 22/22 |
| Afspeelgedrag/timeline | ✅ runtime ongewijzigd |
| Opslaan/heropenen | ✅ regulier doc-pad (e2e eerder bewezen) |
| Nieuwe én bestaande les | ✅ beide in echte WebView2 |
| Undo/redo | ✅ generiek object-pad |
| Bestaande lesinhout behouden | ✅ append-only, target-gemuteerd niet |
| Echte WebView2-E2E | ✅ insertLesson pads live |
| Geen regressies | ✅ 162+9 Python, 3/3 JS-harness |
| **Owner-acceptatie** | ⏳ **OPEN** |

**Owner-preview:** conform WP-08A §10 wordt de handmatige
whiteboard-beoordeling ná de creative-generation-fase
aangepakt —-technische integratie is klaar; de owner-test
("zet in een nieuwe les" / "voeg toe aan de bestaande les" →
Whiteboard openen → animatie afspelen/heropenen) staat in de
WP-08A-ownerinstructies gebundeld.

**Geen commit, push, tag of release.**
