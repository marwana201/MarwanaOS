# WP-Connected-13 — Unified Collaboration Capability Audit & Integration Blueprint

**Date:** 2026-07-24 · **Branch:** `main` · **HEAD:** `b9e4199` · **origin/main:** `7eedca7` (3 local commits ahead, unpushed)
**Type:** Audit + planning only. No product code, API, schema or WIP was modified. No commits, pushes, tags or deploys.

---

## 1. Verified current architecture

### 1.1 Layers (all verified by direct inspection)

```
ui/connected_window.py   (~1 360 lines)  Connected shell — canonical hub (approved)
ui/chat_window.py        (~1 562 lines)  Standalone Chat — complementary entry point
ui/workspaces_window.py  (~912 lines)    Standalone Workspaces — complementary entry point
        │                        │                        │
        └──────────┬─────────────┴──────────┬─────────────┘
                   ▼                        ▼
        core/connected/ facades — SINGLE shared service layer (no duplicated HTTP)
        chat.py (ChatService ~40 methods + SSE)   workspaces.py (WorkspaceService ~30)
        notifications.py (SSE + poll + toast policy)  share.py (ShareService ~20)
        directory.py  chat_ai.py  collab.py  navigation.py (typed Destination)
                   │
                   ▼
        backend/api/v1/  FastAPI — chat.py (~35 routes), workspaces.py (~27),
        share.py (~20), notifications.py (~10), directory.py, collaboration.py (~18)
```

**Key architectural fact:** the standalone windows and Connected already share the *same* facades. The integration gap is **purely at the UI layer** — Connected consumes roughly a third of the ChatService surface and ~10 % of WorkspaceService. No new backend work is required for the proposed roadmap.

### 1.2 Connected shell (post-12B, committed `b9e4199`)

Four tabs: `overview`, `conversations`, `teams`, `activity`. Header: title, org selector, logout, status line.

- **Overview:** unread conversation count, recent shared documents (opens in Whiteboard/download), team cards, quick actions.
- **Conversations:** conversation list (DM counterpart titles, unread badges, live SSE refresh), message pane (own/other bubbles by `sender.id`, share_ref doc cards, send with idempotent `client_key`), share-document dialog, new-DM dialog via colleague directory.
- **Teams:** workspace list → detail card (name, description, members) + "Open team chat" (authoritative `chat_link` → conversation).
- **Activity:** interactive notification list (select → detail, Open deep-link via `navigation.Destination` re-authorized, mark read/unread, archive, unread badge).
- Colleague discovery: org selector (RSG Enkhuizen / custom) + search + "start conversation".

### 1.3 Standalone Chat (`ui/chat_window.py`) — capability surface actually implemented

Three-pane UI. Verified methods: conversation list with per-conv context menu; **DM + group creation**; conversation rename; **message pagination** ("load earlier"); **reply-to**; **edit/delete own messages**; **reactions**; **typing indicators + presence**; conversation **info panel** (members, roles); **in-conversation message search**; member add/remove/role/transfer; leave group; conversation prefs (mute etc.); mark read/unread; **block user**, report, settings (show_presence); **AI mention** (`@MarwanAI` → `chat_ai` module, cancel, status); unread badges; SSE event handling with targeted refresh; skeleton loading; auth gate.

### 1.4 Standalone Workspaces (`ui/workspaces_window.py`) — capability surface actually implemented

Sidebar + six detail tabs: **Overview** (description, stats, activity snippet, chat shortcut), **Members** (list, role change, remove, invite by email, revoke invitations, leave), **Projects** (create, archive, restore), **Resources** (link/unlink shared docs), **Activity** (workspace feed), **Settings** (rename, archive/restore, transfer, delete). All permission-denied responses surface as errors.

### 1.5 Backend surface (all contracts already exist)

