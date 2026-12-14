# WP-Connected-12A — Connected UX, Product Experience & Workflow Audit

**Type:** audit only — no implementation. **Date:** 2026-07-24 · **Branch:** `main` @ `a77191a`

## 1. Executive summary

Connected is a **well-architected but strategically misplaced** product. Technically it is solid: clean facade boundaries, authenticated re-fetch on every deep link, SSE + polling fallback, toast policy, lifecycle cleanup, and honest empty/error states. But as a *product* it currently **duplicates five mature standalone apps with a fraction of their functionality** — and loses.

The single most important finding: MarwanaOS already ships a full-featured **Chat** window (1 562 lines: groups, search, typing, presence, reply/edit/delete, conversation prefs) and a full **Workspaces** window (912 lines: create, members, projects, resources, activity, settings). Connected re-implements thin slices of both and is presented to teachers as the "unified collaboration environment" while the capable versions remain separate launcher icons. A teacher who opens Connected finds *less* than the apps it claims to unify.

**Central answer:** for Connected to become the environment teachers prefer, it must either **absorb the full capability of the standalone collaboration apps** (port chat/workspace features into the Connected shell) or those apps must **deep-link into Connected** so there is exactly one collaboration surface. Today there are two — and the weaker one wears the flagship name.

## 2. Implementation baseline

- HEAD `a77191a` (local-only commits `dbeab6f`, `a77191a` on top of `7eedca7`); 536 uncommitted WIP entries preserved.
- Connected shell: `ui/connected_window.py` (1 104 lines working tree; committed version lacks the uncommitted `tr()` i18n sweep and beta_gate).
- Sibling apps audited for comparison: `ui/chat_window.py` (1 562), `ui/workspaces_window.py` (912), `ui/share_window.py` (674), `ui/notifications_window.py` (610), `ui/invitations_window.py` (512).
- Facade layer `core/connected/` exposes far more than the UI uses (see §8).
- Prior audits: WP-Connected-10 (technical), 11A (SSE/i18n), 11B (toasts/deep links) — this audit covers UX/product dimension.

## 3. Audit methodology

Full read of `connected_window.py`, `notifications_window.py`, `invitations_window.py` (structure), capability inventory of `chat_window.py`/`workspaces_window.py` via targeted greps, facade API surface enumeration, app-registry topology, i18n key audit, and the existing automated suites. **No GUI session was driven and no screenshots captured** — findings are code-evidence based; live second-account workflows remain unverified (see §14).

## 4. Screen-by-screen findings

### 4.1 Overview tab
- Quick actions (New chat, Invitations) — good.
- "Recente gesprekken" — clickable, shows `•n` unread — good but only 6 items, no timestamp, no preview of last message.
- "Recent gedeeld" — document names are **plain labels, not clickable** — dead end; user must hunt the doc elsewhere.
- "Teams" — clicking a workspace only switches to the Teams tab; does not open that workspace.
- Card titles are hardcoded Dutch in the committed build ("Recente gesprekken", "Recent gedeeld", "Teams", "Geen gesprekken yet…").

### 4.2 Conversations tab
- Sidebar: colleague search (Return-key only, no button), results max 8, conversation list.
- **No own/other message distinction** — every message renders as an identical left-aligned card with sender name; in a group chat you cannot tell your messages from others'.
- **Unread badges go stale**: `_on_chat_event` refreshes only the nav-tab counter (`_refresh_badges` → conversations call used solely for the `•n` label); `_convs`/list items are not updated until a full `_refresh_all`.
- Message history capped at last 80, no "load earlier" despite `chat_service.messages(before=…)` support.
- No empty state in the conversation list itself.
- Composer: text + 📎 share + Send. No typing indicator, no presence, no emoji/reactions, no reply/edit/delete — all available in `chat_service` and already implemented in `chat_window.py`.
- New conversation = free-text username prompt; the colleague search sitting directly above is not offered as a picker.
- Share flow: pick from **own published documents only**; sends `share_ref` metadata + caption "Gedeeld: {title}". Cannot attach a file directly, cannot share a document received from someone else, cannot pick a permission at send time.
- Doc card: Open → download→(maybe) Whiteboard; Download → always saves `.json` into `~/Documents/MarwanaOS Gedeeld`. Non-native formats end with "import manually" — honest but clunky.

