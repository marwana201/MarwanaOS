# NOTIFICATION_SETTINGS — Increment 3.6 Phase F

## Bestaande settings (ongewijzigd)

`apps/settings.py::build_notifications` dekt: enabled, sound,
display_duration, keep_history, max_history, retention_days,
max_visible_toasts, position, toast_size, min_priority,
sound_type/sound_file, quiet_hours (enabled/start/end/weekdays/
follow_schedule), app_filters, clear-history.

## Toegevoegd: één minimale setting

| Sleutel | Config | Standaard | UI |
|---|---|---|---|
| `notifications.classroom_quiet` | boolean | **True** | `switch_row` "Minder meldingen tijdens lessen" / "Fewer notifications during lessons" |

- Geplaatst direct onder "Meldinggeschiedenis bijhouden" in de
  bestaande Meldingen-sectie — geen nieuw scherm/dashboard.
- `save_notif_settings` persist `nc["classroom_quiet"]` — alle
  andere notification-keys onaangeroerd (save overschrijft de
  hele `notifications`-dict uit de vars; de nieuwe var is
  initialized uit config → round-trip safe).
- `DEFAULT_CONFIG["notifications"]["classroom_quiet"] = True` —
  expliciete default; ontbrekende key in oude configs →
  `config.get(..., True)` fallback = zelfde effect. Migratie:
  geen actie nodig, niets overschreven.
- **Reversibel:** toggle uit → `lesson_floor` ≡ "low" → exact
  pre-3.6 gedrag. Geen permanente suppressie, geen les-state
  opgeslagen.
- **Uitleg in UI:** label is docent-taal; de precieze floors
  staan in docs (spec: geen interne thresholds exposen).

## Locales

- `locales/nl.json`: `"settings.classroom_quiet": "Minder
  meldingen tijdens lessen"`
- `locales/en.json`: `"settings.classroom_quiet": "Fewer
  notifications during lessons"`
- `tr()`-fallback dekt ontbrekende keys; beide talen gezet.

## Wat NIET is toegevoegd

- Geen priority-matrix, geen per-app les-filters, geen
  "les-pauze"-knop — spec verbiedt een grote preference-matrix;
  één toggle dekt de classroom-behoefte.
