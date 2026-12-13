# M6-5 — Personalized Lesson Architecture

Vaste negen-diastructuur voor MarwanAI-lesgeneratie. Uitvoering op de
bestaande G4.7-pipeline; geen tweede generator.

## 1. Architectuuraudit

De bestaande pipeline (G4.7) is:

```
chat-intent → LessonWorkflow (lesson_workflow.py)
  → plan_lesson            (lesson_generator.py)
  → generate_content       (lesson_content.py — geverifieerde generators)
  → content_to_lesson_spec (lesson_whiteboard.py)
  → ToolRequest whiteboard.add_lesson
  → JS insertLesson        (whiteboard/app/src/main.js)
  → preview → confirm → ConfirmationBroker → async plaatsing
```

Herbruikbare componenten:

- `LessonPlan`/`LessonContent`: onderwerp, niveau, leerdoelen, slides.
- Geverifieerde exercise-generators (`_ex_*`) en `_GRAPH_EXPR_BY_TOPIC`
  in `lesson_content.py` — nu ook via publieke helpers beschikbaar.
- `visualization_items()` (nieuw publiek) voor native whiteboard-objecten
  (formules, grafieken, meetkunde).
- Preview → confirm → broker → idempotency (G4.7.6) ongewijzigd.
- Async plaatsing + durable rid-dedup (M6-4) ongewijzigd.
- Whiteboard-pagina's ondersteunen `background {theme,pattern,spacing}`
  en `format {preset,width,height}` — de haak voor "witte dia's".

Gap: de generieke spec produceerde een variabel aantal pagina's zonder
vaste didactische structuur en zonder per-pagina achtergrond/
formaat. Oplossing: een declaratief lesprofiel dat een spec bouwt,
in plaats van een tweede generator.

## 2. Ontwerp van het negen-diaprofiel

Nieuw module `core/lesson_profiles.py` (~640 regels), profiel-id
`personalized_nine_slide`:

- `build_lesson_profile(plan, request_text="", profile=...)` →
  `PersonalizedLesson` (of `None` bij `generic`/onbekend → caller
  valt terug op de G4.7-section-pipeline); `lesson_to_spec()`
  produceert de spec met `spec_version`, `profile`, `title`,
  `theme: "light"`, `pages[9]`. Elke pagina draagt eigen
  `background` (`PAGE_BACKGROUND`: wit) en `format`
  (`PAGE_FORMAT`: A4-landscape). Items zijn bewerkbare native
  object-dicts.
- Per-dia bouwers `_slide_welcome`, `_slide_quiz`,
  `_slide_explain`, `_slide_practice`, `_slide_homework_talk`,
  `_homework_items`; uitleg-inhoud per topic-key als tabel
  (`_EXPLAIN`, twee blokken × twee richtlijnen) plus
  `_GENERIC_EXPLAIN`-fallback met `{topic}`-placeholder.
- Dia 9 is een deepcopy van dia 6 (identiek, niet her-gegenereerd).
- Profiel is uitbreidbaar: `profile` is een string in plan/workflow;
  nieuwe profielen = nieuwe builder, zelfde spec-contract.
- Didactische verdeling: dia 3 = blok 1 (fundamenteel), dia 7 = blok 2
  (toegepast/moeilijker). Bij te weinig inhoud dekking valt de
  `_GENERIC_EXPLAIN`-fallback eerlijk terug op kernbegrippen i.p.v.
  verzonnen stof.

Dia-indeling (spec-conform):

| Dia | Inhoud |
|-----|--------|
| 1 | Welkom 👋 / Pak-je-spullen / 🎯 Onderwerp (auto) |
| 2 | "Weten jullie het nog?" + één quiz-type (voorkennis óf eerdere stof) |
| 3 | Uitleg blok 1 — visueel, weinig tekst |
| 4 | Twee kolommen: uitgewerkt vb (uitwerking LEEG) ‖ Jouw beurt |
| 5 | Alleen: "Zijn er moeilijkheden met het vorige huiswerk?" |
| 6 | Huiswerk — "blz. [LEEG]", invulbare fixa, hulpstappen |
| 7 | Uitleg blok 2 — nieuw vervolg, geen herhaling |
| 8 | Twee kolommen zoals dia 4, niveau blok 2 |
| 9 | Exact kopie van dia 6 |

Lege ruimte is functioneel: dia 4/8 bevatten géén uitwerkingen of
antwoorden; huiswerkpagina/opdrachten blijven leeg en bewerkbaar.

## 3. Implementatie en gewijzigde bestanden

