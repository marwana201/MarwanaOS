# LIFECYCLE & RESOURCE AUDIT

**Fase C — construction, initialization, cleanup, resource safety.**

## Lifecycle phases

| Phase | Behavior | Verified |
|---|---|---|
| **Construction** | `__init__` sets RLock, IDLE state, lazy context fields, `_closed=False` | ✅ |
| **Initialization** | Lazy — contexts/adapters created on first access | ✅ |
| **Activation** | `start_lesson` → PREPARING; `begin_active` → ACTIVE | ✅ |
| **Pause/Resume** | ACTIVE⇄PAUSED | ✅ |
| **End** | ACTIVE\|PAUSED→ENDING→IDLE (finish) | ✅ |
| **Shutdown** | `shutdown()` sets `_closed`, unsubscribes, releases watcher | ✅ |
| **Reinit** | `reset_controller()` drops singleton; new controller fresh | ✅ |

## Resource audit

### Event subscriptions
- `_combined_sub` — one subscription to DISPLAY_CONTEXT_CHANGED,
  created lazily via `_subscribe_combined_source()`.
- **Idempotent** — guarded by `if self._combined_sub is not None`.
- **Cleaned in shutdown()** — `event_bus.unsubscribe(sub)`.
- No duplicate subscriptions possible.

### Display watcher (display_guard.runtime)
- `_dg_watcher_held` flag tracks hold state.
- `_acquire_display_watcher()` on IDLE→non-IDLE edge.
- `_release_display_watcher()` on non-IDLE→IDLE edge + shutdown.
- **Reference-counted** in `core.display_guard.runtime` — safe
  if Display Guard app also holds it.
- **Lazy** — only acquired if display adapter exists.
- Pure lifecycle (no display_context call) → watcher never spins
  up. **Verified by test.**

### Display adapter
- `_display_adapter` lazy — created on first `display_context()`.
- `shutdown()` calls `adapter.shutdown()` if exists.
- Factory injectable (`_display_adapter_factory`) for tests.

### Recommendation engine
- `_reco_engine` lazy — created on first `recommendations()`.
- No shutdown method needed — pure in-memory rules.
- Preferences loaded per-call via `lc_prefs.load_preferences()`.

### Context caches
- `_math_context` + `_math_context_fp` — fingerprint-gated.
- `_combined` + `_combined_fp` — fingerprint-gated.
- `_combined` rebuilt on display/math/lifecycle changes.
- No unbounded growth — single cached context each.

### Timers/background
- **None.** No `threading.Timer`, no `after()`, no polling.
- Display refresh is event-driven (watcher → adapter → event).
- All transitions synchronous.

### Memory retention
- `LessonState` is frozen dataclass — immutable, no references
  to windows/apps.
- Contexts hold normalized data only — no widget references.
- `LessonProfile` declarative — no app handles.
- **No UI dependencies** — headless by design.

## Cleanup verification (BEWEZEN)

| Scenario | Result |
|---|---|
| `shutdown()` then transitions | all rejected "shut down" |
| `shutdown()` twice | idempotent, no raise |
| `shutdown()` preserves state | final mode kept |
| `reset_controller()` | old controller closed, new is IDLE |
| watcher during ACTIVE→IDLE | released |
| watcher without adapter | never acquired |
| event subscription | unsubscribed in shutdown |
| adapter | shutdown() called |

## Potential issues (minor, not defects)

1. **`_last_success`/`_last_rejected`** — diagnostic dicts, not
   cleared on shutdown. Harmless (small, diagnostic only).
2. **`pending_transition`** — field exists, never set. Reserved.
3. **Context caches after shutdown** — `_math_context`,
   `_combined` not cleared. If controller is GC'd, they go with
   it. If singleton persists, stale contexts remain readable —
   acceptable (read-only, fingerprint-gated).
4. **No explicit `close()`** — `shutdown()` is the only cleanup;
   naming is consistent.
5. **Thread-safety of `closed` property** — reads `_closed`
   without lock. `_closed` is set under lock in `shutdown()` but
   read without — benign race (bool read is atomic in CPython).

## Lifecycle verdict

**Clean.** Lazy init, explicit shutdown, idempotent cleanup,
no leaks, no UI coupling, no background threads. The controller
is safe to create/destroy/recreate.
