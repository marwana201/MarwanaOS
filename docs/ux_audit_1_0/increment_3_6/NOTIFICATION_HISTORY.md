# NOTIFICATION_HISTORY — Increment 3.6 Phase E

## Suppressie ≠ verwijdering (bevestigd)

De toast-gate staat **na** de history-store in `notify()`:

```
notify() → validate → history.insert + _save_history
         → toast-listener? (floor/quiet/min_priority/enabled)
         → NOTIFICATION_CREATED-event
```

Les-floor onderdrukt **alleen** de listener-call. History,
unread-count, events, actions-data — alles blijft. Getest:
`test_active_lesson_suppresses_ordinary_keeps_important` assert
4 records in history bij 0 toasts.

## Statussen (niet verward)

| Status | Betekenis | Bij les-floor-suppressie |
|---|---|---|
| recorded | in `_notifications` + events | ✅ altijd (persistent) |
| toast displayed | listener → ToastCard | alleen als ≥ floor |
| toast suppressed | floor/quiet/min_priority blokkeert | history blijft |
| action completed | action_eventAfhandeling | n.v.t. — actions leven op toast |

## Geen replay / geen storm-na-exit

- Er is **geen** deferred-delivery: suppressed toasts wordenniet
  later getoond. Spec §7 prefereert dit boven replay.
- Les-einde → floor "low" → alleen **nieuwe** notificaties toasten;
  er is geen mechanisme dat oude suppressed items opnieuw afvuurt.
- `NOTIFICATION_CREATED` vuurt per notify() één keer — context-
  wisselingen dupliceren niets (floor is stateless).
- Mode-exit (Presentation/Focus) behaved identiek — 3.3-ongewijzigd.

## Inspecteerbaarheid

- `get_notifications(unread_only/category/source_app)` ongewijzigd
  — docente ziet suppressed items gewoon in het
  meldingscentrum (`settings.sc_notifications` bestaat al).
- `max_history`/`retention_days` blijven de enige opruiming —
  les-context voegt geen extra pruning toe.

## Beperking (eerlijk)

Actions op suppressed toasts zijn niet klikbaar (toast bestaat
niet) — maar dat is per definitie van suppressie; de history-
record bevat `action_event`/`action_data` voor toekomstige
history-UI. Geen dataverlies.