### 4.3 Teams tab
- Lists workspaces as cards with description, "Members & resources" and "Open team chat".
- **"Members & resources" shows a `messagebox.showinfo` with counts only** — members/resources are fetched then thrown away.
- **"Open team chat" does not open a chat** — it switches to the Conversations tab and sets a status message telling the user to find the team conversation manually. The workspace↔conversation link exists in data (`CHAT_LINKED`) but not in UX.
- **No workspace creation, invitation, project, resource, activity or settings UI** — all exist in `workspace_service` and in `workspaces_window.py`.

### 4.4 Activity tab
- Read-only notification list grouped by category, newest first, unread bold+dot. **No click, no mark-read/unread/archive, no deep link, no preferences, no badge on the tab.** It is a strictly worse duplicate of the standalone Notifications window — and the 11B deep links only exist there.
- SSE ping refreshes this panel (11A) — good — but items are labels, not actions.

### 4.5 Header / account
- Org selector (self-declared, persisted via `directory_service.set_organization`) — fine, but colleague search is **blocked until org is set** with only a status-line hint; first-run teachers may not discover it.
- Logout works; auth gate reused — good.

### 4.6 Standalone siblings (context)
- `chat_window.py`: conversation+message search, pin/mute/archive/unread, leave/info, reply/edit/delete, typing indicators, presence, group conversations, blocks/reports.
- `workspaces_window.py`: create/archive/delete/transfer, members+roles, invitations, projects, resources, activity feed, settings tabs.
- `notifications_window.py`: filters, search, archived view, preferences, deep links (11B), SSE+poll.
- `invitations_window.py`: send/receive/accept/decline/revoke incl. document invitations — a **second document-sharing path** parallel to chat `share_ref`.

## 5. Mathematics-teacher workflow analysis

| Workflow | Today | Gap |
|---|---|---|
| Discuss a lesson with a colleague | ✅ DM via username or org colleague search | Needs org set first; no message actions/indicators |
| Share a Whiteboard lesson doc in chat | ⚠️ Multi-app dance: publish in Share → open Connected → 📎 → pick → send; recipient Open→download→(maybe) import | No "share this board" from Whiteboard; no permission choice at send; `.json` suffix; manual import for non-native |
| Subject-team workspace | ⚠️ Can view teams; **cannot create one from Connected**; team chat not reachable | Workspace management lives in separate app |
| Follow up on feedback | ⚠️ Notification→(Notifications app)→Open→conversation | Deep link works only via separate window; toast click dead-ends |
| Find a previously shared doc | ❌ Overview "Recent gedeeld" not clickable; no search in Connected | Share app has the real library |
| Group planning chat | ❌ No group creation UI in Connected (exists in Chat app + `chat_service.create_group`) | — |

**Verdict:** the *plumbing* for excellent teacher workflows exists end-to-end (facades, SSE, deep links, share refs, toasts). The *surface* is a demo-grade subset.

## 6. Visual & interaction findings

- Design tokens consistent (BG/PANEL/CARD/BORDER/ACCENT), calm dark theme, restrained — matches Elegant Floating Glass direction.
- Sidebar tabs are plain text buttons, no icons/unread badges except conversations `•n`; Activity has no badge despite being notification-driven.
- Card/label hierarchy is clean but several interactive-looking elements are inert (overview docs, team names).
- Mixed languages on one screen: tab labels + card titles Dutch-hardcoded while buttons use `tr()` — jarring in EN locale.
- Dialogs (`_share_doc_dialog`, `_select_org_dialog`, `_new_conversation_dialog`) are raw CTkToplevels — inconsistent with `ui.dialogs.open_dialog` used elsewhere (uncommitted WIP already migrates notifications prefs to it).
- Emoji glyphs (📎 📄 👤 ⬡ 🏫 ●) carry meaning without labels — icon-only 📎 attach button has no tooltip/accessible name.

## 7. Accessibility findings

- `ui/a11y.py` exists (app-level accessible names + icon tips) but **Connected uses none of it**.
- CustomTkinter is canvas-drawn: no native UIA names, no focus ring guarantees, tab order is pack-order. Documented platform limitation — Connected does not even apply the app-level naming layer.
- Icon-only controls (📎) lack tooltips; status messages are visual-only (no aria-live equivalent).
- **Not compliant; not claimed compliant.** Recommend adopting `accessible_name`/`icon_tip` on Connected controls as a cheap first step.

