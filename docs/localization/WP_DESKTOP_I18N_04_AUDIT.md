# WP-DESKTOP-I18N-04 · Audit & Triage Update

Date: 2026-10-18 · Repo `MarwanaOS` · `main` @ `eef8b3f`

## Git state

- Start: **549** paths · End: **549** (+2 report files).
- No git mutations; protected files untouched.

## Implementation vs I18N-03 inventory

The I18N-03 triage identified ~80 UI strings across
`providers.py`, `transcript.py`, `quality.py`, `sessions.py`.
This phase implemented them via `tr()` with namespaces
`marwanai.provider.*`, `marwanai.quality.*`, `marwanai.transcript.*`,
`marwanai.session.*`.

### Implemented (this phase)

- `quality.py`: cancel-detection fix (`+ "cancel"` — language-
  independent), check-failed error, 4 status labels, window title,
  variant note.
- `transcript.py`: answer fallback, generated-by subtitle, level
  default, save/PDF status messages (5).
- `providers.py`: mode labels (auto/local/cloud), picker visibility
  logic, provider descriptions, "more models", "— geen —",
  status-line assembly, consent dialog (title/body/requested),
  provider-switched + incomplete-response errors (~14 applied; a few
  multi-line literals missed due to formatting — see limitations).
- `sessions.py`: category labels (Vandaag…Eerder), new/empty chat,
  plural-aware message counts (`msg_one`/`msg_other`), full context
  menu, rename dialog, archive/delete/restore statuses + confirms,
  sort labels, multi-select bulk ops, 3-dot menu (all entries),
  view/theme/font submenus, export/import filetypes + statuses
  (~45 applied).

### Preserved (per triage)

- Follow-up prompts ("Leg het vorige antwoord uit…" etc.) — LLM
  instructions, untouched.
- Stream event kinds, config keys, sort mapping values, file
  extensions, session payload fields — untouched.
- `quality.py` variant/quality payload structure — untouched.

### Known misses / deferred

- ~7 multi-line literals in `providers.py`/`sessions.py` not matched
  by exact-string patch (formatting differences) — still Dutch.
- `chat_engine.py` (~92 hits), `marwana_chat.py`, remaining
  `marwana_chat_parts/*` (commands, conversation, dialogs,
  lesson_flow, memory, worksheet_flow, attachments) — **not done**.
- Shell widgets, Display Guard, Teaching Library, FileManager,
  Calendar, Terminal, Connected panes — **not done**.
- WebView i18n-flow audit — **not done**.

## Catalog

- 2,311 → **2,401 keys/locale** (+90)
- Parity EN=NL: PASS · Empty values: 0 — PASS

## Tests

- `ast.parse` all 4 edited files: PASS
- Catalog parity/non-empty: PASS
- Runtime EN/NL verification: not performed
- Full suite: not run (pre-existing dirty tree)
