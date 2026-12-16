# WP-DESKTOP-I18N-01 · Localization Audit

Date: 2026-10-18 · Scope: MarwanaOS desktop repo (`main`, HEAD `eef8b3f`)

## Method

- Automated scan of `apps/`, `ui/`, `core/` for hardcoded Dutch/English
  user-facing strings (regex over string literals containing typical
  Dutch words/characters).
- Manual review of every hit to exclude code comments, docstrings,
  developer diagnostics, math terminology and identifiers.
- Result: ~76 files flagged by the raw scan; ~30 contain real
  user-facing hardcoded text. Full inventory retained in the scan
  output; categorized below.

## Existing infrastructure (kept, not replaced)

- `core/i18n.py` — `tr(key, **kwargs)` catalog lookup, Dutch fallback.
- `locales/en.json` + `locales/nl.json` — JSON catalogs.
- `core/webview_i18n.py` — WebView2 JS-side `mwI18n` injection.
- `core/config.py` — `language` setting (`nl` default, `en` supported);
  language change requires restart (existing `language_restart_notice`).

## Coverage before this task

| Catalog | Keys |
|---|---|
| en.json / nl.json | 2,155 each (reported parity, non-empty) |

Hardcoded-Dutch hotspots (raw scan hits, manually triaged):

| Area | Files | Severity | Status |
|---|---|---|---|
| Lesson Planner | `apps/lesson_planner.py` | High — entire UI Dutch | **Fixed** |
| Math Toolbox | `apps/math_toolbox.py` | High — entire UI Dutch | **Fixed** |
| Math Studio | `apps/math_studio.py` | High — menus, labels, statuses, exam template | **Partially fixed** (main user-facing strings; generator internals and some dynamic labels remain) |
| Teacher Workspace | `apps/teacher_workspace.py` | Medium — tool descriptions/categories/shortcut dialog | **Fixed** |
| Connected shell | `ui/connected_window.py` | High — tabs, cards, status, share flow + `minscale` crash | **Partially fixed** (shell strings; `ui/connected_chat.py`, `connected_teams.py`, `connected_activity.py`, `connected_common.py` still contain Dutch) |
| MarwanAI chat | `apps/marwanai_web/chat_engine.py` (90 hits), `apps/marwana_chat*.py`, `apps/marwana_chat_parts/*` | High | **Not fixed — remaining** |
| Display Guard | `apps/display_guard.py` | Medium | **Not fixed — remaining** |
| Classroom Mode | `apps/classroom_mode.py` | Medium | **Not fixed — remaining** |
| Teaching Library | `apps/teaching_library.py` | Medium | **Not fixed — remaining** |
| Lesson Assistant | `apps/lesson_assistant.py` | Medium | **Not fixed — remaining** |
| Calculator | `apps/calculator.py` | Low | **Not fixed — remaining** |
| Whiteboard (py side) | `apps/whiteboard.py` (18 hits) | Medium | **Not fixed — remaining** |
| Shell / widgets | `ui/desktop_widgets.py`, `ui/quick_settings.py`, `ui/command_palette.py`, `ui/shell.py`, `ui/hub.py`, `ui/activity_panel.py`, `core/desktop_layout.py`, `core/notification_service.py` | Medium | **Not fixed — remaining** |
| Notes/FileManager/Calendar/Terminal | `apps/notes.py`, `apps/file_manager.py`, `apps/calendar.py`, `apps/terminal.py` | Low–Medium | **Not fixed — remaining** |
| WebView JS/HTML | `whiteboard/app/`, `apps/marwanai_web/` static assets | Unknown — needs separate pass | **Not audited in depth** |

## New translation keys added

- `lesson_planner.*` — 20 keys
- `math_toolbox.*` — 17 keys
- `math_studio.*` — ~75 keys (incl. `topic.*` family)
- `tw.*` — 22 keys
- `connected.*` — 28 keys (shell-level)

Catalog totals after merge: **2,305 keys per locale**, 100% parity,
zero empty values (verified programmatically).

## Connected `minscale` crash — root cause

`ui/connected_window.py:69` called `window.minscale(900, 600)`.
`minscale`/`maxscale` are **tkinter.Canvas** methods; `CTkToplevel`
has no such attribute → `AttributeError` on window creation.
`window.minsize(900, 600)` on the next line already enforces the same
constraint, so the fix is deleting the bogus call. **Fixed and verified
by syntax check; runtime launch still requires a Connected backend
session (auth gate) — see implementation report.**

## Ambiguities / non-issues

- Math terminology (`"Verticaal"`, `"Machtsverheffing"`, unit labels in
  generators) is partly legitimate Dutch math vocabulary shown inside
  generated content, not UI chrome — left as-is where it is document
  content rather than interface text.
- `apps/marwanai_web/chat_engine.py` mixes UI strings with LLM prompt
  text and provider diagnostics; only clearly user-facing lines should
  be localized — needs careful per-line review.
