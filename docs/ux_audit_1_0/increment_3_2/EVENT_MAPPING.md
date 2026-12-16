# EVENT MAPPING — Controller ↔ Workflow

**Fase C — expliciete mapping tussen de twee state machines.**

## Ontwerpprincipe

LessonController en LessonWorkflow zijn **orthogonale** state
machines. De mapping is **event-driven en eenrichtings** —
geen gedeelde state, geen API-vervanging.

```
LessonController lifecycle events
    ↓ (LessonEvents via EventBus)
core.lesson_context subscribers (facade)
    ↓
Apps / Orchestrator observers

LessonWorkflow status changes
    ↓ (return values — functionele API)
Orchestrator session tracking
```

## Gemapte events

| Source event | Target behavior | Conditions | Failure handling |
|---|---|---|---|
| `lesson.started` (begin_active) | Observers notified; orchestrator session ACTIVE | mode PREPARING→ACTIVE | Publish is best-effort; observer exceptions caught |
| `lesson.paused` | Observers notified; session PAUSED | ACTIVE→PAUSED | Same |
| `lesson.resumed` | Observers notified; session ACTIVE | PAUSED→ACTIVE | Same |
| `lesson.ending` | Observers notified; session ENDING | ACTIVE\|PAUSED→ENDING | Same |
| `lesson.ended` (finish) | Observers notified; session IDLE | ENDING→IDLE | Same |
| `lesson.mode.changed` | Generic mode-change signal | Any lifecycle | Same |
| `lesson.environment.changed` | Environment switch signal | ACTIVE only | Same |
| `lesson.display_context.changed` | Display topology update | Adapter refresh | Combined context refusion |
| `lesson.math_context.changed` | Math content update | Fingerprint change | Combined context refusion |
| `lesson.combined_context.changed` | Fused context update | Fingerprint change | Recommendations re-eval |

## Workflow → Controller mapping

LessonWorkflow is **functioneel** — geen events, geen callbacks.
Status changes are returned synchronously:

| Workflow action | Controller expectation | Orchestrator behavior |
|---|---|---|
| `prepare()` → `lw.start()` | controller PREPARING | session_id = wf.request_id |
| `begin()` → `begin_active()` | workflow preview exists | ACTIVE; content NOT auto-delivered |
| `delivery_request()` → `to_tool_request()` | ACTIVE + preview confirmed | Returns ToolRequest; caller executes |
| `mark_delivered(result)` | ok+document_id → wf.status="done" | Delivery subsystem result |
| `pause()/resume()` | ACTIVE⇄PAUSED | Content preserved |
| `end()/finish()` | ACTIVE→ENDING→IDLE | wf.status unchanged (content kept) |
| `abort()` | PREPARING→IDLE | wf.status="cancelled" |

## Critical mappings — verified

| Vereiste | Implementatie | Verified |
|---|---|---|
| Start ≠ auto-generate content | `prepare()` builds workflow but does NOT deliver | ✅ test |
| Pause ≠ destroy content | `pause_lesson()` only changes mode; wf untouched | ✅ test |
| Resume ≠ restart content | `resume_lesson()` only changes mode | ✅ test |
| End ≠ delete content | `end_lesson()`/`finish_lesson()` don't touch wf.placed/spec | ✅ test |
| Content failure ≠ lifecycle failure | workflow exception → OrchestrationResult(subsystem="workflow"); controller stays PREPARING | ✅ test |
| Delivery failure ≠ silent success | `mark_delivered` requires ok+document_id; else subsystem="delivery" | ✅ test |
| Repeated events ≠ duplicate ops | Controller guards reject; orchestrator idempotent | ✅ test |
| Shutdown removes subscriptions | `unsubscribe()` safe; facade has no persistent subs | ✅ test |
| Partial init recoverable | prepare failure → controller PREPARING; abort() cleans | ✅ test |

## No recursive loops

- Controller events → facade subscribers → orchestrator observers.
- Orchestrator verbs → controller transitions → controller events.
- **No cycle**: orchestrator does NOT subscribe to controller
  events; it calls controller methods directly (synchronous).
- Facade subscribers are user-registered; orchestrator is not
  auto-subscribed.

## No duplicate processing

- `prepare()` idempotent — returns existing session.
- `begin()` → controller guard rejects if not PREPARING.
- `end()` → orchestrator `_ended` flag + controller guard.
- `mark_delivered()` → workflow status check (preview→done once).
- Event subscribers: each `subscribe()` is independent; no
  auto-multiplexing.

## Missing events — none needed

All required signals exist in `LessonEvents`. Workflow status
is synchronous (function return), not event-based — this is
correct for a functional pipeline. **No new event types
introduced.**

## Subscription lifecycle

```
subscribe() → Subscription(handle)
  ↓
event_bus.subscribe(event_name, wrapped_callback)
  ↓
[events flow]
  ↓
unsubscribe(sub) → event_bus.unsubscribe(handle)
  ↓
[no more callbacks]
```

- Observer exceptions caught in `_safe_dispatch`.
- `unsubscribe()` idempotent (safe twice).
- `subscribe_lifecycle()` returns list — caller unsubscribes each.
- No auto-cleanup on controller shutdown — caller responsibility
  (documented; facade is stateless).
