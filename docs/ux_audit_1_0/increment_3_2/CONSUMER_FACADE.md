# CONSUMER FACADE — `core/lesson_context`

**Fase B — public boundary voor lesson context.**

## Ontwerp

`core/lesson_context/__init__.py` — één module, ~200 regels.
Headless, geen tkinter/UI-imports, testbaar zonder desktop.

## Public API

### Snapshot

```python
@dataclass(frozen=True)
class LessonContextSnapshot:
    mode: str                    # "idle"|"preparing"|"active"|"paused"|"ending"
    environment: str             # "laptop"|"presentation"|"interactive_board"
    previous_environment: str | None
    revision: int
    started_at: str | None
    last_transition_at: str | None
    controller_closed: bool
    display_available: bool      # UNKNOWN-safe flag
    math_available: bool         # UNKNOWN-safe flag
    combined_fingerprint: str | None
```

**Properties:** `is_idle`, `is_active`, `is_lesson_running`.

### Convenience

```python
snapshot() → LessonContextSnapshot       # never raises
current_mode() → str
current_environment() → str
is_lesson_active() → bool
```

### Subscription

```python
@dataclass(frozen=True)
class Subscription:
    handle: Any                          # opaque event-bus handle

subscribe(event_name, callback) → Subscription | None
unsubscribe(sub) → None                 # safe twice, safe post-shutdown
subscribe_lifecycle(callback) → list[Subscription]
```

## Garanties

| Vereiste | Implementatie |
|---|---|
| Read-only | `LessonContextSnapshot` frozen dataclass |
| No private internals | Only `snapshot()` + `_display_adapter`/`_math_context`/`_combined` **existence checks** (not access) |
| UNKNOWN-safe | `*_available` flags; `combined_fingerprint=None` when absent |
| Never raises | All paths try/except → safe defaults |
| No side effects | `snapshot()` never triggers adapter/pipeline creation |
| Safe subscribe | Returns None on failure; observer exceptions caught |
| No callbacks post-unsubscribe | event_bus.unsubscribe removes handle |
| No duplicate subs | Caller owns handle; no auto-resubscribe |
| Shutdown-safe | `controller_closed` flag exposed; unsubscribe idempotent |
| Thread-safe | Delegates to controller RLock; no facade locks held during callbacks |

## UNKNOWN vs defaults

| Situatie | Gedrag |
|---|---|
| Controller unavailable | `controller_closed=True`, mode="idle" (safe fallback) |
| Display context not created | `display_available=False` |
| Math context not created | `math_available=False` |
| Combined not built | `combined_fingerprint=None` |
| Event bus down | `subscribe()` → None |

**UNKNOWN is never converted to False/disabled** — the flags
distinguish "no data" from "data says no".

## Observer exception safety

```python
_safe_dispatch(callback, event):
    try: callback(event)
    except Exception: _log.debug(...)   # never propagates
```

Observer failures are logged, never reach controller state.

## Event delivery semantics

- `subscribe(event_name, cb)` — cb receives the Event object.
- `subscribe_lifecycle(cb)` — subscribes to all 7 lifecycle
  events (started/paused/resumed/ending/ended/mode_changed/
  environment_changed).
- Events are **post-commit** (controller publishes after state
  commit) — subscribers see consistent state.
- Payload is a compact hint — consumers call `snapshot()` for
  authoritative state.

## What consumers should do

```python
from core import lesson_context as lc

# Read state
s = lc.snapshot()
if s.is_lesson_running:
    ...

# Subscribe once, unsubscribe on cleanup
sub = lc.subscribe("lesson.mode.changed", on_change)
# ... later
lc.unsubscribe(sub)

# Or all lifecycle events
subs = lc.subscribe_lifecycle(on_lifecycle)
for s in subs: lc.unsubscribe(s)
```

## What consumers must NOT do

- ❌ `from core.lesson_controller.state import get_controller`
  then `._state`, `._combined`, `._display_adapter`
- ❌ Poll `snapshot()` in tight loops — use events
- ❌ Assume `display_available=True` means data is fresh —
  check `combined_fingerprint` for staleness
- ❌ Store `LessonContextSnapshot` across transitions — always
  re-read `snapshot()`
