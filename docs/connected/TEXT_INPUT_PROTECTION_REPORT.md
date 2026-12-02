# Text Input Protection & Administrator Sign-In UX — Report

## 1. Root cause of the large-paste crash

No single crash site was isolated; the audit found systemic exposure:

- **Unbounded Tkinter text widgets.** Notes body, chat composer, AI
  prompts and whiteboard text accepted unlimited pasted content.
- **Full-content serialization on autosave.** `apps/notes.py`
  re-serialized the *entire* `notes.json` (all notes) on every debounced
  save — a multi-MB paste made every save O(total store size) on the
  GUI thread.
- **Per-keystroke full-text reads.** Chat composer and counters called
  `get("1.0","end")` on every key release — O(n) copy per keystroke.
- **No client-side limits matching backend.** Desktop accepted content
  the backend would reject with a 422 anyway (chat was 8 000 chars,
  workspace descriptions 2 000).
- **No paste interception.** `<<Paste>>` was never guarded, so a
  multi-megabyte clipboard payload was inserted wholesale before any
  validation could run.

## 2. Affected inputs & final limits

Central module: **`core/text_limits.py`** — `KINDS` map, `validate_text`,
`guard_paste` (pre-insert `<<Paste>>` rejection), `would_exceed`,
`attach_counter` (near-limit `n / limit` label).

| Field | Limit | Where enforced |
|---|---:|---|
| username | 64 | account form (paste guard + validate) |
| display_name | 80 | account form |
| email | 320 | account form, admin login |
| password | 128 / admin 256 | account form, admin login |
| title (notes etc.) | 250 | Notes title |
| search | 2 000 | reserved |
| chat message | **50 000** (was 8 000) | composer guard + send validation; backend `MessageSend`/`MessageEdit` raised to 50 000 |
| AI prompt (MarwanAI + MARWANA CHAT) | 100 000 | paste guard + send validation |
| note body | 500 000 | Notes guard + counter + save validation |
| long document | 1 000 000 | reserved |
| whiteboard text | 50 000 | reserved (engine pending collab UI) |
| description (workspace/project) | **10 000** (was 2 000) | create/rename dialogs + backend schemas |
| workspace/project name | 160 | rename entry guard, create dialogs |
| notification body | 8 000 | backend (unchanged) |
| admin reason | 256 | backend (unchanged) |

Rationale for changes: chat `Text` column and workspace `Text` columns
are unbounded in the DB, so raising Pydantic `max_length` needed **no
migration** and keeps desktop/backend consistent. Auth fields keep
their tighter security-relevant limits. Descriptions got 10 000 (not
the suggested 100 000) — a description is metadata, not a document.

## 3. Paste protection

`guard_paste` binds `<<Paste>>` on the underlying tk widget (CTk
`_textbox`/`_entry` unwrapped). Oversized clipboard → `break`,
localized warning naming the limit, **existing content preserved** —
nothing is silently truncated or partially inserted. Verified with
real Tk widgets: oversized paste blocked, content intact; normal paste
inserts; unicode/emoji counted as code points.

Counters appear only within 10 % of the limit (chat composer shows
count near 50k; Notes/AI prompts get `n / limit` labels).

## 4. Performance

- Validation is O(1) (`len()` only — no copies/transforms).
- Paste rejection happens **before** insertion — the expensive part
  never runs.
- Counters update on KeyRelease/Paste/Cut only, one label, no app
  re-render, no worker threads.
- Autosave debounce (1.5 s) unchanged; save() now validates before
  serializing and aborts with a warning instead of writing oversized
  content.
- 5 MB validation benchmark: < 0.5 s (single `len()` call).

## 5. Administrator Sign-In — what it means

Two separate security domains (documented in
`ADMINISTRATOR_ACCOUNT_SETUP.md`):

- **Local Owner** = passphrase protecting the local Owner Console.
- **Online Administrator** = email+password in the backend DB,
  provisioned ONLY via `backend/scripts/provision_admin.py` (no
  registration endpoint, no default account, no default password).

UI changes (`ui/owner_accounts.py`):
- Clearer subtitle (EN+NL) stating it is a separate account, not the
  local Owner passphrase.
- New **"How do I get an administrator account?"** button opening a
  real guide dialog with the exact provisioning command.
- Error mapping: `invalid_credentials` / `account_suspended` /
  `rate_limited` / offline now produce distinct messages instead of a
  generic failure.
- Paste guards on admin email/password fields.

## 6. Files changed

- `core/text_limits.py` (new), `tools/test_text_limits.py` (new)
- `backend/schemas/chat.py`, `backend/schemas/workspace.py` (limits)
- `backend/tests/test_text_limits.py` (new)
- `apps/notes.py`, `apps/marwana_ai.py`, `apps/marwana_chat.py`
- `ui/chat_window.py`, `ui/account_window.py`, `ui/workspaces_window.py`,
  `ui/owner_accounts.py`
- `locales/en.json`, `locales/nl.json` (`text.*`, `owner.acct.*`)
- `docs/connected/ADMINISTRATOR_ACCOUNT_SETUP.md`, this report

## 7. Tests

- `tools/test_text_limits.py`: **13 pass** — boundaries, unicode,
  5 MB perf, real-Tk paste guard (block + allow), counter kinds.
- `backend/tests/test_text_limits.py`: **7 pass** — schema boundaries.
- Regression: `test_chat.py` + `test_workspaces.py` + text_limits =
  **64 backend pass**; desktop batch (text_limits, backend_host,
  auth_gate, connected, chat_ai) = **100 pass**.
- Backend supervisor regression: `test_backend_host.py` 10/10;
  `/api/v1/health` still `ok` on the running instance.

## 8. Limitations / unverified

- Whiteboard text objects, Lesson Planner, Teaching Library and
  Command Palette inputs were audited but not all wired — they are
  local single-purpose fields; limits reserved in `KINDS`.
- Search fields (2 000) defined but not yet bound to every search box.
- GUI click-through of every guarded field not manually performed;
  paste guard verified at real-Tk level.
- Packaged build not tested.
