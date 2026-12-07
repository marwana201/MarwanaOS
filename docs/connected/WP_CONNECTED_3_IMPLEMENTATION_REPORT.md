# WP-Connected-3 — Everyday Experience Completion: Implementation Report

Status: **implemented with one documented blocker** (Whiteboard
in-session document load — precise technical reason below). Dev
backend only, isolated data, no commits/deps.

## 1. Initial state verified

- WP-1 shell + `share_ref` cards and WP-2 auth gate/logout/org chip
  confirmed in `ui/connected_window.py`.
- **No directory/discovery API existed** — verified across
  `backend/api/v1/` and `backend/services/`.
- User model has `metadata_json` (JSON) — org/discoverability stored
  there: **no schema migration needed**.
- Whiteboard: shared docs are native `.mwb` JSON (`format`+`pages`,
  validated by `share_service.validate_content`).

## 2. Organization-aware colleague discovery — implemented

**Backend (additive):**
- `profile_service.update_organization()` — stores
  `organization` + `organization_normalized` + `discoverable` in
  `user.metadata_json`. Self-declared; grants nothing.
- `ProfileUpdateRequest`/`OwnProfile` gained `organization` +
  `discoverable` (optional, backward compatible).
- `POST /auth/profile` handles the new fields.
- **`GET /api/v1/directory/colleagues?q=`** — new router +
  `directory_service.list_colleagues()`: same normalized org +
  `discoverable != False` + `status == active` only; returns
  `{id, username, display_name, same_organization}` — **never email**
  or private fields. Rate-limited (60/min). Caller without org → `[]`.

**Client:** `AccountClient.directory_colleagues()` +
`update_profile(organization=, discoverable=)`; new facade
`core/connected/directory.py` (`DirectoryService`, same session/
refresh pattern as other facades).

**UI:** Gesprekken tab has a "🔍 Collega zoeken…" field (Return or
implicit) → results (max 8) → click starts a conversation via the
existing `chat_service.create_direct` flow. Org chip "Organisatie
instellen" → RSG Enkhuizen / custom entry → now also persists to the
backend profile (best-effort, offline-safe).

**Privacy guarantees (tested):** opt-out (`discoverable:false`)
hidden; different org hidden; caller org-less → empty; no email in
payload; org affiliation grants no access — Share/workspace/chat
membership checks unchanged.

## 3. Whiteboard open-in-app — blocker documented

Investigated `apps/whiteboard.py` + `whiteboard/app/src/main.js`:

- `open_whiteboard(path=...)` — `path` is a **legacy no-op** (old
  .mwb format retired).
- `objects=` → `/__wb_insert` + `/__wb_pending` IPC carries **neutral
  items for the current page only** — cannot load a multi-page
  document and would silently merge into whatever doc is open
  (violates "never replace an unrelated unsaved document").
- Real document load exists only via `importDocument()` → file-picker
  → `readMwbdArchive` → `docStore.replace` + `loadDocument`.

**Precise blocker:** there is no headless "open this document JSON"
IPC. Safe in-session opening requires a new pending-*document* queue
endpoint + webapp poll + stale-request guards — a real feature, not a
wiring job. **Per WP rules, the working fallback is retained:**
fetch → save `.json` to `~/Documents/MarwanaOS Gedeeld/` → open
Whiteboard (user imports via Document → Importeren, `.json` accepted).
Recommended as WP-Connected-4 with the exact IPC design.

## 4. Activity v2

`_fill_activity` now groups real inbox notifications by category
(desc-count order), shows unread `●` marker + bold + accent category
headers + timestamps. No fabricated events, no extra polling,
empty state retained.

## 5. UX/visual state

Org chip + auth gate + logout + 4 tabs + doc cards + colleague
search + grouped activity — all Elegant Floating Glass palette,
consistent controls. Broader pixel-level polish remains iterative.

## 6. Tests — `test/test_connected_shell.py`: **12 tests**

| Area | Result |
|---|---|
| Shell/registry/no-duplication (WP-1) | PASS |
| `share_ref` schema/serializer/client/signature | PASS (venv) / skip (sys) |
| Org session roundtrip + persistence (WP-2) | PASS |
| Directory facade + client methods | PASS |
| `directory_service` logic: org match, opt-out, cross-org, no-org, **no email field** | PASS (venv) / skip (sys) |

`python -m unittest` → 9 pass + 3 env-skips; `.venv` → **12/12 OK**.

## 7. Known limitations

- Whiteboard in-session open: blocked (above) — fallback intact.
- Colleague discovery requires caller org set; no global search
  (deliberate privacy choice).
- Org lives in `metadata_json` — fine for v1; a dedicated column is
  optional future cleanup.
- Activity navigation-to-source not wired (notifications lack deep
  links in payload v1).

## 8. Preservation

Additive only: 2 new backend files, schema field additions, router
line, client/facade/UI additions, tests appended. No deletions, no
commits/pushes/deps; parallel WIP untouched.

## 9. Recommended next WP

**WP-Connected-4**: Whiteboard pending-document IPC (host endpoint +
webapp poll + identity/stale guards) → true in-session open; then
Activity deep-links and visual polish pass.
