# Connected — Integrated UX Blueprint

**Date:** 2026-12-04 · **Type:** product/UX blueprint (geen
implementatie, geen scope-wijziging)
**Visie:** *Elegant Floating Glass — Professional Collaboration
Edition.* Connected is **één** collaboratie-omgeving, geen vijf apps.
**Gerelateerd:** `CONNECTED_UX_CURRENT_STATE_AUDIT.md`.
**Let op:** dit document wijzigt `V1_SCOPE.md` NIET; inclusie van
nieuwe Connected-werkstromen vereist aparte owner-besluiten.

---

## 1. Product vision

> *"One professional collaboration environment where teachers
> communicate, share educational resources and work together
> without switching between disconnected applications."*

Connected is de plek waar een docententeam werkt: gesprekken,
teams, gedeelde lesmaterialen, activating, en — uniek —
wiskundige content die direct in Math Studio/Whiteboard opent.

Niet: WhatsApp-kloon, Teams-kloon, of drie apps in een jasje.
Wel: de academische collaboratielaag bovenop wat MarwanaOS al is.

## 2. Target information architecture

```
┌──────────────────────────────────────────────────────────┐
│  Connected                                    [🔔] [⚙]  │
├────────────┬─────────────────────────────────────────────┤
│ OVERZICHT  │                                             │
│ Gesprekken │   CONTENT-PANE (context-afhankelijk)        │
│ Teams      │                                             │
│ Activiteit │   • overview: recente chats + resources     │
│            │   • conversatie: berichten + documents      │
│ [Zoeken…]  │   • team: leden + project + resources       │
│            │   • activiteit: unified feed               │
└────────────┴─────────────────────────────────────────────┘
```

Vier bestemmingen, geen vijf):

- **Overzicht** — landing: recente gesprekken, team-activiteit,
  belangrijke notificaties, recent gedeelde resources,
  "verder waar je gebleven was".
- **Gesprekken** — DM's, groepen, team-gesprekken; zoekbare
  history; documents inline.
- **Teams** — teaching teams, vaksecties, projecten; leden,
  rechten, team-gesprek, team-resources.
- **Activiteit** — unified feed: nieuwe berichten, gedeelde
  documenten, invites, team-updates, notificaties.

Share en Invitations **verdwijnen als primaire bestemmingen** —
hun functionaliteit gaat op in Gesprekken/Teams/Activiteit.
(De Share-*services* blijven volledig intact; dit is pure UX-
integratie.)

## 3. Unified navigation proposal

- Links: vier items + zoeken. Geen aparte Share/Invite-knoppen.
- Context-breadcrumb boven content: `Team Wiskunde › Project
  Toetsvoorbereiding › #.alg-raadsels`.
- Chat blijft de:dense interactielaag; documentcards leven in de
  gespreksstroom, niet in een aparte bibliotheek.
- "Open in app"-knoppen op documentcards: Whiteboard /
  Math Studio / bestandsviewer — opent het eigen MarwanaOS-venster
  met dat document (diep-link contract, zie §9).

## 4. Kern-workflows

### 4.1 Document delen in een gesprek (vóór → na)

**Vóór (5+ stappen, 2 apps):** Share openen → doc publiceer/link →
gebruiker LinkedIn→ Share →"Shared with me" → downloaden →
importeren in Whiteboard.

**Na (2 stappen, 1 app):** in Gesprek → paperclip/"Deel
materiaal" → kies Math Studio-doc of Whiteboard-les → er verschijnt
een documentcard in de stream → teammate klikt **Open in
Whiteboard** → document opent direct in de app (of download als
fallback).

Backend: geen nieuw Share-protocol — hergebruik
`share_service.create_document` + direct share naar
conversation-leden, vastgelegd als `share_ref` in
`ChatMessage.metadata_json` (bestaande seam). Permission-model
viewer/editor blijft gelden; SHARE-doc blijft de bron van waarheid
(versies/edit-history blijven server-side).

### 4.2 Document terugvinden

- In gespreksstroom: scroll of zoek `type:document` / titel.
- In Team: tab Resources toont alle door het team gedeelde docs
  (query op share-shares/workspace-resources — bestaande data).
- In Overzicht: "Recent gedeeld"-rail.

### 4.3 Team aanmaken/joinen

- "Nieuw team" vanuit Gesprekken of Teams → naam + vaksectie +
  leden kiezen → automatisch team-gesprek (CHAT_LINKED —
bestaande koppeling) + optionele project/resources.
- Uitnodiging integreren: pending invites verschijnen in
Overzicht/Activiteit, niet als aparte app.

