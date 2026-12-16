# LESSON CONTROLLER — ARCHITECTURE INVENTORY

**Fase A — complete architectuur-inventaris van
`core/lesson_controller/` (11 modules, ~2500 regels).**

## Package-overzicht

| Module | Regels | Verantwoordelijkheid |
|---|---|---|
| `__init__.py` | 43 | Public exports |
| `models.py` | 162 | Typed immutable models |
| `transitions.py` | 95 | Guard tables + run_guards |
| `events.py` | 70 | EventBus publish helpers |
| `state.py` | 754 | LessonController + singleton |
| `profiles.py` | 92 | Declarative environment profiles |
| `preferences.py` | 77 | Teacher preference load/save |
| `display_context.py` | 475 | Display topology adapter |
| `math_context.py` | 372 | Math content normalization |
| `combined_context.py` | 349 | Fused context + fingerprint |
| `recommendations.py` | 673 | Rule-based suggestions |
| `diagnostics.py` | 37 | describe() helper |

## State machine

### States (`LessonMode`)
```
IDLE → PREPARING → ACTIVE ⇄ PAUSED → ENDING → IDLE
```

### Transitions (guards → commit → events)

| Naam | Van → Naar | Guards | Events |
|---|---|---|---|
| `start_lesson(env)` | IDLE → PREPARING | `_require_idle` | mode_changed |
| `begin_active()` | PREPARING → ACTIVE | `_require_mode(PREPARING)` | started, mode_changed |
| `pause_lesson()` | ACTIVE → PAUSED | `_require_mode(ACTIVE)` | paused, mode_changed |
| `resume_lesson()` | PAUSED → ACTIVE | `_require_mode(PAUSED)` | resumed, mode_changed |
| `end_lesson()` | ACTIVE\|PAUSED → ENDING | `_require_mode(ACTIVE,PAUSED)` | ending, mode_changed |
| `finish_lesson()` | ENDING → IDLE | `_require_mode(ENDING)` | ended, mode_changed |
| `abort_preparation()` | PREPARING → IDLE | `_require_mode(PREPARING)` | mode_changed |
| `request_environment_change(env)` | ACTIVE (env swap) | `_require_active` + `_valid_environment` + `_different_environment` | environment_changed |

### Guard semantics
- Guards are **pure predicates** — evaluated BEFORE mutation.
- First failure rejects; state untouched, no events.
- `_reject_locked` increments `_transitions_failed`, records
  `_last_rejected`.
- `TransitionResult` is **frozen dataclass** — immutable.

### Commit pipeline (`_transition`)
```
with RLock:
    closed? → reject
    run_guards → reject if reason
    build_state(state) → new_state
    self._state = new_state  (atomic under lock)
    counters++ → _transitions_ok, _last_success
    result = TransitionResult(...)
# lock released
on_commit()          # best-effort, exceptions logged
_publish_events()    # best-effort, exceptions logged
_refresh_combined()  # never raises
_sync_display_watcher(prev_mode, new_mode)
```

**Atomicity:** state commit is atomic under RLock. Side-effects
(events, watcher, combined) run AFTER lock — a crash there does
NOT corrupt state.

## Environment modes

`EnvironmentMode`: LAPTOP / PRESENTATION / INTERACTIVE_BOARD.

- Mutable ONLY while ACTIVE (guard `_require_active`).
- `_different_environment` rejects no-op switches.
- `_valid_environment` coerces string→enum, rejects invalid.
- `finish_lesson` resets env to LAPTOP, preserves
  `previous_environment`.
- **Not mutually exclusive** — it's a single current value, not
  a set.

## Context modules

### DisplayContext (`display_context.py`, 475 rules)
- `DisplayContextAdapter` — lazy, read-only topology detection.
- Fed by shared `DisplayWatcher` (display_guard.runtime,
  reference-counted).
- `context()` cached; `refresh()` authoritative re-detect;
  `schedule_refresh()` deferred.
- Publishes `DISPLAY_CONTEXT_CHANGED` events.

### MathContentContext (`math_context.py`, 372 rules)
- Normalized from `MathResponsePlan` or `RequestIntelligence`.
- `update_math_context(source)` stores ONLY normalized context,
  never raw plan. Fingerprint-diff → publish on change.
- `refresh_math_context(message)` runs G4.1–G4.5 pipeline.
- Failure preserves previous context (returns None).

### CombinedLessonContext (`combined_context.py`, 349 rules)
- Fuses display + math + lesson state.
- `combine_lesson_context(disp, math, snapshot)` pure function.
- `fingerprint()` + `relevance_fingerprint()` for dedup.
- `_refresh_combined()` never raises; fingerprint-gated publish.

## Recommendations (`recommendations.py`, 673 rules)

- `RecommendationEngine` — rule-evaluated, deduplicated.
- Lifecycle: new → shown → accepted|dismissed|expired.
- `respond()` records choice ONLY — never executes.
- `collect(proposals, fp)` dedups by context fingerprint.
- `set_relevance_fingerprint()` — Fase 2.8 suppression keyed on
  rule-relevant projection (metadata churn doesn't re-arm).
- `generate_combined()` preferred over legacy `generate()` when
  combined context available (stricter rules).

## Events & contracts

### EventBus integration
- `events.py` publish helpers — best-effort, post-commit.
- `LessonEvents` in `core.event_catalog` — STARTED, PAUSED,
  RESUMED, ENDING, ENDED, MODE_CHANGED, ENVIRONMENT_CHANGED,
  DISPLAY_CONTEXT_CHANGED, MATH_CONTEXT_CHANGED,
  COMBINED_CONTEXT_CHANGED.
- `_payload()` compact hint — consumers re-read `snapshot()`.
- `_subscribe_combined_source()` — one-shot subscription to
  DISPLAY_CONTEXT_CHANGED → `_refresh_combined()`.

### Public API (state.py)
```
start_lesson(env) → TransitionResult
begin_active() → TransitionResult
pause_lesson() → TransitionResult
resume_lesson() → TransitionResult
end_lesson() → TransitionResult
finish_lesson() → TransitionResult
abort_preparation() → TransitionResult
request_environment_change(env) → TransitionResult
snapshot() → LessonState (immutable)
get_profile(env) → LessonProfile | None
describe() → dict
display_context() → DisplayContext
refresh_display_context() → DisplayContext
math_context() → MathContentContext
update_math_context(source) → ctx | None
refresh_math_context(msg) → ctx | None
combined_context() → CombinedLessonContext
refresh_combined_context() → ctx
recommendations(refresh=True) → list
respond_to_recommendation(id, accepted) → bool | None
mark_recommendation_shown(id) → bool
shutdown() → None
closed → bool
```

### Singleton
- `get_controller()` — lazy, thread-safe double-checked.
- `reset_controller()` — shutdown + drop (test helper).

## Thread-safety

- Single `threading.RLock` guards all state.
- Guards + commit inside lock; events/watchers/combined AFTER.
- `snapshot()` returns immutable `LessonState` — safe to share.
- Context modules have own locks/fingerprints.
- Display watcher refcounted in `display_guard.runtime`.

## Key design decisions (verified)

1. **Headless** — no tkinter, no apps.*, no Win32 in controller.
2. **Two dimensions** — lifecycle (LessonMode) vs environment
   (EnvironmentMode) are separate; math is context not env.
3. **Profiles are declarative** — never open apps/move windows.
4. **Events post-commit** — subscribers can't corrupt state.
5. **Fingerprint dedup** — contexts publish only on real change.
6. **Best-effort side-effects** — publish/refresh failures logged,
   never break transitions.
7. **Read-only contexts** — display/math/combined are advisory.
