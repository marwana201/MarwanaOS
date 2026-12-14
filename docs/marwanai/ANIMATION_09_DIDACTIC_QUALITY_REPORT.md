# WP-MARWANAI-ANIMATION-09 — Didactische Animatiekwaliteit

**Status: GO WITH LIMITATIONS** — de didactische ontwerplaag is
geïmplementeerd, gevalideerd en in de preview-pitch zichtbaar;
handmatige owner-beoordeling van de nieuwe gelijkvormig-animatie
staat nog open (geen owner-preview in dit WP vereist).

---

## 1. Auditbevindingen

Voor WP-09 bestond er een didactische metadata-laag
(`spec["didactics"]` met `goal/arc/interactions/audience`) maar:

- **Geen gestructureerde scene/fase-opbouw** — `arc` was een platte
  lijst vantrekjes, geen rol per scène.
- **Geen werkvormen** — alle animaties waren impliciet
  "demonstratie"; het onderscheid demonstratie/ontdekking/
  begeleid onderzoek/toepassing ontbrak.
- **Geen misconcepties, geen student-rol, geen expliciete
  conclusie** — de pitch kon niet zeggen wat leerlingen moeten
  léren of zelf doen.
- **Geen automatische kwaliteitscontrole** — een spec zonder
  doel of interactie werd niet als "mager" gemarkeerd.
- **Onderwerpstrouw-gat** — `self_concept` (self-idea-pool) gold
  ook als de gebruiker wél een expliciet topic noemde
  ("bedenk zelf … over functies" → willekeurige andere
  animatie). `_designs_for` matchte bovendien op de volledige
  request-tekst i.p.v. op het geëxtraheerde onderwerp.
- **Gelijkvormig was didactisch mager** — twee driehoeken met
  scale-factor k en drie ratio-labels, maar geen scene-ritme,
  geen practiseeropdracht, geen conclusie-entiteit.

Herbruikbaar (ongewijzigd): de spec/validator
(`validate_or_raise`), parameter/`expr`-architectuur, timeline-
actions, preview/renderer, patch/undo, Math Studio- en
Whiteboard-integratie, providerrouter (cloud → Ollama →
deterministisch).

## 2. Nieuwe architectuur en datamodel

### `core/math_animation_designs.py` (uitgebreid)

`_didactics()` is uitgebreid naar een echte ontwerplaag:

| Veld | Inhoud |
|---|---|
| `goal` | Leerdoel (verplicht voor "didactisch compleet") |
| `audience` | Doelgroep/leerjaar |
| `modes` | Werkvormen: `demonstratie`, `ontdekking`, `begeleid`, `toepassing` (combineerbaar) |
| `arc` | Leerlijn als platte samenvatting |
| `scenes` | Gestructureerde scènes `{title, phase, role}` |
| `misconceptions` | Gekende misconcepties van leerlingen |
| `student_role` | Wat de leerling zélf doet/voorspelt |
| `conclusion` | Afsluitende wiskundige conclusie |
| `checks` | zelfbeoordelingen van de builder |

### `didactic_check(spec)` + `didactic_report(spec)` (nieuw)

Automatische validatie die **harde fouten** (`errors`) van
**kwaliteitswaarschuwingen** (`warnings`) onderscheidt:

- errors: geen leerdoel, geen entities, lege timeline,
  niet-chronologische timeline.
- warnings: geen expliciete conclusie, geen scènes/boog,
  misconcepties ontbrekend, discoverie/toepassing zonder
  bewerkbare parameters, "alleen demonstratie", te korte
  leerlijn.

De preview-pitch toont deze check eerlijk — nooit "volledig
didactisch uitgewerkt" zonder bewijs.

### Onderwerpstrouw (WP-09 §7)

- `choose_design`/`_designs_for` matchen nu op `topic_key` +
  **geëxtraheerd topic** i.p.v. de volledige request-tekst —
  "over een rechthoek" kan niet meer per ongeluk op
  bij/random-woorden matchen.
- `self_concept` gilt alleen als er géén echt topic is. Vage
  self-idea-topics ("iets wiskundigs", "een onderwerp",
  "anything") worden herkend via `_GENERIC_SELF_TOPIC_RE` en
  blokkeren de zelf-keuze niet; een echt topic
  ("lineaire functies") zonder passend design → AI-laag of
  eerlijke clarify, nooit een verwisseling.

