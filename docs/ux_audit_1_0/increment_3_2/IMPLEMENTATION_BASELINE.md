# IMPLEMENTATION BASELINE — Increment 3.2

**Fase A — repository-verificatie voor implementatie.**

## Huidige staat (geverifieerd)

| Component | Bestaat? | Status |
|---|---|---|
| `core/lesson_controller/` | ✅ | 11 modules, ~2500 regels, Fase 2.1+ WIP |
| `core/lesson_workflow.py` | ✅ | 466 regels, deterministische pipeline |
| `core/event_catalog.LessonEvents` | ✅ | 10 event-namen gedefinieerd |
| `core/event_bus` | ✅ | publish/subscribe/unsubscribe |
| `core/lesson_context/` | ❌→✅ | **Nieuw** — facade gecreëerd |
| `core/lesson_orchestrator.py` | ❌→✅ | **Nieuw** — dunne coördinatie |
| App-callers van LessonController | ❌ | Geen — facade is eerste consumer-laag |

## Bestaande interfaces (ongewijzigd)

### LessonController public API
```
start_lesson(env), begin_active(), pause_lesson(),
resume_lesson(), end_lesson(), finish_lesson(),
abort_preparation(), request_environment_change(env),
snapshot(), get_profile(env), describe(),
display_context(), refresh_display_context(),
math_context(), update_math_context(source),
refresh_math_context(msg), combined_context(),
refresh_combined_context(), recommendations(),
respond_to_recommendation(id, ok),
mark_recommendation_shown(id), shutdown(), closed
get_controller(), reset_controller()
```

### LessonWorkflow public API (functioneel)
```
LessonWorkflow dataclass: request_id, request_text, plan,
  content, spec, preview, status, placed, created
is_request(msg), classify(msg), start(msg)→wf|None,
preview_message(wf), apply_edit(wf,msg),
to_tool_request(wf)→ToolRequest, placement_message(result),
is_expired(wf), WORKFLOW_TTL_S
WorkflowClarify exception
```

### Events (core.event_catalog.LessonEvents)
```
STARTED, PAUSED, RESUMED, ENDING, ENDED, MODE_CHANGED,
ENVIRONMENT_CHANGED, DISPLAY_CONTEXT_CHANGED,
MATH_CONTEXT_CHANGED, COMBINED_CONTEXT_CHANGED
```

## Dependency map

```
core.lesson_context (facade)
  └─→ core.lesson_controller.state.get_controller()
  └─→ core.lesson_controller.models (enums)
  └─→ core.event_bus (subscribe/unsubscribe)
  └─→ core.event_catalog.LessonEvents

core.lesson_orchestrator
  └─→ core.lesson_controller.state.get_controller()
  └─→ core.lesson_controller.models.EnvironmentMode
  └─→ core.lesson_workflow (start, to_tool_request)

LessonWorkflow → lesson_generator, lesson_content,
  lesson_whiteboard, ToolRequest (G4.6 executor contract)
```

## Wat hergebruikt is

- LessonController — **ongewijzigd**, alleen consumer-facing
- LessonWorkflow — **ongewijzigd**, alleen consumer-facing
- EventBus + LessonEvents — **ongewijzigd**
- ToolRequest/`whiteboard.add_lesson` — **ongewijzigd**
- `get_controller()` singleton — **ongewijzigd**

## Wat ontbreekt → nu toegevoegd

- `core/lesson_context/` — public facade (snapshot, subscribe)
- `core/lesson_orchestrator.py` — session correlation + verbs

## Interfaces die NIET gewijzigd zijn

- Geen LessonController API-wijziging
- Geen LessonWorkflow API-wijziging
- Geen event-contract wijziging
- Geen whiteboard IPC wijziging
- Geen ToolExecutor wijziging
- Geen app-code gewijzigd

## Protected WIP — onaangeroerd

lesson_controller/, math_studio, whiteboard, display_guard,
glass — **nul wijzigingen**.
