# MarwanaOS Chat

Status: **Proposal.** New platform messaging — **unrelated to MARWANA Chat**
(the local Ollama AI app). Naming in UI should disambiguate: "MarwanaOS
Chat" (people) vs "MarwanAI" (assistant).

---

## 1. Conversation types

| Type | Membership | Notes |
|------|-----------|-------|
| `private` | exactly 2 accounts | 1:1 |
| `group` | 2..N accounts, any member can leave | named, optional topic |
| `project` | linked to workspace/project | membership follows workspace or explicit list |
| `workspace` | all workspace members (or role-filtered) | auto-join on membership |

A conversation has `id, type, title?, created_by, created_at,
last_message_at, archived_at`. Membership in `conversation_members`
with per-member `last_read_message_id`, `muted`, `role`
(owner/member — for groups).

## 2. Features (v1)

- Send/receive text messages (Markdown-lite subset, size cap ~16 KB).
- Timestamps, edit-own-message (15 min window), soft-delete-own-message.
- Reply-to (quote reference), reactions (small fixed emoji set).
- Read receipts per conversation ("seen by" for groups, optional).
- Typing indicators + presence (online/away) via WS — cosmetic, never
  authoritative.
- Unread counts → existing notification badge path.
- File attachments **phase 2** (via Content service, see SHARE.md);
  v1 may allow links/embeds only.
- Conversation search (server-side, per-user authorized).
- Leave conversation; group owners can remove members; archive view.
- Block/report user → blocks DMs + hides content; reports go to moderation
  queue (metadata + reported messages only).

## 3. Privacy model — designed in, not bolted on

- **Participants-only read.** Every message fetch is authorized against
  `conversation_members`; non-members get 404 (not 403 — avoid existence
  leaks).
- **No owner bypass.** Platform admins/owners have **no** access to message
  bodies. Moderation sees only: report context submitted by a participant,
  metadata (timestamps, participant list), and can suspend accounts —
  never read private content silently. Any future lawful-access mechanism
  requires explicit policy + audit + transparency notice.
- Encryption: TLS in transit; at-rest encryption is a deployment concern
  (disk/DB encryption) — document honestly, no E2E claim in v1
  (decision D-5 in RISKS).
- Retention: messages retained until conversation deleted or account
  deletion policy applies; per-conversation "disappearing messages" timer
  is a v2 option.

## 4. Anti-abuse

- Rate limits: per-account messages/min, per-conversation fan-out caps.
- New-account restrictions: cannot DM non-contacts until account age/X
  verified messages (tunable).
- Invite-to-chat requires existing relationship or shared workspace —
  prevents stranger spam (see INVITATIONS flows in roadmap §F).
- Report/block; spam heuristics later.

## 5. Data model

```
conversations(id, type, title, created_by, created_at, last_msg_at,
              archived_at)
conversation_members(conversation_id, account_id, role, muted,
              last_read_msg_id, joined_at, PK(c,a))
messages(id, conversation_id, author_id, kind[text|system|deleted],
              body, reply_to_id, edited_at, created_at,
              client_msg_id UNIQUE)          -- idempotency
reactions(message_id, account_id, emoji, PK(m,a,e))
chat_blocks(blocker_id, blocked_id, created_at, PK(b,b))
chat_reports(id, reporter_id, conversation_id, message_id?, reason,
              status, created_at, resolved_by?)
```

`client_msg_id` gives exactly-once semantics on retry (offline outbox).

## 6. Realtime

- WS channel per connected user: `chat.message.new`, `chat.typing`,
  `chat.presence`, `notification.*`.
- Server fan-out only to online participants; offline get history pull.
- Ordering: server-assigned `id`/`created_at` is authoritative;
  `client_msg_id` for dedupe.

## 7. Desktop integration

- New app `apps/marwana_chat_people.py` (working name) OR a tab inside a
  future "Communication" hub — decision in roadmap Phase G; keep separate
  from `apps/marwana_chat.py` (AI).
- `core/connected/api/chat.py` + `sync/stores.py` mirror:
  `connected_chat_conversations.json`, `connected_chat_messages/<id>.json`
  (paginated, capped retention per conversation).
- UI reuses `design.py` + `motion.py`; chat may be slightly warmer per
  DESIGN_SYSTEM.md §6.
- Outbox for offline sends; `client_msg_id` dedupe on flush.

## 8. Notifications integration

New message → notification to offline/other participants:
category `chat`, deep link `connected.open_chat{conversation_id}`,
respecting per-conversation mute + user prefs (NOTIFICATIONS.md §5).

## 9. Acceptance criteria

- Two test accounts: DM, group, reply, reaction, edit, delete-own work.
- Non-member fetch → 404; removed member loses access immediately.
- Offline send → queued → delivered once on reconnect (dedupe verified).
- Block prevents DM delivery; report lands in moderation queue.
- Platform admin API returns 403 for message-body reads (tested).
- Unread badge counts match across devices.
