# CONTEXT CONTRACT PROPOSAL

**Fase E — stabiel contract voor toekomstige app-consumers.**

## Ontwerpprincipes

1. **Controller is authority** — apps consumeren `snapshot()` +
   context-methods, nooit private `_state`/`_combined`.
2. **Immutable snapshots** — `LessonState`/`DisplayContext`/
   `MathContentContext`/`CombinedLessonContext` zijn frozen/
   read-only.
3. **Fingerprint dedup** — consumers needn't poll; events signal
   change.
4. **No UI leakage** — contract is headless; apps zelf
   rendering.
5. **Backward-compatible** — additions only, geen breaking
   changes aan bestaande public methods.

## Voorgesteld contract

### 1. Lesson state (lifecycle)

```python
@dataclass(frozen=True)
class LessonStateSnapshot:
    mode: str                    # "idle"|"preparing"|"active"|"paused"|"ending"
    environment: str             # "laptop"|"presentation"|"interactive_board"
    previous_environment: str | None
    started_at: str | None
    last_transition_at: str | None
    revision: int
```

**Source:** `controller.snapshot().to_dict()` — already stable.

### 2. Environment state

```python
class EnvironmentMode(str, Enum):
    LAPTOP = "laptop"
    PRESENTATION = "presentation"
    INTERACTIVE_BOARD = "interactive_board"
```

**Source:** `models.EnvironmentMode` — already public.

### 3. Lesson profile (per environment)

```python
@dataclass(frozen=True)
class LessonProfile:
    profile_id: str
    environment: str
    desired_apps: tuple[str, ...]
    layout_preferences: dict
    notification_policy: str      # "quiet"|"normal"|"lesson"
    hints: tuple[str, ...]
```

**Source:** `profiles.get_profile(env)` — already public.

### 4. Display context

```python
@dataclass(frozen=True)
class DisplayContextSnapshot:
    monitors: tuple[MonitorInfo, ...]
    primary_monitor: str | None
    external_connected: bool
    presentation_ready: bool
    fingerprint: str
```

**Source:** `controller.display_context()` — already public,
read-only, UNKNOWN before first refresh.

### 5. Math context

```python
@dataclass(frozen=True)
class MathContextSnapshot:
    reliability: str             # "high"|"medium"|"low"|"unknown"
    topic: str | None
    level: str | None
    has_visualization: bool
    fingerprint: str
```

**Source:** `controller.math_context()` — already public.

### 6. Combined context (fusion)

```python
@dataclass(frozen=True)
class CombinedContextSnapshot:
    lesson_mode: str
    environment: str
    display: DisplayContextSnapshot
    math: MathContextSnapshot
    recommendations_eligible: bool
    fingerprint: str
    relevance_fingerprint: str
```

**Source:** `controller.combined_context()` — already public.

### 7. Recommendations

```python
@dataclass(frozen=True)
class RecommendationSnapshot:
    recommendation_id: str
    type: str
    title: str
    description: str
    priority: int
    status: str                   # "new"|"shown"|"accepted"|"dismissed"|"expired"
    requires_consent: bool
```

**Source:** `controller.recommendations()` + `respond_to_recommendation()`.

### 8. Events (subscriptions)

Apps subscribe via `core.event_bus` to `LessonEvents`:

```
lesson.started, lesson.paused, lesson.resumed,
lesson.ending, lesson.ended, lesson.mode_changed,
lesson.environment_changed,
lesson.display_context.changed,
lesson.math_context.changed,
lesson.combined_context.changed
```

**Payload:** compact hint — consumers call `snapshot()`/
`combined_context()` for truth.

## Application consumption matrix

| App | Needs | Contract methods | Optional? |
|---|---|---|---|
| **Desktop** | mode, environment | `snapshot()`, events | mode only |
| **Lesson Planner** | mode, combined | `snapshot()`, `combined_context()` | math optional |
| **Math Studio** | math context | `math_context()`, `update_math_context()` | display optional |
| **Whiteboard** | mode, environment | `snapshot()`, `combined_context()` | math optional |
| **Display Guard** | environment, display | `display_context()`, `snapshot()` | math no |
| **Notifications** | mode, environment | `snapshot()`, profile.notification_policy | context no |
| **Window Manager** | mode, environment, profile | `snapshot()`, `get_profile()` | math no |
| **Taskbar** | mode | `snapshot()` | env no |
| **Start Menu** | mode | `snapshot()` | env no |

## Capability state (what's unknown)

| Capability | Status | Reason |
|---|---|---|
| Touch targets | UNKNOWN | No hardware test |
| Stylus pressure | UNKNOWN | WebView2-side |
| Multi-monitor present | PARTIAL | display_context detects, no routing |
| Notification suppression | READY | infra exists, needs LessonMode hook |
| Window spotlight | NOT READY | no implementation |
| External screen route | NOT READY | display_guard detects only |

## Stability guarantees

- **`snapshot()` always safe** — immutable, no side effects.
- **Context methods never raise** — return UNKNOWN/empty on failure.
- **Events never break transitions** — best-effort publish.
- **No UI dependency** — all headless.
- **Singleton is process-wide** — one controller per process.

## What apps should NOT do

- ❌ Access `controller._state`, `_combined`, `_display_adapter`
- ❌ Call `request_environment_change` without user consent
- ❌ Assume environment = math content (math is context)
- ❌ Poll `snapshot()` in tight loops — use events
- ❌ Store `LessonState` references — always re-read snapshot()
- ❌ Create own LessonController — use `get_controller()`

## Versioning

Contract is **additive-only** — new fields/methods may be added,
existing never removed/renamed. `revision` counter allows
consumers to detect staleness.
