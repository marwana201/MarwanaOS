# WP-Connected-7B — Safe Hosting Changes Publication Readiness

**Audit only — no commit, push, staging, branching or file modification
performed.** All WIP preserved.

## 1. Status of each required file

| File | Git state | Content verified |
|---|---|---|
| `backend/Dockerfile.render` | `??` untracked | Exactly the WP-7A production Dockerfile (PORT, 0.0.0.0, no sqlite/dev defaults, no auto-migrate, non-root). Tested via `test_hosting_prep`. |
| `backend/app/db.py` | ` M` modified | Diff = WP-6 pool settings **+** WP-7A `prepare_threshold=None`. Verified against WP-7A report. |
| `docs/connected/WP_CONNECTED_7A_RENDER_READINESS.md` | `??` untracked | Report as delivered. |

None of the three exist on any local branch or on `origin/main`
(`git log`/`git branch` checked; GitHub 404 confirmed by owner).

## 2. Isolated publication? — **NO, unsafe**

Publishing only the 3 files would break the deployed backend:

- **`db.py` depends on `backend/app/config.py`** (uncommitted WP-6
  changes): it reads `settings.database_pool_size` /
  `database_max_overflow`, which **do not exist in HEAD's config.py**.
  On `main` today that raises `AttributeError` for any Postgres URL —
  i.e. exactly the Render/Supabase path.
- **`main.py` is also modified** (WP-6 startup warnings **and** a new
  `directory_router` import). If `main.py` were ever included without
  `backend/api/v1/directory.py` (untracked, WP-3) the app **crashes at
  import**. Conversely `main.py` is *not* required for the 7A deploy —
  but `config.py`, `share_storage.py` and the WP-3 directory files
  form one coherent backend change set.
- **`share_storage.py`** (uncommitted WP-6) is required for the
  Supabase Storage path the owner will configure; without it the
  `MARWANA_SHARE_STORAGE_BACKEND=supabase` env var silently does
  nothing and share docs land on Render's ephemeral disk.

## 3. Minimal safe file set (backend deploy coherence)

For a *working* Render deployment the commit must include the whole
Connected backend-prep chain (all currently uncommitted, all tested):

```
backend/Dockerfile.render                      (new)
backend/app/config.py                          (WP-6 settings+warnings)
backend/app/db.py                              (WP-6 pool + 7A pooler fix)
backend/app/main.py                            (warnings + directory route)
backend/services/share_storage.py              (SupabaseShareStorage)
backend/services/directory_service.py          (new, WP-3)
backend/api/v1/directory.py                    (new, WP-3)
backend/api/v1/auth.py                         (org/discoverable fields)
backend/schemas/auth.py                        (OwnProfile/ProfileUpdate)
backend/services/profile_service.py            (org functions)
backend/api/v1/chat.py                         (share_ref passthrough)
backend/schemas/chat.py                        (share_ref field)
backend/services/chat_messages.py              (share_ref metadata)
```

Client-side counterparts (needed for the *desktop* app, not for the
backend deploy itself): `core/connected/{client,chat,directory}.py`,
`ui/connected_window.py`, `core/app_registry.py`,
`test/test_connected_shell.py`, `test/test_wb_doc_ipc.py`,
`test/test_hosting_prep.py`, and the `docs/connected/WP_CONNECTED_*`
reports. Whether to bundle client+backend in one commit or split is an
owner choice — the backend set above is the minimum for a coherent
deployable backend.

**Excluded deliberately:** `backend/*.log`, `backend/*.db-shm/-wal`,
`backend/tests/test_e2e_workflows.py` (untracked WIP test — owner
decision), and all unrelated streams.

## 4. Tests re-verified this audit

`test_hosting_prep` 13/13, `test_connected_shell` +
`test_wb_doc_ipc` green, `backend/tests/test_share.py` 26/26 — run
during WP-7A; worktree unchanged since (no source edits this WP).

## 5. Dependencies / blockers

- `db.py` ↔ `config.py` hard dependency (settings attrs).
- `main.py` ↔ `api/v1/directory.py` + `services/directory_service.py`
  hard dependency (import at app creation).
- `auth.py`/`profile_service.py`/`schemas/auth.py` interdependent
  (org fields) — must travel together.
- `chat.py`/`schemas/chat.py`/`chat_messages.py` interdependent
  (share_ref) — must travel together.
- No blocker for the *full coherent set* — it is tested and ready.

## 6. Precise owner action required

When ready to publish, the owner (or an explicitly authorized agent)
must commit **at minimum the 13 backend files in §3** — ideally the
backend set + client set + tests + docs as one "Connected
hosting-prep" commit — then push `main`. Suggested message scope:
`feat(connected): WP-Connected-1..7A unified shell, share_ref, org
directory, hosting prep`. The owner may also choose to land the
larger Connected UX chain (ui/connected_window.py etc.) in the same
or a preceding commit — required eventually for the desktop side but
not for the Render deploy itself.

## Verdict

**NOT READY — SAFE PUBLICATION BLOCKED** for the 3-file subset
(`db.py` would crash on Postgres without `config.py`; `main.py`'s
directory import would crash without the WP-3 files). The full
coherent backend set in §3 **is** ready and tested — publication is
safe once scoped that way, pending explicit owner commit/push
authorization.
