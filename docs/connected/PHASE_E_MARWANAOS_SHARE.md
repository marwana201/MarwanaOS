# Phase E — MarwanaOS Share: Design

Secure, account-aware document sharing for the MarwanaOS Connected
backend and desktop environment. First supported document type: the
MarwanaOS Whiteboard (`.mwb`).

## Architecture

```
Desktop app (ui/share_window.py, core/connected/share.py)
        │  Bearer token (user account session)
        ▼
/api/v1/share/*            owner + recipient operations (authenticated)
/api/v1/public/share/*     token-authenticated link operations (no login)
/api/v1/admin/share/*      aggregate metadata only (admin session)
        │
        ▼
services/share_service.py  authorization, permission resolution,
                           version claiming, link lifecycle, events
services/share_storage.py  blob storage abstraction (local FS impl)
models/share.py            SharedDocument, DocumentVersion,
                           DocumentShare, ShareLink, DocumentEvent
```

Authorization is enforced server-side on every request. Permission is
re-read from the database per call — there is no session-cached grant,
so revocation and permission changes take effect immediately.

## Database schema (migration `0005_share`, additive)

- **shared_documents** — UUID pk, `owner_user_id` FK → users, `doc_type`,
  `filename`, `display_name`, `mime_type`, `size_bytes`,
  `current_version`, `status` (active/archived), timestamps.
  No document content column — blobs live in storage.
- **document_versions** — `document_id` FK, `version_no`,
  `storage_key`, `size_bytes`, `created_by`, `created_at`;
  `UNIQUE(document_id, version_no)`.
- **document_shares** — account grants: `document_id`,
  `recipient_user_id`, `permission` (viewer/editor),
  `created_by`, `revoked_at`;
  `UNIQUE(document_id, recipient_user_id)` prevents duplicates.
  Revocation is soft (`revoked_at`) so history survives; re-granting
  reuses the row via upsert semantics in the service.
