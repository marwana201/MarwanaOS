# CLASSROOM_NOTIFICATION_POLICY — Increment 3.6 Phase B

## Policy: classroom floor — meest restrictieve wint

De toast-beslissing is deterministisch en centraal in
`NotificationService.notify()`. De **effectieve floor** is het
maximum van twee onafhankelijke floors:

```
effective_floor = max(presentation_mode_floor, lesson_floor)
toast_toon ⇔ priority ≥ effective_floor
            ∧ min_priority_ok ∧ ¬quiet_hours ∧ enabled
```

`max` isPrioriteitsgewijs (low<normal<high<critical) — de strengste
context wint; geen enkele context kan een andere **verzwakken**.

## Les-floor mapping (`_lesson_floor`)

| Les-mode (`lesson_context.snapshot().mode`) | Floor | Effect |
|---|---|---|
| `active` | **high** | low+normal toasts onderdrukt; high+critical blijven |
| `preparing` | **normal** | alleen low-toasts onderdrukt |
| `paused` | **low** | geen extra suppressie → bestaande voorkeuren |
| `ending` | **low** | les loopt af → normale gedrag |
| `idle` | **low** | geen les → ongewijzigd |
| onbekend/`""`/`None` | **low** | nooit als "les actief" behandelen |
| snapshot() faalt/ontbreekt | **low** | veiligste fallback |

Toegelicht: ACTIVE is de enige staat waar "ordinary distracting
toasts" echt storing zijn; PREPARING is transitioneel (alleen de
laagste ruis weg); PAUSEDexisting voorkeuren (spec-tabel).

## Volledige beslissingsvolgorde

1. `notifications.enabled` — uit → geen history/toast/event
   (bestaand; log-only).
2. `app_filters[source_app]` — ⚠-existing bug: logt, blokkeert niet
   (ongewijzigd; los probleem, niet door 3.6 aangeraakt).
3. **History**: `persistent ∧ keep_history` → opslaan. Altijd,
   ongeacht floors — suppressie is toast-only.
4. **Toast**: `enabled` ∧ `min_priority(config)` ∧
   `priority ≥ effective_floor` ∧ `¬quiet_hours`.
   - `effective_floor = max(mode_floor, lesson_floor)`
   - `lesson_floor` alleen actief als `classroom_quiet` ≠ False
     (default True).
5. `NOTIFICATION_CREATED`-event — altijd (persistent), zodat
   historie-UI en listeners consistent blijven.

## Prioriteitssemantiek

- Geen nieuwe priority-waarden; low/normal/high/critical ongewijzigd.
- Les-gerelateerde notificaties worden **niet** automatisch
  gepromoveerd — urgentie komt van de producer, niet van de context.
- "high" floor tijdens les = ordinary (low/normal) onderdrukt;
  HIGH/CRITICAL (_updates, backup-fail, security_) komen door —
  "genuinely require immediate attention" blijft intact.

## Reversibiliteit & predictibiliteit

- `classroom_quiet=False` → lesson_floor ≡ "low" → exact het oude
  gedrag (test:`test_opt_out_disables_lesson_floor`).
- Les-einde → snapshot()==idle → floor "low" → direct normale
  notificaties (geen burst: suppressie verhinderde alleen toast,
  history stapelde gewoon — er is geen replay-mechanisme).
- Geen state in de service: floor wordt per `notify()` freshly
  berekend → geen subscriptions, geen polling, geen callbacks na
  shutdown, geen duplicate-init issues.
