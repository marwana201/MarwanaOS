# Database Schema — MarwanaOS Backend

Status: **Proposal.** PostgreSQL 16. Logical schema; physical DDL is a
Phase-B deliverable. All tables: `id UUID PK DEFAULT uuidv7()`,
`created_at TIMESTAMPTZ`, soft-delete where noted, RLS optional later.

---

## 1. Identity & profiles

```sql
accounts(
  id UUID PK,
  handle CITEXT UNIQUE NOT NULL CHECK (handle ~ '^[a-z0-9._-]{3,30}$'),
  email_ciphertext BYTEA,            -- envelope-encrypted; nullable
  email_hash BYTEA,                  -- for lookup w/o decrypt
  password_hash TEXT NOT NULL,       -- Argon2id PHC string
  status TEXT NOT NULL DEFAULT 'active'
         CHECK (status IN ('active','suspended','pending_verification','deleted')),
  platform_role TEXT NOT NULL DEFAULT 'user'
         CHECK (platform_role IN ('owner','admin','moderator','user')),
  mfa_enabled BOOLEAN DEFAULT false,
  created_at, updated_at, deleted_at,
  last_login_at
)

credentials(                        -- refresh tokens / sessions
  id UUID PK,
  account_id UUID REFERENCES accounts,
  token_hash BYTEA UNIQUE NOT NULL,  -- SHA-256 of opaque token
  device_label TEXT,
  family_id UUID NOT NULL,           -- rotation family for reuse detection
  expires_at TIMESTAMPTZ NOT NULL,
  rotated_from UUID REFERENCES credentials,
  revoked_at TIMESTAMPTZ,
  last_used_at,
  ip_hash BYTEA, ua TEXT
)

profiles(
  account_id UUID PK REFERENCES accounts,
  display_name TEXT NOT NULL,
  avatar_blob_id UUID,
  bio TEXT,
  visibility JSONB DEFAULT '{}',     -- per-field-group: public|contacts|private
  updated_at
)

tokens(                              -- one-time tokens (verify/reset)
  id UUID PK,
  account_id UUID REFERENCES accounts,
  kind TEXT CHECK (kind IN ('verify_email','password_reset')),
  token_hash BYTEA UNIQUE NOT NULL,
  expires_at, used_at
)

login_events(
  id BIGSERIAL PK,
  account_id UUID NULL,              -- null for unknown handles
  ip_hash BYTEA, ua TEXT,
  success BOOLEAN, lockout_until TIMESTAMPTZ, at TIMESTAMPTZ
)
```

## 2. Notifications

```sql
notifications(
  id UUID PK,
  dedupe_key TEXT UNIQUE,            -- e.g. chat.msg.{id}
  kind TEXT NOT NULL,                -- broadcast|chat|invite|share|system|…
  category TEXT NOT NULL,            -- system|security|updates|announcements|
                                     -- collaboration|account|chat|share
  priority TEXT NOT NULL DEFAULT 'normal',
  title TEXT NOT NULL, body TEXT NOT NULL,
  actor_id UUID NULL,
  workspace_id UUID NULL,
  deep_link JSONB,
  scheduled_at TIMESTAMPTZ NULL,
  published_at TIMESTAMPTZ,
  expires_at TIMESTAMPTZ
)

notification_recipients(
  notification_id UUID REFERENCES notifications ON DELETE CASCADE,
  account_id UUID REFERENCES accounts ON DELETE CASCADE,
  read_at TIMESTAMPTZ, dismissed_at TIMESTAMPTZ,
  delivered_at TIMESTAMPTZ,          -- WS delivered or first pull
  PRIMARY KEY (notification_id, account_id)
)

notification_prefs(
  account_id UUID PK REFERENCES accounts,
  channel_defaults JSONB,            -- {category:{in_app,min_priority}}
  muted_workspaces UUID[],
  quiet_hours JSONB,
  digest_mode BOOLEAN DEFAULT false
)

delivery_events(                     -- optional analytics
  id BIGSERIAL PK, notification_id UUID, account_id UUID,
  channel TEXT, status TEXT, at TIMESTAMPTZ
)
```

## 3. Chat

