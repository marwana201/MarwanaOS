# FINDINGS REGISTER — Classroom UX

**Geïntegreerde bevindingen uit alle zeven
onderzoeksgebieden.** Statussen: BEWEZEN / GEDEELTELIJK
GEVERIFIEERD / VOORGESTELD / ONBEKEND.

---

## P0 — Blokkeert betrouwbare les-ervaring

**Geen.** Geen crashes, data-loss of a11y-blockers objectief
aangetoond.

## P1 — Grote invloed op dagelijks docentgebruik

| ID | Bevinding | Gebied | Status | Impact | Complexiteit | Afhankelijkheden |
|---|---|---|---|---|---|---|
| CU-01 | **Geen unified lesson-flow** — docent moet zelf chat→preview→confirm→whiteboard orkestreren; geen "nu les starten" | B,D | BEWEZEN | Hoog | Hoog | lesson_controller WIP, deep-link router |
| CU-02 | **LessonController heeft geen app-callers** — state machine + context + recommendations bestaan maar apps lezen hem niet | D | BEWEZEN | Hoog | Middel | lesson_controller Fase 2.1+ |
| CU-03 | **Geen presentation/focus mode** — geen single-gesture "les-modus"; chrome blijft, notifications storend | C,F | BEWEZEN | Hoog | Hoog | LessonMode events, window_manager, notification filter |
| CU-04 | **Geen "vandaag's les" op desktop-home** — les-hervatten vereist app→bestanden→hervatten | A | BEWEZEN | Middel-Hoog | Middel | desktop_widgets, teacher_workspace deep-link |
| CU-05 | **Math Studio ↔ Whiteboard geen transfer** — wiskundige content = twee werelden, copy-paste | B,D | BEWEZEN | Middel-Hoog | Middel | math_content_model WIP |

## P2 — Efficiëntie/consistentie/gebruiksgemak

| ID | Bevinding | Gebied | Status | Impact |
|---|---|---|---|---|
| CU-06 | Classroom Mode naming verwarrend ("mode" = window presets, geen les-modus) | B | BEWEZEN | Middel |
| CU-07 | `fullscreen_start` op prep-apps (planner, library) — focus op_wrong_moment | B | BEWEZEN | Laag-Middel |
| CU-08 | Notifications niet lesson/presentation-aware (infra bestaat, filter mist) | F | BEWEZEN | Middel |
| CU-09 | Geen touch-target audit; CTk vs web touch inconsistency | E | ONBEKEND | Middel |
| CU-10 | Geen multi-monitor lesson preset (les op bord, notes op laptop) | E,C | BEWEZEN | Middel |
| CU-11 | Les-planner docs niet gelinkt aan whiteboard docs | B,D | BEWEZEN | Middel |
| CU-12 | Drie "les"-concepten (assistant/workflow/planner) — verwarring | B | BEWEZEN | Middel |
| CU-13 | FAINT contrast ongetest voor lange lessen | G,H | ONBEKEND | Laag-Middel |
| CU-14 | CTk sticky-kleur: live accent-wijziging vereist recreate | G | BEWEZEN | Laag |
| CU-15 | Whiteboard buiten CTk-token-systeem (web palette) | G | BEWEZEN | Laag |

## P3 — Visuele verfijning / extra functionaliteit

| ID | Bevinding | Gebied |
|---|---|---|
| CU-16 | Geen shared timer/progress/focus componenten (alleen app-level) | G |
| CU-17 | Geen "presentation density" variant (compact/spacious) | G,E |
| CU-18 | Geen notification digest na les (onderdrukte meldingen verdwijnen) | F |
| CU-19 | Start Menu recents zijn app-level, niet document/les-level | A |
| CU-20 | Widget-catalogus generiek — geen les-specifieke widgets (agenda, klas-tijd) | A |
| CU-21 | `COLORS["accent_hover"]` legacy conditional | G |
| CU-22 | Math Studio badge-duplicatie (deferred, WIP) | G |

## Afhankelijkheden & risico's

- **lesson_controller is Fase 2.1 WIP** — CU-01/02/03/08 hangen
  af van voltooiing van state machine → UI-binding.
- **math_content_model is WIP** — CU-05 blocked tot klaar.
- **display_guard WIP** — CU-10 partially blocked.
- **Geen hardware** — CU-09/10 vereisen fysieke validatie.
- **Whiteboard is webapp** — stylus/touch werk is web-side.

## Behouden (moet niet "verbeterd" worden)

- Chat→Whiteboard IPC pipeline (mature, permission+confirm).
- LessonController architectuur (guards, events, context).
- Desktop widget-infrastructuur (WidgetFrame, drag, ticks).
- Notification filter-infra (quiet_hours, min_priority, app_filters).
- Teacher Workspace hub (presets, deep-links).
- Elegant Floating Glass + Increment-2 token/accent system.
- `fullscreen_start` + snap + window overview.

## Prioriteit voor 1.0.0

**Must-have (P1):** CU-01, CU-02, CU-03 — de "één les-ervaring"
trio. Zonder deze is MarwanaOS een verzameling apps, niet een
les-werkomgeving.

**Should-have (P2):** CU-04, CU-05, CU-08 — en consistentie.

**Nice-to-have (P3):** rest — polish na stabiel.
