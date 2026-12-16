# DESKTOP_INTEGRATION — Increment 3.4 Phase C

## Gekozen aanpak: widget + preset (combinatie, justified)

| Optie | Oordeel |
|---|---|
| Nieuw dashboard-scherm | ✗ Spec 2.1 verbiedt tweede shell; spec §4 "not a generic dashboard". |
| Bestaand `teacher`-preset wijzigen | ✗ Spec: established presets nietisileren zonder sterke reden; `teacher` isAlgemeen-docent, `classroom` is les-specifiek. |
| **Nieuwe widget `lesson_status` + nieuw preset `classroom`** | ✓ Minste nieuwe infra, volledig reversibel, opt-in. |

## Layout-wijzigingen in `core/desktop_layout.py`

1. **`_PRESET_SPECS["classroom"]`** — 7 widgets in fractional coords:
   - `clock` (0.04,0.05), `agenda` (0.04,0.27) — links,
   - `lesson_status` (0.30,0.05), `classroom_timer` (0.57,0.05) — midden,
   - `math_access` (0.57,0.45), `timer_access` (0.30,0.45) — midden-onder,
   - `system` (0.82,0.27) — rechts.
   Via `preset_layout("classroom")` → `make_instance` → zelfde
   single-instance-regels als elk ander preset. Geen bypass.
2. **`PRESET_NAMES` += `"classroom"`**, `PRESET_LABELS["classroom"] =
   "Klaslokaal"** — verschijnt automatisch in elke preset-UI die deze
   dicts leest.
3. **`WidgetDef("lesson_status", "Les-status", "Huidige les en snelle
   les-acties", "Classroom", (0.26,0.22), min_size=(240,160),
   resizable=True, permissions=("local_data",))`** — gent categorized,
   paste in catalogus naast `classroom_timer`.

## Widget-wijziging in `ui/desktop_widgets.py`

- `_build_lesson_status(wf)` + helpers (`_ls_refresh`, `_ls_pause`,
  `_ls_resume`, `_ls_enter`, `_ls_exit`, `_ls_fail`, `_ls_unsub`,
  `_ls_snapshot_safe`, `_ls_controller_safe`, `_ls_mode_safe`,
  `_ls_key`, `_LS_STATUS`, `_LS_ENV`).
- `_BUILDERS["lesson_status"] = _build_lesson_status`.
- **Geen** `_TICKS`-entry → geen polling; updates via lifecycle-events.
- Bestaande builders (clock, agenda, classroom_timer, …) onaangeroerd.

## Persoonlijkheid & reversibiliteit

- Toepassen via bestaande preset-mechaniek → `persist_layout` schrijft
  normale layout-json; terug naar eigen/`clean`-layout is één preset-
  keuze, niets is "vergrendeld".
- `validate_layout`/`serialize_layout` ongewijzigd — migratie nodig?
  Nee: widget-config is optioneel, layout-version ongewijzigd.
- Bestaande `teacher`-presetfunctioneel identiek (test
  `test_teacher_preset_untouched` dekt dit).

## Configuratie-migratie

Geen migratie nodig: nieuwe widget heeft geen verplichte cfg;
`register_builtin_widgets()` is idempotent en voegt def toe zonder
bestaande layouts te invalidëren (onbekende wid's worden door
`validate_layout` genegeerd/verborgen zoals gebruikelijk).
