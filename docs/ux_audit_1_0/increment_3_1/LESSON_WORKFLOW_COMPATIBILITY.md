# LESSON WORKFLOW COMPATIBILITY

**Fase D — `core/lesson_workflow.py` (466 regels) analyse.**

## Huidige situatie (BEWEZEN via code)

### Pipeline
```
lesverzoek → is_lesson_request → plan_lesson
  → generate_content → content_to_lesson_spec
  → preview in chat → gebruiker bevestigt
  → whiteboard.add_lesson (ToolExecutor, permission 2,
    ConfirmationBroker) → deliver_lesson → docs
```

### Architectuur
- **Deterministisch** — geen LLM, geen provider-afhankelijkheid.
- **Eén bron van waarheid** — edits muteren plan/content,
  regenereren spec+preview. Geen tweede les-engine.
- **Eerlijkheid** — unsupported edits/failed generators
  rapporteren; succes pas op gevalideerd IPC-resultaat.
- **Veiligheid** — plaatsing via `whiteboard.add_lesson`
  (permission level 2) door ToolExecutor — zelfde
  confirm-dialoog, idempotency, audit als elke tool.

## Compatibiliteit met LessonController

| Aspect | Workflow | Controller | Compatible? |
|---|---|---|---|
| **Les-state** | Eigen `LessonWorkflow` state (preview/confirmed/delivered) | `LessonMode` lifecycle | ⚠️ **Twee state machines** |
| **Les-identity** | `request_id` per workflow | `started_at` timestamp | ⚠️ Geen gedeelde ID |
| **Environment** | Weet niets van PRESENTATION/INTERACTIVE_BOARD | EnvironmentMode | ❌ Los |
| **Whiteboard delivery** | `whiteboard.add_lesson` IPC | Geen whiteboard-koppeling | ✅ Onafhankelijk |
| **Cancellation** | `cancel()` eigen state | `abort_preparation`/`end_lesson` | ⚠️ Niet gekoppeld |
| **Retry** | Idempotency via request_id | revision counter | ✅ Complementair |
| **Context** | Werkt met `lesson_content`/`lesson_generator` | `math_context`/`display_context`/`combined_context` | ⚠️ Geen gedeelde context |

## Kritieke bevinding: twee "les"-state machines

**LessonWorkflow** beheert zijn eigen lifecycle:
```
request → plan → generate → preview → confirm → deliver → done
```

**LessonController** beheert:
```
IDLE → PREPARING → ACTIVE ⇄ PAUSED → ENDING → IDLE
```

**Deze zijn orthogonale maar overlappend:**
- Workflow's "preview" ≈ Controller's "PREPARING"
- Workflow's "deliver" ≈ Controller's "ACTIVE" (lesson running)
- Workflow's "done" ≈ Controller's "ENDING→IDLE"

**Geen van beide weet van de ander.** Een les kan "ACTIVE" zijn
in de controller terwijl de workflow nog in "preview" zit, of
andersom. **Dit is de kern-onverzoenbaarheid.**

## Failure handling (BEWEZEN)

| Scenario | Behavior |
|---|---|
| Generator fails | rapporteert, geen succes-claim |
| Unsupported edit | rapporteert, geen mutatie |
| IPC fails | geen succes-claim, retry Mogelijk |
| Duplicate deliver | idempotency via request_id |
| Cancel mid-flow | eigen state, geen rollback van whiteboard |

## Delivery determinism

- `whiteboard.add_lesson` via ToolExecutor — permission-2,
  ConfirmationBroker, idempotent.
- `deliver_lesson` HTTP IPC → pywebview → async result.
- **Deterministisch** — zelfde payload → zelfde whiteboard-doc.
- Retry veiliger dan duplicaat (idempotency key = request_id).

## Integration boundary (VOORGESTELD)

**Safeste boundary:** LessonController is de **lifecycle
authority**; LessonWorkflow is de **content pipeline**.

```
LessonController (lifecycle)          LessonWorkflow (content)
  IDLE → PREPARING                      request → plan → generate
    │ workflow.start()                    │
    ▼                                      ▼
  ACTIVE ← workflow.deliver() ──────→ whiteboard.add_lesson
    │                                      │
  PAUSED/ENDING ← workflow.cancel()   deliver_lesson()
    │                                      │
  IDLE ← finish_lesson()             done/error
```

**Mapping:**
- `controller.start_lesson()` → workflow.on_lesson_start()
- `controller.begin_active()` → workflow.on_lesson_active()
- `workflow.deliver()` → controller expects ACTIVE
- `workflow.cancel()` → controller.abort_preparation() or end_lesson()
- `controller.end_lesson()` → workflow.on_lesson_end()

**Geen API-wijziging nodig** — workflow callbacks registreren
zich op controller events. Workflow blijft content-only.

## Open vragen

1. **Les-identity** — workflow's request_id vs controller's
   started_at. Voorstel: workflow used request_id as lesson_id;
   controller exposes `active_lesson_id` (toekomstig).
2. **Pause during preview** — kan workflow pauseneren? Voorstel:
   preview is PREPARING; pause only in ACTIVE.
3. **Multiple workflows** — kan er meer dan één les tegelijk
   zijn? Voorstel: controller is singleton → één les per
   moment; workflow queue is app-level.

## Verdict

**Compatible met conditions.** De twee state machines zijn
orthogonal maar niet geconflicteerd. De veiligste integratie is
event-driven mapping (controller events → workflow callbacks),
geen API-hervorming. **Geen workflow-wijziging in deze fase.**