- **share_links** — `document_id`, `token_hash` (sha256 hex,
  unique-indexed), `permission`, `password_hash` (Argon2id via the
  project's `security/passwords`), `expires_at`, `revoked_at`,
  `last_accessed_at`, `access_count`. The plaintext token is returned
  exactly once at creation and never stored or retrievable.
- **document_events** — audit trail: `document_id`, `action`
  (created/updated/archived/share_created/share_revoked/
  link_created/link_updated/link_revoked/version_conflict/…),
  `actor_user_id`, `share_link_id`, `detail` JSON (no content, no
  tokens, no passwords), `created_at`.

All timestamps UTC; FKs and indexes are dialect-portable
(SQLite + PostgreSQL 16).

## Document storage

`ShareStorage` protocol (`put/get/exists/delete`) with a
`LocalShareStorage` implementation rooted at
`settings.share_storage_dir` (default `./data/share_storage`, outside
any served directory). Keys are generated server-side
(`<doc_uuid>/v<n>.mwb`) — user filenames never touch the filesystem.
`validate_key` rejects `..`, absolute paths and separators; writes are
atomic (temp file + `os.replace`) so interrupted writes cannot corrupt
a stored version. `get_storage()`/`set_storage()` allow swapping in an
object-storage provider later without touching the service layer.

Limits: `share_max_bytes` = 25 MiB per document (configurable).

## Document model & .mwb

`DocumentType.WHITEBOARD = "whiteboard"`; `SUPPORTED_TYPES` maps it to
the magic format string `"MarwanaOS Whiteboard"`. `validate_content`
decodes UTF-8, parses JSON, and requires `format`, integer `version ≥ 1`
and a `pages` array — mirroring the desktop serializer
(`core/whiteboard`). Client-supplied MIME types are ignored; content is
inspected directly. Unsupported `doc_type` values are rejected with
`unsupported_type` — nothing pretends to support other formats yet.

## Account sharing

`POST /share/documents/{id}/shares` resolves the recipient **on the
server** by username or email (`recipient` is a lookup string, never a
trusted user id). Deleted accounts cannot be resolved; suspended
accounts are rejected (`recipient_ineligible`); the owner cannot share
with themselves. Duplicate active shares are blocked by the unique
constraint plus a service-level check; re-sharing after revocation
reuses the row. Permission changes (`PATCH`) and revocation (`DELETE`)
are owner-only.

On grant and revoke the service writes a Phase D notification
(`category="account"`, body contains display name + permission only —
never document content) via `notification_service.notify_users` inside
the same transaction.

## Link sharing

- Token: `secrets.token_urlsafe(32)`; only `sha256(token)` is stored.
  URLs are built as `{share_public_base_url}/s/{token}`.
- Password (optional): Argon2id hash via `security/passwords`;
  `has_password` is exposed, the hash never is.
- Expiry (`expires_at`, optional) and revocation (`revoked_at`) are
  verified on **every** access — there is no authz caching.
- Unknown, revoked and expired tokens all return the same
  `share_unavailable` 404 — no existence oracle.
- Password attempts are rate-limited per IP+token
  (`rate_limit_share_password_per_minute`, default 10/min); view
  requests are limited per IP (`rate_limit_share_view_per_minute`,
  default 60/min). Passwords travel in the `X-Share-Password` header —
  never in URLs or logs.
- `last_accessed_at`/`access_count` are updated per successful access.

## Permission model

Three mutually composable sources, resolved per request in
`effective_permission`:

1. **Owner** — implicit full control (manage shares/links/archive).
2. **Account share** — viewer or editor, per `document_shares`.
3. **Link** — viewer or editor, per `share_links`, after token +
   password + expiry checks.

Effective permission is the strongest applicable grant. Editors may
`PUT .../content`; viewers get 403. Changing a link from editor to
viewer takes effect on the next request because permission is read from
the DB every call — no long-lived edit sessions exist.

## Version conflicts

Every save requires `base_version`. `save_content` claims the next
version number in the database **before** writing the blob, so a racing
loser cannot overwrite the winner's bytes; a `base_version` mismatch
raises `version_conflict` (409) with `current_version` in the error
details. `DocumentVersion` rows preserve every accepted version's
storage key — history is durable even though only the current blob is
served.

## Browser experience

No web frontend existed, so the backend serves one self-contained page:
`GET /s/{token}` → `backend/app/static/share.html` (vanilla JS + inline
SVG, no framework, no build step). The page:

- extracts the token from the path and calls
  `/api/v1/public/share/{token}` (+`/content`) with the password in the
  `X-Share-Password` header (JS memory only, never URL/logs);
- shows a password gate on `share_password_required`, a generic
  "unavailable" page on 404 — no metadata leaks;
- renders `.mwb` pages as SVG (strokes, shapes, text, math, geometry,
  plots, algebra blocks; unknown future kinds degrade to a marker);
- supports pan (drag), zoom (wheel/buttons) and touch;
- editor mode adds a draw tool that appends stroke objects and saves
  via `PUT .../content` with `base_version`; a 409 opens a conflict
  dialog with reload — stale writes are never silently merged.

Limitations (documented, not hidden): the browser editor supports
stroke drawing only — moving/resizing existing objects remains a
desktop-Whiteboard feature; function plots render as labels, not
curves; real-time collaboration is out of scope.

## Desktop integration

- `core/connected/client.py` — typed wrappers for every `/share`
  endpoint; `http.py` gained `put`/`patch`.
- `core/connected/share.py` — `ShareService` facade with the same
  session/refresh plumbing as `NotificationService`; worker-thread only.
- `ui/share_window.py` — "MarwanaOS Share" app: publish a local `.mwb`,
  document list, per-document Links tab (create with permission /
  optional password / optional ISO expiry, one-time URL copy to
  clipboard, permission change, confirmed revoke) and People tab
  (share by username/email, permission change, confirmed revoke), plus
  a "Shared with me" section with download.
- Plaintext tokens exist only in the creation response; the window
  copies the URL to the clipboard once and never stores it.
- Local Whiteboard files are untouched; nothing requires connectivity
  for ordinary local use. Sharing is strictly opt-in.

## Owner Console

New **Share** tab (`ui/owner_share.py` + `admin_share` service/client)
shows aggregate metadata only: document counts (total/active/archived),
account shares, link counts (total/active/revoked/expired/
password-protected) and storage bytes. The API
(`/api/v1/admin/share/overview`) contains no content or token access —
the boundary is architectural; a future audited break-glass feature
would be a separate design.

## Security model summary

- Server-side authorization on every endpoint; owner checks via
  `owner_user_id`, recipient checks via fresh DB reads.
- No predictable-URL access: link auth is a 256-bit random token,
  stored hashed; document ids alone never authorize.
- sha256 token hashes and Argon2id password hashes only; plaintext
  exists once in the create response.
- Path traversal impossible (server-generated keys + `validate_key`).
- Content validation by inspection, not client MIME.
- Atomic writes; version claiming prevents lost-update races.
- Audit events for every lifecycle action; never logs tokens,
  passwords, hashes or content.
- Rate limits on public view + password attempts.
- Admin metadata ≠ content access (tested).

## Operational limitations

- Local filesystem storage only (object storage is a future provider).
- Browser editor is stroke-only; no object manipulation, no realtime.
- `expires_at` is enforced on access, not proactively reaped.
- Account-share recipient lookup accepts username **or** email;
  display of private account fields is limited to username in lists.
- Desktop share window is service/import-tested; manual GUI smoke
  test recommended.