### 4.4 Activiteit

Unified feed uit bestaande bronnen: `DocumentEventType` (share-
events), chat events (nieuwe berichten in teams), workspace
activity, invitation events, notifications (MESSAGE-categorie
die toch al bestaat). Filter per team/type; "mark all read".

## 5. Team collaboration model

- **Team** = workspace (bestaand) + bijbehorend CHAT_LINKED-
  gesprek + resources (share-docs/links).
- Rollen: bestaand workspace-lidmaatschap + chat-rollen;
  doc-rechten via bestaande share-permissions (viewer/editor).
- Projecten blijven optioneel (bestaande projects-tab); géén
  projectmanagement-systeem toevoegen.
- Wiskunde-sectie: team kanvaklabel"Wiskunde"/leeftijdsgroep
  krijgen — metadata, geen nieuwe auth-laag.

## 6. Mathematics-teacher differentiators

| # | Ervaring | Probleem | Bouwt op | Nieuw? | Waarde |
|---|---|---|---|---|---|
| M1 | **Les/Lesplan direct in chat** — deel een Whiteboard-les of Math Studio-document als card; teammate opent in de echte app | Docenten exporteren/importeren bestanden handmatig | Share docs (whiteboard-type), chat metadata_json | Klein: msg_type/metadata + open-in-app | Hoog — dé schoolworkflow |
| M2 | **"Bespreek deze opgave"** — vanaf Math Studio "Deel naar Connected": maak/selecteer gesprek, documentcard met context (opgave-titel) | Los context-verlies bij Switching | M1 + existing Math Studio docs | Klein | Hoog |
| M3 | **Team-wiskunde-hub** — sectie-team met gedeelde lesmap, toetsvoorbereiding-project, vak-specifieke chat | Versnipperde WhatsApp/mail/discusiegroepen | Workspaces+CHAT_LINKED+Share | Klein (config) | Hoog |
| M4 | **Opgavenbibliotheek per team** — resources-tab toont alle gedeelde wiskunde-docs met preview (formule-render via math_render) | Documenten zijn anonieme bestandsnamen | Share + math_render.py | Middel (preview) | Middel-hoog |
| M5 | **Whiteboard-samenwerking (toekomstig)** — gedeeld whiteboard-document in team met commenting | Live co-editing bestaat niet | Share whiteboard-doc + versions | **Groot — P3, aparte autorisatie** | Visionair |
| M6 | **Math Studio ↔ chat-terugkoppeling** — "open in Math Studio" opent doc met chat-contextbalk | Contextbreuk | M1 | Klein | Middel |

**Eerlijke scheiding:** M1–M4, M6 zijn met bestaande componenten +
kleine integratie realiseerbaar. M5 (live multi-user whiteboard)
bestaat NIET en vereist eigen WP + owner-autorisatie.

## 7. Visual design principles (Professional Collaboration Edition)

- **Kalm & premium:** hoge whitespace, één accentkleur (subtiel
  blauw), geen overdaad aan gradients/cards.
- **Duidelijke hiërarchie:** gesprekslijst (links) → content
  (midden) → contextpaneel (rechts, optioneel) — niet drie
  volwaardige apps naast elkaar.
- **Documentcards** in de stream: thumbnail/icoon + titel + type +
  "Open in …"-actie; geen generieke bestandsrijen.
- **Typografie:** bestaande design-tokens; Nederlandstalig eerst,
  i18n via bestaande `tr()`-patronen.
- **Staten:** hover/active/disabled consistent met app; ongelezen-
  badges subtiel.
- **Responsive:** minimum vensterbreedte ~1100px; smallere layouts
  stapelen contextpaneel onder content.

## 8. Concrete user journeys

**J1 — "Deel mijn les over kwadraten"**
Docent staat in team-gesprek "Wiskunde 3" → paperclip → "Math
Studio" → kiest document "Kwadraten_V4" → card verschijnt →
collega klikt **Open in Math Studio** → document opent, chat blijft
op de achtergrond → antwoord in dezelfde thread.

**J2 — "Wat is ernieuw in mijn sectie?"**
Ochtend: opent Connected → Overzicht toont: 3 ongelezen team-
berichten, 1 nieuwe gedeelde les, 1 pending invite → klikt
Activiteit → filter "Wiskunde" → ziet document-share met
preview.

