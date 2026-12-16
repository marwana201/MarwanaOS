# STATE MACHINE STABILITY

**Fase B — transition matrix, invalid transitions, edge cases.**

## Complete transition matrix

| From | To | Preconditions | Side effects | Failure behavior |
|---|---|---|---|---|
| IDLE | PREPARING | env valid, not closed | started_at set, revision++ | reject: "already active" if not IDLE |
| PREPARING | ACTIVE | mode=PREPARING | _started_monotonic, events started+mode_changed | reject if wrong mode |
| ACTIVE | PAUSED | mode=ACTIVE | events paused+mode_changed | reject if wrong mode |
| PAUSED | ACTIVE | mode=PAUSED | events resumed+mode_changed | reject if wrong mode |
| ACTIVE\|PAUSED | ENDING | mode in (ACTIVE,PAUSED) | events ending+mode_changed | reject if IDLE/PREPARING/ENDING |
| ENDING | IDLE | mode=ENDING | env→LAPTOP, prev_env preserved, started_at=None | reject if wrong mode |
| PREPARING | IDLE | mode=PREPARING | env→LAPTOP, prev_env preserved | reject if wrong mode |
| ACTIVE | env-change | mode=ACTIVE, env valid, env≠current | env swap, prev_env=old, events environment_changed | reject if not ACTIVE/invalid/same |

## Invalid transitions — all rejected (BEWEZEN via tests)

| Attempt | From | Result |
|---|---|---|
| start while PREPARING/ACTIVE/PAUSED/ENDING | non-IDLE | ❌ "lesson already active" |
| begin_active while IDLE/ACTIVE/PAUSED/ENDING | non-PREPARING | ❌ guard rejects |
| pause while IDLE/PREPARING/PAUSED/ENDING | non-ACTIVE | ❌ guard rejects |
| resume while not PAUSED | any | ❌ guard rejects |
| end while IDLE/PREPARING/ENDING | non-ACTIVE/PAUSED | ❌ guard rejects |
| finish while not ENDING | any | ❌ guard rejects |
| abort while not PREPARING | any | ❌ guard rejects |
| env-change while IDLE/PREPARING/PAUSED/ENDING | non-ACTIVE | ❌ "requires ACTIVE" |
| env-change to invalid string | ACTIVE | ❌ "unknown environment" |
| env-change to same env | ACTIVE | ❌ "environment unchanged" |
| ANY after shutdown | closed | ❌ "controller is shut down" |

## Edge cases — verified (BEWEZEN, 20 new tests)

| Case | Result |
|---|---|
| **Repeated start** | 2nd rejected — "already active" |
| **Repeated pause** | 2nd rejected — wrong mode |
| **End inactive lesson** | rejected — guard |
| **Concurrent start (20 threads)** | exactly 1 winner (RLock) |
| **Concurrent pause (10 threads)** | exactly 1 winner |
| **snapshot() during event publish** | no deadlock (RLock reentrant) |
| **Double shutdown** | idempotent, no raise |
| **shutdown then any transition** | all rejected "shut down" |
| **shutdown preserves final state** | ACTIVE stays ACTIVE |
| **abort → restart** | clean IDLE→PREPARING again |
| **end from PAUSED** | works → ENDING |
| **env-change while PAUSED/PREPARING** | rejected "requires ACTIVE" |
| **invalid env string** | rejected "unknown environment" |
| **finish resets env→LAPTOP** | prev_env preserved |
| **revision monotonic** | strictly increasing per transition |
| **TransitionResult immutable** | frozen dataclass |

## Atomicity analysis

**State commit is atomic** — `self._state = new_state` under
RLock. Guards evaluate before mutation. No partial state possible.

**Side-effects are post-commit** — `on_commit`, `_publish_events`,
`_refresh_combined`, `_sync_display_watcher` all run AFTER lock
release. A crash in any of these does NOT corrupt `self._state`.

**Exception during build_state** — if `build_state` raises inside
the lock, the exception propagates but `self._state` was NOT yet
assigned (assignment happens after build returns). State stays
consistent. The exception is NOT caught in `_transition` — it
propagates to caller. **This is a gap**: an unexpected exception
in build_state would propagate as a Python exception rather than
a TransitionResult. However, all current `build` functions are
simple dataclass constructors — they cannot realistically fail.

## Re-entrancy

- `snapshot()` during event publish: **safe** — RLock is
  reentrant, subscriber can call back.
- Transition during event publish: **safe** — events publish
  outside lock; a subscriber calling `start_lesson()` would
  acquire the lock fresh and run a new transition.
- **No deadlock risk** — single RLock, no nested locks across
  modules (contexts have own locks).

## Concurrency verdict

**Thread-safe.** Single RLock, atomic commit, post-lock side
effects. 20-thread race → exactly 1 winner. No torn state.

## Minor observations (not defects)

1. `build_state` exceptions propagate as Python exceptions, not
   TransitionResult — acceptable since builders are trivial.
2. `_last_success`/`_last_rejected` are diagnostic, not part of
   LessonState — fine.
3. `pending_transition` field exists in LessonState but is never
   set — reserved for future async transitions.
4. No timeout on transitions — all synchronous, appropriate for
   a state machine.
