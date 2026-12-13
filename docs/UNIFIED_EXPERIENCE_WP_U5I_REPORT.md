# WP-U-5I — Math Toolbox Focus Pane Integration

**Date:** 2026-12-13 · **Status:** implemented, tested, uncommitted ·
**Verdict:** complete — simplest pane integration yet (stateless)

Math Toolbox is the fourth pane-capable app. The standalone window
path is unchanged; the Focus Pane is an additional surface on the
same stateless calculator/tools.

## 1. Geschiktheidscontrole (verified against current code)

`apps/math_toolbox.py` was 122 lines — confirmed **stateless**:

- **Geen storage:** geen `read_json`/`write_json`/`data_store`-import;
  expressies en resultaten leven alleen in widgets.
- **Geen threads/timers:** geen `threading`, geen `after()`-lussen,
  geen backendcalls.
- **Geen dialogs:** geen `messagebox`/`filedialog`/`CTkInputDialog` —
  `winfo_toplevel()`-parenting is therefore not needed.
- **Berekeningen+:** `SAFE`-eval sandbox (ast-walk reject
  Attribute/Subscript/Import, `__builtins__` verwijderd) — werkt
  identiek in container;gewijzigd.
- **Theme:**gebruikte legacy design-constanten — `resolve()`
  shadowing toegevoegd (dark identiek, light = shared ramp; `card()`
  was al theme-aware).
- **Callercompatibiliteit:** `classroom_mode.py` roept
  `open_math_toolbox(app)` positioneel aan — keyword-only params
  breken dat niet; `_window_of(...)` krijgt nog steeds de toplevel.
- **Conlusie:** WP-U-4 fase-B-classificatie klopt nog — GO.

## 2. Gewijzigde bestanden

| Bestand | Wijziging |
|---|---|
| `apps/math_toolbox.py` | `open_math_toolbox(app, *, container=None, compact=None)` — pane-build zonder toplevel/registratie/chrome; `resolve()`-shadowing; compacte padding (14 vs 24) + tool-knoppen 96px (4×140 past niet in ~460px pane); window→pane ⧉-knop (desktop.focus_pane-gate); return `w` |
| `core/app_navigation.py` | Route `"Math Toolbox"`: `window_key="MATH-TOOLS"`, `pane_supported=True` (untargeted) |
| `ui/focus_pane.py` | `_build_math_toolbox` + `_BUILDERS`/`_TITLES` (`math_toolbox.title`) |
| `test/test_math_toolbox_pane.py` | **Nieuw** — 13 headless tests |
| `test/test_focus_pane_notes.py` | Exact-set assertion uitgebreid naar 4 apps (WP-U-5H guard) |

Geen locale-wijzigingen nodig — alle `math_toolbox.*` keys bestonden
al in beide catalogi (parity geverifieerd in test).

## 3. Implementatie-notities

- **Geen `_pane_flush`/`_surface_reload`:** stateless — FocusPane's
  `getattr`-opties dekken dit; rebuild-on-focus is gratis correct
  (frisse widgets, lege entries — gewenscht voor een calculator).
- **Compacte layout:** enke pads smaller; de 4 quick-tool knoppen
  schalen 140→96px in pane (anders overflowen ze de ~460px breedte).
  Verder identieke functionaliteit — geen functies verwijderd.
- **`_ttag` tutorial targets** werken ongewijzigd (taggen widgets,
  niet het toplevel).
- **Lifecycle:** app-wissel destructeert de host zoals bij alle
  pane-apps (uit smoke verified); geen achtergebleven widgets.

## 4. Testresultaten

| Suite | Resultaat |
|---|---|
| `test/test_math_toolbox_pane.py` (nieuw) | **13/13 PASS** — signature, statelessness (source-scan: geen storage/threads/dialogs), SAFE-sandbox, route/builder/title wiring, exact-set guard, compact layout, locale parity |
| Real-Tk smoke (NL/dark + EN/light) | **22/22 PASS** — pane activatie, calc `sqrt(144)+2**3=20.0` in pane, fraction-tool, cross-app switch (Notes↔Toolbox host-destructie), pane→window (`MATH-TOOLS`), window→pane ⧉, window-reuse |
| `test/` volledige suite | **380/381 PASS** — 1 flaky `test_connected_notif_sse.py::test_realtime_active_gates_polling` (SSE timing; **passes in isolation 13/13** — pre-existing flake, unrelated) |

Let op: `<Return>`-binding is focus-afhankelijk in headless Tk —
smoke gebruikt de CALCULATE-knop (zelfde code path); interactief
werkt Enter gewoon.

## 5. Beperkingen & aandachtspunten

- Calculator-overlap met de Calculator-app is per WP-U-4-design:
  Toolbox = expression bar + tools, Calculator-window = numpad.
- Pane-toestand (ingetikte expressie) reset bij app-wissel —
  acceptabel voor stateless tool, consistent met pane-contract.
- Geen `_surface_reload` nodig; window-reuse behoudt invoer
  (window is canonical surface).

## 6. Git & WIP

HEAD `6679d38`; ~717+ WIP-items intact — geen commits/staging/push.
De `apps/settings.py` `tr()`-fix uit de U-5H-audit blijft behouden.
Gebruiker-WIP (geo-whiteboard, marwanai, animations) onaangeroerd.

## 7. Advies voor de volgende fase

- De "eenvoudige" pane-kandidaten uit WP-U-4 zijn hiermee DONE —
  Math Toolbox was de laatste low-risk kandidaat.
  **Classroom Timer** (HYBRID) vereist een shared-state-hook
  (pane = remote van het timer-venster) — eigen ontwerp-WP.
  **Calendar** (HYBRID, phase C) evenzo: agenda-pane pas na
  A/B-acceptatie. Marwana Chat blijft DEFER (R4H-WIP).
- **Aanbevolen:** commit-WPs voor de accumulated Unified Experience
  (U-1a→U-5I + Connected-fix + i18n + settings-fix) — dit is nu de
  grootste debt; daarna Priority-3 1.0.0-roadmap hervatten.