**J3 — "Maak een toetsvoorbereiding-project"**
Teams → Nieuw team → "Wiskunde Team" → nodig 4 Kollegen uit →
project "Toets HAVO-3" → resources-tab: upload/toevoeg les +
opgavenbibliotheek → team-gesprek automatisch aangemaakt.

## 9. Bestaand vs. voorgesteld

**Bestaand (hergebruiken ongewijzigd):** chat-protocol + UI-patronen
(`_post`/`_bg`/event-stream), share documents/versies/links/
permissions/events, workspace+CHAT_LINKED+membership-sync,
notifications+prefs, invitations, auth-gate, i18n, design-tokens.

**Voorgesteld (nieuw, vereist autorisatie):**
- `ui/connected_window.py` — unified shell met 4 tabs
  (Overzicht/Gesprekken/Teams/Activiteit) die de bestaande
  `_Controller`-vensters als panelen embedt of vervangt.
- `share_ref` in `ChatMessage.metadata_json` + optioneel
  msg_type `document` (backward-compatible).
- "Deel in gesprek"-actie in share_window/chat + "Open in
  Whiteboard/Math Studio"-deep-link (app-launch contract).
- `SUPPORTED_TYPES` uitbreiden naar math_studio e.a.
  (scope-beslissing).
- Unified activity-feed aggregator (backend read-model of
  client-side merge van bestaande events).
- Optionele document-preview (math_render) in resource-lijsten.

**Expliciet NIET voorgesteld:** live multi-user whiteboard-editing,
nieuwe projectmanagement-suite, Slack/Teams-feature-pariteit,
productiebackend-afhankelijkheid.

## 10. Prioritized roadmap

### Priority 1 — Essential UX foundation
1. Unified Connected-shell (4 tabs) met Overzicht-landing.
2. Gesprek-documentcards via `metadata_json.share_ref` +
   permission-aware rendering.
3. "Deel in gesprek"-flow (share→conversation, 2 stappen).
4. "Open in app"-deep-link voor whiteboard-docs.
5. Activiteit-feed v1 (chat+share+invite events).
6. Visuele consistentie-pas (design tokens, dichte hiërarchie).

### Priority 2 — Educational differentiation
7. Math Studio-doc-type in Share (`SUPPORTED_TYPES` +
   validate_content) + open-in-Math-Studio.
8. "Deel naar Connected" vanuit Math Studio/Whiteboard.
9. Team-resources-weergave met document-preview.
10. Math-context in documentcards (opgave-titel/niveau via
    metadata).

### Priority 3 — Future collaboration
11. Whiteboard live co-editing (eigen WP, owners-autorisatie).
12. Geavanceerde team-rollups, read-tracking, externe integraties.
13. Productie-backend-aansluiting (buiten V1_SCOPE).

## 11. Risks & dependencies

- **Scope:** Connected is V1_SCOPE-verplicht; P1 is grotendeels
  integratie van bestaandecomponenten — P2 vereist Share-
  doc_type-uitbreiding (kleine backend-wijziging) en P3 is
  expliciet uit scope.
- **Backward-compat:** metadata_json/deep-links mogen geen
  contractbreuk veroorzaken; bestaande Share-API's blijven.
- **Authz:** doc-permissions moeten in chat-context correct
  renderen (geen lek van docs aan niet-leden).
- **WIP-botsing:** lopende M6-6/chat-WIP en ui-UX-cluster hebben
  eigen Rhythm; shell-werk moet die respecteren (geen rewrite).
- **Testing:** nieuwe GUI-flows vereisen additions op
  `test_connected`/backend-tests; geen bestaande tests verzwakken.

## 12. Acceptance criteria

- Één Connected-venster met 4 duidelijke bestemmingen; Share en
  Invitations niet langer als primaire apps nodig voor
  kernflows.
- Document delen in een gesprek in ≤2 acties; open-in-app werkt
  voor whiteboard-docs.
- Activiteit toont chat+share+invite-events unified.
- Bestaande chat/share/workspace/notification-tests blijven
  groen; nieuwe integratie heeft eigen tests.
- Visueel: calm professional glass; geen overdaad; NL-first.

## 13. Recommendation — next work package

**WP-Connected-1: Unified Connected Shell (P1-fase 1–3).** Bouw
`ui/connected_window.py` als wrapper die de vier bestaande
`_Controller`-vensters in tabs embedt + Overzicht-landing +
Activiteit-feed v1, mét `share_ref`-documentcards in chat.
Deliverable: werkend prototype op dev-backend + testuitbreidingen.
Geen P2-doc-type-uitbreiding en geen P3 in deze WP.
