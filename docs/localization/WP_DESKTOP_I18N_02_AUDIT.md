# WP-DESKTOP-I18N-02 · Audit (delta vs I18N-01)

Date: 2026-10-18 · Repo `MarwanaOS` · `main` @ `eef8b3f`

## Initial state

- `git status --short`: **549 paths** at start (was 548 at I18N-01
  close; +1 = `docs/localization/` reports dir contents untracked).
- No git mutations performed.

## Revalidation of I18N-01 inventory

Re-scanned all flagged files. Classification:

### Resolved this phase

| File | Strings | Notes |
|---|---|---|
| `apps/calculator.py` | 1 | `calc.unsupported` |
| `apps/classroom_mode.py` | 2 | `cm.active`, `cm.during` |
| `apps/lesson_assistant.py` | 1 | `la.more` |
| `apps/notes.py` | 2 + `tr` import | `notes.search`, `notes.unsaved` |

### Deferred — user-facing UI text remaining (next phase)

| File | Est. hits | Content |
|---|---|---|
| `apps/marwana_chat_parts/commands.py` | ~17 | Slash-command replies ("Gebruik: /onthoud…", "Vergeten…") — user-facing |
| `apps/marwana_chat_parts/sessions.py` | ~20 | Session UI labels ("Deze week", archive/delete dialogs) |
| `apps/marwana_chat_parts/providers.py` | ~6 | Provider picker labels |
| `apps/marwana_chat_parts/transcript.py` | 2 | "Gegenereerd door MarwanAI", saved-material msg |
| `apps/marwana_chat_parts/quality.py` | ~2 | Variant-switch notice |
| `apps/marwana_chat_parts/lesson_flow.py` | ~28 | Mixed: some UI strings, mostly prompts/flow internals — needs per-line review |
| `apps/marwana_chat_parts/worksheet_flow.py` | ~34 | Mostly regex/prompt internals — per-line review needed |
| `apps/marwana_chat_parts/conversation.py` | ~16 | Mixed: user hints + LLM prompt blocks (prompt parts must NOT be translated) |
| `apps/marwana_chat_parts/dialogs.py`, `memory.py`, `attachments.py` | ~14 | Mixed UI vs prompts |
| `apps/marwanai_web/chat_engine.py` | ~92 | Largest; mix of UI strings, slash-commands, LLM prompts, provider diagnostics — needs careful per-line pass |
| `apps/marwana_chat.py` | ~13 | Transcript/context-menu labels ("✎ Bewerk in MathLive", hover action bar) |
| `apps/display_guard.py` | ~12 | Status strings ("Niet beschikbaar", watcher states) |
| `apps/teaching_library.py` | ~2 | Delete-confirm dialog, empty-state hint |
| `apps/file_manager.py` | ~11 | Filter label, empty states, preview notices |
| `apps/calendar.py` | ~20 | Date hints, quick-entry syntax help, relative-time strings |
| `apps/terminal.py` | ~3 | Busy notice, help hint |
| `ui/desktop_widgets.py` | ~14 | Widget labels/descriptions (EN text already in places; NL leftovers) |
| `ui/quick_settings.py` | ~6 | Quick-settings labels + battery strings |
| `ui/command_palette.py` | ~8 | Palette command descriptions |
| `core/desktop_layout.py` | ~15 | Widget registry labels/descriptions |
| `ui/connected_window.py` | ~3 | Org-name validation messages |
| `ui/connected_chat/teams/activity/common` | unknown | Pane-level strings not yet inventoried |

### Invalid / intentionally untouched

- `apps/whiteboard.py` hits (~13): all `logger.*` diagnostics and
  internal comments — developer-facing, **correctly not localized**.
- `apps/marwana_chat_parts/memory.py`, `conversation.py`,
  `lesson_flow.py`, `worksheet_flow.py`: majority are **LLM prompts,
  regex patterns and protocol strings** — must not be translated;
  only embedded UI strings need extraction (per-line review).
- `apps/whiteboard/app/` WebView JS + `core/webview_i18n.py`
  injection: not yet audited this phase (whiteboard.js has its own
  `mwI18n` flow — needs separate verification pass).
- `core/notification_service.py` hits: docstrings/comments only —
  **invalid** findings.

## Catalog state

- Before: 2,305 keys/locale · After: **2,311 keys/locale**
- Parity EN=NL: verified programmatically — PASS
- Empty values: 0 — verified — PASS
