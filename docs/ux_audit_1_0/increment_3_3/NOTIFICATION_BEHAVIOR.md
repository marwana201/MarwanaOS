# NOTIFICATION BEHAVIOR

**Fase E — contextgevoelige notificaties.**

## Mechanism

`core/presentation_mode.notification_floor()` returns the
minimum priority allowed to show a toast:

| Mode | Floor | Toasts shown |
|---|---|---|
| NORMAL | `low` | All (existing behavior) |
| FOCUS | `high` | HIGH + CRITICAL only |
| PRESENTATION | `critical` | CRITICAL only |

`notification_service.notify()` checks the floor before calling
the toast listener:

```python
mode_floor = _pm().notification_floor()
_floor_ok = (_prio_order.get(p_val, 1)
             >= _prio_order.get(mode_floor, 0))
if (listener is not None and ... and _floor_ok ...):
    listener(notif)
```

## What is preserved

| Aspect | Behavior |
|---|---|
| Notification history | **Always persists** — nothing deleted |
| Event publish | `NOTIFICATION_CREATED` always fires |
| Notification Center | All notifications visible (Ctrl+N) |
| User preferences | `enabled`, `app_filters`, `min_priority`, `quiet_hours` untouched |
| Priority model | LOW/NORMAL/HIGH/CRITICAL unchanged |
| Toast listener | Only the toast display is gated |

## What is suppressed

| Mode | Suppressed toasts | Still shown |
|---|---|---|
| FOCUS | LOW, NORMAL | HIGH, CRITICAL |
| PRESENTATION | LOW, NORMAL, HIGH | CRITICAL |

**CRITICAL** = errors, system failures, backup-fail — always
visible even during presentation.

## Restoration

- `exit()` → floor returns to `low` → normal behavior resumes.
- No state persists after exit — floor is computed live from
  `_mode`.
- Notifications suppressed during mode are NOT replayed —
  they exist in history/center for later review.

## Design rationale

- **Floor, not filter** — reuses existing priority model;
  no parallel queue, no deleted notifications.
- **Toast-only suppression** — the notification itself is
  never lost; only the transient popup is gated.
- **Live computation** — floor reads current mode each call;
  no caching, no stale state.
- **Fail-safe** — if `presentation_mode` import fails,
  floor defaults to `low` (normal behavior).

## Limitations (documented)

- Toast suppression is **UI-level** — the notification is
  created and persisted normally.
- No "digest" of suppressed notifications — they live in
  Notification Center history.
- No per-app override during modes — floor is global.
- Sound/haptic feedback not addressed (out of scope).
