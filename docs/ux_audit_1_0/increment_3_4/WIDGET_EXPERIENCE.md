# WIDGET_EXPERIENCE — Increment 3.4 Phase F

## Widgetkeuze: alleen `lesson_status` toegevoegd

| Kandidaat | Oordeel |
|---|---|
| `classroom_timer` | **Bestaand, onaangeroerd** — `_build_classroom_timer` is functioneel (start/pauze/reset + presets, 1s-tick). Geen tweede timer gebouwd. |
| `lesson_status` | **Nieuw** — enige widget die de les-context echt nodig heeft; catalogus had geen les-status. |
| `agenda` (bestaand) | Toont calendar-afspraken, **geen lessen** — geen rooster-bron, dus geen "komende les"-data verzonnen. |
| "Komende les"-widget | **Niet gebouwd** — geen reliable timetable/schedule-bron in repo. Dependency expliciet: vereist lesrooster-backend (buiten scope). |
| Quick actions als aparte widgets | Niet nodig — `lesson_status` bundelt ze contextueel; `*_access` widgets dekken pure launches al. |

## `lesson_status` — specificaties

- **Doel:** beatvende "wat nu / wat nu doen"-widget voor de les.
- **Grootte:** default 0.26×0.22 fractie, `min_size=(240,160)`,
  `resizable=True` — past in `classroom`- en `teacher`-achtige layouts.
- **Data:** `lesson_context.snapshot()` (read-only) + lifecycle-events.
- **Acties:** alleen echte contracten (zie LESSON_FLOW_ENTRY.md).
- **Verwijderbaar:** ja — standaard widget remove via layout/RC-menu;
  destroy roept `_on_destroy` → unsubscribe, geen leaks.
- **Configureerbaar:** nee (geen cfg-behoefte) — consistente met
  `classroom_timer` die ook geen cfg heeft.
- **UNKNOWN/unavailable:** neutrale "Niet beschikbaar", nooit valse staat.
- **Refresh:** event-driven (`subscribe_lifecycle` + `after_idle`);
  **geen** `_TICKS`-entry → nul polling. `_ls_refresh` is idempotent
  (destroy+rebuild van `_ls_body` children).
- **Subscriptions:** één per widget-instance, unsubscribed op destroy;
  geen duplicaten bij refresh (sub build, niet in refresh).

## Bestaande widgets in `classroom`-preset

`clock`, `agenda`, `classroom_timer`, `math_access`, `timer_access`,
`system` — allemaal bestaande, beproefde builders; preset is alleen een
nieuwe *combinatie*, geen nieuwe widget-code.