- `chat.py`: conversations CRUD-lite, DM/group create, read/unread, leave/close, members+roles+transfer, messages list/send/edit/delete, reactions, `/search`, `presence`, `typing`, SSE `/events`, blocks, reports, settings.
- `workspaces.py`: CRUD/archive/restore/transfer/leave, `/chat` link, members+roles, invitations, projects CRUD/archive/restore, resources link/unlink, activity.
- `share.py`: documents, shared-with-me, content versions/events, shares + permissioned links.
- `collaboration.py`: realtime co-editing documents (sessions, ops, versions) — used by Whiteboard.
- `navigation.py` (client): typed `Destination` kinds = conversation, workspace, document, notification, colleague — the deep-link contract already supports every integration target proposed below.

---

## 2. Complete capability comparison

Legend: ✅ implemented · ◐ partial · ✗ absent · — n/a

### 2.1 Conversations & messaging

| Capability | Connected | Standalone Chat | Facade ready? |
|---|---|---|---|
| Conversation list + unread badges (live) | ✅ (12B) | ✅ | ✅ |
| DM titles (counterpart name) | ✅ (12B) | ✅ | ✅ |
| Send message (idempotent `client_key`) | ✅ | ✅ | ✅ |
| Receive via SSE, targeted refresh | ✅ | ✅ | ✅ |
| Message history pagination ("load earlier") | ◐ latest page only | ✅ | ✅ (`messages(before=)`) |
| Reply-to | ✗ | ✅ | ✅ (`reply_to_id`) |
| Edit / delete own message | ✗ | ✅ | ✅ |
| Reactions (emoji) | ✗ | ✅ | ✅ |
| Typing indicator | ✗ | ✅ | ✅ (`typing()`) |
| Presence (online/away) | ✗ | ✅ | ✅ (`presence()`) |
| In-conversation message search | ✗ | ✅ | ✅ (`search()`) |
| Conversation info panel (members/detail) | ◐ title only | ✅ full panel | ✅ (`members()`) |
| Group creation / rename | ◐ DM only (new-conv dialog) | ✅ | ✅ |
| Member add/remove/role/transfer | ✗ | ✅ | ✅ |
| Leave / close conversation | ✗ | ✅ | ✅ |
| Conversation prefs (mute), mark unread | ◐ read-only mark | ✅ | ✅ |
| Block user / report / chat settings | ✗ | ✅ | ✅ |
| AI mention (`@MarwanAI`) | ✗ | ✅ | ✅ (`chat_ai`) |
| Share document into conversation | ✅ (12B `share_ref` cards) | ◐ via share flow | ✅ |
| Deleted/edited message markers | ✅ (12B) | ✅ | ✅ |

### 2.2 Teams & workspaces

| Capability | Connected | Standalone Workspaces | Facade ready? |
|---|---|---|---|
| List workspaces | ✅ | ✅ | ✅ |
| Workspace detail (name/desc/members) | ◐ summary card | ✅ 6 tabs | ✅ |
| Open workspace team chat (real `conversation_id`) | ✅ (12B) | ✅ | ✅ (`chat_link`) |
| Create workspace | ✗ | ✅ | ✅ |
| Invite by email / revoke invite | ✗ | ✅ | ✅ |
| Member role change / remove / leave | ✗ | ✅ | ✅ |
| Projects (create/archive/restore) | ✗ | ✅ | ✅ |
| Resources (link/unlink shared docs) | ✗ | ✅ | ✅ |
| Workspace activity feed | ✗ | ✅ | ✅ |
| Rename / archive / restore / transfer / delete | ✗ | ✅ | ✅ |

### 2.3 Activity & notifications

| Capability | Connected Activity | Notifications window | Notes |
|---|---|---|---|
| List + unread badge | ✅ (12B) | ✅ | Shared `NotificationService` |
| Select → detail | ✅ (12B) | ✅ | |
| Deep-link Open (re-authorized) | ✅ (12B) | ✅ (11B) | Same `navigation` contract |
| Mark read / unread / archive | ✅ (12B) | ✅ | |
| Archive-all-read, preferences UI | ✗ | ✅ | Deliberately deferred — see §8 |
| Windows toast policy | ✅ (11B, service-level) | — | Toasts fire from service regardless of surface |
| SSE live refresh | ✅ | ✅ | |

### 2.4 Colleagues & organization