### Preview-pitch (`preview_text`)

Toont nu: Leerdoel, Doelgroep, Werkvorm, Verloop, Scènes
(met faseletters), Interactie, Leerlingen-rol, Conclusie én de
Didactische check (of warnings). Geen JSON-achtige output.

## 3. Gewijzigde bestanden

| Bestand | Wijziging |
|---|---|
| `core/math_animation_designs.py` | Didactische schema-uitbreiding, `didactic_check`/`didactic_report`, herschreven `_gelijkvormig` (scènes A–F), topicstrouw in `_designs_for`/`choose_design`, didactische metadata van alle designs |
| `core/math_animation_gen.py` | `choose_design` nieuwe signatuur, self-idea-gate met `_GENERIC_SELF_TOPIC_RE`, `preview_text` met alle didactische lagen + check |
| `tools/test_math_animation_designs.py` | grade-context-test gecorrigeerd, +5 WP-09-tests |

Geen wijzigingen aan engine, renderer, preview-app, WebView2-
host, whiteboard of locales — scopebewaking gerespecteerd.

## 4. Referentieontwerp: gelijkvormige driehoeken

`_gelijkvormig()` is herschreven van 8s/14 events naar
**14s/27 timeline-events** in zes didactische scènes:

- **A Introductie** — grote driehoek, dan ontstaat de kleine
  ernaast (consistent dezelfde basisvorm).
- **B Gelijke hoeken** — vertexlabels A,B,C ↔ A′,B′,C′ in
  paarkleuren + `∠A = ∠A′ …`-formule.
- **C Schaalfactor** — `a′/a = b′/b = c′/c = k` als drie
  ratio-labels.
- **D Verhoudingen** — echte zijdenlengtes (`a={p}`,
  `a′={k*p}`, … `c={sqrt(p*p+q*q)}`) + de drie verhoudingen.
- **E Zelf toepassen** — opdracht "sleep k tot b′ = {target}";
  afgeleide parameters `target = 0.55·q` en
  `miss = abs(k·q − target)` met live "afwijking: {miss}"-feedback
  → 0. Echte begeleideUDIO-opdracht, geen truc.
- **F Conclusie** — definitie-entiteit "Gelijkvormig ⇔ gelijke
  hoeken én overeenkomstige zijden verhouden als k".

Visueel: overeenkomstige zijden per paar dezelfde kleur
(a-blauw, b-violet, c-amber) — correspondentie is direct
leesbaar. Parameters: `k`, `p`, `q` bewerkbaar;
`target`, `miss` afgeleid (`expr`, per definitie niet
bewerkbaar). Camera: xmin −6 … xmax 42, ymin −11 … ymax 20.

Didactische metadata: modes
`[demonstratie, ontdekking, begeleid, toepassing]`, 6 scenes
met fase+rol, 3 misconcepties ("alleen langste zijde bepaalt
vorm", "verkleinen = inkorten", "k is een verschil"),
student_role (voorspellen, k zelf instellen tot miss=0,
eigen driehoek nakijken), expliciete conclusion.

## 5. Andere onderwerpen

De ontwerplaag is generiek — elke design in de catalogus heeft
nu scenes/modes/conclusion:

- **pythagoras_areas** — demonstratie+ontdekking, 4 scenes
  (driehoek → vierkanten → vergelijking → formule),
  misconcepties "a+b=c" en "alleen zijden kijken".
- **pythagoras_klassiek** — idem, classic-variant.
- **oppervlakte_vs_omtrek** — demonstratie+ontdekking+toepassing,
  3 scenes, misconceptie "meer rand = meer vlakte".

Didactische check draait op élke spec (catalogus én
AI-gegenereerde) — een AI-spec zonder doel krijgt dezelfde
eerlijke waarschuwing in de pitch.

## 6. Testresultaten

| Suite | Resultaat |
|---|---|
| `tools/test_math_animation_designs.py` | **14/14 PASS** (9 bestaande + 5 nieuwe WP-09) |
| `tools/test_math_animation_gen.py` | **70/70 PASS** |
| designs+gen samen | **84/84 PASS** |
| Brede regressie: math_animation, engine, gen, designs, studio, whiteboard_transfer, marwanai_web_animation, marwanai_web_chat, latex_modal_regression | **172/172 PASS** |
| `tools/test_math_animation_preview.py` | **3/3 PASS** |
| WebView2 `animation_preview_qa.py` — Pythagoras (ongewijzigd) | **22/22 PASS** |
| WebView2 `animation_preview_qa.py` — gelijkvormig v2 (nieuw) | **10/10 PASS** |

Nieuwe WP-09-tests:

- `test_didactic_check_clean_for_all_designs` — élke catalogus-
  design scoort `ok` zonder errors.
- `test_didactic_check_flags_incomplete` — spec zonder doel →
  error; spec zonder conclusion → warning.
- `test_gelijkvormig_reference_scenes` — 6 scènes A–F, `miss`/
  `target` afgeleid, ≥10 distincte tijdstippen, preview toont
  Werkvorm/Scènes/Leerlingen/Conclusie.
- `test_topic_faithfulness_explicit_unknown` — "bedenk zelf …
  over lineaire functies" → `AnimationSpecError` (eerlijk
  clarify, géén verwisseling); idem zonder self-idea voor een
  onzin-topic.
