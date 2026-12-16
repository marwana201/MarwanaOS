# WP-MARWANAI-ANIMATION-23E — Teacher-Led Classroom Mode

Datum: 2026-10-22 · Status: **klaar voor owner-acceptance**
Scope: gerichte uitbreiding van de WP-23D-presentatiearchitectuur.
De animatie focust nu expliciet op de **docent voor de klas**: de
docent leidt, de animatie ondersteunt. Geen WP-24, geen fase 3,
geen proactieve verbeterfunctie. Geen commits/pushes.

---

## 1. Analyse van de bestaande architectuur (WP-23D-basis)

WP-23D leverde `presentation.moments` met vier modi
(`visual`, `visual_text`, `visual_qa`, `visual_explain`), een
volledige replay-reset en `snap_exact`. Wat nog ontbrak:

- **Geen klassikale vraagvorm.** `predict`/`choice` vereisen een
  individuele invoer — de animatie pauzeerde tot een *individu*
  antwoordde. Voor een projector-lezer leidt dat tot een stille,
  weigerende animatie: er is niemand die "de leerling" is.
- **Geen stap-navigatie voor de docent.** Het enige tempo was
  play/pause/stop/replay — de docent kon niet "één leermoment
  terug" of "één stap vooruit".
- **Moment-modi waren declaratief maar niet handmatig
  bestuurbaar.** `visual_qa` zei dat er Q&A was, maar de docent
  had geen instrument om het tempo te bepalen.

## 2. Ontwerp Teacher-Led Classroom Mode

**De docent is de presentator.** Drie gerichte mechanismen:

### 2.1 `class_question` — de klassikale vraag

Nieuw declaratief interactietype `class_question` (in
`math_animation.py` `INTERACTION_TYPES`; validatie eist
`prompt` + didactische velden; `at_ms` verplicht zoals de rest):

```json
{"type": "class_question", "id": "cq_nen",
 "prompt": "Wat valt je op aan PA en PB?",
 "at_ms": 7000,
 "prompt_text": "Kijk naar punt P op de oranje middellijn.\n\nWat valt je op aan PA en PB?",
 "question_focus": "Op de middellijn zijn PA en PB altijd even lang."}
```

- **Interactie-laag (JS):** `buildInteractions` routeert op `type`;
  `_fire` triggert op `at_ms` en **pauzeert playback** — de animatie
  wacht. Een panel toont de prompt + een **"Verder ▸"**-knop (geen
  keuzes, geen invoer). De docent stelt de vraag mondeling aan de
  klas en klikt Verder wanneer de klas klaar is.
- **Wiskundig:** er is geen geometrie-verandering — een
  `class_question` is pure communicatie (geen `constraints`,
  `snap_exact` of `hint`). Python-validatie handhaaft:
  `type` ∈ `INTERACTION_TYPES`, `prompt` niet-leeg, `at_ms`
  numeriek.

### 2.2 Docent-tempo via prev/next-stapknoppen

`animation-preview.html` heeft nu **Previous** en **Next** knoppen
in de playback-controls. Ze zijn clickbaar in
`animationPreviewApp.js` (`_stepPrev`/`_stepNext`) en scrubbend
tussen `presentation.moments[].at_ms` — prev/next cyclen door de
moment-volgorde, `playback.seek(…)` + render. **De docent kan dus
één leermoment terugkijken, één stap vooruit stappen, en op elk
moment pauzeren/verdergaan.** De automatische overgangen blijven
ongewijzigd — de knoppen zijn een *toevoeging*, geen vervanging.

### 2.3 Presentatie-model — geen tweede systeem

`presentation.moments` blijft de enige bron; `class_question` is een
**interactie** (net als `predict`), niet een presentation-moment —
de interactie is tijd-gestuurd (`at_ms`), niet prose-gebaseerd. Het
`visual_qa`-moment bij de class_question blijft correct: de clip is
op dat moment in Q&A-stap.

## 3. Wijzigingen aan het presentatiemodel

| Component | Verandering |
|---|---|
| `INTERACTION_TYPES` (Python) | `+ "class_question"` |
| `at_ms`-validatie (Python) | `class_question` treedt toe tot de at_ms-verplichte groep |
| `class_question`-validatie | eist `prompt` + didactische velden |
| `_AI_SPEC_PROMPT` (Python) | documentatie: class_question vs predict/choice/drag/construct |
| `animationInteractions.js` | `case "class_question"` in `_fire`, `_showClassPanel`, `_classContinue`, `reset()` wist hem |
| `animation-preview.html` | Prev/Next-knoppen + labels |
| `animationPreviewApp.js` | `_stepPrev`/`_stepNext`, knoop-binding naar playback |
| `test_math_animation_designs.py` | `interaction_check`-samenvatting + `class_question` |
| WP-23E Python-tests | 4 nieuwe tests: validatie, fake-clock-pauze, is_class_question, interactie-count |
| middellijn-spec (`math_animation_designs.py`) | `class_question` op 7000ms + moment-notitie-update |
| `tools/test_animation_interactions.js` | `class_question` _fire + continue-path |
| `tools/animation_preview_qa.py` | WebView2-checks: class-paneel, Verder-knop, play hervat |

## 4. Klassikale vragen vs individuele interacties

| | class_question | predict/choice | drag | construct |
|---|---|---|---|---|
| **Wie antwoordt** | heel de klas | één individu | één individu | één individu |
| **Input** | geen (alleen Verder) | invulveld/keuze | sleep | klik-construeer |
| **Playback** | pauzeert tot Verder | pauzeert tot antwoord | geen pauze | pauzeert tot done |
| **Wiskunde** | geen | geometrie-check | continue | geometrie+constraints |

