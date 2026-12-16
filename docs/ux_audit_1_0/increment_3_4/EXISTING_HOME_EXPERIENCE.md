# EXISTING_HOME_EXPERIENCE — Increment 3.4 Phase A audit

Audit van de bestaande Home-ervaring zoals die in de **huidige** working
tree staat (niet alleen uit eerdere increment-documenten). Datum:
2026-10-24.

## Bestaande desktop-infrastructuur

| Onderdeel | Locatie | Bevinding |
|---|---|---|
| Layout engine | `core/desktop_layout.py` | WidgetDef-registry, `make_instance`, `preset_layout(name)`, serialize/validate, add/remove/move/resize/configure, `persist_layout`/`load_saved_layout`. Volledig reversibel. |
| Widget surface | `ui/desktop_widgets.py` | `DesktopSurface` + `WidgetFrame`; `_BUILDERS` dict (wid → builder), `_TICKS` dict (wid → (tick, interval)). `_on_destroy` cleanup-hook per widget. |
| Presets | `desktop_layout.py::_PRESET_SPECS` | `clean`, `minimal`, `starter`, `productivity`, **`teacher`** (bestond al: clock, agenda, timer_access, math_access, notifications, system). |
| Widget-catalogus | `register_builtin_widgets()` | clock, agenda, quick_notes, classroom_timer, math_quickref, favorites, notifications, recents, system, ai_access, notes_access, timer_access, math_access, weather (status=planned). |
| Snelle app-launch | `_build_app_launch` + `self_launch` | Generieke quick-access widgets via `registry.by_name` + `registry.launch` — respecteert auth-gates. |
| Start Menu | `ui/start_menu.py` | Favorieten + recents (`recent_apps`/`recent_apps_ts` config). |
| Notificaties | `core/notification_service.py` | quiet_hours/min_priority/app_filters; presentation_mode floor (3.3). |

## Les-infrastructuur (uit 3.1/3.2/3.3)

| Onderdeel | Publieke interface | Voor widget bruikbaar? |
|---|---|---|
| `core/lesson_context` | `snapshot()` → LessonContextSnapshot (mode, environment, is_idle/is_active/is_lesson_running); `subscribe_lifecycle(cb)`; `unsubscribe(sub)`; `subscribe(event, cb)` | Ja — read-only facade, precies voor dit doel bedoeld. |
| `core/lesson_orchestrator.py` | per-sessie instanties (prepare/begin/pause/resume/end/finish/abort/delivery_request/mark_delivered) | Beperkt — geen singleton; widget kan geen willoze sessie-besturing zonder sessie-object. |
| `core/lesson_controller` | `get_controller()` singleton; `pause_lesson()`/`resume_lesson()`/`end_lesson()` → `TransitionResult.success`; `start_lesson(environment)` | Ja voor pause/resume — publieke singleton-methoden, geen privates. |
| `core/presentation_mode` | `get_controller()`; `.enter(mode)`/`.exit()`/`.toggle(mode)` → `ModeResult.ok`; `DesktopMode.NORMAL/PRESENTATION/FOCUS`; `.mode` property | Ja — 3.3 authority, widget mag togglen maar niet dupliceren. |

## Bevindingen die het ontwerp bepalen

1. **Geen timetable-bron** — er is geen lesrooster-backend. De `agenda`
   widget toont agenda-afspraken (calendar), geen lessen. "Komende les"
   widget is daarom **niet** gebouwd; dependency gedocumenteerd in
   WIDGET_EXPERIENCE.md.
2. **`teacher`-preset bestond al** maar bevatte geen les-context. In plaats
   van die te wijzigen (spec: established presets nietisileren) is een
   nieuw **`classroom`**-preset toegevoegd —teacher blijft ongemoeid.
3. **Orchestrator is geen singleton** — unified lesson flow (prepare →
   preview → confirm → deliver) leeft in MarwanaAI/chat. De widget kan
   "Les voorbereiden" alleen echt aanbieden als app-launch, niet als
   directe orchestrator-call.
4. **Event-driven updates beschikbaar** — `subscribe_lifecycle` dekt
   ending/ended/mode_changed/environment_changed → geen polling nodig.
5. **`_on_destroy` hook** bestaat al → unsubscribe-cleanup is triviaal.

## WIP die niet aangeraakt is

display_guard.py, math_studio.py, whiteboard main.js, tutorials
builtin.py, chat_window.py, app_cycle_stress.py, wb_workload.py,
probe_j.py — geen conflicten; Increment 3.4 raakte alleen
`desktop_layout.py` en `desktop_widgets.py` (plus nieuwe test/doc-bestanden).
