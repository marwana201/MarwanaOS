# INCREMENT 3.6 — FINAL REPORT
## Classroom Notifications

Datum: 2026-10-24 · Status: **IMPLEMENTED + UNIT-TESTED** (GUI open)

## Mission check

> "Notifications remain useful during teaching without unnecessarily
> interrupting lessons — one system, history preserved, teacher in
> control, normal desktop behavior intact."

**Geleverd:** een classroom-floor in de **bestaande**
`NotificationService.notify()` — geen tweede service, geen queue,
geen renderer, geen history-wijziging. De presentation/focus-floor
(3.3) en de nieuwe les-floor combineren most-restrictive-wint.

## Gewijzigde componenten

| Component | Status |
|---|---|
| `core/notification_service.py` — `_lesson_floor(config)` + effective-floor-combinatie in `notify()` | ✅ MODIFIED |
| `core/config.py` — `DEFAULT_CONFIG.notifications.classroom_quiet=True` | ✅ MODIFIED |
| `apps/settings.py` — `classroom_quiet`-var + save + `switch_row` | ✅ MODIFIED |
| `locales/nl.json` + `en.json` — `settings.classroom_quiet` | ✅ MODIFIED |
| `tools/test_classroom_notifications_36.py` — 14 tests | ✅ NEW, 14/14 |
| `docs/ux_audit_1_0/increment_3_6/` — 10 docs | ✅ COMPLETE |

`ui/toast.py`, `core/presentation_mode.py`, `core/lesson_context/`,
`lesson_orchestrator`, `lesson_status`-widget, Math↔Whiteboard-pad:
**allemaal onaangeroerd**.

## Gedragsmatrix (uitgevoerd)

| Context | Floor | Ordinary toast | Important toast |
|---|---|---|---|
| Normale desktop | low | ✅ | ✅ |
| Les preparing | normal | alleen low muted | ✅ |
| Les **active** | high | ❌ muted (history ✅) | high/critical ✅ |
| Les paused | low | ✅ | ✅ |
| Les ending/idle | low | ✅ | ✅ |
| +Presentation | critical | alleen critical | critical ✅ |
| +Focus | high | high+ | high+ ✅ |
| Context UNKNOWN/fout | low | ✅ (nooit aannemen) | ✅ |

## Testresultaten

- New: **14/14** ✅
- Regression: **88 passed** (notification 8, presentation 23,
  classroom_home 16, lesson_flow 21, lesson_stability 20) +
  settings/i18n 19/20 (1 pre-existing config-quarantine-failure,
  unrelated)

## Eerlijk open

1. **GUI NIET geverifieerd** — checklist in GUI_VERIFICATION.md.
2. **`app_filters`-bug gedocumenteerd, niet gefixt** — filter
   logt maar blokkeert niet (pre-existing; fix = behaviour change
   buiten scope).
3. **Geen deferred delivery** — suppressed toasts replayen niet
   (spec-preferentie: history-behoud boven replay).
4. **Actions op suppressed toasts** ontoegankelijk zolang toast
   niet bestaat — history-record behoudt action-data.
5. Default `classroom_quiet=True` = nieuwe les-context
   suppressie is **standaard aan** — reversible via Settings;
   specgedragstabel eist dit, expliciet gemaakt.

## Out-of-scope gerespecteerd

Geen nieuwe subsystem/queue/renderer/priority-enum, geen
settings-redesign, geen replay-mechanisme, geen les-states,
geen timetable, geen touch, geen multi-monitor-work, geen
Math↔Whiteboard-wijzigingen, geen ongerelateerde refactors.

## STOP

Increment 3.6 is complete. **Increment 3.7 niet gestart.** Wacht
op goedkeuring.
