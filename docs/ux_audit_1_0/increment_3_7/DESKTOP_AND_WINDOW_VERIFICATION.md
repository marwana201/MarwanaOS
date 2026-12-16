# DESKTOP_AND_WINDOW_VERIFICATION — Increment 3.7 Phase B

## Wat opfeitelijke hardware is geverifieerd

Alle desktop/windowing-logica is **unit/integration-getest op de
ARM64-machine** (118+71 tests groen — zie REGRESSION_RESULTS).
Dat dekt: layout-presetdata, widget-constructie/destructie,
window-manager-register, focus/raise/minimize-logica,
classroom-preset-spec, lesson_status-widgetdata.

## Wat NIET is geverifieerd (eerlijk)

Fysieke GUI-interactie — echt openen/sluiten/minimaliseren van
vensters op het echte scherm, visuele layout, focus-stealing,
orphaned-window-checks — vereist de draaiende Tkinter-desktop.
Als CLI-agent kan ik die niet Meaningvol aansturen zonder de
actieve usersessie te“T_printf” — en spec §2.2 verbiedt
disturbance. **Markering: NOT GUI-VERIFIED.**

## Code-inspectiebevindingen (desktop-stabiliteit)

- `desktop_layout.py`: preset-activation is data-driven; classroom
  preset is spec + `lesson_status`-WidgetDef — geen nieuwe
  window-code.
- `desktop_widgets.py::_build_lesson_status`: read-only
  `lesson_context.snapshot()` + `subscribe_lifecycle` — géén
  `_TICKS`-polling, géén window-creatie; widget destructie volgt
  het bestaande widget-levencyclus-pad (zelfde als alle widgets).
- Window-manager: single-instance via mutex (core/app-launch
  pad) — duplicaat-open wordt door het OS-pad geblokkeerd; dit
  is de protective laag die 3.7 niet mag omzeilen.
- Layout-persistence: `desktop_layout` slaat widget-set op;
  classroom-preset de/activeert via bestaande save/load —
  **geen** permanente-layout-mutatie door de les-status zelf.

## Handmatige checklist (vereist)

1. Desktop starten → widgets zichtbaar, geen duplicaten na
   refresh.
2. `classroom`-preset activeren → `Lesstatus`-widget verschijnt;
   deactiveren → vorige layout hersteld.
3. Math Studio + Whiteboard openen → switch/minimize/restore →
   geen orphan/duplicate; normale close + heropen via launcher.
4. Les-context laden → widget updaten zonder polling-visible
   CPU-piek.

## Conclusie

**Logic/integratie: VERIFIED op ARM64-hardware. Fysieke
window-behavior: NOT VERIFIED** — checklist vereist.
