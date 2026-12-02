# MarwanaOS Share

Status: **Proposal (Phase E foundation, iterated in I/J).** Integrates the
"MarwanaOS Share" concept from `docs/product_vision/architecture_blueprint.md`
(Layer 3) and the Phase-6 P2P vision — implemented server-mediated with an
optional future LAN mode.

---

## 1. Shareable content types

| Type | Local format | Payload |
|------|-------------|---------|
| Whiteboard | `.mwb` JSON (format v5, `core/whiteboard/`) | serialized document JSON (+ optional PNG preview render — export currently stubbed; Phase E implements renderer export) |
| Note | `notes.json` record | JSON `{title, body, …}` |
| Lesson material | file on disk (pdf/docx/pptx/…) | raw blob |
| Lesson plan | `lessons.json` record | JSON |
| Math Studio doc | `math_studio_documents.json` record | JSON |
| Chat export / other | file | raw blob |
| Project / workspace | — | share = grant, not blob |

Rule: **share the content, not the local path.** `library.json`'s absolute
paths never leave the device; the client uploads bytes and stores a
content ref.

## 2. Share object model

```
shares(id, owner_id, kind[account|workspace|link],
       content_type, content_id, blob_id?,
       title, description?,
       permissions JSONB,          -- view|comment|edit|share|manage
       password_hash?,             -- optional link password (Argon2id)
       expires_at?, max_accesses?,
       status[active|revoked|expired],
       created_at, revoked_at, revoked_by?)
share_grants(share_id, account_id, rights, expires_at?,
             created_by, revoked_at)
share_link_tokens(share_id, token_hash, password_required,
                  expires_at, uses, max_uses)
```

- **Account share:** grant to specific accounts/workspaces (`share_grants`).
- **Link share:** bearer token URL `https://<host>/s/{token}` (web viewer
  Phase J; desktop deep link `marwana://share/{token}` earlier).
- One share object can have both grants and a link.

## 3. Capabilities

- View-only / comment / edit / manage (re-share, change rights, revoke).
- Optional password on links; optional expiry; optional max accesses.
- Revoke instant; expiry enforced server-side; access counter for
  max_accesses.
- Versioning: each "publish" of a `.mwb` creates a new blob revision;
  share points to `latest` or pinned revision (decision D-8).
- Audit: every grant/revoke/password-set/expiry event logged; content
  *reads* are logged as metadata only (who/when/which share), never body.

## 4. Flows

### 4.1 Share with account/workspace

```
Desktop → POST /shares {content meta} → PUT /blobs/{id} (chunked, sha256)
        → POST /shares/{id}/grants {account_id|workspace_id, rights}
        → invite notification to recipient(s) (INVITATIONS.md)
Recipient desktop → GET /shares (inbox) → open → download blob
        → launch .mwb in whiteboard app / note in notes app
```

### 4.2 Secure link

```
Owner → POST /shares {kind:link, permissions, password?, ttl?}
      → GET link URL/token (shown once, copyable)
Recipient (browser or desktop) → /s/{token} → password if required
      → view in web viewer (J) or "Open in MarwanaOS" deep link
Revoke → status=revoked → immediate 410 for all tokens
```

### 4.3 Edit-rights flow (Phase I)

Editor recipient opens doc → edits locally → "Publish changes" →
new blob revision → other grantees see updated version + notification.
Conflict policy: same as COLLABORATION.md §5 (v1 no real-time merge).

## 5. Content service

- Blobs in S3-compatible store, **content-addressed** (sha256 key) →
  dedupe, integrity, easy GC.
- Chunked upload (8–16 MiB parts), resumable; client computes sha256.
- Previews: server generates PNG thumb for whiteboards client-side at
  publish time (client renders — no server-side renderer in v1).
- Size caps per content type (config; e.g. 50 MiB default, whiteboards
  typically <2 MiB).

## 6. Authorization

```
share access = owner? OR grant(account∈grants, rights∋action)
             OR link token valid AND (password ok) AND not expired/revoked
```

- `view` ⊂ `comment` ⊂ `edit` ⊂ `manage` — implement as bitmask/enum set.
- Workspace shares: effective rights = min(grant rights, member role
  ceiling) — a viewer can't edit even with an edit grant unless grant
  explicitly elevates (owner choice, audited).
- Link shares bypass accounts entirely — that's the point; still
  rate-limited, password-able, expirable, revocable.

## 7. Desktop integration

- Share sheet in Whiteboard/Notes/Lesson Planner/Math Studio: "Share…"
  → account picker / workspace picker / copy link.
- Inbox: "Shared with me" section (Settings or new Hub tab) → open with
  associated app via `marwana://` deep links.
- `core/connected/api/share.py` + blob upload/download with progress.
- Offline: "Shared with me" shows cached items marked stale.

## 8. Relationship to existing export

Manual exports (PDF worksheets, TXT lessons, chat exports) stay. Share is
an *additional* distribution channel, not a replacement. `.mwb` files
shared remain ordinary `.mwb` files — recipients need MarwanaOS (or the
Phase-J web viewer) to open.

## 9. Acceptance criteria (Phase E)

- Upload `.mwb` → share to account → recipient opens in whiteboard,
  content identical (round-trip JSON validation).
- View-only recipient cannot publish edits (403).
- Link share: open without account → view; password required works;
  expiry/revocation → immediate denial; max_accesses enforced.
- Re-share right absent → recipient cannot create new grants (403).
- All grant/revoke events audited; blob sha256 verified on download.
- Works fully offline for cached content; publish requires connectivity
  with clear UX.