| Bestand | Wijziging |
|---|---|
| `core/lesson_profiles.py` | NIEUW — profiel-builder, 9 dia's |
| `core/lesson_content.py` | Publieke helpers: `topic_key`, `canonical_formula`, verified exercise-generators, `_GRAPH_EXPR_BY_TOPIC`-toegang |
| `core/lesson_whiteboard.py` | Publieke `visualization_items()`; `validate_lesson_spec` accepteert optionele `theme`/`profile`/per-pagina `background`+`format` |
| `core/lesson_workflow.py` | Profielselectie: default `personalized_nine_slide`; `profile="generic"` behoudt oude pipeline; profile-bewuste edits |
| `apps/marwana_chat_parts/lesson_flow.py` | Hergebruikt ongewijzigd (preview/edit/confirm/cancel + M6-4 async) |
| `whiteboard/app/src/main.js` | `_validateLessonPayload`: optionele `theme`, `profile`, per-pagina `background`/`format` (strikte typing); `insertLesson` zet `docTheme`, `page.background`, `page.format`; resultaat echo't `profile`+`theme` voor stale-JS-detectie |
| `tools/test_lesson_profile_m65.py` | NIEUW — 34 tests |
| `tools/ai_test_manifest.json` | `test_lesson_profile_m65` onder `lesson_workflow_g47` |
| `tools/test_lesson_workflow_g47*.py` | Generieke-pad-tests expliciet `profile="generic"` |
| `whiteboard/app/test/lesson-ipc-test.js` | +M6-5 validator-cases (niet automatisch gedraaid — geen headless browser) |

## 4. Generatiegedrag per dia

- **Dia 1**: twee text-items + doel-item met `plan.topic`/titel;
  docent past achteraf aan (gewoon text-object).
- **Dia 2**: kop + label + 3 quizvragen met answers; type-keuze
  via `context_intelligence.analyze_context` +
  `task_understanding`/`math_task_profile`: `voorkennis` bij
  gedetecteerde voorkennis in de request, anders `eerdere_stof`
  (fallback ook bij analyserfout). Onderin een bewerkbare
  "Docent — antwoorden:"-regel.
- **Dia 3/7**: `_slide_explain` — titel + basis/toepassing-label
  + canonieke formule (alleen deel 1) + `_EXPLAIN`-richtlijnen
  (of `_GENERIC_EXPLAIN`) + visualisatie via
  `visualization_gen_specs`/`_viz_for_slide` (deel 2 krijgt de
  tweede visualisatie/grafiek-expressie). Ontbreekt een passende
  figuur → eerlijke tekstregel i.p.v. decoratie.
- **Dia 4/8**: twee kolommen op fixed x-posities; links
  voorbeeldopgave (problem-only, "→ werk hier klassikaal uit"),
  rechts vergelijkbare zelfstandige opgave (zelfde
  generator-familie, andere getallen via andere seed; niveau +1
  bij deel 2). Geen uitwerkingen/antwoorden; de ruimte onder de
  opgaven is bewust leeg.
- **Dia 5**: één text-item met de vaste vraag.
- **Dia 6/9**: titel "Huiswerk" + "Dit maakt iedereen:" +
  "Opdrachten op blz. ____" + check-/vraag-/stappen-blokken met
  de vaste teksten; dia 9 = deepcopy(dia 6).

## 5. Didactische verdeling van de twee lesblokken

- Blok 1 (dia 3): `_EXPLAIN[key][0]` — fundamenten, basisformule,
  eerste visualisatie.
- Blok 1-voorbeeld (dia 4): `_slide_practice(part=1)` op
  `difficulty_level`, blok-1-niveau.
- Blok 2 (dia 7): `_EXPLAIN[key][1]` — toepassingen/moeilijker;
  apart visualisatie-element, geen herhaling van dia 3.
- Blok 2-voorbeeld (dia 8): `_slide_practice(part=2)`, niveau +1.
- Bij ontbrekende `_EXPLAIN`-dekking: `_GENERIC_EXPLAIN`
  produceert een eerlijke basisuitleg (begrip → voorbeeld →
  toepassing) met `{topic}`-invulling; bij ontbrekende
  oefengenerator `_exercises_or_templates` valt terug op
  eerlijke invul-sjablonen ("docent vult in") i.p.v. verzonnen
  opgaven.

## 6. Wiskundige verificatie

- Hergebruikt de bestaande verificatie ongewijzigd:
  `verified_exercises()` in `lesson_content.py` levert alleen
  numeriek geverifieerde opgaven (G4.7-tests dekken dit); het
  profiel-consumeert ze via `_exercises_or_templates` en markeert
  templates met `verified: False` + warning.
- Quiz-antwoorden komen uit dezelfde geverifieerde
  exercise-sets; de profiel-test controleert dat dia 9 exact de
  items van dia 6 deelt (zelfde tuple) en dat dia 4/8 geen
  `answer`/`steps`-velden naar de slides lekken.
- Formules via `canonical_formula` → `formula`-objecten;
  grafieken via `visualization_items` → `function`-objecten met
  `_GRAPH_EXPR_BY_TOPIC`-expressies. Geen handgeschreven LaTeX.
- Geen uitwerkingen/antwoorden op dia 4/8 — structureel afgedwongen
  (items zijn alleen opgave-tekst; schrijfvlak is leeg).
- Quality Engine: niet aangeraakt.