## 8. Technical & UX boundary audit

- **Facade boundary: excellent.** UI calls services only; no raw HTTP in `connected_window.py`. `navigation.py` re-fetches destinations — authorization never bypassed.
- **Unused capability (the core technical finding):** `chat_service` exposes `create_group`, `rename`, `leave`, `close`, `member_add/remove/role`, `transfer`, `edit`, `delete`, `react`, `typing`, `presence`, `search`, `blocks`, `reports`, `prefs`, `mark_read/unread`; `workspace_service` exposes `create/update/archive/restore/delete/transfer/leave/member_role/member_remove/invite/invite_revoke/project_*/resource_*/activity`. Connected uses ~15% of the chat surface and ~10% of the workspace surface — all already implemented and tested in the standalone windows.
- Lifecycle: SSE subscriptions cleaned on destroy, `_closed` guards post-destroy callbacks, `pending_nav` consumed once — solid.
- `_bg` thread-per-call is fine at this scale; no cancellation but daemon threads die with process.
- Error classification honest (`res.ok`/`offline`/`message` → status line); but status line is single-slot — concurrent failures overwrite each other.
- i18n: committed build has hardcoded Dutch throughout; the `tr()` sweep is **uncommitted WIP** — release builds would regress.

## 9. Prioritized findings register

| ID | Area | Finding | Severity | Evidence | Recommendation | Complexity | Owner decision? |
|---|---|---|---|---|---|---|---|
| F1 | Product | Two parallel collaboration surfaces; Connected is the weaker one | **High** | app_registry L66-71; chat_window 1562 ln vs connected chat ~400 ln | Decide canonical surface; port or deep-link | L | **YES — strategic** |
| F2 | Activity | Read-only dead-end; no actions/deep-link/badge | High | connected_window L886-942 | Embed notification-center actions or deep-link into Notifications window | M | No |
| F3 | Teams | "Open team chat" opens nothing; members view is a count-only messagebox | High | L858-876 | Resolve workspace→conversation id and `_open_conv` it; render members list | S-M | No |
| F4 | Chat | No own/other bubble distinction | High | `_render_message` L615-636 | Right-align own messages (session user id) | S | No |
| F5 | Chat | Stale unread in conversation list on SSE | Medium | `_on_chat_event`/`_refresh_badges` L276-284,371-384 | Update `_convs` + re-render list on event | S | No |
| F6 | Chat | No group chats, message actions, typing, presence, search despite facade support | Medium | facade API list §8 | Port subset from chat_window (WP-sized) | L | Depends on F1 |
| F7 | Chat | New-chat requires memorized username; colleague search not integrated | Medium | `_new_conversation_dialog` L804-817 | Picker fed by `directory_service.colleagues` | S | No |
| F8 | Share | Docs not attachable from Whiteboard directly; own-docs-only picker; `.json` suffix; manual import fallback | Medium | `_share_doc_dialog`, `_download_doc` L706-734 | Share-intent entry point; preserve filename/ext; format roadmap | M | Partially |
| F9 | Overview | Docs/teams cards inert or tab-only | Medium | L437-466 | Make docs open share flow; teams open `_show_ws` panel | S | No |
| F10 | i18n | ~30+ hardcoded Dutch strings; TAB_LABELS always Dutch; tr() sweep uncommitted | Medium | connected_window throughout | Finish+commit i18n sweep; key TAB_LABELS | S | No |
| F11 | Notifications | Toast clicks can't deep-link (packaging) — documented | Low | toast.py docstring | Package identity / AUMID shortcut at install time | M | Yes (packaging) |
| F12 | Discovery | Colleague search gated on manual org entry | Low | `_search_colleagues` L1030-1034 | Inline org prompt or profile-based org | S | No |
| F13 | A11y | No accessible names/tooltips; icon-only attach | Low | a11y.py unused in Connected | Adopt a11y helpers | S | No |
| F14 | Chat | No pagination (last 80), no conv-list empty state | Low | `_render_messages` L608 | "Load earlier" + empty label | S | No |
| F15 | Notifications | Preferences only in separate window | Info | notifications_window._open_prefs | Link from Activity tab | S | No |
| F16 | Sharing | Dual share paths (chat share_ref vs Invitations doc invites) may confuse | Info | invitations_window create tab | Document intended roles; possibly unify entry points | S | Yes |

