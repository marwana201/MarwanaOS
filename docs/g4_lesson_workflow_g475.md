# G4.7.5 — MarwanAI Chat Integration & Lesson Workflow

Status: **GO** (workflow + IPC-niveau geverifieerd; chat-GUI-dialoog
via bestaand G4.6-pad).

## Architectuur

```
chatbericht
  → core.lesson_workflow.is_request()          (les_generator.is_lesson_request)
  → plan_lesson → generate_content → content_to_lesson_spec
  → preview_message() → _handle_local_response (lokaal, geen provider)
  → classify(): confirm | cancel | edit | other
  → edit: apply_edit() muteert plan/content, regenereert spec+preview
  → confirm: to_tool_request() → ToolExecutor.execute(
        on_confirm=_confirm_tool_request)     (bestaande G4.6-dialoog)
      → whiteboard.add_lesson (L2) → deliver_lesson → insertLesson()
      → placement_message() → chatfeedback
```

* `core/lesson_workflow.py` (nieuw): `LessonWorkflow`, `WorkflowClarify`,
  `is_request`, `classify`, `start`, `preview_message`, `apply_edit`,
  `to_tool_request`, `placement_message`.
* `core/lesson_content.py` (additief): `_plan_pages` honours
  `target_pages` (adaptive capacity); nieuwe public API
  `add_exercises(content, n)` en `add_graph(content)` + `_repack`.
* `apps/marwana_chat.py`: `_lesson_workflow_step()` vroege intercept
  in `send()` (vóór social-intent én provider-routing), plus
  `_lesson_wf_map` per sessie-id (max 8).

## Provider-onafhankelijkheid

De volledige pipeline is deterministisch/lokaal: géén LLM-call,
géén providerkeuze, géén budget-impact. Werkt identiek onder
Ollama, Gemini en offline. Bevestiging loopt via de bestaande
G4.6-policy + ConfirmationBroker — geen tweede mechanisme.

## Edits (voor bevestiging)

| Opdracht | Werking |
|---|---|
| `N pagina's` | `plan.target_pages` → adaptive page-packing |
| `N minuten` / `uur` | her-plan met `duration_min`-override |
| `voor vmbo/havo/vwo N` | plan-velden + difficulty-map |
| `eenvoudiger/moeilijker` | `difficulty_level` ±1 (clamp 1–3) |
| `voeg N oefeningen toe` | `add_exercises` — geverifieerde generators, antwoorden teacher_only |
| `voeg een grafiek toe` | `add_graph` — alleen topics met graph-generator |
| `verwijder de differentiatie` | sectie gefilterd + her-generatie |

Elke edit reset `status→preview`/`placed→None`: herbevestiging is
altijd vereist. Unsupported → eerlijke melding, workflow ongewijzigd.

## Security / integriteit

* Plaatsing alleen via `whiteboard.add_lesson` (L2, mutating).
* `request_id` stabiel per workflow → executor-idempotency replay;
  dubbele bevestiging maakt geen tweede document.
* `placement_message` claimt succes alléén bij `ok`+`document_id`;
  timeout → "controleer het whiteboard, plaats niet blind opnieuw".
* Preview-fouten (`WorkflowClarify`) → gerichte docentevraag, geen
  verzonnen context.

## Testresultaten

| Suite | Resultaat |
|---|---|
| `test_lesson_workflow_g475` (nieuw) | **51/51** |
| Regressies G4.1–G4.7.4 (15 suites) | **707 passed** |
| `_tmp_g475_gui.py` (echte host) | **12/12** |

GUI-dekking: A herkening, B geen valse positiviteit, D edits,
E annuleren→geen doc, F confirm→doc (5 p., 42 objecten),
G multi-page, H/I state+persist na herstart, J invalid→nooit succes,
K idempotent replay.

## Beperkingen

* "Maak er N pagina's mét uitleg/oefeningen" matcht de
  les-detector vóór edit-classificatie → nieuwe les i.p.v. edit
  (bewuste ambiguïteitskeuze).
* Time-out bij IPC: document kan alsnog later verschijnen;
  `deliver_lesson` gebruikt eigen rid — retry maakt potentieel een
  tweede doc (workflow-status voorkomt auto-retry; docent krijgt
  eerlijke waarschuwing).
* Bevestigingsdialoog draait synchron op de UI-thread (tot ~45 s
  bij trage host) — zelfde patroon als bestaande L2-tools.
* Geen LLM-polish van tekstuele secties; structurele tekst blijft
  `draft_template` (docent-editeerbaar).

**Stop — wacht op goedkeuring voor G4.7.6.**
