# Connected — Forensic Progress Audit & Development Handover

**Datum:** 2026-12-03 · **Type:** read-only forensic audit · **Doel:** exacte ontwikkelingspositie vaststellen voor beta.6

---

## A. Current development position

| Gegeven | Waarde |
|---|---|
| Branch | `main` |
| HEAD | `6372ac0` — `chore(release): publish 1.0.0-beta.5 updater manifest` |
| Sync | `main` = `origin/main` (schoon) |
| Stash | **leeg** |
| Working tree | 111 status-entries: 17 modified tracked + ~94 untracked |
| Laatste Connected-commit | `aceafc2` product-baseline (2026-12-02) — Connected-code sindsdien **ongewijzigd** |
| Recente commits | release-pipeline: beta.4-prep → RC14-fix → beta.5-prep → merge → manifest-publish |

### Ongecommitte WIP (relevant)

- **`apps/math_studio.py` + `core/math_html.py` + `tools/test_math_html.py`** (+329/−16) — **nieuwe feature in ontwikkeling: "Fase 2.6C" MathVisualization via `gen_spec`** (function_graph, geometry_triangle, fraction_model, statistics_chart). Geen Connected-werk — math/AI-lijn.
- Screenshots `docs/phase_v/shots/*` (17 bestanden) — visuele acceptatie-artifacts.
- Untracked: `docs/release/ROUND_*.md` (R22–R48), `docs/roadmap/`, `backend/*.log`, `backend/marwanaos_dev.db*`, `tools/_*` ad-hoc scripts.

## B. Historical reconstruction

### Geverifieerde timeline (uit docs + git)

1. **Phases A–H (Connected-functies)** — accounts/auth → admin → notifications → share → invitations → chat → workspaces. Allemaal "PASSED WITH LIMITATIONS". Backend-tests groeiden 260→285.
2. **Phases I–V (post-H serie, andere nummering dan roadmap)** — I = realtime collaboration + MarwanAI-in-chat (migratie `0009_collaboration`), II = text-input coverage, III = reliability+widgets, IV = architecture, V = visual excellence (Elegant Floating Glass audit + packaged interactive verification).
3. **Phase V Closure** — "RELEASE READY WITH LIMITATIONS" met sub-rondes R9.8–R13.8.
4. **ROUND_11_5_RELEASE_AUDIT** (2026-12-01/02) — release-readiness audit; RC11 blocked op mutex; geen kritieke defecten.
5. **ACCOUNT_EXPERIENCE_2** (2026-12-01) — startup session-restore, gepersonaliseerde greeting, unified account status.
6. **Release-pipeline** (2026-12-02/03) — product-baseline `aceafc2`, beta.4-publicatie, RC14/RC15, **beta.5 publiek released** (R46).
7. **Heden** — Round 49-audit + deze forensic audit; **enige actieve dev-WIP = Fase 2.6C math-visualization** (uncommitted).

### Antwoord op checkpoint-vragen

- **Laatste volledig afgeronde taak:** Phase V Closure + ACCOUNT_EXPERIENCE_2 (pre-release); daarna beta.5-releasecyclus (R34–R48) — **CLOSED WITH WARNINGS**.
- **Laatst gedeeltelijke taak:** **Fase 2.6C MathVisualization** — code + tests aanwezig, **uncommitted**, validatiestatus onbekend (tests niet gedraaid in deze ronde).
- **Wachtte op goedkeuring:** Phase H was dat op het oude checkpoint — **sindsdien voltooid** (§C). Roadmap-fase I (Whiteboard/Notes-integratie) en J (web surface) **niet gestart**.
- **Tussen checkpoint en nu:** Phases H, I–V, V-closure, ROUND_11_5, Account Experience 2, volledige beta.4/beta.5-releasecyclus. Checkpoint-informatie is **achterhaald**.

## C. Completed functionality (geverifieerd)

Backend API routers (20): auth, chat, collaboration, invitations, notifications, share, workspaces, admin_{accounts,auth,chat,collab,invitations,notifications,share,workspaces}, dev, health, public_{invitations,share}.
Services: auth, admin_auth/accounts, chat(+messages/events), collab(+events/ops/state), email, invitation, notification, workspace (+admin), share, session.
Migrations: `0001`–`0009_collaboration` (head). Models: user, account_profile, notification, share, invitation, chat (7 tabellen), workspace (5 tabellen), collaboration.
Client: `core/connected/` 21 modules + `ui/` windows (chat, workspaces, share, invitations, notifications, owner_*).
Docs: ~60 bestanden in `docs/connected/` incl. alle fase-rapporten, security-reviews, architecture, roadmap.

**Getest deze ronde (verse runs):**
- `pytest backend/tests` → **318 passed** (0 fail; 2 deprecation-warnings) — was 285 bij Phase H; gegroeid via I–V + account-work.
- `tools/test_connected.py` → **66/66 OK** — was 53 bij Phase G.

## D. Outstanding work

### Fase G bevindingen — herverifieerd tegen code

