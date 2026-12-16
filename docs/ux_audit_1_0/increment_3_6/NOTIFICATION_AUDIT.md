# NOTIFICATION_AUDIT — Increment 3.6 Phase A

Audit van de **huidige** working tree. Datum: 2026-10-24.

## Architectuur (bestaand, onaangeroerd)

| Onderdeel | Locatie | Bevinding |
|---|---|---|
| Authority | `core/notification_service.py` | Singleton `NotificationService`; `notify()` → history + `NOTIFICATION_CREATED`-event + toast-listener. |
| Prioriteiten | `NotificationPriority` | low(0)/normal(1)/high(2)/critical(3); invalid → normal. |
| History | `_notifications` + `notifications.json` | atomic_write; `persistent`-flag; `keep_history`/`max_history`/`retention_days` config; unread-count, mark-read, dismiss, filters (unread/category/app). |
| Toast-renderer | `ui/toast.py` `ToastManager`/`ToastCard` | stacking (`max_visible_toasts`, default 4), reposition, hover-pause countdown, priority-durations, auto-dismiss, actions, reduced-motion via design tokens. |
| Toast-gating | `notify()` regels ~265-285 | listener vuurt ALLEEN als: `enabled` ∧ `_meets_min_priority` ∧ `mode_floor_ok` ∧ `not _quiet_hours_active`. |
| Mode-floor (3.3) | `presentation_mode.notification_floor()` | NORMAL→"low", FOCUS→"high", PRESENTATION→"critical". Al in `notify()` geïntegreerd. |
| Quiet hours | `_quiet_hours_active` | HIGH+ breekt altijd door; `follow_schedule`→calendar-today; weekdays_only; overnight-window ok. |
| min_priority | `_meets_min_priority` | user-floor, onafhankelijk van mode-floor. |
| Sources | event-bus `NOTIFICATION_DISPATCH` (calendar, notes), `auto_update`, `broadcast_service`, `BACKUP_COMPLETED` | alle via dezelfde `notify()`. |
| Settings UI | `apps/settings.py::build_notifications` | enabled/sound/history/quiet_hours/min_priority/app_filters/position/toast_size/sound_file. |

## Beslissingsvolgorde (bestaand, vóór 3.6)

1. `notifications.enabled` — globally uit → skip (log only).
2. `app_filters[source_app]` — ⚠ **BEVINDING: filter logt maar blokkeert NIET** (geen return/skip; notification wordt gewoon aangemaakt). Bug in bestaand gedrag — gedocumenteerd, NIET gefixt (buiten scope, zou behaviour change zijn).
3. History: `persistent ∧ keep_history` → altijd opgeslagen (ongeacht toast).
4. Toast: `enabled` ∧ `min_priority` ∧ `presentation_floor` ∧ `¬quiet_hours`.

## 3.3-compatibiliteit (`notification_floor`)

- Semantiek: minimum-priority-string; NORMAL→"low" = geen extra suppressie.
- Ordering correct (low<normal<high<critical).
- Quiet-hours: onafhankelijk — HIGH+ doorbreekt quiet hours én floor.
- app_filters:zie bevinding hierboven (toast-onafhankelijk).
- FOCUS→"high", PRESENTATION→"critical" — onaangeroerd.
- Suppressie = **toast-only**: history + `NOTIFICATION_CREATED`-event
  vuren altijd (persistent). Bevestigd in code én tests.

## Gaten t.o.v. Increment 3.6

1. **Geen les-bewustzijn** — tijdens ACTIVE les worden ordinary
   (low/normal) toasts normaal getoond; spec eist suppressie van
   "ordinary distracting toasts" met behoud van importante.
2. **Geen les-floor** — presentation/focus-floor bestaat al;
   les-context ontbreekt volledig in de keten.
3. **Geen/docent-instelling** — teacher kan les-gedrag niet
   afstemmen (spec staat opt-out voor).

## Wat NIET gevonden is (spec-checklist)

- Geen deferred-delivery mechanisme — suppression is toast-only,
  geen replay. Acceptabel: spec prefereert history-behoud boven
  replay (§7).
- Geen tweede toast renderer/queue — ToastManager is single.
- Geen les-gerelateerde notificaties — sources zijn system/app-
  level; les-events gaan via EventBus, niet via notify().

## Readiness

**READY** — de bestaande floor-mechaniek (presentation_mode +
`_floor_ok`) is exact het hook-punt dat de spec voor ogen had;
les-floor voegt daar natloos aan toe zonder tweede mechanisme.