*Verified defects:* F3 (button literally does not do what it says), F4, F5, F9.
*Subjective/design:* F1 framing, F13, card density.

## 10. Proposed work-package roadmap

1. **WP-Connected-12B — Canonical-surface decision + Activity tab upgrade** *(recommended next)*
   - Scope: owner decision on F1; make Activity tab actionable (click→detail, mark read/unread, Open deep-link reusing `navigation.activate_connected`, unread badge); fix F3 (`_open_ws_chat` resolves real conv id); F5 stale-unread fix.
   - Benefit: notifications become first-class inside Connected; Teams tab stops lying.
   - Components: `ui/connected_window.py`, maybe reuse `ui/notifications_window` controller; `core/connected/navigation.py`.
   - Acceptance: every activity item clickable with working deep link; team chat button opens the actual conversation; unread badges live-update.
   - Tests: extend `test_connected_navigation.py` + shell tests; manual checklist.
   - Risk: Low-Medium. Owner decision needed for F1 direction only — 12B can proceed on the "Connected is canonical" assumption since that's the stated product direction.
2. **WP-Connected-12C — Conversation experience pass**: own/other bubbles (F4), timestamps grouping, empty states, pagination (F14), colleague-picker new-chat (F7), live unread (done in 12B).
3. **WP-Connected-12D — Teams tab depth**: workspace detail panel (members/resources/activity) replacing messagebox; create/invite entry points or explicit "open in Workspaces" deep link; resolve F16 sharing-path documentation.
4. **WP-Connected-12E — Capability parity decision**: port group chats + message actions + typing/presence from `chat_window.py` into Connected, or formally retire standalone Chat/Workspaces apps and redirect their registry entries into Connected tabs. **Requires owner decision.**
5. **WP-Connected-12F — Math-teacher workflow**: "Share to conversation" intent from Whiteboard/Share; permission choice at share time; filename-preserving download; document the intended share paths.
6. **WP-Connected-12G — Polish**: finish+commit i18n sweep (F10), a11y naming (F13), dialog migration to `open_dialog`, toast-click packaging investigation (F11).

## 11. Recommended next step

**WP-Connected-12B** — smallest package with the highest product impact: it makes the Activity tab real, fixes the broken team-chat button, and live-updates unread state, all inside files already touched by 11A/11B. It also forces the F1 canonical-surface conversation early, before more capability is duplicated.

## 12. Files inspected

`ui/connected_window.py` (full), `ui/notifications_window.py` (full), `ui/invitations_window.py` (structure), `ui/chat_window.py` + `ui/workspaces_window.py` + `ui/share_window.py` (capability greps), `core/app_registry.py`, `core/connected/{chat,workspaces,share,directory,notifications,navigation,toast}.py` (API surfaces), `ui/a11y.py`, `ui/auth_gate.py` (referenced), `locales/{en,nl}.json` (key audit), `backend` notification/share services (prior WPs).

## 13. Tests executed

- `test_connected_shell.py` + `test_connected_navigation.py` + `test_connected_notif_sse.py`: **46/46 pass**
- `tools/test_connected.py`: **72/72 pass**
- Backend suite unchanged since WP-11B verification (120/120 notifications/share/workspaces/chat) — not re-run; no backend changes since.

## 14. Verification limitations

- **No live GUI session**: app not launched; all findings are code-evidence based. Visual assessment is from source (tokens, layout calls), not pixels.
- **No second account**: cross-user workflows (actual message delivery, share permission UX, workspace invite flow) verified only via code+tests, not live.
- Committed vs working tree differ (uncommitted `tr()` sweep, beta_gate, open_dialog migration) — audit describes the working tree; committed build is *worse* on i18n (F10).
- Screenshot capture not performed — recommend a follow-up visual pass if desired.

## 15. Git status & WIP preservation

- HEAD `a77191a`; `origin/main` = `7eedca7` (the two 11B commits remain local-only, unpushed — as authorized).
- 536 porcelain entries before report creation; **only file added by this audit: this report.** No code, config, locale or WIP file modified. No commits, pushes, tags, releases or deploys.
