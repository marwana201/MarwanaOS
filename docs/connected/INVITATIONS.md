# Invitations

Status: **Proposal (Phase F).** Single invitation service used by Accounts,
Chat groups, Workspaces, Projects and Share.

---

## 1. Purpose

Every "bring someone into something" flow uses one token-based mechanism:
account signup invites, group/chat invites, workspace invites, project
invites, document-share invites.

## 2. Lifecycle

```
create → pending → accepted | declined | revoked | expired
                  └── (token single-use: accepted/declined/revoked/expired
                       all permanently invalidate)
```

Fields: `id, token_hash, kind, inviter_id, invitee (account_id | email |
handle | null=link), scope {type, id}, rights JSONB, message?,
created_at, expires_at, status, accepted_by?, decided_at`.

- Token: 256-bit `secrets.token_urlsafe`; **only hash stored** (SHA-256).
- TTL per kind (defaults: account 7 d, workspace 14 d, share-link per
  SHARE.md). Expiry enforced server-side on every use.
- Revocation: inviter or scope-admin can revoke; immediate.
- No reuse: accepted/declined/revoked/expired tokens can never be reused —
  a new invite must be created (prevents leaked-link replay).
- Rate limits on create + accept to prevent token guessing (tokens are
  unguessable anyway; limits stop enumeration/abuse).

## 3. Kinds & scopes

| kind | scope | rights granted on accept |
|------|-------|--------------------------|
| `account` | platform | ability to register/login (closed-beta mode) |
| `chat_group` | conversation | membership in group conversation |
| `workspace` | workspace | role (viewer/editor/admin per inviter rights) |
| `project` | workspace project | project membership + role |
| `share` | share object | view/edit per share grant |

## 4. Flows

### 4.1 Direct invite (known account)

```
Inviter → POST /invitations {kind, invitee_account_id, scope, rights, ttl}
Server → create + notify invitee (notification kind=invite,
         deep link connected.open_invite{id})
Invitee → accept/decline in-app or via link
Server → apply grant (membership/share/account-activation), notify inviter
```

### 4.2 Link invite (unknown/pending user)

```
Inviter → POST /invitations {kind, scope, rights} → shareable URL
        /i/{token}  (web page later; desktop deep link marwana://invite/{token})
Recipient opens → if no account: register-then-accept chained flow
               → if account: preview scope/rights/inviter → accept/decline
```

- Link preview shows inviter display name, scope name, rights — no sensitive
  content before acceptance.
- Wrong-account acceptance is allowed (invite follows the person, not the
  device) but is audit-logged.

### 4.3 Share invites

Handled by SHARE.md grant model; invitation is the delivery mechanism for
the initial grant.

## 5. Authorization to invite

| Actor | May invite to |
|-------|---------------|
| any user | chat groups they own; share objects they own |
| workspace owner/admin | that workspace (roles ≤ own) |
| workspace editor | workspace as viewer only (configurable) |
| platform admin | anything (audited) |

Rights can never exceed inviter's own rights (no privilege escalation
via invite).

## 6. Data model

```
invitations(id, token_hash UNIQUE, kind, inviter_id, invitee_account_id?,
            invitee_email_hash?, scope_type, scope_id, rights JSONB,
            message?, status, created_at, expires_at, decided_at,
            decided_by?)
invite_events(id, invitation_id, event[created|viewed|accepted|declined|
              revoked|expired], actor_id?, at)
```

## 7. Desktop & web surfaces

- Desktop: notification deep link → invite card (accept/decline);
  Settings → Pending invitations list.
- `marwana://invite/{token}` URI registration (extends the planned scheme
  in `docs/product_vision/architecture_blueprint.md`).
- Web: `/i/{token}` landing page (Phase J; until then link shows
  instructions + desktop deep link).

## 8. Notifications integration

- Invite created → notification to invitee (category `account` or
  `collaboration`), deep link to accept flow.
- Invite accepted/declined/revoked/expired → notification to inviter
  (where useful).
- Invite links themselves are bearer tokens — treat as secrets: never log
  full token, store hash only, mask in UI after creation.

## 9. Acceptance criteria

- Create → accept grants exactly the specified rights; verify no
  escalation (editor cannot invite as admin).
- Expired/revoked/accepted token reuse → 410/404, audit event.
- Link invite works for new user (register→accept) and existing user.
- Invitee can decline; inviter notified.
- All transitions appear in audit log + invite_events.
