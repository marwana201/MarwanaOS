# Connected — Huidige Staat Audit (Current-State Audit)

**Date:** 2026-12-04 · **Type:** read-only implementatie-audit
**Scope:** MarwanaOS Connected — Chat, Share, Workspaces,
Notifications, Invitations (desktop UI + backend API).
**Gerelateerd:** `CONNECTED_INTEGRATED_UX_BLUEPRINT.md` (doelbeeld).

---

## 1. Productoppervlakte

Connected is anno nu **vijf aparte applicaties** in de App Registry
(`core/app_registry.py:59-63`), alle `requires_authentication=True`:

| App | Venster | Kerntaak |
|---|---|---|
| Chat | `ui/chat_window.py` (1563 regels) | DM's, groepen, team-gesprekken |
| MarwanaOS Share | `ui/share_window.py` (671 regels) | Documenten, publieke links, directe shares |
| Workspaces | `ui/workspaces_window.py` (912 regels) | Teams, projecten, resources, activity |
| Notifications | `ui/notifications_window.py` (554 regels) | Inbox, filters, read/unread |
| Invitations | `ui/invitations_window.py` (509 regels) |Uitnodigingen sturen/beantwoorden |

plus MarwanaOS Account (auth) en Owner-Console-varianten
(`ui/owner_{chat,share,workspaces,invitations,notifications}.py`)
voor het owner-deel van dezelfde backend.

**Bevinding:** de WP-beschrijving "three separate applications" is in
feite **vijf** — plus de MarwanAI-chat (`apps/marwana_chat.py` +
`apps/marwana_chat_parts/`, 979+ regels) als zesde,
**verwante maar gescheiden** chat-ervaring (AI-assistent, geen
Connected-messaging). Dit is de kern van het UX-probleem.

## 2. Bestaande functionaliteit (wat er wél is)

### Chat (`backend/api/v1/chat.py`, `services/chat_service.py`,
`models/chat.py`)

Rijk en compleet: direct + group conversations, members/roles/
ownership-transfer,bericht bewerken/verwijderen, replies,
reactions, zoeken (`/search`), presence, typing-indicators,
read/unread, mute/notify-voorkeuren, blocks, idempotente
client_keys, SSE events-stream (`/events`), AI-mention in de UI
(`_ask_ai`), conversation-preferences.

- `MessageType`: **alleen `text` en `system`** — géén
  attachment/document/share-type.
- `ChatMessage.metadata_json` bestaat als extensie-seam maar wordt
  door de UI niet voor documentverwijzingen gebruikt.
- **Geen enkele share/attach/document-flow in `ui/chat_window.py`** —
  grep op share/attach/file/document: nul functionele hits.

### Share (`backend/api/v1/share.py`, `services/share_service.py`,
`models/share.py`, `ui/share_window.py`)

Document-centric delingssysteem: documents CRUD, content
GET/PUT met versies (`current_version`, `DocumentVersion`,
`/versions`, `/events`), direct shares met `viewer`/`editor`
permissions, revoked state, public invite links met eigen
permissions, "shared with me"-overzicht.

- **`SUPPORTED_TYPES = {whiteboard: "MarwanaOS Whiteboard"}`** —
  de ENIGE ondersteunde documenttype is Whiteboard. Math Studio-
  documenten, lessen, SVG's enz. **kunnen niet** via Share.
- `validate_content` eist `format == "MarwanaOS Whiteboard"`.
- UI:`_download_shared` schrijft content weg naar disk —
  **er is géén "Open in Whiteboard/app"-actie**; de doc blijft een
  los bestand.

### Workspaces (`backend/api/v1/workspaces.py`,
`services/workspace_service.py`, `models/workspace.py`,
`ui/workspaces_window.py`)

Teams/projecten met members, roles, projects, resources,
activity-feed en **workspace-linked chat conversations**
(`ConversationLinkType.CHAT_LINKED`; membership-sync met chat-authz
is geïmplementeerd in `workspace_service`). Tabs:
overview/members/projects/resources/activity.

### Notifications (`models/notification.py`,
`services/notification_service.py`, `api/v1/notifications.py`,
`ui/notifications_window.py`)

