# REGRESSION & WIP SAFETY — Increment 3.2

**Fase G — protected workstreams verification.**

## Protected areas — untouched

| Area | Status | Evidence |
|---|---|---|
| `core/lesson_controller/` | ✅ Zero modifications | Only consumed via public API |
| `core/lesson_workflow.py` | ✅ Zero modifications | Only consumed via public API |
| `core/lesson_content.py` | ✅ Zero modifications | Indirect via workflow |
| `core/lesson_generator.py` | ✅ Zero modifications | Indirect via workflow |
| `core/lesson_whiteboard.py` | ✅ Zero modifications | Indirect via workflow |
| Math Studio | ✅ Zero modifications | Not touched |
| Whiteboard | ✅ Zero modifications | `to_tool_request()` unchanged |
| Display Guard | ✅ Zero modifications | Not touched |
| Glass/desktop | ✅ Zero modifications | No UI changes |
| Apps | ✅ Zero modifications | No app callers added |

## New files only

| File | Type |
|---|---|
| `core/lesson_context/__init__.py` | NEW — facade |
| `core/lesson_orchestrator.py` | NEW — orchestrator |
| `tools/test_lesson_flow_32.py` | NEW — tests |
| `docs/ux_audit_1_0/increment_3_2/*.md` | NEW — docs |

## Modified files

**None.** Zero modifications to existing code.

## API compatibility

| Contract | Status |
|---|---|
| LessonController public API | ✅ Unchanged — only consumed |
| LessonWorkflow public API | ✅ Unchanged — only consumed |
| LessonEvents catalog | ✅ Unchanged — only subscribed |
| EventBus subscribe/unsubscribe | ✅ Unchanged — only used |
| `whiteboard.add_lesson` ToolRequest | ✅ Unchanged — only produced |
| `deliver_lesson` IPC | ✅ Unchanged — not touched |
| `get_controller()` singleton | ✅ Unchanged — only used |

## WIP dependencies — respected

| WIP | Impact |
|---|---|
| lesson_controller Fase 2.1+ | Consumed via stable public API only |
| display_guard | Not touched; watcher lifecycle unchanged |
| math_content_model | Not touched; math_context read-only |
| whiteboard geometry/selection | Not touched; IPC contract only |
| glass/desktop | Not touched; no UI changes |

## Regression verification

| Suite | Before (3.1) | After (3.2) | Delta |
|---|---|---|---|
| test_lesson_controller | 39 ✅ | 39 ✅ | 0 |
| test_lesson_controller_stability | 20 ✅ | 20 ✅ | 0 |
| test_lesson_workflow_g475 | 51 ✅ | 51 ✅ | 0 |
| test_lesson_lifecycle_28 | 26 ✅ | 26 ✅ | 0 |
| **New** test_lesson_flow_32 | — | 21 ✅ | +21 |

**Zero regressions.** All existing tests still pass.

## Pre-existing failures (unchanged)

| Failure | Status |
|---|---|
| test_config_persistence corrupt-file | Pre-existing WIP — unrelated |
| ai_tool_g46 | Pre-existing WIP — unrelated |
| math_content_model | Pre-existing WIP — unrelated |
| update_* | Pre-existing WIP — unrelated |

**None caused by Increment 3.2.**

## Safety verdict

**Clean.** Additive-only implementation:
- New facade consumes existing public API
- New orchestrator coordinates existing components
- Zero modifications to protected code
- Zero API changes
- Zero regressions
- All new tests pass