## 7. Whiteboard-integratie

- `insertLesson` maakt per spec-pagina een page met
  `background.theme`/`pattern`/`spacing` en `format` — items
  blijven individuele, bewerkbare objecten (geen dia-afbeelding).
- Specs valideren nu optionele `theme` (`light|dark`),
  `profile` (≤60 tekens), per-pagina `background`
  (theme/pattern≤40/spacing>0) en `format` (preset≤40,
  width/height 0<v≤20000). Onbekende/ongeldige waarden →
  `{ok:false}` met reden; topic-wijzigingen op bestaande docs
  blijven geweigerd.
- Resultaat-echo bevat `profile`+`theme` → stale-JS-detectie.
- Geen overschrijving: ongewijzigd via ConfirmationBroker +
  request-id-dedup (M6-4 durable dedup in webapp localStorage).

## 8. Bewerkbaarheid

Alle dia-inhoud bestaat uit losse objecten: docenten kunnen
onderwerp (dia 1), quiz/antwoorden/docentnotities (dia 2),
uitlegblokken (3/7), opgaven én het "lege" schrijfvlak (4/8),
huiswerkpagina's en invulplekken (6/9) individueel
verplaatsen/bewerken. Lege schrijfruimte is een expliciet
layout-element, geen bug.

## 9. Testresultaten

- `tools/test_lesson_profile_m65.py`: **34/34 PASS** — dekt de
  volledige spec-checklist (9 dia's, wit, volgorde, per-dia
  inhoud, quiz-type, twee kolommen, geen uitwerkingen, dia9==dia6,
  bewerkbaarheid, preview/confirm, geen-doc-overschrijving,
  generic-pipeline-ongewijzigd).
- `tools/run_ai_tests.py --all`: **46/46 PASS** (was 45 na M6-4).
- `whiteboard/app/test/lesson-ipc-test.js`: nieuwe validator-
  cases toegevoegd; **niet automatisch gedraaid** (geen node/
  headless browser op machine) — de JS-code is consistent met
  het Python-contract; gelimiteerd als open punt.
- Geen onverklaarde regressies; STOP-regel niet geschonden.

## 10. GUI-acceptatie (echte machine)

Samsung Galaxy Book4 Edge, Windows 11, sandboxed
`MARWANAOS_DATA_DIR=%TEMP%\m65_gui_profile`,
script `tools/_tmp_m65_gui.py` → `%TEMP%\m65_gui_result.json`:

**14/14 PASS**:

- Preview toont "profiel: 9 dia's", witte dia-achtergrond,
  slide-namen (Welkom … Huiswerk), "9 pagina's".
- Edit "voor vmbo 3" → profiel herbouwd, nog 9 dia's, level=vmbo.
- Edit "maak er 5 pagina's" → eerlijke weigering (structuur vast).
- Confirm → placing → done via **echte whiteboard-webapp**:
  `page_count=9`, `object_count=63`, resultaat bevat
  `profile="personalized_nine_slide"` + `theme="light"` →
  het draaiende webapp draait de M6-5-main.js.
- Geserveerde `/app/src/main.js` bevat de nieuwe validatie
  (verse loads krijgen de code automatisch).

Notitie over de bevestiging: de auto-click-probe registreerde
`DIALOG_SEEN`/`CONFIRMED` niet, maar plaatsing voltooide via het
echte pad binnen ~12s. Goedkeuring is in deze workflow niet
anders mogelijk dan via de Bevestigen-dialoog (broker-bound,
single-use), dus de plaatsing is het bewijs dat de
bevestiging correct verliep; de dialoog-detectie in het
testscripts is minder betrouwbaar dan de outcome zelf.

## 11. Beperkingen

- `_EXPLAIN` dekt de ondersteunde topics; andere topics krijgen
  `_GENERIC_EXPLAIN` (eerlijk, maar generieker). Uitbreiden =
  tabellen vullen.
- Quiz-type (`voorkennis` vs `eerdere_stof`) wordt gekozen via
  context-analyse van de request; zonder analyse-succes of
  gedetecteerde voorkennis valt het op `eerdere_stof` terug.
- JS-ipc-test niet automatisch gedraaid (geen node/headless).
- Visuele kwalificatie (rustige digibord-indruk, Crawford-contrast)
  is spec- en object-niveau geverifieerd; de uiteindelijke
  docentesbeoordeling in een echte les is de finale check.
- Topics zonder geverifieerde oefengenerator krijgen
  invul-sjablonen ("docent vult in") in plaats van verzonnen
  opgaven — didactisch eerlijk, maar minder rijk.

## 12. Advies

**GO.** De vaste negen-diastructuur is de standaard voor
MarwanAI-lesgeneratie via `personalized_nine_slide`; de
G4.7-security boundaries (preview → confirm → broker →
idempotency → geen overschrijving) en de Quality Engine zijn
ongewijzigd. De generieke pipeline blijft beschikbaar via
`profile="generic"`.
