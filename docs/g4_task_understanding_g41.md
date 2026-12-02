# G4.1 — Intelligent Task Understanding

Bepaalde: 2026-12 (G4.1 implementatiefase)
Module: `core/task_understanding.py` · Tests: `tools/test_task_understanding_g41.py` (55 tests)

## Doel

Deterministische, trage classificatielaag die een gebruikersvraag **vóór** de
modelkeuze analyseert en een gestructureerd taaktype retourneert. Geen LLM,
geen netwerk, geen modelinitialisatie, geen bestandslezing, geen
provider-/modelkeuze, geen configuratiewijziging.

## Publieke API

```python
from core.task_understanding import classify_task, TaskUnderstanding, TASKS

r = classify_task(message, *, attachments=None)
# TaskUnderstanding(primary_task, confidence, secondary_tasks,
#                   signals, is_ambiguous, classifier_version)
```

- `attachments`: optionele lijst paden of bestandsnamen; alleen de
  extensie wordt gebruikt (metadata, nooit bestandsinhoud).
- `signals`: alleen patroon-groepsnamen (bijv. `"math_equation"`,
  `"image_attachment"`) — nooit berichtinhoud.
- `confidence`: heuristische score in [0, 1], geen gekalibreerde kans.
- `classifier_version`: `"1.1"`.

## Categorieën

`general_knowledge`, `mathematics`, `programming`, `document_analysis`,
`vision`, `education`, `reasoning`, `creative`, `system_task`,
`general_chat`, `unknown`.

## Werking

1. Normalisatie (lowercase, unicode-accente genormaliseerd, witruimte
   samengeperst).
2. Gewogen patroongroepen per categorie (`_PATTERNS`): elke groep is een
   gecompileerde regex-verzameling met een weight.
3. Attachment-metadata: extension → vision/document_analysis/programming
   boost; "inhoudsvraag" zonder bijlage → `vision`-signaal.
4. Secundaire categorieën = alle categorieën met score > 0 (top 3).
5. Ambiguïteit: deictische verwijzingen ("dit", "deze", "this") en vage
   werkwoorden ("maak", "verbeter", "help") zonder object →
   `is_ambiguous=True` en/of `unknown`.
6. Prioriteit bij gelijke score (`_PRIORITY`, lager wint):
   vision < system_task < mathematics < programming < document_analysis
   < education < reasoning < creative < general_knowledge < general_chat
   < unknown.

## Beslisregels (samengevat)

- Expliciete afbeelding (bijlage of inhoudsvraag over een image) → vision.
- Expliciete OS-actie (werkwoord + OS-noun, bijv. "open de instellingen")
  → system_task.
- Code/extension of debugpatronen → programming.
- Vergelijkingen/"los op"/rekenpatronen → mathematics.
- Les-/onderwijsconcepten → education.
- Documentwerkwoorden + documentnomen → document_analysis.
- Vergelijkings-/logica-/dilemma-patronen → reasoning.
- Creatieve werkwoorden + creative substantieven → creative.
- Vragen met "wat is/wie was/hoe werkt" → general_knowledge.
- Groetingen/bedankjes/algemene comments → general_chat.
- Geen of zwakke signalen → unknown (lage confidence, ambiguous).

## Integratiepunt voor G4.2

`classify_task()` wordt in `marwana_chat.send()` **vóór**
`ai_model_router.route()` en `chat_bridge.plan_for_chat` aangeroepen —
zuiver als diagnostiek in G4.1. De routerfase (G4.2) gebruikt dan
`primary_task` + `confidence` als input. Bestaande `task_intent`-pijplijn
(achteraf, quality-metadata) blijft ongemoeid.

## Benchmark (deze machine, 3600 classificaties)

| Metriek | Waarde | Doel |
|---|---|---|
| Gemiddeld | 0.061 ms | < 5 ms |
| P95 | 0.095 ms | < 15 ms |
| Max | 1.654 ms | — |

Deterministisch: identieke invoer → identieke `TaskUnderstanding`
(`frozen` dataclass, geen mutable state, geen entropy).

## Beperkingen

- Heuristische confidence; niet statistisch gekalibreerd.
- Geen semantisch begrip — synoniemen buiten de patroonlijst vallen op
  `unknown`/`general_knowledge` terug (bewust: veilig, niet aggressief).
- `system_task` is tekstherkenning; de echte OS-actie is tool-laag (G4.6).
- Ambiguïteit dekt deictische/vage patronen; subtiele contextuele
  ambiguïteit ("analyseer dit" mét attachment) leunt op attachments.
