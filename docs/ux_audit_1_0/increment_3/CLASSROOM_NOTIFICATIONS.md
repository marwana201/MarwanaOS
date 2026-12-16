# CLASSROOM NOTIFICATIONS — Analyse

**Onderzoeksgebied F:** Contextgevoelige notificaties tijdens
onderwijs.

## Huidige situatie (BEWEZEN via code)

### Notification infrastructure (`core/notification_service.py`)

| Feature | Bestaat? | Detail |
|---|---|---|
| NotificationService (singleton) | ✅ | EventBus subscription |
| Toast listener | ✅ | `set_toast_listener` |
| quiet_hours | ✅ | `_quiet_hours_active(config, priority)` |
| min_priority filter | ✅ | `_meets_min_priority` |
| app_filters | ✅ | per-app on/off |
| Priority levels | ✅ | low/medium/high/... |
| Dismiss/dismiss_all | ✅ | |
| Backup-complete events | ✅ | auto-notify |

### Wat NIET bestaat

- **LessonMode-awareness** — notifications checken niet of een
  les ACTIEF is.
- **Presentation-awareness** — geen "fullscreen/presenting" flag.
- **Classroom-context filter** — geen "during lesson, suppress
  non-critical" logica.
- **Escalation** — geen "urgent-only during lesson" mode.

## Sterke punten

1. **Filter-infrastructuur isrijp** — quiet_hours, min_priority,
   app_filters zijn precies de hooks die een lesson-mode nodig
   heeft.
2. **EventBus integratie** — notifications komen via events, dus
   LessonController kan eventspublishen die de filter respecteert.
3. **Toast listener is gescheiden** — UI kan kiezen om wel/niet te
   renderen.
4. **Priority model bestaat** — "suppress low-priority during
   lesson" is triviaal bovenop.

## Tekortkomingen

| # | Tekortkoming | Impact |
|---|---|---|
| N-01 | **Geen lesson-awareness** — LessonMode.ACTIVE verandert niets aan notifications | Meldingen kunnen les verstoren |
| N-02 | **Geen presentation-awareness** — fullscreen/presenting heeft geen effect | Toast kan over lesmateriaal |
| N-03 | **Geen "classroom hours" profile** — quiet_hours is generic, niet les-specifiek | Docent moet handmatig instellen |
| N-04 | **Geen notification batching** — meerdere meldingen = meerdere toasts | Les = visuele ruis |
| N-05 | **Geen "return after lesson" digest** — onderdrukte meldingen verdwijnen | Docent mist context na les |
| N-06 | **Toast positioning** — geen "corner during lesson" variant | Kan canvas overlappen |

## Mogelijke verbeteringen

1. **LessonMode → notification filter** — ACTIVE → suppress
   low/medium, keep high/urgent.
2. **"Les-uren" profile** — aparte quiet_hours preset gekoppeld
   aan LessonController.schedule.
3. **Notification digest** — onderdrukte meldingen → samenvatting
   na ENDING→IDLE.
4. **Toast placement** — during lesson → subtiele corner, geen
   center-overlay.

## Risico's

- **Niet alle meldingen onderdrukken** — backup-fail, errors moeten
  altijd zichtbaar zijn.
- LessonController is WIP — integratie-afhankelijk.
- User moet controle houden — filter moet opt-out zijn.

## Acceptatiecriteria

- Tijdens LessonMode.ACTIVE: geen low/medium toasts.
- High-priority (errors, backup-fail) altijd zichtbaar.
- Na les: optionele digest van onderdrukte meldingen.
- Bestaande quiet_hours/min_priority blijven werken.
