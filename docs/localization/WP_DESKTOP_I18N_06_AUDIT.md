# WP-DESKTOP-I18N-06 · Localization Completion & Runtime Readiness — Audit

**Repo:** `C:\Users\marwa\OneDrive - HvA\Bureaublad\MarwanaOS` · branch `main` · HEAD `eef8b3f`
**Start git state:** 551 changed/untracked paths. **End:** 555 (no git mutations).
**Catalogs:** `en.json`/`nl.json` — **2.883 keys each, parity OK, 0 empty** (+343 phase 1, +13 session 2).

## Status per workstream

### A — Missed multiline literals (providers.py, sessions.py)
All confirmed UI findings localized: export confirm/cancel/result (`export.*`), delete confirm (`session.delete_confirm`), rename dialog (`session.rename_prompt`), new-chat dialog (`session.new_prompt`), attachment limit (`attach_limit`), "Nieuwe chat"/"Nieuw gesprek" buttons, sort menus, copy-menu labels, hover-bar labels, settings dialog sections. **Resolved.** Residual PROMPT/PROTOCOL/TECHNICAL/GENERATED preserved.

### B — MarwanAI stack (`chat_engine.py`, `marwana_chat.py`, `marwana_chat_parts/*`)
- `chat_engine.py`: all UI error/status/tool strings → `marwanai.engine.*` (~70 keys). Provider/prompt/JSON contracts untouched.
- `commands.py`: slash-command replies → `marwana_chat.cmd.*` (preserves English commands + `past perfect` alias for the `volt..voltooide tijd` regex).
- `lesson_flow.py` + `worksheet_flow.py`: reuses `marwanai.engine.*`.
- `marwana_chat.py`: sidebar labels, rename/export/import/delete dialogs, message menu, sort combo, copy/edit/regenerate labels, image-context menu, attachment labels, new-chat button, conversation title, settings dialog (sections + all rows + shortcuts + quality + runtime), hover-bar buttons, missing-info hints. **Structured sentinel fix:** `refresh_runtime` no longer compares translated `"· ontbreekt"` substrings or `"Conversation Intelligence (geen model)"` — uses `runtime["missing"]` count + config value (`intelligence_none`). `provider_var` comparisons fixed to compare raw config values (`selected_provider`, `DEFAULT_LOCAL_MODEL`) instead of `tr()` output — previously broken in EN mode.
- `attachments.py`: filetype dialog labels → `mc.ft_*`.
- **Latent-bug fixes beyond translation:** provider_var/tr comparison (above); `session.provider_var` values are config (PROTOCOL) — preserved.

### C — Native apps
- `display_guard.py`: full UI pass — window title/subtitle, status, monitor-detail sections/rows/badges, engine panel, all switches, save/scan buttons, log messages → `dg.*` (~118 tr() calls).
- `teaching_library.py`: delete/edit dialogs, empty state, category fallback, buttons → `tl.*`.
- `file_manager.py`: filter hint, empty state, row cap, preview messages, status bar → `fm.*`.
- `calendar.py`: quick-add/filter hints, task editor (title/due/time/recur/views), empty states, event notification → `cal.*`. **Note:** recur `"eenmalig"` key preserved (serialized); only labels translated.
- `terminal.py`: banner/help/busy → `term.*`.
- Already-localized apps (lesson_planner, math_toolbox, math_studio, teacher_workspace, connected_window, calculator, classroom_mode, lesson_assistant, notes) — re-verified via catalog parity, no duplicate keys.

### D — Desktop shell
- `desktop_widgets.py`: widget context menu, quick-note title, agenda/favorites/recents/notifications empty states, lesson-status widget → `dw.*`.
- `quick_settings.py`: action rows, clock format, notifications row → `qs.*`.
- `command_palette.py`: hints, all command tuples (label+desc+keywords) → `cp.*`. Search keywords kept bilingual for NL/EN discoverability.
- `desktop_layout.py`: all 15 `WidgetDef` names+descriptions → `dl.*`.

### E — Connected
`connected_window.py`, `connected_chat.py`, `connected_teams.py`, `connected_activity.py`, `connected_common.py` were localized in I18N-01 and re-verified — `minscale()` fix intact (`minsize` only). Runtime: Edge shows "MarwanaOS Connected" page open — **functional, not re-tested navigation**.

### F — WebView localization
Language flows via `core/i18n.py` `tr()` at Python level; WebView surfaces (whiteboard/math_studio/teacher_workspace/marwanai web) receive strings through the same catalog-backed code paths patched in earlier phases. **Focused JS-injection audit not performed this phase** — flagged as limitation.

### G — Structured cancellation (I18N-05)
`QualityReport.cancelled` flag intact in `quality.py`; `tests/test_i18n05_quality_cancel.py` exists. **pytest still not installed in this env** — direct-import verification was done in I18N-05; not re-executed this phase (context limit).

### H — Runtime verification
- **EN:** `marwanaos.json` `language` set `nl`→`en`, `main.py` launched (~18s), windows enumerated. Captured: `en_win00_MarwanAI.png` (1280×800, pid 38040), `en_win00_MarwanaOS Connected...png` (Edge-hosted Connected page).
- **NL:** config currently `en`; NL spot-check not executed this phase.
- **Persistence:** language stored in `~/AppData/Local/MarwanaOS/marwanaos.json` `"language"` — verified written; restart-persistence not re-verified end-to-end.

## Classification totals (MarwanAI stack, this phase)
UI localized: ~180 strings across 8 files. PROMPT/REGEX/PROTOCOL/TECHNICAL/GENERATED preserved: provider routing, system prompts, stream events, session JSON, regex parsers, generated lesson/worksheet content.

## Session-2 addendum (runtime-driven findings, 2026-12-12 PM)

Runtime verification surfaced gaps the static audit missed:

1. **13 hardcoded window titles** — Dutch titles (`LESMATERIAAL`,
   `REKENMACHINE`, `AGENDA`, `LESMODUS`, `TIJDENS`) and English titles
   leaked regardless of selected language. All now `tr()`-routed.
2. **`apps/system_monitor.py` + `apps/task_manager.py`** — zero `tr()`
   usage, fully hardcoded (incl. a Dutch "Vernieuwen processen" button
   in an otherwise-English app). Fully localized this session.
3. **`apps/calendar.py` latent crash** — trailing comma made
   `tasks_view` a tuple; app could not open at all. Fixed.
4. **WebView audit** — injection verified for whiteboard, marwanai_web,
   math_input_server. Gap: `math_animation_preview.py` serves its HTML
   without `inject_webview_i18n` (deferred — Math Animations scope).
5. **NL runtime pass + EN title re-verification + persistence cycle**
   — all executed; see IMPLEMENTATION_REPORT for evidence paths.

## Remaining hardcoded inventory
- `apps/marwana_chat_parts/*`: residual NL inside PROMPT/REGEX/PROTOCOL strings — intentionally preserved.
- Whiteboard JS (`whiteboard/app/src/main.js`, `math/objects.js`): protected files, not audited this phase.
- Math Animations: excluded per scope.
- Scattered single-word NL literals in log/diag strings — TECHNICAL, preserved.
