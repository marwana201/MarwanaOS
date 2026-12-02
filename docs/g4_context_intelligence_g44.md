# G4.4 — Context Intelligence & Educational Awareness

Deterministische contextlaag bovenop G4.1–G4.3. Begrijpt *waarom*
en *voor wie* een vraag wordt gesteld. Pure CPU, geen LLM-call,
geen persistente opslag.

## Module

`core/context_intelligence.py`

```python
c = analyze_context(message, *, conversation=None,
                    app_context=None, understanding=None,
                    math_profile=None)
# EducationalContext(user_role, audience, education_level,
#   year_group, subject, topic, learning_objective,
#   prior_knowledge, lesson_phase, teaching_intent,
#   differentiation_target, relevant_context, clarification,
#   context_fields, confidence, is_uncertain,
#   context_version="1.0")
```

`ContextField(value, source, confidence)` bewaart provenance per
veld; `source ∈ {current_message, app_context, conversation}`.

## Contextschema

| Veld | Waarden |
|---|---|
| `user_role` | teacher / student / parent / general_user / `None` |
| `audience` | students / teachers / parents / general_public / `None` |
| `education_level` | havo / vwo / vmbo(-t/-b/-k) / mbo / basisonderwijs / hbo / wo / … |
| `year_group` | "havo 2", "vwo 4", "vmbo-t 3", "mbo niveau 4", "7" (groep), … |
| `subject` | "mathematics" (default; alleen bij expliciete vermelding gezet) |
| `topic` | 15 canonieke schooltopics (breuken, procenten, vergelijkingen, …) |
| `learning_objective` | begrijpen / toepassen / herkennen / berekenen / verklaren / bewijzen / analyseren / vergelijken / evalueren |
| `prior_knowledge` | max 2 snippets ≤80 chars, alleen klascontext |
| `lesson_phase` | introductie / instructie / begeleide_inoefening / zelfstandige_verwerking / differentiatie / evaluatie / afsluiting / remediëring |
| `teaching_intent` | nieuwe_stof / verdiepen / oefenen / controleren / toetsen / remediëren / Uitdagen / differentiëren |
| `differentiation_target` | korte snippet (sterke/zwakke leerlingen, …) |
| `relevant_context` | labels van overgenomen conversatievelden |
| `clarification` | `None` of één gerichte vraag |

Onbekend blijft `None`/`()` — nooit verzonnen.

## Bronnen & prioriteit

1. **`current_message`** (priority 3) — expliciete info in de
   vraag wint altijd.
2. **`app_context`** (priority 2) — alleen wat de aanroeper echt
   aanlevert (dict met `education_level`, `topic`, …); nooit
   verzonnen. In de huidige pipeline wordt `app_context=None`
   gebruikt — er is nog geen actieve-les-integratie.
3. **`conversation`** (priority 1) — relevanter historische
   context, alleen als `_needs_context` (deictische referentie
   zoals "daar", "deze les", "mijn klas" — of korte follow-up
   zonder eigen anker).

Conversatie-scan: laatste 12 turns (`_HISTORY_WINDOW`),
retrograde over max 3 informatieve *user* turns; assistant-
content levert nooit velden; nieuwste waarde wint per veld;
confidence gekapt op 0.75 en gesource `conversation`.

## Contextselectie & topic-shift

- Expliciete context uit de huidige vraag heeft prioriteit.
- "Hoe werkt een integraal?" na een havo-2-breukenles → eigen
  topic → geen conversatie-scan → oude level/topic vallen weg.
- "daar drie extra opdrachten" na dezelfde les → deictische
  referentie → topic+level+year erven.
- Volgende expliciete vermelding ("nu voor vwo 4") overschrijft
  alleen dat veld; topic blijft erven.

## Ambiguïteit (§8)

- **A. Niet noodzakelijk**: "Wat is 12×8?" → geen vraag.
- **B. Nuttig maar niet noodzakelijk**: "Maak een uitleg over
  breuken" → algemeen antwoord, `clarification=None`.
- **C. Essentieel**: pedagogie-ontwerptaak (assessment /
  lesson_design / differentiation / didactics / curriculum) +
  deictische klassenreferentie ("mijn klas", "de klas") +
  ontbrekend level/year → exact één gerichte vraag
  (≤140 tekens, één `?`).

`is_uncertain` bij confidence <0.35, lege input, of deictische
referentie zonder opgeloste context.

## Integratie

`analyze_request(message, …, conversation=None, app_context=None)`
roept `analyze_context` aan (lazy import, eigen try/except —
failure → `educational_context=None`, pipeline onveranderd).
`RequestIntelligence.educational_context` is een optioneel
veld — backward compatible.

`send()` in `apps/marwana_chat.py` geeft
`conversation=clean_history[-12:]` mee (display history:
rol+content, geen model_message/attachments). Diagnostics
krijgen `edu_context` (alleen veld=`waarde`-labels, max 120
tekens) en `edu_clarification=yes|—`. Geen router-, consent-,
budget- of provider-wijziging.

## Benchmark (deze machine)

| Metriek | Waarde | Doel |
|---|---|---|
| `analyze_context` avg | 0.466 ms | < 15 ms |
| `analyze_context` P95 | 0.703 ms | < 40 ms |
| `analyze_request` (totaal) avg | 0.803 ms | — |
| `analyze_request` P95 | 1.291 ms | — |

## Tests

`tools/test_context_intelligence_g44.py` — **151 tests, alle
PASS**: extractie (rol/publiek/niveau/jaar/topic/doel/voorkennis/
fase/intent/differentiatie), conversatiecontext (deictisch,
relevant, topic-shift, reemplasing, threads), conflictresolutie
(bronprioriteit current>app>conversation), ambiguïteit,
integratie (G4.1–G4.3 intact, contract, geen dubbele
classificatie) en privacy.

## Privacy

- Context is per-request, in-memory; niets persistent.
- Geen leerlingenamen in `context_fields` (alleen canonieke
  veldwaarden en ≤80-char didactische snippets).
- Geen volledige prompts in signals/diagnostics.
- Geen externe requests; pure regex/CPU.
- `app_context` wordt gescand tegen een whitelist van veldnamen —
  onbekende sleutels (bijv. `api_key`) worden genegeerd.

## Bekende beperkingen

- `app_context` heeft in de live pipeline nog geen bron (wordt
  `None` meegegeven) — klaar voor G4.5+/UI-koppeling.
- Topic-vocabulaire is school-niveau; hele-specifieke
  vaktermen vallen terug op G4.2-signalen.
- Deictische resolutie is heuristisch; "daar" zonder context in
  het venster → `is_uncertain`, geen gok.
- Prior-knowledge snippets zijn tekstfragmenten (geen
  gestructureerde curricula).
- `clarification` is detectie+vraagformulering; de eigenlijke
  wedervraag in de UI is een latere fase.

## Voorbereiding G4.5

`EducationalContext` levert de "waarom/voor wie"-dimensie die
G4.5 (Mathematical Intelligence 2.0) kan combineren met
vakinhoudelijke diepgang: topic + learning_objective +
prior_knowledge + lesson_phase → didactisch getinteerde
wiskundige antwoorden. `relevant_context` markeert welke
historie meetelde — bruikbaar voor latere contextdigest-
selectie zonder de bestaande digest-pipeline te vervallen.
