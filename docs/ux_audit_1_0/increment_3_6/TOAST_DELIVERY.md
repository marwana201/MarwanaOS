# TOAST_DELIVERY — Increment 3.6 Phase D

## Huidige delivery (ongewijzigd)

`notify()` → `listener(notif)` = `ToastManager.show_toast` →
`ToastCard` op `notifications.position` (default top-right),
stacking via `_reposition_toasts`, max `max_visible_toasts` (4),
oudste vervalt bij overloop, hover pauzeert countdown,
priority-gedifferentieerde durations, action-knoppen intact.

## Les-context effect

Alleen de **floor** verandert: welke prioriteiten de listener
déén bereiken. Wie door de floor komt, krijgt exact de
bestaande toast-ervaring — geen aparte les-toast-stijl, geen
tweede renderer, geen verplaatste .

| Context | Toast-gedrag |
|---|---|
| ACTIVE les | low+normal onderdrukt; high/critical normale toast |
| PREPARING | alleen low onderdrukt |
| PAUSED/IDLE/UNKNOWN | ongewijzigd |
| +PRESENTATION | stringenter: critical-only (3.3) |
| +FOCUS | stringenter: high+ (3.3) |

## Storm-beheersing (bestaand)

- `max_visible_toasts=4` → overschot dismisses oldest;
  `_reposition_toasts` herschakelt — geen overlap-bomb.
- priority-durations: critical langer visible.
- Suppressie zelf is storm-remmer: ordinary storm tijdens les
  produceert géén toasts (history blijft stapelen, bounded door
  `max_history`).

## Plaatsing & focus

- Geen wijziging: top-right-corner conform `notifications.position`;
  geen automagische repositioning toegevoegd (spec: alleen als
  existing implementatie dat echt nodig heeft — hij doet dat niet;
  teaching-canvas-dekking is position-config affaire).
- Geen focus-steal: toasts zijn transient windows, geen
  raise/focus-opdragen; actions zijn opt-in clicks.
- Geen window-movement, geen desktop-layout-wijziging, geen
  presentation/focus-mode-interferentie (mode is dominant van toast).

## Actions & lifecycle

- `action_event`/`action_data` op Notification ongewijzigd —
  wie door de floor komt, heeft werkende actions.
- Toast-destroy ruimt card op (`_on_toast_closed` → reposition);
  geen leaks als floor wisselt (floor is stateless per-call).