```sql
conversations(
  id UUID PK, type TEXT CHECK (type IN
    ('private','group','project','workspace')),
  title TEXT NULL, created_by UUID, workspace_id UUID NULL,
  last_msg_at TIMESTAMPTZ, archived_at TIMESTAMPTZ
)

conversation_members(
  conversation_id UUID REFERENCES conversations ON DELETE CASCADE,
  account_id UUID REFERENCES accounts ON DELETE CASCADE,
  role TEXT DEFAULT 'member' CHECK (role IN ('owner','member')),
  muted BOOLEAN DEFAULT false,
  last_read_msg_id UUID NULL,
  joined_at TIMESTAMPTZ,
  PRIMARY KEY (conversation_id, account_id)
)

messages(
  id UUID PK, conversation_id UUID REFERENCES conversations,
  author_id UUID REFERENCES accounts,
  kind TEXT DEFAULT 'text' CHECK (kind IN ('text','system','deleted')),
  body TEXT, reply_to_id UUID NULL,
  client_msg_id TEXT,                -- dedupe, UNIQUE per conversation
  edited_at TIMESTAMPTZ,
  created_at TIMESTAMPTZ,
  UNIQUE (conversation_id, client_msg_id)
)

reactions(message_id UUID, account_id UUID, emoji TEXT,
          PK(message_id, account_id, emoji))

chat_blocks(blocker_id UUID, blocked_id UUID, created_at,
            PK(blocker_id, blocked_id))

chat_reports(
  id UUID PK, reporter_id UUID, conversation_id UUID,
  message_id UUID NULL, reason TEXT, status TEXT DEFAULT 'open',
  resolved_by UUID NULL, created_at, resolved_at
)
```

## 4. Invitations

```sql
invitations(
  id UUID PK,
  token_hash BYTEA UNIQUE NOT NULL,
  kind TEXT CHECK (kind IN ('account','chat_group','workspace',
                            'project','share')),
  inviter_id UUID REFERENCES accounts,
  invitee_account_id UUID NULL,
  invitee_email_hash BYTEA NULL,
  scope_type TEXT NOT NULL,          -- conversation|workspace|share|platform
  scope_id UUID NULL,                -- null for platform/account invites
  rights JSONB DEFAULT '{}',
  message TEXT,
  status TEXT DEFAULT 'pending'
         CHECK (status IN ('pending','accepted','declined','revoked','expired')),
  created_at, expires_at, decided_at, decided_by UUID NULL
)

invite_events(
  id BIGSERIAL PK, invitation_id UUID REFERENCES invitations,
  event TEXT, actor_id UUID NULL, at TIMESTAMPTZ
)
```

## 5. Workspaces & collaboration

```sql
workspaces(
  id UUID PK, name TEXT NOT NULL, description TEXT,
  avatar_blob_id UUID NULL, owner_id UUID REFERENCES accounts,
  created_at, archived_at
)

workspace_members(
  workspace_id UUID REFERENCES workspaces ON DELETE CASCADE,
  account_id UUID REFERENCES accounts ON DELETE CASCADE,
  role TEXT CHECK (role IN ('owner','admin','editor','viewer')),
  invited_by UUID, joined_at,
  PK(workspace_id, account_id)
)

workspace_content(
  id UUID PK, workspace_id UUID REFERENCES workspaces,
  content_type TEXT,                -- share|conversation|link|file
  content_id UUID, added_by UUID, added_at,
  UNIQUE(workspace_id, content_type, content_id)
)

workspace_activity(
  id BIGSERIAL PK, workspace_id UUID, actor_id UUID,
  action TEXT, target_type TEXT, target_id UUID, at TIMESTAMPTZ
)

content_comments(
  id UUID PK, share_id UUID REFERENCES shares,
  account_id UUID, body TEXT, parent_id UUID NULL,
  created_at, edited_at
)
```

## 6. Share & content

```sql
shares(
  id UUID PK, owner_id UUID REFERENCES accounts,
  kind TEXT CHECK (kind IN ('account','workspace','link')),
  content_type TEXT NOT NULL,       -- whiteboard|note|lesson|file|…
  content_id TEXT NULL,             -- app-level id
  blob_id UUID NULL REFERENCES blobs,
  title TEXT NOT NULL, description TEXT,
  permissions JSONB NOT NULL,       -- rights bitmask
  password_hash TEXT NULL,
  expires_at TIMESTAMPTZ NULL,
  max_accesses INT NULL, access_count INT DEFAULT 0,
  status TEXT DEFAULT 'active' CHECK (status IN
         ('active','revoked','expired')),
  created_at, revoked_at, revoked_by UUID NULL,
  current_revision INT DEFAULT 1
)

share_grants(
  id UUID PK, share_id UUID REFERENCES shares ON DELETE CASCADE,
  subject_type TEXT CHECK (subject_type IN ('account','workspace')),
  subject_id UUID NOT NULL,
  rights JSONB NOT NULL,
  expires_at TIMESTAMPTZ NULL,
  created_by UUID, revoked_at TIMESTAMPTZ,
  UNIQUE(share_id, subject_type, subject_id)
)

share_revisions(
  share_id UUID, revision INT,
  blob_id UUID REFERENCES blobs, published_by UUID, published_at,
  PK(share_id, revision)
)

blobs(
  id UUID PK, sha256 BYTEA UNIQUE NOT NULL, size_bytes BIGINT,
  content_type TEXT, storage_key TEXT NOT NULL,   -- s3 key
  owner_id UUID, status TEXT DEFAULT 'pending'
         CHECK (status IN ('pending','ready','failed')),
  created_at, ready_at
)

blob_parts(upload_id UUID, part_no INT, etag TEXT,
           PK(upload_id, part_no))                -- resumable uploads
```

