# INCREMENT 3.4 — FINAL REPORT
## Classroom Home Experience

Datum: 2026-10-24 · Status: **IMPLEMENTED + UNIT-TESTED** (GUI niet
geverifieerd — open item)

## Mission check

> "When a teacher opens MarwanaOS, the desktop should make the relevant
> classroom context and next teaching actions easy to understand and
> access."

**Geleverd:** één nieuwe widget `lesson_status` (les-context + echte
snelle acties) + één optioneel `classroom`-layout-preset, volledig
binnen de bestaande desktop/widget-infrastructuur. Geen dashboard,
geen tweede shell, geen nieuwe state machine, geen verzonnen rooster.

## Opgeleverde componenten

| Component | Status |
|---|---|
| `core/desktop_layout.py` — `lesson_status` WidgetDef + `classroom` preset + labels | ✅ MODIFIED |
| `ui/desktop_widgets.py` — `_build_lesson_status` + helpers + `_BUILDERS` entry | ✅ MODIFIED |
| `tools/test_classroom_home_34.py` — 16 tests | ✅ NEW, 16/16 green |
| `docs/ux_audit_1_0/increment_3_4/` — 10 docs | ✅ COMPLETE |

## Kern-eigenschappen (spec-conformiteit)

- **Optioneel & reversibel** — preset is één keuze; `teacher`/eigen/
  `clean` layouts onaangeroerd (test-dekt).
- **Read-only context** — `lesson_context.snapshot()` +
  `subscribe_lifecycle`; geen controller-privates, geen duplicate state.
- **UNKNOWN/unavailable veilig** — "Niet beschikbaar" neutraal, nooit
  valse idle; facade-fout ≠ "geen les".
- **Echte actions only** — prepare→MarwanaAI-launch, pause/resume→
  LessonController, modes→presentation_mode. Geen decorative buttons.
- **Preview→confirm→delivery behouden** — widget is deurganger, geen
  delivery-pad; geen auto-delivery.
- **Event-driven** — géén polling (`_TICKS` bewust weggelaten);
  unsubscribe op destroy via `_on_destroy`.
- **Elegant Floating Glass** — bestaande tokens/factory's, subtiele
  statuskleuren, geen dashboard-clutter.
- **Beschermde workstreams intact** — LessonController, lesson_context,
  orchestrator, LessonWorkflow, Whiteboard, Math Studio,
  presentation_mode: **geen wijzigingen**.

## Testresultaten

- New: **16/16** ✅
- Regression: desktop_layout+widgets_phase3+stability **54** ✅,
  presentation_mode **23** ✅, lesson_flow_32 **21** ✅
- Totaal relevant: **114 green, 0 failures**

## Eerlijk open

1. **GUI NIET geverifieerd** — headless env + user-desktop-risico;
   handmatige checklist in GUI_VERIFICATION.md.
2. **Geen "komende les"-widget** — geen timetable-bron; dependency
   gedocumenteerd, niet gefabricerd.
3. **Geen les-einde-knop** — ENDING→IDLE vereist orchestrator-finish;
   bewust weggelaten om sessie-vastzetting te voorkomen.
4. **PREPARING toont alleen status** — geen orchestrator-access
   (per-sessie object, geen singleton).
5. Widget is NL-only (consistent met bestaande widget-strings).

## Out-of-scope gerespecteerd

Geen Math↔Whiteboard transfer, geen timetable-backend, geen persistent
session storage, geen notification-redesign, geen touch/stylus, geen
nieuwe LesController-states, geen tweede shell/WM, geen auto-delivery.

## STOP

Increment 3.4 is complete. **Increment 3.5 niet gestart.** Wacht op
goedkeuring.