| Bevinding (checkpoint) | Huidige status | Evidence |
|---|---|---|
| SSE single-process | **ONVERANDERD — documented limitation** | `chat_events.py:21` docstring: registry per-process; polling blijft fallback |
| Presence grof/in-memory | **ONVERANDERD — by design** | `chat_events.py:43` `_presence` dict, ephemeral, bounded (50k), nooit gepersistreed |
| Mention parsing missing | **ONVERANDERD** | alleen `@AI`-mention in `chat_window.py`; geen user-@mentions in chat_service/API |
| Group invitations vs Phase F | **Gedeeltelijk** — workspace-invites geïntegreerd (Phase H), maar `GROUP = "group"` staat **gecommentarieerd** in `invitation.py:34` | group-type niet ondersteund |
| Environmentele regressiefailure | **Niet herhaald** — `tools/run_tests.py` niet gedraaid; backend+connected suites groen | |
| GUI-scenario's alleen import-verified | **Onveranderd** — read-only ronde, geen GUI-smoke | |

### Overige openstaande items

- **Roadmap Phase I** (Whiteboard/Notes publish-to-workspace, comments, copy-to-library): **niet gestart** — `SUPPORTED_RESOURCE_TYPES = {document}` only; geen comment-systeem gevonden. Phase I-realtime-collab (aparte serie) ís wél gedaan — naming-collision tussen roadmap en uitgevoerde fases.
- **Roadmap Phase J** (web surface `/s`,`/i`, account pages): deels aanwezig (`workspaces.html`, `public_share`, `public_invitations` routers) maar volledige scope niet gevalideerd.
- **Production-readiness** — backend draait op SQLite dev.db; PostgreSQL getest (16.4), geen production deployment.
- **Offline-gedrag** — `errors.py` mapt fouten → `ConnectedError`; offline-UX in desktop niet live gevalideerd.
- **Fase 2.6C WIP** — ongeteste oncommitte feature (math-lijn, niet Connected).

## E. Round 49 reconciliation

R49-schattingen klopten: ~20 routers, ~20 services, 21 client-modules. R49's "preview/onafgerond"-bezorgdheid is nu Smaller: phasedocs + verse testruns bewijzen dat Connected **volwassener is dan R49 suggereerde**. R49's "Connected E2E/production-readiness"-prioriteit blijft correct — backend is feature-compleet maar niet production-deployed.

## F. Risk assessment

| Risico | Ernst | Toelichting |
|---|---|---|
| SSE/presence single-process | MIDDEL | documented limitation; multi-worker deploy vereist Redis/NATS of sticky sessions |
| Group-invitations ontbreken | LAAG | feature-gap, geen defect; workspace-pad dekt collaborated-toegang |
| User-@mentions ontbreken | LAAG | UX-gap in chat |
| Production deployment afwezig | **HOOG** | dev.db/sqlite; geen hosted backend, TLS, secrets-management |
| Offline-degradatie ongevalideerd | MIDDEL | error-mapping bestaat; UX niet bewezen |
| Fase 2.6C ongecommit/ongetest | MIDDEL | WIP kan verloren gaan of conflicteren |
| Test-organisatie (`tools/` rommel) | LAAG | works, maar onoverzichtelijk |

## G. Recommended beta.6 roadmap (Connected-deel)

1. **B6-4a — WIP-afronding:** Fase 2.6C voltooien + committen (of expliciet parkeren) — protectslopend werk.
2. **B6-4b — Connected stabilisatie:** offline-scenario-tests, error-path UX, presence/SSE documentatie-beleid (of Redis-abstractie als multi-worker nodig is).
3. **B6-4c — Feature-gaps:** user-@mentions, group-invitation type (klein, fase-G-restant), project-level access overrides (H-restant).
4. **B6-4d — E2E & production-readiness:** staging-backend (PostgreSQL), E2E-suite, deployment-plan, secrets/TLS, backup/restore.
5. Roadmap-Phase I/J pas heroverwegen als productprioriteit dat rechtvaardigt — ze zijn niet de logische "next step"; stabilisatie gaat voor.

## H. Immediate next task

**Voorstel: Fase 2.6C afronden en committen** (math-visualization WIP) — of, als de eigenaar Connected prioriteert, **Connected offline/E2E-testontwerp (B6-4b)**.

Justificatie: er ligt ongecommit, ongetest werk in de boom; dat is het concrete "waar we gebleven zijn". Het is geen Connected-werk, maar het is de enige actievelijn. Alternatief: als beta.6 Connected-focus heeft, start dan met B6-4b-testontwerp — **geen** automatische Phase H/I/J, want H is af en I/J zijn productbeslissingen.

**Acceptatiecriteria (voorstel Fase 2.6C):** `tools/test_math_html.py` groen; visualisatie-blokken renderen in MathStudio; `.mwbd`/document-formaat ongewijzigd; commit met kern+test.

## I. Preservation report

- **Geen** productcode gewijzigd, **geen** commits/pushes/merges, **geen** deletes.
- Git-status voor/na identiek (111 entries); stash onaangeroerd (leeg).
- Alle WIP (math-visualization, screenshots, docs, backend logs) behouden.
- Beta.4/beta.5/RC13/RC14-artifacts onaangeroerd.

---

*Einde forensic audit. Wacht op goedkeuring voordat implementatie begint.*