| Capability | Connected | Standalone | Notes |
|---|---|---|---|
| Org selection (RSG/custom) | ✅ header | — | `DirectoryService.set_organization` |
| Colleague search → start DM | ✅ | — | Connected is *ahead* here |
| Discoverability prefs | ✗ (profile app?) | — | Out of Connected scope; unchanged |

### 2.5 Sharing & documents

| Capability | Connected | Standalone Share | Notes |
|---|---|---|---|
| Share doc into conversation (`share_ref`) | ✅ | — | 12B |
| Doc card → open in Whiteboard / download | ✅ | — | `_open_shared_doc`, `_download_doc` |
| Recent shared docs on Overview | ✅ | — | |
| Versions / events / permissioned links mgmt | ✗ | ✅ (Share surface) | Share remains its own app — see §4 decision |
| Workspace resource linking | ✗ | via Workspaces | Gap in Connected Teams |

### 2.6 Summary verdict

Connected post-12B is a **credible read-mostly hub**: it can browse, read, send, share docs, open team chats and act on notifications. It is **not yet a complete chat client** (no reply/edit/react/typing/presence/search/group-admin) and **not a workspace manager** (read-only teams). Every missing capability already exists behind a tested facade — this is a UI-completion program, not a backend program.

---

## 3. Identified gaps and defects (post-12B state)

### Verified defects / functional gaps

| ID | Severity | Finding | Evidence |
|---|---|---|---|
| G1 | High | No message pagination — long conversations show only the latest page; no "load earlier" | `connected_window._reload_messages` calls `messages()` once; `chat_window._load_earlier` exists |
| G2 | High | No reply/edit/delete/reactions — parity gap vs Chat; teachers can't correct or annotate messages in the canonical surface | absent from `_Controller` methods; all facade methods exist |
| G3 | High | Teams tab is read-only — cannot create workspace, invite, manage members/projects/resources; teacher must context-switch to standalone Workspaces for every management action | `_render_teams`/`_show_ws` surface only |
| G4 | Medium | No typing indicators or presence — conversation feels static next to Chat | `ChatService.typing/presence` unused by Connected |
| G5 | Medium | No group creation or group administration in Connected — only DM start | `_new_conversation_dialog` is colleague-DM only |
| G6 | Medium | No in-conversation search; no conversation info panel | `ChatService.search/members` unused |
| G7 | Medium | Standalone Chat/Workspaces have **no navigation into Connected** — the "complementary entry point" direction is one-way (Connected → destinations works; Chat → Connected context does not) | no `activate_connected`/`Destination` usage in `chat_window.py`/`workspaces_window.py` |
| G8 | Low | Connected duplicates a subset of the Notifications window (by design) — risk of drift; Activity lacks archive-all/preferences | intentional scope; manage via §8 deferral |
| G9 | Low | Conversation list lacks type filtering (DM vs group) and search | list renders flat |
| G10 | Info | Block/report/settings parity absent in Connected — acceptable if Chat remains the moderation surface; document as deliberate | `chat.blocks/reports_mine/settings` unused |

### Non-defects confirmed

- Envelope parsing, live unread, ownership, team-chat link, activity actions — all fixed/verified in 12B with 24 focused tests.
- No raw HTTP in any UI layer; all calls go through `core/connected` facades.
- Backend contracts require **zero changes** for §6 packages WP-13.1–13.4.

---

## 4. Recommended target architecture

**Principle: Connected is the canonical *experience*; facades remain the single *capability* layer; standalone windows remain fully functional entry points that can deep-link into Connected.**

```
                ┌─────────────────────────────┐
                │   ui/connected_window.py    │  canonical hub
                │  (grows to full capability)  │
                └──────┬───────────┬──────────┘
        deep-link in   │           │  deep-link out
   ("Open in Connected")   │           │  (Destination contract)
                ┌──────▼───┐   ┌───▼──────────┐
                │chat_window│   │workspaces_   │  unchanged capability,
                │workspaces_│   │window        │  gain "Open in Connected"
                │window     │   │              │  affordance
                └─────┬─────┘   └──────┬───────┘
                      └──────┬─────────┘
                             ▼
              core/connected/*  (unchanged — already complete)
                             ▼
                   backend/api/v1/*  (unchanged)
```