## 7. Audit & broadcast

```sql
audit_events(
  seq BIGSERIAL PK,
  day DATE NOT NULL,                    -- partition key
  actor_id UUID NULL, actor_kind TEXT,  -- user|owner|system|admin
  action TEXT NOT NULL,                 -- e.g. account.block, chat.report
  target_type TEXT, target_id UUID,
  details JSONB,                        -- NEVER secrets/bodies/tokens
  prev_hash BYTEA, entry_hash BYTEA,    -- tamper-evident chain
  at TIMESTAMPTZ NOT NULL
) PARTITION BY RANGE (day)

broadcasts(
  id UUID PK, title TEXT, body TEXT, category TEXT, priority TEXT,
  audience JSONB NOT NULL,              -- same DSL as notifications
  status TEXT CHECK (status IN
         ('draft','scheduled','published','retracted')),
  scheduled_at, published_at, retracted_at,
  signature BYTEA NOT NULL,             -- Ed25519 over canonical payload
  created_by UUID, version_range TEXT
)
```

## 8. Indexes (initial set)

- `notification_recipients(account_id, read_at)` — inbox queries.
- `messages(conversation_id, id DESC)` — history pagination.
- `conversation_members(account_id)` — conversation list.
- `invitations(token_hash)`, `invitations(status, expires_at)` — sweeper.
- `shares(owner_id)`, `share_grants(subject_type, subject_id)` — inbox.
- `audit_events(day, seq)`, `audit_events(action, at)`.
- `login_events(account_id, at)`, `login_events(ip_hash, at)`.

## 9. Consistency & integrity rules

- All FKs enforced; `ON DELETE CASCADE` only where semantically correct
  (membership, recipients); accounts use anonymization, not hard delete.
- Unique constraints enforce dedupe (`client_msg_id`, `dedupe_key`,
  token hashes, blob sha256).
- Transactions for multi-row mutations (invite accept → grant+membership+
  notification; share create → share+grants+audit).
- Sweeper jobs: expire invitations/credentials/shares/notifications;
  partition maintenance for `audit_events`/`login_events`.

## 10. Desktop mirror schema (local JSON)

Mirrors under `%LOCALAPPDATA%\MarwanaOS\connected\` via `core/storage.py`:

```
connected/account.json          -- profile cache, prefs
connected/credentials.bin       -- DPAPI-protected refresh token
connected/outbox.json           -- pending mutations [{id,endpoint,payload,at}]
connected/notifications.json    -- synced inbox mirror (bounded)
connected/chat/conversations.json
connected/chat/messages/<conv>.json   -- paginated windows
connected/workspaces.json
connected/shares.json           -- inbox + owned
connected/blobs/<sha>.part/.bin -- download cache
connected/sync_state.json       -- cursors {since, per-resource}
```

All versioned (`{"version":N,…}` like `chat_sessions.json`) and tolerant
of unknown fields for forward compatibility.

---

## Phase C additions (migration `0002_admin_lifecycle`)

- `users.deleted_at` (timestamptz, nullable) — soft-delete marker;
  `status="deleted"` is terminal and blocks authentication.
- `admins` — id UUID PK, unique `email`, `display_name`, `password_hash`
  (Argon2id), `status`, `email_verified`, `last_login_at`, `metadata` JSON,
  timestamps.
- `admin_sessions` — id UUID PK, FK→admins CASCADE, unique `refresh_hash`,
  created/expires/last_activity, `revoked_at`/`revoked_reason`, ip, ua.
- `admin_events` — append-only audit: admin_id FK→admins SET NULL,
  action, target_type/target_id, result, reason, ip, ua, `detail` JSON,
  created_at. No update/delete endpoints exist.