Categorieën: system/security/account/announcement/update/
maintenance/general/**message**. Verplichte vs optionele
categorieën; chat-service honorereert mute/notify-voorkeuren bij
nieuwe berichten (`api/v1/chat.py:348-388`).

### Invitations (`api/v1/{invitations,public_invitations}.py`,
`services/invitation_service.py`, `ui/invitations_window.py`)

Versturen/beantwoorden van account- en share-gerelateerde
uitnodigingen; public token-flow bestaat.

## 3. Huidige UX-problemen (vastgesteld in code)

1. **Vijf gescheiden bestemmingen** — Chat, Share, Workspaces,
   Notifications, Invitations zijn vijf registry-apps zonder
   gedeeld navigatie- of contextmodel. Er is **geen Overview**.
2. **Share is een silo** — documentdelen vereist: Share-app
   openen → doc selecteren/publiceren/link aanmaken → doc-id of
   link bij de gebruiker krijgen → gebruiker opent Share-app →
   downloadt → importeert in Whiteboard. **Geen conversatie-
   context, geen "deel in chat"-actie, geen open-in-app.**
3. **Chat kent geen resources** — een(doc)kan niet in een
   conversatie appearen; "resources" bestaan alleen als
   workspace-tab en als share-lijst.
4. **Geen conversatie↔share-koppeling** — `chat_conversations`
   heeft geen share/document-verwijzing; `SharedDocument` heeft
   geen conversation-id. De twee subsystems delen alleen
   auth/session.
5. **Workspace↔chat wél gekoppeld** (CHAT_LINKED) — dit is het
   enige bestaande precedent van integratie; toont dat de
   architectuur integratie toelaat.
6. **Document-open pad ontbreekt** — Share downloadt bytes; er is
   geen deep-link "open dit document in MarwanaOS Whiteboard" of
   Math Studio.
7. **Whiteboard-only documenttype** — de belofte "deel les/
   wiskunde-materiaal" dekt feitelijk alleen whiteboard-bestanden.
8. **MarwanAI-chat is een zesde chat** — `apps/marwana_chat.py`
   (AI-gesprekken met chat_display/formatting-delen) heeft niets
   te maken met Connected-messaging; docenten zien twee "chat"-
   iconen zonder duiding.
9. **Activity is versnipperd** — workspace-activiteit, share-events,
   chatberichten en notificaties leven in vierschermen; er is geen
   "wat is er nieuw"-aggregatie.

## 4. Herbruikbare functionaliteit (bewaard blijven)

- Volledige chat-protocol/API (conversations, members, messages,
  reactions, search, presence, typing, events, blocks, prefs).
- `ChatMessage.metadata_json` — kant-en-klare seam voor
  documentverwijzingen zonder schema-break (msg_type kan
  evt. uitgebreid worden, mits backward-compatible).
- Share documents/versies/links/shares/permissions/events —
  volledige server-side basis, alleen ontkoppeld van chat.
- Workspace↔chat linking + membership-sync — precedent voor
  "team-gesprek" in het verenigde model.
- Notification categories + mute-prefs — Activiteit kan daarop
  voortbouwen.
- `DocumentEventType`-events — geschikt voor Activity-feed.
- Owner-Console varianten — zelfde backend, geen extra werk.

## 5. Testdekking (bestaand)

- Backend: `backend/tests/test_{chat,share,workspaces,
  notifications,invitations,collaboration,concurrency,e2e_workflows,
  security,text_limits}.py`.
- Desktop/tools: `tools/test_{connected,chat_*,marwana_chat,
  notification_system,classroom_notifications_36,
  connected_resilience}.py`, `tools/connected_e2e/`.
- R50-3e: 338 backend + 72 desktop + 14 live-resilience PASS.
- **Onbrekend:** GUI-tests voor share↔chat integratie (bestaat
  niet), document-open-in-app flow, unified-navigation prototypes.

## 6. Bekende beperkingen

- Share: alleen `whiteboard`-docs; geen Math Studio/les-documenten.
- Geen attachments in chatberichten (text/system only).
- Geen "open in app"-actie; download is het enige output-pad.
- Geen overview/landing; elke app is een eigen venster.
- Geen live multi-user whiteboard (document sharing is
  version/gebaseerd, géén realtime co-editing).
- Live publicatie/production backend: buiten V1_SCOPE (X4/D3) —
  local-first dev-backend is de referentie.

## 7. Technische afhankelijkheden voor het doelbeeld

- Backend: optionele `share_ref` in `ChatMessage.metadata_json` of
  nieuw msg_type — **kleine, backward-compatible** uitbreiding;
  Share API's self ongewijzigd hergebruiken.
- `SUPPORTED_TYPES` uitbreiden (math_studio e.a.) vereist
  `validate_content`-aanpassing — expliciete scope-beslissing.
- "Open in app" vereist een app-launch/deep-link contract tussen
  Connected en Whiteboard/Math Studio — nieuw, klein surface.
- Unified shell kan als nieuwe `ui/connected_window.py` bovenop
  bestaande `_Controller`-patronen (zelfde `_post`/`_bg`/event-
  model) gebouwd worden; registraties blijven per-app
  (backward-compat) of er komt één "Connected"-app.
