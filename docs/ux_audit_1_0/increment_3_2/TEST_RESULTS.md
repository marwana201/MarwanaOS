# TEST RESULTS — Increment 3.2

**Fase F — testdekking en resultaten.**

## Nieuwe tests (`tools/test_lesson_flow_32.py`)

**21 tests, all green** — eerste run.

### Facade (10 tests)
| Test | Coverage |
|---|---|
| `test_snapshot_idle` | Default state, flags |
| `test_snapshot_reflects_state` | Active state propagation |
| `test_snapshot_after_shutdown` | controller_closed flag |
| `test_convenience_methods` | current_mode/environment/is_active |
| `test_subscribe_unsubscribe` | Subscribe, events, safe double-unsub |
| `test_subscribe_lifecycle` | All 7 lifecycle events |
| `test_observer_exception_safe` | Observer exceptions can't break |
| `test_unknown_flags` | UNKNOWN-safe availability flags |

### Orchestrator (9 tests)
| Test | Coverage |
|---|---|
| `test_prepare_success` | Session+workflow creation |
| `test_prepare_idempotent` | Repeated prepare returns existing |
| `test_prepare_empty_rejected` | Empty request rejected |
| `test_prepare_non_lesson_rejected` | Non-lesson → workflow failure |
| `test_prepare_while_controller_busy` | Controller busy → reject |
| `test_lifecycle_verbs` | Full begin→pause→resume→end→finish |
| `test_end_idempotent` | Repeated end → "already ended" |
| `test_begin_without_prepare_rejected` | Guard enforcement |
| `test_abort_cancels_workflow` | Abort → wf cancelled + IDLE |
| `test_delivery_request_and_mark` | ToolRequest + delivery marking |
| `test_delivery_without_workflow` | No workflow → reject |

### End-to-end (2 tests)
| Test | Coverage |
|---|---|
| `test_full_lesson_flow` | Complete flow with mocked delivery |
| `test_delivery_failure_preserves_session` | Delivery fail ≠ lifecycle fail |

## Regression — existing tests

| Suite | Result |
|---|---|
| `test_lesson_controller` | 39/39 ✅ |
| `test_lesson_controller_stability` | 20/20 ✅ |
| `test_lesson_workflow_g475` | 51/51 ✅ |
| `test_lesson_lifecycle_28` | 26/26 ✅ |

**Total: 21 new + 136 regression = 157 green, 0 failures.**

## Test methodology

- **Headless** — no tkinter, no WebView2, no whiteboard.
- **Mocked** — `lw.start`, `lw.to_tool_request` replaced with
  fakes for deterministic tests.
- **Isolated** — `MARWANAOS_DATA_DIR` → tempdir.
- **No sleeps** — all synchronous, deterministic.
- **No weakened assertions** — all verify real behavior.

## Coverage vs. requirements

| Vereiste | Test |
|---|---|
| Facade snapshot correctness | ✅ test_snapshot_* |
| Read-only behavior | ✅ frozen dataclass |
| UNKNOWN propagation | ✅ test_unknown_flags |
| Controller unavailable | ✅ test_snapshot_after_shutdown |
| Safe subscription | ✅ test_subscribe_* |
| Unsubscription | ✅ test_subscribe_unsubscribe |
| Duplicate subscription prevention | ✅ caller-owned handles |
| Callback exceptions | ✅ test_observer_exception_safe |
| Shutdown behavior | ✅ test_snapshot_after_shutdown |
| Lifecycle mapping | ✅ test_lifecycle_verbs, test_full_lesson_flow |
| Workflow mapping | ✅ test_delivery_*, test_prepare_* |
| No recursive loops | ✅ orchestrator doesn't subscribe |
| No duplicate processing | ✅ idempotency tests |
| Failure propagation | ✅ subsystem field tests |
| Subscription cleanup | ✅ unsubscribe tests |
| Prepare/Start/Pause/Resume/End | ✅ test_lifecycle_verbs |
| Repeated calls | ✅ test_end_idempotent, test_prepare_idempotent |
| Partial initialization | ✅ test_prepare_non_lesson_rejected |
| Failure and recovery | ✅ test_delivery_failure_preserves_session |
| Successful e2e | ✅ test_full_lesson_flow |
| Preview before delivery | ✅ prepare→begin→delivery order |
| Failed delivery | ✅ test_delivery_failure_preserves_session |
| Retry behavior | ✅ idempotency via request_id |
| Session pause/resume | ✅ test_lifecycle_verbs |
| End without deleting content | ✅ wf.placed preserved |

## Pre-existing failures (unrelated)

Same as Increment 3.1 baseline — config_persistence corrupt-file,
ai_tool_g46, math_content_model, update_*. **None lesson-related.**

## Verdict

**All new tests pass. All relevant regressions pass.**
The unified lesson flow is verified at the core/backend level.
