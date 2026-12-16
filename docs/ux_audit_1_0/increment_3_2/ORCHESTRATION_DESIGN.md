# ORCHESTRATION DESIGN — `core/lesson_orchestrator`

**Fase D — dunne coördinatie-grens.**

## Verantwoordelijkheden

| Verantwoordelijkheid | Owner |
|---|---|
| Lesson lifecycle (IDLE→PREPARING→ACTIVE⇄PAUSED→ENDING→IDLE) | LessonController |
| Environment mode | LessonController |
| Display/math/combined context | LessonController |
| Lesson content (plan→generate→preview→spec) | LessonWorkflow |
| Whiteboard delivery (add_lesson IPC) | ToolExecutor + whiteboard |
| **Session correlation** (wf.request_id ↔ controller session) | **Orchestrator** |
| **Idempotent verbs** (prepare/begin/pause/resume/end/finish/abort) | **Orchestrator** |
| **Failure attribution** (subsystem field) | **Orchestrator** |

## Wat de orchestrator NIET doet

- ❌ Reimplementeert LessonController
- ❌ Reimplementeert LessonWorkflow
- ❌ Slaat eigen lifecycle-state op (delegeert naar `snapshot()`)
- ❌ Dupliceert les-content
- ❌ Owns whiteboard internals
- ❌ UI-afhankelijk
- ❌ Generic service locator

## Public API

```python
class LessonOrchestrator:
    def __init__(self, environment=EnvironmentMode.LAPTOP)

    # Session info
    session_id → str | None          # wf.request_id
    workflow → LessonWorkflow | None
    snapshot() → LessonState         # delegates to controller

    # Verbs (all idempotent)
    prepare(request_text) → OrchestrationResult
    begin() → OrchestrationResult
    pause() → OrchestrationResult
    resume() → OrchestrationResult
    end() → OrchestrationResult
    finish() → OrchestrationResult
    abort() → OrchestrationResult

    # Delivery (uses existing contract)
    delivery_request() → ToolRequest | None
    mark_delivered(result) → OrchestrationResult
```

```python
@dataclass(frozen=True)
class OrchestrationResult:
    ok: bool
    subsystem: str          # controller|workflow|delivery|session
    action: str
    reason: str
    session_id: str | None
    workflow: Any           # LessonWorkflow | None
    detail: dict | None
```

## Idempotency matrix

| Call | First | Repeated | Behavior |
|---|---|---|---|
| `prepare()` | creates session+workflow | returns existing | `already prepared` |
| `begin()` | PREPARING→ACTIVE | controller rejects | `success=False` |
| `pause()` | ACTIVE→PAUSED | controller rejects | `success=False` |
| `resume()` | PAUSED→ACTIVE | controller rejects | `success=False` |
| `end()` | ACTIVE→ENDING | `already ended` | `ok=True, reason="already ended"` |
| `finish()` | ENDING→IDLE | controller rejects | `success=False` |
| `abort()` | PREPARING→IDLE | `already ended` | `ok=True` |
| `mark_delivered()` | preview→done | status check | idempotent via request_id |

## Failure attribution

| Failure | subsystem | reason |
|---|---|---|
| Empty request | `session` | "empty request" |
| Controller not idle | `controller` | mode value |
| Controller transition rejected | `controller` | guard reason |
| Workflow clarify | `workflow` | clarify question |
| Workflow exception | `workflow` | exception type+msg |
| Not a lesson request | `workflow` | "not a lesson request" |
| Delivery failed | `delivery` | error string |
| No workflow | `workflow`/`delivery` | "no workflow" |

**No failure is hidden** — every result names its subsystem.

## Ordering — verified

```
prepare(request_text)
  ├─ controller.start_lesson(env)     → PREPARING
  └─ workflow.start(text)             → content pipeline
       ├─ success → session_id = wf.request_id
       └─ failure → controller stays PREPARING (recoverable)

begin()          → controller.begin_active()   → ACTIVE
preview()        → workflow.preview_message()  → teacher sees
confirm+deliver  → delivery_request() → ToolRequest
                   → caller executes ToolExecutor
                   → mark_delivered(result)

pause()/resume() → controller transitions
end()            → controller.end_lesson()     → ENDING
finish()         → controller.finish_lesson()  → IDLE
abort()          → controller.abort_preparation() → IDLE
                 + wf.status = "cancelled"
```

**Why this order is correct:**
- Controller session exists BEFORE content generation — if
  content fails, the session is still valid (PREPARING).
- Content is built during PREPARING — teacher previews before
  ACTIVE.
- Delivery requires ACTIVE — lesson must be running.
- Teacher controls preview→confirm→deliver — orchestrator never
  auto-delivers.

## Thread safety

- `self._lock` (RLock) guards `_workflow`, `_session_id`, `_ended`.
- Controller has own RLock — no nested lock issues.
- `snapshot()` delegates — no state caching.
- `delivery_request()`/`mark_delivered()` lock briefly.

## Lifecycle

- Orchestrator is NOT a singleton — one per lesson session.
- No `shutdown()` needed — it holds no resources beyond refs.
- `abort()`/`end()`/`finish()` mark `_ended` — prevents reuse.
- After `_ended`, `prepare()` rejects — new orchestrator needed.

## Singleton?

**No.** Unlike `get_controller()`, orchestrators are per-session.
A teacher prepares one lesson at a time; creating a new
orchestrator per lesson is cleaner than resetting state.
