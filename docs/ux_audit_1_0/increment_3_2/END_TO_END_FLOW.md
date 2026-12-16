# END-TO-END FLOW — Unified Lesson Flow

**Fase E — eerste end-to-end lesflow (backend/core).**

## Gekozen sequence (geverifieerd)

```
1. Teacher: "Geef een les lineaire vergelijkingen voor havo 4"
2. orchestrator.prepare(text)
   ├─ controller.start_lesson(LAPTOP)  → PREPARING
   └─ workflow.start(text)             → plan→content→spec→preview
3. Context: lc.snapshot() → mode="preparing"
4. Teacher reviews preview (workflow.preview_message)
5. Teacher confirms → orchestrator.begin() → ACTIVE
6. orchestrator.delivery_request() → ToolRequest(whiteboard.add_lesson)
7. Caller executes ToolExecutor → whiteboard IPC → document
8. orchestrator.mark_delivered(result) → wf.status="done"
9. Observers receive lifecycle events throughout
10. orchestrator.pause()/resume() → PAUSED⇄ACTIVE
11. orchestrator.end() → ENDING
12. orchestrator.finish() → IDLE
```

## Waarom deze volgorde

| Stap | Waarom |
|---|---|
| Controller FIRST | Session bestaat voor content — content-failure laat session intact |
| Workflow in PREPARING | Content wordt gebouwd terwijl session "preparing" is |
| Teacher preview | `preview_message()` — teacher-controlled, geen auto-delivery |
| begin() → ACTIVE | Les is officially running; delivery now allowed |
| delivery_request() | Returns ToolRequest — caller executes existing contract |
| mark_delivered() | Honest success: ok+document_id only |

## Teacher control points

| Moment | Teacher action | System response |
|---|---|---|
| After prepare | Review preview | `preview_message(wf)` |
| After preview | Confirm or edit | `apply_edit()` or `begin()` |
| After begin | Deliver to whiteboard | `delivery_request()` → executor |
| During lesson | Pause/resume | `pause()`/`resume()` |
| After lesson | End | `end()` → `finish()` |

**No auto-delivery** — orchestrator never calls the executor.
**No auto-publish** — content stays in preview until teacher
confirms via the existing chat/executor path.

## Failure paths (tested)

| Scenario | Result | Session state |
|---|---|---|
| Empty request | `subsystem="session"` | IDLE |
| Controller busy | `subsystem="controller"` | unchanged |
| Workflow clarify | `subsystem="workflow"` | PREPARING (recoverable) |
| Workflow exception | `subsystem="workflow"` | PREPARING |
| Not a lesson | `subsystem="workflow"` | PREPARING |
| Delivery fails | `subsystem="delivery"` | ACTIVE (preserved) |
| Delivery succeeds | `subsystem="delivery"`, ok | ACTIVE |
| End during PREPARING | `subsystem="controller"` reject | PREPARING |
| Abort during PREPARING | `subsystem="controller"`, ok | IDLE + wf cancelled |

## Event flow during lesson

```
prepare → mode_changed (IDLE→PREPARING)
begin   → started + mode_changed (PREPARING→ACTIVE)
pause   → paused + mode_changed (ACTIVE→PAUSED)
resume  → resumed + mode_changed (PAUSED→ACTIVE)
end     → ending + mode_changed (ACTIVE→ENDING)
finish  → ended + mode_changed (ENDING→IDLE)
```

Context events (display/math/combined) fire independently
when their fingerprints change — not part of lifecycle.

## What is NOT implemented (correctly)

- ❌ No UI/dashboard — backend orchestration only
- ❌ No auto-delivery — teacher confirms via existing chat
- ❌ No new preview/editor — uses `preview_message()`
- ❌ No whiteboard internals — uses `to_tool_request()`
- ❌ No lesson persistence — session is in-memory
- ❌ No multi-lesson queue — one orchestrator per lesson

## Integration points for future phases

| Future need | Current hook |
|---|---|
| UI "Start les" button | `orchestrator.prepare(text)` |
| Context display | `lc.snapshot()` + `subscribe_lifecycle()` |
| Chat integration | `orchestrator.delivery_request()` → existing executor |
| Notification suppression | `lc.snapshot().mode` in notification filter |
| Focus mode | `lc.snapshot().environment` + `get_profile()` |

## Verified end-to-end (test_full_lesson_flow)

```
prepare → PREPARING → begin → ACTIVE →
delivery_request → mark_delivered(ok) →
pause → PAUSED → resume → ACTIVE →
end → ENDING → finish → IDLE
Events: 7+ lifecycle events observed
```