- `test_self_idea_grade_context` (aangepast) — "voor havo 3"
  zónder topic → design uit de havo-pool.

### 6a Overige suites

- `tools/test_math_studio_editor.py` (53 GUI-tests,
  customtkinter): **niet voltooid** — de run (>25 min) is
  afgebroken omdat deze scope onaangeroerd is door WP-09
  (alleen `math_animation_designs.py`/`math_animation_gen.py`
  gewijzigd) en er gelijktijdig een tweede GUI-pytest op de
  desktop draaide (TestAutosave). Geen regressie verwacht; de
  suite kan in een rustiger moment opnieuw
  gedraaid worden.
- `tools/test_math_animation_preview_client.py`: niet in deze
  ronde gedraaid (preview-client onaangeroerd).

## 7. Bekende beperkingen

- **Didactische Scenes zijn metadata, geen aparte render-
  chapters** — de timeline is één doorlopende boog; de
  "scènes" structureren de pitch en validatie maar er is geen
  expliciete "Ga naar scène B"-navigatie in de preview.
- **De E-opdracht is een Parameter-Suchopdracht** (k instellen
  tot miss=0), geen vrije invoer — paste binnen de bestaande
  parameterarchitectuur; een echt tekst-invoer-element would een
  engine-uitbreiding vergen (buiten scope).
- **Converse/topic-faithfulness is heuristisch** — de
  `_GENERIC_SELF_TOPIC_RE` dekt de bekende vage formuleringen;
  nieuwe vage topics kunnen alsnog in de AI-laag/clarify
  belanden (veilig — nooit een verwisseld topic).
- **AI-specs erven de check maar niet de scenes** — een
  AI-gegenereerde spec zonder didactische metadata krijgt
  warnings in de pitch maar geen automatisch gegenereerde
  scene-structuur.
- Handmatige owner-beoordeling van de nieuwe gelijkvormig-animatie
  (scène-overgangen, lesbaarheid van 27 events, opdracht-
 ROPERTY) staat open — WP-09 eist geen owner-preview.

## 8. Visuele QA-bewijzen

Wél gedraaid — de WebView2-QA (`tools/animation_preview_qa.py`)
tegen de NIEUWE gelijkvormig-spec:

- **10/10 PASS** (generiek deel): pagina laadt, 3 range-sliders
  (k, p, q), `target`/`miss` correct read-only "afgeleid ·
  automatisch" getoond, canvas rendert (43→1138 colors),
  param-wijziging live, 0 JS-fouten, bridge ready.
- Pythagoras-spec parallel geverifieerd: **22/22 PASS** —
  regressie op de onaangeroerde builders.

Renderer/preview/js-harness ongewijzigd; de pitch-laag is
puur Python (`preview_text`).

## 9. Oordeel

**GO WITH LIMITATIONS.**

De didactische ontwerplaag is reëel (geen cosmetica): structu-
reerde scenes, werkvormen, misconcepties, student-rol, conclude,
automatische controle en een interactieve leeractiviteit
(miss→0). Onderwerpstrouw is hersteld. Beperkingen: scenes zijn
metadata-niveau, de E-opdracht is param-Gebaseerd, en er is nog
geen owner-acceptatie van de nieuwe animatie-ervaring.