Rules:

1. **No new services, no new endpoints.** Every WP below consumes existing facade methods.
2. **No wholesale port of `chat_window.py`/`workspaces_window.py`.** Connected gets the *teacher-critical subset* first; long-tail admin features (roles/transfer/blocks/reports) may legitimately remain Chat-only if the owner prefers — flagged as owner decision D2.
3. **Shared widgets over copy-paste.** Where Connected and Chat would render the same thing (message bubble, conversation row, workspace member row), extract a small shared module (e.g. `ui/connected/widgets.py` or `ui/chat_parts.py`) rather than duplicating ~200 lines twice. Decision D3.
4. **Deep links are symmetric.** Standalone windows gain an "Open in Connected" action per conversation/workspace that calls `activate_connected(pending_nav=Destination(...))` — the contract already exists.
5. **SSE stays single-owner.** Connected already subscribes to chat + notification streams; adding typing/presence must reuse the existing subscription, not spawn parallel streams.

---

## 5. Teacher-focused UX blueprint

Target daily flow for a mathematics teacher ("Elegant Floating Glass + Scientific Minimalism" — calm, scannable, no metric widgets):

1. **Open Connected → Overview answers "what needs me?"** in ≤5 s: unread conversations with counterpart names, unread notifications count, today's shared lesson docs. *(exists post-12B; keep hierarchy, resist adding charts/cards.)*
2. **Conversations tab = the chat.** Same information density as standalone Chat but calmer: conversation list left (search + DM/group filter), message pane center, optional info panel right *on demand* (not permanent). Reply/edit/react/typing/presence make it feel alive; "load earlier" makes history reachable.
3. **Sharing stays inside the conversation.** The share-doc dialog already works; extend so a shared doc card can be *re-shared into another conversation* and *linked as a workspace resource* in one action — one mental model: "documents live in conversations; workspaces organize them."
4. **Teams tab becomes a workspace home, not a directory.** Select a workspace → see its chat, projects, linked resources and recent activity inline (the data is one `WorkspaceService` call away per section, lazy-loaded). "New team" and "Invite colleague" are first-class buttons, not hidden in standalone Workspaces.
5. **Activity stays a triage surface.** Open → land in context; mark read/archive inline; "Open notification center" escapes to the full window for archive-all/preferences. No second inbox paradigm.
6. **Colleagues stay in the header/sidebar** — search → DM is already Connected's unique strength; keep it visible on the Conversations tab too (currently overview-centric).

Explicitly *not* added: dashboards, presence avatars everywhere, unread-count widgets on every card, a fifth tab, real-time cursors in chat.

---

## 6. Prioritized implementation work packages

Dependency order: each WP is independently shippable and testable. Sizes are relative (S/M/L), not time estimates.

### WP-13.1 — Conversation depth (messaging parity core) · **L** · *recommended next*

**Outcome:** Connected conversations support the daily messaging verbs teachers actually use.