MarwanAI kan nu **bewust kiezen**: is de leervraag "Wat valt je
op?" → `class_question`; moet de leerling een getal invullen of een
keuze maken → `predict`/`choice`; moet de leerling construeren →
`construct`; is een continue sleep-demonstratie nodig → `drag`.
Geen automatische vermenging — elke spec beslist expliciet.

## 5. Docentgestuurde playback

- **Pauzeren:** play/pause-knop (bestaand) + automatische pauze op
  `class_question`-`at_ms`, predict/choice-wacht, construct-stap.
- **Verder:** Verder-knop op het class-paneel, of play hervatten na
  individueel antwoord.
- **Vorige stap bekijken:** Previous-knop → seek naar vorige
  `presentation.moment.at_ms`.
- **Stap vooruit:** Next-knop → seek naar volgende `at_ms`.
- **Opnieuw:** Stop → Play = volledige `_fullReset()` (WP-23D).
- **Stilzetten:** pause op elk moment; de rAF stopt, canvas blijft.

## 6. Resultaten per wiskundeonderwerp

| Topic | interacties | presentation-moments | class_question? | visuele keuze |
|---|---|---|---|---|
| **Loodrechte middellijn** | construct (5 stappen: M,Q,lijn,P-sleep,R-sleep) + **class_question** + predict | visual → visual_qa → visual → visual_qa → visual | **ja** ("Wat valt je op aan PA en PB?") | Visual-only voor constructie; Q&A op het didactische piek-moment |
| **Pythagoras** | (geen interactie) | alle visual_text | nee — visuele vierkant-opvulling + "a²+b²=c²" is voldoende | Tekst alleen bij de wiskundige kern |
| **Gelijkvormigheid** | drag + predict + choice | visual → visual_qa → visual | nee — predict+choice zijn individueel didactisch | Choice-gebaseerde keuzetoets |
| **Functie/grafiek** | (geen interactie) | alle visual_text | nee | zuivere grafiek-beweging |

**Leereffect:** `class_question` wordt **alleen** gebruikt waar de
vraag "aan de klas" is — niet als standaard. De andere specs
behouden hun individuele interacties. De keuze is **per design** en
**per moment** (declaratief), niet globaal.

## 7. Testresultaten

| Test | Resultaat |
|---|---|
| `pytest tools/test_math_animation*.py` | **212/212 PASS** (+4 WP-23E tests) |
| `test_animation_interactions.js` | **7/7 PASS** (class_question _fire + continue) |
| `animation_preview_qa.py` (pythagoras) | **30/30 PASS** |
| `animation_preview_qa.py --spec middellijn` | **38/38 PASS** (incl. class_question paneel+Verder+play hervat) |
| `animation_preview_qa.py --spec gelijkvormig` | **23/23 PASS** |
| `animation_construct_pixels_qa.py` | **10/10 PASS** (pixel-verified ongewijzigd) |

**Nieuwe WP-23E Python-tests:**
- `class_question` in INTERACTION_TYPES + at_ms-verplicht
- `class_question` eist prompt + didactische velden
- class_question firing pauzeert en continue hervat (fake-clock)
- interactie-type-samenvatting bevat `class_question`

**Nieuwe WebView2-checks (middellijn):**
- class_question-paneel verschijnt op 7000ms
- geen keuze-knoppen, alleen Verder
- Verder hervat playback, paneel verdwijnt
- replay-checks (WP-23D) blijven groen

## 8. WebView2-screenshots

De QA-tools capturaen automatisch naar `tools/qa_artifacts/`:

- `middellijn_final.png` — eindframe met class_question
- `pythagoras_final.png` — visual_text eindframe
- `gelijkvormig_final.png` — visual_qa eindframe

De van de artifacts is verifieerbaar via de tool-output van
de runs hierboven.

## 9. Resterende beperkingen

- **Geen proactieve klas-vragen:** MarwanAI stelt nog geen vragen
  *tijdens* de les — de class_question staat op een **vaste
  `at_ms`**, niet adaptief op basis van klasreactie (buiten scope).
- **Prev/Next is moment-gebaseerd, geen free-seek:** de knoppen
  scrubbend tussen `presentation.moments` — geen willekeurige
  milliseconde-seek in de UI (technisch mogelijk via playhead).
- **Geen modus-switch live:** een lopende animatie kan niet van
  "individual mode" naar "classroom mode" worden omgeschakeld — de
  keuze is baked in de spec.
- **AI-gegenereerde specs:** de prompt legt `class_question` uit,
  maar de LLM kan nog steeds suboptimale keuzes maken — de
  `presentation_check` en `didactic_check` gates vangen flagrante
  fouten (qa-moment zonder interactie), niet subtiele didactiek.

## 10. Instructies voor owner-acceptance

1. **Open de owner-preview** (herstart met WP-23E-code):
   ```
   python tools/marwanai_owner_preview.py --spec math_animation_designs.py:loodrechte_middellijn
   ```
2. **Speel de middellijn af** — bij 7000ms pauzeert de animatie met
   de class_question "Wat valt je op aan PA en PB?" en een
   **Verder ▸**-knop. De docent kan nu mondeling vragen aan de klas
   en dan Verder klikken.
3. **Test Prev/Next** — de twee nieuwe knoppen in de
   playback-controls scrubbend tussen presentation-moments.
4. **Test replay** — Stop → Play geeft een schone herstart
   (WP-23D-functionaliteit, ongewijzigd).
5. **Vergelijk met andere specs** — pythagoras heeft geen
   class_question (zuivere visual_text), gelijkvormig behoudt
   predict+choice. De keuze is per design.

**Eindoordeel: GO** — de Teacher-Led Classroom Mode is
geïmplementeerd als gerichte uitbreiding van WP-23D, met volledige
testdekking en eind-gebruiker-verifieerbare playback-controles.
