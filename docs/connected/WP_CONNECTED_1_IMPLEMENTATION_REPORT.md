# WP-Connected-1 — Connected UX Transformation: Implementation Report

Status: **implemented, dev-backend verified by focused tests**. No
commits, no dependency installs, no release activity.

## 1. Initial usability problems (verified in code, per WP-R50-9 audit)

- Connected was **five separate registry apps** (Chat, Share,
  Workspaces, Notifications, Invitations) plus an unrelated MarwanAI
  chat — no shared navigation, no overview.
- Document sharing required leaving the conversation entirely:
  publish in Share → find doc → download → re-open manually. Chat
  messages supported only `text`/`system`; `share_ref` did not exist.
- No "open in app" path for shared documents — download was the only
  output.
- Teams and conversations were disconnected surfaces.

## 2. New architecture

**`ui/connected_window.py`** — one `CTkToplevel` shell, four
destinations, orchestrating the *existing* service facades only
(`chat_service`, `share_service`, `workspace_service`,
`notification_center`, `invitation_center`). No HTTP client, no
business logic duplicated inside the shell (asserted by test).

| Tab | Contents |
|---|---|
| Overzicht | Quick actions (new conversation, invitations), recent conversations w/ unread badges, recently shared docs, teams |
| Gesprekken | Conversation list + active chat pane; composer with 📎 share-doc action; message bubbles render document cards |
| Teams | Workspace cards: description, members/resources summary, link to team conversation |
| Activiteit | Notification inbox v1 (title/body list) |

Realtime: single `chat_service.subscribe` stream token, cleaned up on
close/destroy; events refresh the open conversation and badges only —
no duplicate listeners.

Registry: new **"Connected"** entry added as primary surface;
Chat / MarwanaOS Share / Workspaces / Notifications / Invitations
entries **all preserved** for migration safety.

## 3. Integrated document sharing (`share_ref`)

End-to-end plumbing, additive and backward compatible:

- `backend/schemas/chat.py` — `MessageSend.share_ref: dict | None`
- `backend/api/v1/chat.py` — passes `share_ref` through
- `backend/services/chat_messages.py` — `send_message(..., share_ref=)`
  stores a **whitelisted** `metadata["share_ref"] = {doc_id, title,
  doc_type}` (never arbitrary client metadata; existing `ai` marker
  untouched); `serialize_message` exposes `share_ref` in the payload
- `core/connected/client.py` — `chat_send(..., share_ref=)`
- `core/connected/chat.py` — `ChatService.send(..., share_ref=)`

Old clients/conversations unaffected: `share_ref` is optional, absent
on old messages, and only rendered when `doc_id` is present.

**Share-in-chat flow (2 steps):** open conversation → 📎 → pick own
published document → message with `Gedeeld: <title>` + card is sent.
Document list comes from `share_service.documents()` — documents the
user already published via the existing Share flow. No duplicate file
storage.

**Document card:** title, doc-type label, "Openen" and "Download"
actions inside the message bubble.

## 4. Open-in-app (v1)

"Openen" fetches content via `share_service.document_content(doc_id)`
— which enforces the Share service's existing viewer/editor
permission checks — saves to `~/Documents/MarwanaOS Gedeeld/`, then
launches Whiteboard via `apps.whiteboard.open_whiteboard(app)`.
Deleted/inaccessible docs surface a status error ("Document niet
toegankelijk") instead of failing silently.

## 5. Activity v1

Activiteit tab renders `notification_center.inbox()` — real
deliveries only, no fabricated events, no extra polling (loaded on
tab open). DocumentEventType-based feed is a documented follow-up.

## 6. Visual direction

Elegant Floating Glass – Connected Edition: calm `#0E1420` background,
`#151C2B`/`#1B2436` panels, single subtle blue accent `#4C7DFF`,
Segoe UI type scale, consistent 10–12px radii, clear active/hover
states, restrained iconography (📎/📄/⬡/＋). No gradients, no
dark-on-dark controls, no decorative clutter.

## 7. Tests — `test/test_connected_shell.py` (7 tests)

| Suite | Result |
|---|---|
| Tabs/entry/registry | PASS — Connected registered; all 5 standalone apps preserved |
| No service duplication | PASS — shell references facades, no raw HTTP |
| `MessageSend.share_ref` schema | PASS (venv) |
| `serialize_message` exposes `share_ref` | PASS (venv) |
| `chat_send` transmits `share_ref` body | PASS |
| `ChatService.send` signature | PASS |

Run: `python test/test_connected_shell.py` → 5 pass + 2 skipped
(system python lacks backend deps);
`.venv/Scripts/python.exe test/test_connected_shell.py` → **7/7 OK**.

## 8. Known limitations / remaining usability issues

- **Open-in-app is a v1 bridge**: content is saved to a local folder
  then Whiteboard opens; it does not yet pass the document *into* the
  Whiteboard session via `/__wb_insert` IPC. Follow-up WP should wire
  `open_whiteboard(path=...)` or the pending-insert queue so the doc
  opens loaded, preserving document identity.
- **Math Studio doc type**: Share `SUPPORTED_TYPES` is still
  `{whiteboard}` only — the card renders `doc_type` generically but
  Math Studio sharing requires backend work (separate WP, per scope).
- **Activity v1** is notifications-only; DocumentEventType feed and
  unread-message aggregation are follow-ups.
- **Team conversation deep-link** currently routes to the
  conversations tab (workspace-linked convs already appear there via
  CHAT_LINKED); auto-selecting the exact team convo is a small
  follow-up.
- Live multi-user whiteboard editing: **not implemented, not claimed**.

## 9. Preservation verification

- Only additive changes: 1 new UI file, 1 new test file, 1 registry
  line, additive `share_ref` params/fields (all optional).
- Zero deletions of existing functionality; standalone windows
  untouched; API contracts extended, not broken.
- No commits/pushes/tags; no dependency installs; dev backend +
  isolated data only.
- Parallel WIP (MarwanAI chat, whiteboard harnesses, BQ streams)
  untouched.

## 10. Recommended next work package

**WP-Connected-2**: (a) wire Whiteboard document import so "Openen"
loads the actual shared document in-session (preserving doc id via
`/ __wb_pending` IPC); (b) Activity v2 using DocumentEventType feed;
(c) auto-open team conversation from Teams tab. After that, P2 scope
(Math Studio doc type) can be scheduled.