- Scope: message pagination ("load earlier"), reply-to, edit/delete own messages, emoji reactions, typing indicator, presence in header, in-conversation search, conversation info panel (members via `members()`), group creation + rename.
- Reuse: `ChatService.messages(before=)`, `send(reply_to_id=)`, `edit/delete/react/typing/presence/search/members/create_group/rename`; `chat_window.py` is the reference implementation for UX patterns (not code to copy blindly — Connected's calmer visual language applies).
- Files: `ui/connected_window.py` (major), possibly new `ui/connected/chat_parts.py` if widget extraction is approved (D3); `locales/{en,nl}.json` (~25 new keys); `test/test_connected_13_1.py`.
- Contracts/security: none — all endpoints exist, authorization unchanged (edit/delete enforced server-side by sender id; Connected must hide affordances by `sender.id` but never rely on it).
- Tests: pagination ordering, reply threading render, edit/delete permission hiding, reaction toggle, typing event throttle, presence render, group create flow, stale-response guards (extend `_conv_seq` pattern), i18n parity.
- Risks: `connected_window.py` is already ~1 360 lines — this WP roughly doubles chat-pane code; mitigated by extracting the message list/bubble composer into a module *within this WP* (still one commit series, local only).
- Standalone nav changes: none required.

### WP-13.2 — Teams as workspace home · **L**

**Outcome:** Selecting a workspace in Connected shows real workspace content and management, not just a chat shortcut.

- Scope: workspace detail sections (lazy-loaded): Overview (desc/activity snippet), Members (list/roles), Projects (list/create/archive), Resources (linked docs + link/unlink), Activity feed; header actions: create workspace, invite, leave, rename/archive (role-gated — mirror `workspaces_window` permission logic, never weaken it).
- Reuse: all `WorkspaceService` methods; `workspace_service.chat_link` already integrated.
- Files: `ui/connected_window.py` or new `ui/connected/workspace_pane.py`; locales (~30 keys); `test/test_connected_13_2.py`.
- Contracts/security: none; role gating must be reproduced faithfully (owner/admin/member/viewer) — port the *rules*, cite `workspaces_window` as reference; backend remains authoritative.
- Tests: per-section lazy load, permission-denied surfaces as error not empty, invite/revoke flow, project archive/restore, resource link/unlink, chat-link regression (12B tests must stay green).
- Risks: largest UI surface; keep sections collapsible/accordion to preserve calm. Depends on D1 (how much management belongs in Connected vs staying in Workspaces).

### WP-13.3 — Symmetric deep links · **S**

**Outcome:** From standalone Chat/Workspaces, "Open in Connected" lands on the exact conversation/workspace inside Connected.

- Scope: add a context-menu/button action in `chat_window` (per conversation) and `workspaces_window` (per workspace + per project?) calling `activate_connected(pending_nav=Destination(...))`; handle the case where Connected is already open (contract already supports reuse).
- Reuse: `navigation.parse_destination`/`Destination`, `activate_connected` (11B).
- Files: `ui/chat_window.py`, `ui/workspaces_window.py` (small additive hunks — these files carry WIP, so commit staging will again need crafted patches), locales (2–4 keys), `test/test_connected_navigation.py` extension.
- Contracts/security: none — read-only navigation, re-authorization on arrival already implemented.
- Tests: destination parse for both kinds, activate with live window, fallback open, invalid-id rejection.
- Risks: minimal. Standalone functionality unchanged — additive only.

### WP-13.4 — Conversation list UX · **S–M**

**Outcome:** finding the right conversation takes one glance.

- Scope: search/filter box (client-side filter over loaded list + optional `chat.search` for messages later), DM/group type filter or badge, pin/archive if backend supports (check `prefs`), sort stability with live unread updates.
- Reuse: `ChatService.conversations`, `prefs`, `search`.
- Files: `ui/connected_window.py`; locales (~10 keys); tests.
- Risks: low; must not regress `_conv_seq` stale-guard and 12B badge logic.

### WP-13.5 — Notification center escape hatch · **S**

**Outcome:** Activity tab links out to the full Notifications window for archive-all/preferences instead of duplicating them.

- Scope: "Open notification center" button → `open_notifications_window(app)` (existing); document the boundary in code comment + report.
- Files: `ui/connected_window.py` (tiny), locales (1 key), test.
- Risks: none.

### Explicitly deferred (see §8)

- Blocks/reports/chat-settings UI in Connected (G10) — pending owner decision D2.
- Workspace transfer/delete UI in Connected — admin-grade; keep in Workspaces unless D1 says otherwise.
- Collab-session awareness ("X is editing this doc") inside Connected — needs `CollabService` presence wiring; separate WP after 13.1/13.2.
- AI mention in Connected composer — cheap (`chat_ai` exists) but product decision whether MarwanAI belongs in the canonical chat; fold into D2.

---

## 7. Test & acceptance criteria (program level)

Per-WP focused tests as listed above. Program-level acceptance:

- All existing suites stay green: `test_connected_shell` (12), `test_connected_navigation` (21), `test_connected_notif_sse` (13), `test_connected_12b` (24), `tools/test_connected.py` (72), plus chat/workspaces suites (`test_chat_*`, workspace tests) — standalone windows must not regress.
- New per-WP suites ≥15 focused tests each.
- i18n: en/nl key parity enforced by existing parity test; no hardcoded strings in new UI.
- Manual smoke (documented, not blocking): DM + group chat round-trip, share doc into group, workspace invite flow — requires two test accounts; previously documented limitation stands.
- Every commit remains local-only, crafted-patch staged where files carry WIP (precedent: 11B/12B commit reports).

---

## 8. Explicitly deferred functionality

| Item | Why deferred | Trigger to revisit |
|---|---|---|
| Blocks/reports/settings UI in Connected | Moderation long-tail; Chat remains the surface | Owner decision D2 |
| Workspace transfer/delete, invitation *acceptance* UX beyond existing flow | Admin-grade; error-prone to half-port | After WP-13.2 stabilizes |
| Full Share document management (versions/links) inside Connected | Share is its own app; doc cards already deep-link | If teachers report context-switching pain |
| Collab co-editing presence in Connected | Requires session/heartbeat lifecycle in hub | Post-13.2, dedicated WP |
| AI mention in Connected | Product decision (D2) | Owner call |
| Standalone app removal/merge | Explicitly out of scope per owner | Never assumed |

---

## 9. Risks & owner decisions

### Owner decisions required

- **D1 — Management depth in Connected.** Should Connected Teams absorb *all* workspace management (invite/roles/projects/resources) or stop at "overview + chat + resources" with a "Manage in Workspaces" escape? Recommendation: absorb overview/members/projects/resources/activity (WP-13.2) but keep destructive/admin ops (transfer/delete) in Workspaces. **Consequence:** determines WP-13.2 size (M vs L) and whether Workspaces remains meaningfully distinct.
- **D2 — Long-tail chat features.** Blocks/reports/settings/AI-mention: port to Connected or declare Chat the moderation/AI surface with deep links? Recommendation: defer all four; revisit after WP-13.1 usage evidence.
- **D3 — Shared widget extraction.** Approve extracting message bubble/conversation row/workspace row into a shared UI module during WP-13.1, or accept temporary duplication? Recommendation: approve — `connected_window.py` size is already a maintainability risk; extraction also de-risks future ports.

### Risks

- **R1 (Medium):** `connected_window.py` growth — mitigated by D3 extraction and per-WP modules (`chat_parts.py`, `workspace_pane.py`).
- **R2 (Low):** SSE handler fan-out as features grow — Connected already routes chat + notif events; typing/presence add event types; keep the existing `_on_chat_event` dispatch table pattern.
- **R3 (Low):** WIP collision — `chat_window.py`, `workspaces_window.py`, `connected_window.py`, locales all carry uncommitted parallel work; every future commit needs crafted-patch staging (established procedure, documented in 11B/12B commit reports).
- **R4 (Info):** Two-account live verification still unavailable — all workflow claims remain code-evidence-based; recommend a hosted pilot WP before 1.0.0 sign-off.

---

## 10. Recommended next step

**WP-Connected-13.1 — Conversation depth**, gated on owner answers to D1–D3 (D3 most urgent; D1/D2 can be answered in parallel since they don't block 13.1). It delivers the largest teacher-visible parity gain, consumes only existing facade methods, and establishes the widget-extraction pattern that WP-13.2 depends on.

---

## Appendix — files inspected

`ui/connected_window.py`, `ui/chat_window.py`, `ui/workspaces_window.py`, `core/connected/{chat,workspaces,notifications,share,directory,chat_ai,collab,navigation,toast}.py`, `backend/api/v1/{chat,workspaces,share,notifications,directory,collaboration}.py`, `backend/schemas/`, `test/test_connected_*.py`, `tools/test_connected.py`, prior reports `WP_CONNECTED_12A_UX_WORKFLOW_AUDIT.md`, `WP_CONNECTED_12B_IMPLEMENTATION_REPORT.md`, `WP_CONNECTED_12B_COMMIT_REPORT.md`.

**Git state at audit:** HEAD `b9e4199`; 538 porcelain entries (all parallel WIP preserved, untouched); no staging, commits, pushes, tags, resets or deploys performed.
