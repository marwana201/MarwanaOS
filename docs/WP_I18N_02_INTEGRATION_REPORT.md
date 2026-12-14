# WP-I18N-02 — Final Localization Residual Integration Report

**Status:** CLOSED WITH LIMITATIONS
**HEAD:** `3194e54` → **`8dece2a`** · 4 lokale commits · geen push.

---

## 1. Inventarisatie & scope

Bronnen: reconciliatie-rapport, owner decisions, git-diff per bestand,
key-parity scans tegen `locales/{en,nl}.json`.

**Werkelijke bevinding:** de locale-WIP was klein en schoon — precies de
resterende residuals. De bredere "i18n-hits" in apps bleken `_ttag`
(Tutorials, Q3 DEFER) ofOil.part van grotere feature-streams
(calendar-taken, settings-tutorials, desktop_layout-classroom) die bij
hun eigen WP's horen.

### Geïntegreerd

| Commit | Inhoud |
|---|---|
| `58cb81c` | `locales/en.json` + `locales/nl.json`: MarwanAI-rename, `marwanai.engine.anim_no_open_lesson`/`anim_no_proposal` (kenden **ontbrekende keys** voor gecommitte `chat_engine.py`), `whiteboard.geo.*` (14 keys, matcht committed `i18n-nl.js`) |
| `11462b3` | Pure `tr()`-conversies: system_monitor, task_manager, terminal, classroom_mode, classroom_timer, toast, desktop_editor(a11y) — 7 files |
| `520fe4b` | Crafted blobs: file_manager, calculator, auto_update, lesson_assistant — alleen i18n-hunks |
| `8dece2a` | MarwanAI-rename-rider: app_registry (crafted, zónder GeoGebra-entry), marwana_chat, nav_groups, beta_gate — atomair zodat naam-lookups consistent blijven |

###crafted-blob details
- **file_manager.py**: i18n-hunks ja; `_ttag`-tailblock (Tutorials) blijft WIP.
- **calculator.py**: alleen tr-import + title + `calc.unsupported`; keypad-herindeling en hover-constanten blijven WIP (UX-stream).
- **auto_update.py**: tr-import + 2× `auto_update.available_title`; `craft_game`/`--no-marwanacraft` (MarwanCraft, deferred) blijft WIP.
- **lesson_assistant.py**: WIP had `from core.i18n import tr` **vóór** de docstring gezet en `from __future__` verwijderd — craft herstelde beide; alleen de 4 tekst-substituties overgenomen.
- **app_registry.py**: MarwanAI-rename ja; GeoGebra Studio `AppDefinition` blijft WIP (WP-05x deferred).

## 2. NL/EN-validatie

- `test_i18n_foundation.py`: **17/17 groen** (JSON validity, key parity, no empty, placeholder parity, fallback, reload, HTML injection).
- `test_desktop4_i18n.py`: **4/4 groen**.
- Key parity: en = nl = **2897** keys, nul missing in beide richtingen.
- HEAD ontbrak exact 2 keys (`anim_no_*`) — nu gedicht; alle `tr()`-keys in committed code ~enclosed.
- `py_compile` alle 14 gewijzigde files OK; `import core.app_registry/nav_groups/ui.beta_gate` OK.

## 3. Fallback & taalwisseling

Ongewijzigd — bestaande `core.i18n.tr` + whiteboard `window.t`-bridge + NL-bundel fallback in `i18n.js`. Geen tweede systeem.

## 4. Bewust NIET meegenomen (blijft WIP bij owner-streams)

- **Tutorials** (Q3 DEFER): alle `_ttag`-hunks in calculator/calendar/file_manager/notes/math_toolbox/settings/command_palette/start_menu/desktop, `core/tutorials/`, `ui/tutorials/`, settings.py tutorial-panel + `classroom_quiet`.
- **Calendar-taken** (+925): feature-WIP met eigen i18n — geen kleine residual.
- **desktop_layout classroom-preset**, desktop/desktop_widgets/quick_settings presentation-hunks → WP-PRESENTATION-01.
- **Display Guard** tr():104 → WP-DISPLAY-GUARD-01.
- **GeoGebra** functionaliteit → WP-05x (only keys committed, geen feature).
- **MarwanCraft update-mode** (auto_update craft_game) → post-1.0.0.
- **marwanai_web/host.py** maximize-hunk → lifecycle-stream.

## 5. Beperkingen

- `whiteboard.geo.*`-keys in locales zijn bestemd voor de deferred GeoGebra-UI; onschuldig zolang feature-WIP uitstaat.
- Tutorial-strings in `ui/tutorials/` vertalen via eigen catalogus — buiten deze WP.
- Browser-side JS-i18n (`marwanai_f.g_*` dynamische prefixes) is geen missing-key probleem.

## 6. WIP-bescherming

303 statusregels over (was ~310); alle niet-i18n WIP geverifieerd intact:
`_ttag`-blokken, calculator-layout, craft_game, GeoGebra-entry, settings-tutorials,
plus alle andere streams (display_guard, presentation, whiteboard-storage,
math-anim-12, lifecycle) onaangeroakt.

**Stop — WP-DISPLAY-GUARD-01 niet gestart. Awaiting owner review.**
