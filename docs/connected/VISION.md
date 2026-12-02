# MarwanaOS Connected — Vision

Status: **Design phase — no implementation authorized yet**
Date: 2026-11-28
Scope: Owner Control Center 2.0, MarwanaOS Accounts, User Management,
Notifications Platform, MarwanaOS Chat, Invitations, Collaboration,
MarwanaOS Share.

---

## 1. Product direction

MarwanaOS is today a **local-first desktop environment** for mathematics
teachers: a CustomTkinter/Python shell (Windows 11 x64, ARM64-capable build)
with a suite of local apps — Whiteboard, Notes, Math Studio, Lesson Planner,
Teaching Library, Classroom tools, MarwanAI (local Ollama), and a local
AI chat. All user data lives under `%LOCALAPPDATA%\MarwanaOS`.

**MarwanaOS Connected** turns MarwanaOS into a connected platform: the layer
that links *users*, *documents*, *conversations* and *collaboration spaces*
while keeping the desktop environment fully usable offline.

MarwanaOS must not become "just another cloud app". The desktop remains the
primary, sovereign environment; connectivity adds accounts, sharing,
notifications, chat and workspaces on top.

## 2. Design principles

1. **Local-first, connected-optional.** Every local app keeps working with
   no network. Connected features degrade gracefully (queue, read-only,
   offline banners) and never block local work.
2. **One ecosystem, clear boundaries.** Local owner identity ≠ user accounts ≠
   workspace roles. No implicit privilege escalation anywhere.
3. **Privacy by design.** Private conversations, documents and profile data
   are never readable by the Owner or other users. Administrative visibility
   is limited to metadata needed for moderation and security — and every such
   access is itself audited.
4. **Reuse before rebuild.** Existing services (notification service, owner
   auth, updater, atomic storage, event bus, design system) are extended,
   not duplicated.
5. **Modular backend.** No database or network logic scattered through the
   desktop app. All remote access goes through a dedicated client layer with
   explicit API contracts.
6. **Verifiable integrity.** The existing Ed25519 manifest signing and
   SHA-256 asset verification model is extended to Connected payloads.

## 3. Capability map

| # | Capability | Summary |
|---|-----------|---------|
| 1 | Owner Control Center 2.0 | Dashboard, Security Center, Activity & Audit, Broadcast Center 2.0, Update Manager |
| 2 | MarwanaOS Accounts | Registration, login, profile, password recovery, account deletion |
| 3 | User Management | Owner-side account administration with full audit |
| 4 | Notifications Platform | Targeted notifications with per-user preferences and delivery |
| 5 | MarwanaOS Chat | Private/group/project conversations between users |
| 6 | Invitations | Account, group, project, workspace and share invitations with expiry/revocation |
| 7 | MarwanaOS Collaboration | Workspaces with roles (Owner/Admin/Editor/Viewer) and scoped rights |
| 8 | MarwanaOS Share | Share `.mwb`, notes, lesson materials, documents via accounts and secure links |
| 9 | Connected apps | Future MarwanaOS apps that consume the platform APIs |

## 4. Relationship to existing vision docs

`docs/product_vision/` already defines "Total Privacy & Offline-First
Sovereignty" and schedules "MarwanaOS Share — Local P2P Exchange" (mDNS/LAN,
E2E transfer) as Phase 6. MarwanaOS Connected **supersedes the transport
assumption** (server-mediated instead of pure P2P) but keeps the
privacy/offline principles. The `marwana://` URI scheme and the
`AppContract`/event-bus decoupling remain valid and are reused.

The earlier P2P/LAN idea is preserved as an optional *local-network* mode
(see `RISKS_AND_DECISIONS.md` D-4), not as the primary architecture.

## 5. What "connected" means concretely

- A user installs MarwanaOS, creates or signs into a MarwanaOS Account.
- The account unlocks: targeted notifications, chat, invitations, workspace
  membership, shared documents.
- The Owner (existing local owner identity, plus an optional platform-level
  owner role) manages users, broadcasts, updates and security from the
  Owner Control Center.
- Documents created locally can be published to a workspace or shared via
  link; shared whiteboards/notes open in the existing apps or a web viewer.
- Everything keeps working when the backend is unreachable.

## 6. Non-goals (this phase)

- No public account registration rollout before the backend is approved.
- No mobile apps in the first implementation phases.
- No monetization, no third-party identity providers (decision deferred —
  see `RISKS_AND_DECISIONS.md`).
- No end-to-end encryption claim beyond what TLS + server-side access
  controls provide, unless a later decision adds it.
