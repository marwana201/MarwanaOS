# ROUND 49 — Complete Product, Ecosystem & Stability Audit

**Project:** MarwanaOS · **Target:** v1.0.0-beta.6 → Stable v1.0.0
**Datum:** 2026-12-03 · **Type:** Audit- en planningsronde (read-only)
**Scope:** volledige repository — ~317 Python-bestanden in `apps/`, `core/`, `ui/`, `updater/`, `backend/`; JS-whiteboard (`whiteboard/`); 117 testbestanden; ~50 `docs/`-rapporten

> **Methode-noot:** deze audit is uitgevoerd via repository-inspectie, code-analyse en bestaande documentatie. Er is **geen** GUI-gebruikersacceptatie op de Samsung Book4_edge uitgevoerd (read-only ronde, geen invoerinjectie). Bevindingen over runtime-gedrag zijn daarom afgeleid van code en eerdere fase-rapporten, niet van live meting. Onzekerheden zijn expliciet gemarkeerd.

---

## 1. Managementsamenvatting

MarwanaOS is een **volwassener dan de naam "beta" doet vermoeden**: een samenhangend desktop-ecosysteem met een CustomTkinter/pywebview-shell, een-serieuze FastAPI-backend (Connected), een JS-whiteboard, een uitgebreid AI-subsys teem en een saga van performance-, glass- en UX-ontwerpen in `docs/`. De updater is na beta.5 gehardend en publicly gepubliseerd.

De audits concluderen:

- **Kern is functioneel en testgestuurd** (2.256 testfuncties in `tools/`, quality-pipeline-tests in `tests/`, 16 backend-tests), maar de testinfrastructuur is **versnipperd en gebrekkig gestructureerd**.
- **Geen kritieke stabiliteitsblocker gevonden** in de statische audit; de grootste risico's zitten in **onderhoudbaarheid** (monolithische bestanden tot 4.307 regels), **UX-consistentie** en **onafgeronde Connected-fases**.
- **Dynamische constructiegeometrie ontbreekt aantoonbaar** op `main` (bevestigt R35); whiteboard-objecten zijn statisch.
- Route naar 1.0 loopt via **beta.6 = reliability + experience-hardening**, niet via nieuwe features.

**Aanbevolen volgorde:** Pijler A (foundation/tests) → Pijler C (whiteboard/meetkunde) → Pijler B (desktop/vloeiendheid) → Pijler D (Connected-afwerking) → Pijler E (AI-kwaliteit) → Pijler G (release readiness).

---

## 2. Volledige productinventarisatie

### 2.1 Bestaande inventaris (feitelijk, uit boomstructuur)

| Laag | Inhoud | Omvang |
|---|---|---|
| Entry | `main.py` (815 r), `updater_app.py`, `Backmainup.py` | desktop + updater |
| Shell/UI | `ui/` — 41 modules | desktop, taskbar, start menu, palette, glass, motion, notifications, owner-console |
| Apps | `apps/` — 25 modules | calculator, calendar, classroom×2, display_guard, file_manager, lesson_assistant/planner, marwana_ai, marwana_chat, marwanacraft (easter egg), math_studio, math_toolbox, model_catalog, notes, settings, system_monitor, task_manager, teacher_workspace, teaching_library, terminal, whiteboard×2, ahk_center |
| Kern | `core/` — 69 entries | registry, window_manager, event_bus, i18n, storage, backup, updater, AI-suite, connected, display_guard, lesson_controller, math_content |
| Updater | `updater/` package + `core/auto_update.py` | manifest, integrity, checker, staging |
| Backend | `backend/` — FastAPI-achtig | api/v1 (20 routers), services (~20), models, repositories, schemas, migrations, security, tests |
| Connected-client | `core/connected/` — 21 modules | auth, chat, collab, invitations, notifications, share, workspaces, admin |
| Whiteboard | `whiteboard/` — JS-app + quickdraw-package | math/, pdf/, selection, snap, persistence, 7 testbestanden |
| Installer | `installer/MarwanaOS.iss` (Inno Setup) | 1 bestand |
| Documentatie | `docs/` — ~50 rapporten + subdirs | release, connected, performance, g4-*, security, ux |

### 2.2 Grootste bestanden (onderhoudbaarheidsignaal)

| Bestand | Regels |
|---|---|
| `apps/marwana_chat.py` | 4.307 |
| `apps/settings.py` | 2.383 |
| `apps/display_guard.py` | 2.304 |
| `ui/desktop.py` | 2.176 |
| `apps/math_studio.py` | 2.010 |
| `core/teacher_intel.py` | 1.833 |
| `core/math_visualizer.py` | 1.753 |
| `ui/owner_console.py` | 1.698 |
| `ui/chat_window.py` | 1.436 |
| `core/math_verifier.py` | 1.345 |

> 10 bestanden >1.300 regels — decompositie-kandidaten voor beta.6.

---

## 3. Status van de acht genoemde ontwikkelgebieden

### A. MarwanaOS Connected — **Gedeeltelijk→Bijna voltooid**

**Bewijs:** `backend/api/v1/` bevat 20 routers (auth, chat, collaboration, invitations, notifications, share, workspaces, admin_*); `backend/services/` ~20 services; `backend/models`, `repositories`, `schemas`, `migrations` (Alembic), `security`, `docker-compose.yml`; `core/connected/` 21 client-modules; `docs/connected/` bevat ~50 fase-rapporten (PHASE_A t/m V+).

| Onderdeel | Status | Evidence |
|---|---|---|
| Authenticatie/accounts | ✅ Geïmplementeerd | `auth.py`, `account_client`, `admin_auth`, `email_tokens`, sessions/revoke |
| Chat | ✅ Geïmplementeerd | `chat_service`, `chat_events`, `chat_messages`, `chat_ai` |
| Workspaces | ✅ Geïmplementeerd | `workspaces.py` router + service + UI (`workspaces_window.py`) |
| Share | ✅ Geïmplementeerd | `share.py`, `public_share.py`, `share_window.py` |
| Notifications | ✅ Geïmplementeerd | `notifications.py`, `notification_events`, Notification Center UI |
| Backend & API's | ✅ Geïmplementeerd | FastAPI-achtig, Alembic-migraties, repositories-laag |
| Database & integriteit | ✅ Met voorgeschiedenis | `DATABASE_MIGRATIONS.md`, `DATABASE_SCHEMA.md`, B2-PostgreSQL-rapport |
| Sessiebeheer | ✅ Geïmplementeerd | `session.py`, `list_sessions`, `revoke_session` |
| Autorisatie/beveiliging | ✅ Met review | `PHASE_I_SECURITY_REVIEW.md`, `security/`, `admin_deps` |
| Foutafhandeling bij uitval | ⚠️ Te verifiëren | `errors.py` mapt fouten → `ConnectedError`; offline-gedrag in UI niet live getest |
| Desktopintegratie | ✅ Geïmplementeerd | `client.py` (sync HTTP op worker threads), `backend_host.py` |
| UX consistentie | ⚠️ Onderzoek nodig | aparte `*_window.py` per domein in `ui/` |

**Gaten:** preview-status van diverse Connected-fases is uit docs af te leiden maar niet alle eindrapporten zijn in deze audit volledig gevalideerd; **live backend-connectiviteit is niet getest** (read-only). `backend/*.log` en `marwanaos_dev.db*` bestanden staan in de werkboom (WIP-ruis).

### B. Math Studio — **Geïmplementeerd, monopolair**

**Bewijs:** `apps/math_studio.py` (2.010 r), `apps/math_toolbox.py`, `core/algebra_engine.py`, `core/math_studio.py`, `core/math_visualizer.py` (1.753 r), `core/math_verifier.py`, `core/math_intelligence.py`, `core/math_content/`.

| Onderdeel | Status |
|---|---|
| Formule-invoer/weergave | ✅ (`math_html.py`, MathLive-koppeling via whiteboard) |
| Formule-chips | ✅ (rapporteerd in eerdere fases; `formulaEditor.js` in whiteboard) |
| PDF-export | ✅ (`whiteboard/app/src/pdf/`) |
| Integratie Whiteboard | ✅ (`lesson_whiteboard.py`, `whiteboard_bridge.py`) |
| Integratie MARWANA AI | ✅ (`math_intelligence`, `math_step_verifier`, `math_task_profile`) |
| Foutafhandeling | ⚠️anggung ( groot, ware testdekkingCannibal unknown) |

**Probleem:** `math_studio.py` is een 2.010-regelig monoliet; integratieoppervlak met whiteboard/AI is breed maar)testdekking isocene (behalve quality_pipeline). **Prioriteit:** decompositie + integratietests.

### C. Whiteboard — **Volledig, minus dynamische geometrie**

**Bewijs:** `apps/whiteboard.py` (633 r) + `apps/whiteboard_window.py` (pywebview-host met localhost-IPC: `/__wb_insert`, `/__wb_pending`, `/__wb_lesson*`, `/__wb_state*`), `whiteboard/app/src/` (JS: main, document, history, selection, snap, lesson, persistence, export, sidebar, thumbnails, archive, backgrounds + `math/` 3.820 r + `pdf/`), `whiteboard/quickdraw` (eigen package met 7 testbestanden), Python-kant `core/lesson_whiteboard.py`, `core/whiteboard_bridge.py`.

| Onderdeel | Status |
|---|---|
| Tekenen/objecten/selectie | ✅ |
| Rich text + MathLive | ✅ (`math/formulaEditor.js`, `objects.js`) |
| Pagina's/zoom/pan | ✅ |
| Slimme uitlijning/magnetisch snappen | ✅ (`snap.js`, `snap-bridge.js`, `WHITEBOARD_MAGNETIC_ALIGNMENT.md`) |
| Coördinatenstelsels | ✅ (`math/`-Pack) |
| Lesmodus | ✅ (`lesson.js`, `lesson_controller/`) |
| `.mwbd`-opslag | ✅ (`persistence.js`, `document.js`) |
| Undo/redo | ✅ (`history.js`) |
| PDF-import/export | ✅ (`pdf/`) |
| **Dynamische constructiegeometrie** | ❌ **ONTBREEKEND** — geen `GeometryDependencyGraph`/`GeometrySolver` in `main`; objecten statisch (bevestigt R35) |
| Grote-document-stabiliteit | ⚠️ Niet live getest; `perf_profile.py` bestaat |

**Whiteboard is de sterkste app maar ook de strategisch belangrijkste gat:** dynamische meetkunde is het enige functionele gat dat in R35 als "enige echte gap" werd benoemd. Port = rebuild in `whiteboard/app/src/math/` (JS), spec = `geometry_solver.py` uit `release/beta-4`.

### D. MarwanAl — **Status: Waarschijnlijk = MARWANA AI-subsystem (benamingverwarring)**

Er is **geen** component letterlijk genaamd "MarwanAl" in de boom. De waarschijnlijke referentie is de AI-suite: `apps/marwana_ai.py`, `apps/marwana_chat.py`, `core/ai_*` (catalog, lab, vision, router, runtime), `core/ai_providers/`, `core/ai_tools/`, `core/context_intelligence.py`, `core/intent_recognizer.py`, `core/intelligent_routing.py`, `core/task_understanding.py`, `core/teacher_intel.py`, `core/math_verifier.py`.

- Architectuur: provider-routing (waarschijnlijk Ollama-lokaal), task-classificatie, quality-pipeline (structure/didactic/math validators + optionele AI-review, enkele bounded improvement-round — `docs/quality_pipeline.md`).
- Status: **ver gevorderd**; `docs/marwanai_g2_blueprint.md`, `g3_*` en `g4_*` documentatieserie aanwezig (zie §12 onzekerheid).
- **Onzekerheid:** zonder definitie van "MarwanAl" kan ik niet uitsluiten dat het een apart project buiten deze repo betreft. **Markeer als te verifiëren bij de eigenaar.**

### E. Display Guard — **Geïmplementeerd, modulair**

**Bewijs:** `apps/display_guard.py` (2.304 r) + `core/display_guard/` package (config_api, detector, events, models, recovery_manager, snapshot, watcher) + `core/display_geometry.py`.

- Detectie multi-scherm/Geo-metrie, recovery-manager, snapshots, watcher — modulair ontwerp.
- Status: **functioneel**; live multi-monitor-gedrag op de Book4_edge niet in deze ronde getest.
- **Risico:** 2.304-regelig app-bestand + aparte core-package; conflict met desktop geometry onduidelijk zonder live test.

### F. Updater — **gehardend (beta.5), gereed**

**Bewijs:** `core/auto_update.py` (538 r) + `updater/` (manifest, integrity/Ed25519, update_checker, ...) + `updater_app.py` + `tools/test_auto_update_runtime.py` (23 tests) + signing/broadcast-tests.

Bevestigd in beta.5: external-runtime staging, SHA-256 + tree-signature, launch-failure cleanup, startup-cleanup met rename-probe, single-flight guard, minimum_version-gate, manifest-signature-validatie.

- Status: **release-klaar**; live-updatepad is voor het eerst operationeel v.a. beta.5→beta.6 (eerste echte testmoment).
- **Let op:** `DEFAULT_MANIFEST_URL` wijst naar `marwana20`-org (redirects werken, maar canonical is `marwana201`) —_warning uit R47.

### G. Bugs — **Inventarisatie uit historie**

- **Opgelost & guarded:** updater pinned-directory (beta.3→4 fix), lesson-assistant empty-state (RC14/15), beta.3/4 manifest-publicatie-fouten, signing-flow.
- **Bevestigde open bug:** *geen* in statische audit gevonden (geen TODO/FIXME/HACK in Python; pytest-suites groen in R43–R47).
- **Vermoedelijk/te verifieren:** offline-gedrag Connected-UI, multi-monitor Display Guard, grande-whiteboard-documenten, ARM64-native paths (alleen alias), `Backmainup.py` (verdacht legacy bestand).
- **Bekende beperkingen:** geen native ARM64-build (x64-under-emulation), geen dynamische meetkunde, private beta-kanaal.

### H. Vloeiendheid (systeembrede UX) — **Ontworpen, niet gemeten**

**Bewijs:** `ui/motion.py` (gedeelde subtiele motion-helpers, respecteert `motion`-setting: enabled + fast/normal/calm), `ui/animation_engine.py`, `ui/glass.py`, `ui/design.py`, `docs/`-serie (ambient_light, aurora, glass_surfaces_6_x, layered_glass_7_1, taskbar_7_2→8_3), `core/perf_profile.py`, `docs/PERFORMANCE_*` (fase 0–3.5).

- Architectuur ondersteunt "calm by default" en reduced-motion — **goede basis**.
- **Niet aangetoond:** frame-tijden, scroll-prestaties, animatie-load onder meerdere apps — vereist live profiling (buiten read-only scope).
- UX-consistentie: owners-console en app-windows hebben eigen shells (`*_window.py` ×8 in `ui/`) — consistentie-druk doorOwner/Connected-apps.

---

## 4. Status van overige apps en systeemcomponenten

| Component | Status | Notitie |
|---|---|---|
| Calculator/Calendar/Notes/Terminal/TaskManager/SystemMonitor/FileManager | ✅ Klasieke apps | cliché; elk ~eigen venster |
| Classroom mode + timer | ✅ | les-specifiek |
| Lesson assistant/planner | ✅ | assistent-fix RC14/15 포함 |
| Teacher workspace/library | ✅ | `teacher_intel.py` 1.833 r |
| Settings | ⚠️ 2.383 r monoliet | decompositie-kandidaat |
| Start Menu / Command Palette / Taskbar / Notifications / Quick Settings / Personalization / Widgets / Window Overview | ✅ | `ui/`-modules aanwezig |
| Owner Console + Accounts/Chat/Invitations/Notifications/Share/Workspaces | ✅ |_connected admin-kant |
| Auth gate / Boot (audio/video/renderer/status/controller) | ✅ | `ui/boot_*`, `auth_gate.py` |
| Search engine/actions, Recommendation panel, Focus | ✅ | `core/search_engine.py`, `ui/` |
| Hotkeys, Event bus/catalog, I18n, Greeting | ✅ | core-services |
| Storage/data_store/backup/config/logger/proc_guard/system | ✅ | core-infra |
| AHK center | ⚠️ | AutoHotkey-integratie — platformafhankelijk |
| MarwanaCraft | ✅ Easter egg | verborgen game (`apps/marwanacraft/`) |
| Installer/Uninstaller | ✅ | Inno Setup |

---

## 5. Architectuuranalyse

- **Patroon:** monolithische Python-shell (customtkinter) + pywebview-child-processen voor heavy apps (whiteboard) + localhost-IPC + aparte FastAPI-backend + stdlib-HTTP-client. **Degelijk en pragmatisch.**
- **Sterk:**-expliciete app-contract (`app_registry`, `app_contract`), event-bus, Central config (`core/config.py` → `APP_DATA_DIR`), i18n.
- **Zwak:** bestandsgrootte-concentratie (10 bestanden >1.300 r); tests in `tools/` naast 100+ ad-hoc scripts (`_tmp_*`, `_accept_*`, `_manual_*`); `build-*`/`dist-*` directories (~50) in repo-root; `Backmainup.py` verdacht.
- **Data:** `core/data_store.py`, `storage.py`, `backup.py`, Alembic-migraties backend —Volw grown.

---

## 6. UX- en vloeiendheidsanalyse

- **Visuele richting:** Elegant Floating Glass is systemisch aanwezig (`glass.py`, `design.py`, glass-docs serie, taskbar_8_x).
- **Onderwijscontext:** owner/admin-oppervlakken gescheiden van les-oppervlakken; instel-diepte bestaat (`settings` groot maarmenu-gestructureerd). ⚠️ niet live gevalideerd.
- **Consistentie-risico:** twee UI-families (customtkinter desktop vs pywebview whiteboard) + owner-windows — overgangen/functionele parity zijn onbekend.
- **Vloeiendheid:** motion-helper is goed abstractsie; afwezigheid van objective performance-data is de voornaamste audit-leemte.

---

## 7. Whiteboard-analyse

Zie §3C. Samenvattend: **volledig product, één strategisch gat (dynamische meetkunde)**, grote-document-prestaties onbekend, JS-testdekking aanwezig (7 testbestanden + quickdraw-tests).

---

## 8. Desktop-analyse

Shell is volwassen (41 UI-modules, boot-sequentie, single-instance, window-manager, overview). Grootste_fontZwaktes: monolithische vensters, gevarieerde venstertypes, ontbrekende objective responsiveness-data.

---

## 9. Connected-analyse

Backend is het meest complete subsystem (20 routers, services, migraties, security-review-docs, docker-compose). Client is sync-HTTP op worker-threads — **eenvoudig en correct, maar polling-gebaseerd** (collab/notifications via events). Open: live E2E, offline-degradatie, production-backend deployment (nu dev.db/sqlite). Prioriteit: E2E-tests + production-readiness, niet features.

---

## 10. Stabiliteitsanalyse

| Gebied | Beoordeling |
|---|---|
| Functionaliteit | ✅ breed, met whiteboard-gat |
| Stabiliteit | ✅ geen kritieke blocker; runtime-risico's: grote documenten, multi-monitor DG, backend-uitval |
| Prestaties | ⚠️ documentos PERFORMANCE-fases 0–3.5 gedateerd; actuele meting ontbreekt |
| UX | ✅ richtingconsistent, consistentie overvensters te valideren |
| Integratie | ✅ IPC/contracten expliciet; E2E-dekking dun |
| Data | ✅ store/backup/migraties; backup-restore live-test unknown |
| Security | ✅ signing, auth, secrets-policy gedocumenteerd; live pentest outside scope |
| Updater | ✅ gehardend; eerste live-run pending (beta.5→6) |
| Compatibiliteit | ⚠️ x64-only (ARM64 alias); Windows 10 1903+ |
| Onderhoudbaarheid | ⚠️ grote bestanden, test-ruis, repo-hygiëne |
| Testing | ⚠️ veel tests maar rommelige organisatie; geen CI-blok in repo zichtbaar |

---

## 11. Prestatiesanalyse

- Boot geoptimaliseerd in eerdere fases (boot-* dirs, PERFORMANCE_PHASE_3_5_FINAL).
- `perf_profile.py`, `proc_guard.py`, `system_monitor`-app, `display_geometry` — meetinstrumenten aanwezig.
- **Ontbreekt:** actuele profiling-run op target-hardware (Book4_edge) — niet in read-only scope uit te voeren.

---

## 12. Buginventarisatie

Zie §3G. Onderscheid:
- **Bevestigde open bugs:** 0 (in statische audit).
- **Vermoedelijk:** 4–5 items (zie §3G) — alle "te verifieren", geen bevestigde defecten.
- **Opgelost:** updater-pinning, lesson-assistant, signing-flow, historic fixes.
- **Beperkingen:** ARM64-alias, geen dynamische meetkunde.
- **Onvoldoende onderzocht:** offline-UX, backup/restore, multi-monitor, grote whiteboard-docs, owner-console flows.

---

## 13. Technische schuld

1. **Monolithen** — 10 bestanden >1.300 r; `marwana_chat.py` 4.307 r is prioritair.
2. **Testrommel** — `tools/` = 107 testbestanden + ~50 ad-hoc `_tmp_/_accept_/_manual_/_probe` scripts; geen duidelijke test/productscheiding.
3. **Repo-hygiëne** — ~50 `build-*`/`dist-*` directories op root; `nul`-bestand; `Backmainup.py`; `__pycache__` tracked-vuil.
4. **Docs-sprawl** — ~50 rapporten; indexing ontbreekt (deze audit musste alles handmatig bundelen).
5. **Backend-dev-artifacts** — `*.log`, `marwanaos_dev.db*` in werkboom.
6. **Duplicatie** — `whiteboard.py` vs `whiteboard_window.py`, `marwana_ai` vs `marwana_chat`, owner_* window family's.

---

## 14. Afhankelijkheden tussen componenten

```
main.py ──► ui/desktop.py ──► app_registry ──► apps/*
                │                    │
                │                    ├─ whiteboard.py ─► whiteboard_window.py ─► whiteboard/ (JS, pywebview, IPC)
                │                    ├─ marwana_chat ─► core/ai_* + core/connected
                │                    └─ display_guard ─► core/display_guard
                ├─► core/connected ─► backend/ (FastAPI, alembic)
                ├─► core/auto_update ─► updater_manifest.json ─► GitHub release
                └─► ui/{taskbar,start_menu,notifications,...}
```

Kritieke ketens: **updater** (manifest→signature→staging→install), **whiteboard-IPC** (host↔webapp), **Connected** (client→backend auth→services), **boot** (auth_gate→desktop).

---

## 15. Risicoanalyse (voor 1.0)

| Risico | Ernst | Kans | Mitigatie |
|---|---|---|---|
| Live-update faalt bij eerste beta.5→6 run | HOOG | MIDDEN | updater-testsuit + staging-dry-run op testmachine |
| Connected-backend niet production-deployed | HOOG | MIDDEN | deployment-plan + E2E-tests |
| Grote whiteboard-documenten crashen | MIDDEN | MIDDEN | perf-test + paginering-check |
| Multi-monitor Display Guard defecten | MIDDEN | MIDDEN | hardware-testmatrix Book4_edge |
| ARM64-only-x64-emulatieperformance | MIDDEN | LAAG | native ARM64-build overwegen |
| Testsuite-vertrouwen (rommelige layout) | MIDDEN | HOOG | testhervorming fase A |
| Tekort aan objectieve perf-data | MIDDEN | HOOG | profiling-fase met targets |

---

## 16. Prioriteiten

**Kritiek (1.0-blocker):**
1. Testinfrastructuur hervormen + CI-bare minimum (Pijler A/G).
2. Updater live-path-echte run valideren (beta.5→6 pilot).
3. Connected production-readiness + E2E.

**Hoog:**
4. Whiteboard dynamische meetkunde (strategisch gat).
5. Monoliet-decompositie (marwana_chat, settings, display_guard, math_studio).
6. Objective performance-baseline op Book4_edge.

**Middel:**
7. UX-consistentie over venstertypes; offline-degradatie Connected.
8. Repo-hygiëne (build/dist dirs, tools-opschoning).
9. Backup/restore live-verificatie.

**Laag:**
10. Native ARM64-build; AHK-center hardening; docs-index.

---

## 17. Concrete beta.6-ontwikkelfases

### Fase B6-0 — Stabilisatie-fundament (Pijler A)
- **Doel:** confiarbare,testbare basis.
- **Werk:** testhervorming (`tools/test_*` → `tests/unit|integration`; ad-hoc scripts → `tools/manual/`), pytest-config, minim
testset in CI-of-releasegate, perf-baseline script (`perf_profile.py` → genormeerde run).
- **Acceptatie:** `pytest tests/ tools/test_*.py` groen in <5 min; geen ad-hoc tests in releasepad; perf-rapport gegenereerd.

### Fase B6-1 — Updater & release-path validatie (Pijler A/G)
- **Doel:** eerste live update beta.5→6 vlekkeloos.
- **Werk:** updater E2E op geïsoleerde install, rollback-scenario's, manifest-URL canonicalisatie (`marwana201`), arch-detectie-tests.
- **Acceptatie:** beta.5-installatie updatet naar RC-beta.6 zonder dataverlies; falen → automatische rollback demonstrated.

### Fase B6-2 — Whiteboard meetkunde & documentstabiliteit (Pijler C)
- **Doel:** dynamische constructies + grote documenten.
- **Werk:** `GeometryDependencyGraph`/`Solver` port als JS-module in `whiteboard/app/src/math/` (spec = beta-4 `geometry_solver.py`);-anchor-objecten (midpoint, middelloodrechte, parallel, loodrecht); dependency-propagatie bij punt-sleep; paginering/grote-doc test.
- **Acceptatie:** constructie-objecten bewegen correct mee; .mwbd compatibel; 500+ objecten scrollen zonder Jank (meting).

### Fase B6-3 — Desktop-vloeiendheid & UX-consistentie (Pijler B)
- **Doel:** Elegant Floating Glass consistent + responsief.
- **Werk:** motion-tokens uniformeren, vensterovergangen meten, owner/app-venster parity-check, reduced-motion respect overal.
- **Acceptatie:** scripted interaction-suite; geenBlocking UI-thread >100 ms bij standaardacties (meting); consistent component-Use.

### Fase B6-4 — Connected E2E & production-readiness (Pijler D)
- **Doel:** backend dependable.
- **Werk:** E2E-tests (register→chat→workspace→share→notify), offline-degradatie UX, production deployment (PostgreSQL + hosting), secrets/config externalisatie.
- **Acceptatie:** E2E-suite groen tegen staging-backend; offline → nette status, geen crashes; backup/restore DB getest.

### Fase B6-5 — AI-kwaliteit & Teacher Intelligence (Pijler E)
- **Doel:** MARWANA AI betrouwbaar in les.
- **Werk:** quality-pipeline metrics, math_verifier dekking, teacher_intel evaluatie, provider-fallbacks.
- **Acceptatie:** case-suite (bekende les-vragen) → geverifieerde antwoorden; fallback zonder Ollama graceful.

### Fase B6-6 — Onderhoud & repo-hygiëne (Pijler F/G)
- **Werk:** monoliet-decompositie (start marwana_chat/settings), tools-opschoning, build/dist dirs archiveren, docs-index.
- **Acceptatie:** geen bestand >2.500 r in apps/ui (doel); repo-root opgeruimd; docs/README-index.

### Fase B6-7 — Release candidate & audit (Pijler G)
- RC-build → independent audit (zelfde protocol als beta.5 R38–47) → signed manifest → publicatie.

---

## 18. Acceptatiecriteria per fase

Elke fase: tests groen + gerapporteerde meting + geen regressie in updater/whiteboard-kern. B6-1/B6-7 extrastick: cryptografische verificatie + independent audit PASS.

---

## 19. Teststrategie

- **Unit:** core-services (algebra, geometry, updater-integrity, connected-client met mocks).
- **Integratie:** IPC whiteboard↔host, app-registry launches, Connected E2E (staging), updater-flow.
- **Regressie:**_existing 2.256 testfuncties behouden + geherrSTRUCTUREerd.
- **Performance:** `perf_profile.py`-runs met thresholds (startup, app-open, scroll, update-check).
- **Hardware:** Book4_edge (ARM64) als enige testmachine; Windows 11; multi-monitor scenario's voor Display Guard.
- **Release:** signing + manifest + updater-acceptatie (bestaand protocol R38–47).

---

## 20. Voorlopige criteria voor stabiele v1.0

1. **Geen open kritieke bugs** (severity=gataal/dataverlies/crash-on-boot).
2. **Geen dataverlies** — backup/restore + update-rollback demonstrated.
3. **Installatie/update betrouwbaar** — updater E2E PASS op  two consecutive releases.
4. **Kernfunctionaliteit stabiel** — desktop, whiteboard, math, chat, connected-core.
5. **Regressie- en integratiesuites groen** in CI-of-releasegate.
6. **Geheugen:** idle desktop < predefined budget (meten, dan normeren — niet verzinnen).
7. **Responsiveness:** UI-threadBlocking < threshold bijacties.
8. **Backendcommunicatie:** graceful offline, auth/refresh correct.
9. **Foutafhandeling:** geen raw tracebacks naar user; gelogde diagnose.
10. **UX-consistentie:** component-tokens uniform; reduced-motion respected.
11. **Onafhankelijke release-audit:** PASS (RXX-protocol) voor tagging.
12. **Documentatie:** release notes EN/NL, install guide, gekende-limitaties.

---

## 21. Eindrapportage (verplicht overzicht)

1. **Onderzochte onderdelen:** ~8 auditgebieden + volledige repo-inventaris (317 py-bestanden, 25 apps, 41 UI-modules, 69 core-modules, 21 connected-clients, 20 backend-routers, whiteboard JS-app, updater, installer, docs).
2. **Goed functionerend:** updater (gehardend), Connected-backend (volledig), whiteboard (behalve dynamische meetkunde), desktop-shell basis, AI-quality-pipeline, testvolume.
3. **Verbetering nodig:** testinfrastructuur, monoliet-bestanden, repo-hygiëne, UX-consistentie, Connected production-readiness, performance-data, offline-degradatie.
4. **Kritieke stabiliteitsrisico's:** updater-eerste-live-run, Connected-deployment, grote-documenten, multi-monitor DG — geen confirmed blockers.
5. **Beschermd werk:** beta.5-release (public), updater-hardening, quality-pipeline, Connected-fasen A–V, glass/taskbar-ontwerpen, RC13/14/15-artifacts.
6. **Belangrijke afhankelijkheden:** updater↔manifest↔release, whiteboard↔IPC↔math-JS, desktop↔app-registry↔apps, client↔backend↔DB.
7. **Voorgestelde volgorde:** B6-0 → B6-1 → B6-2 → B6-3 → B6-4 → B6-5 → B6-6 → B6-7.
8. **Beta.6-roadmap:** §17 (7 fases met acceptatiecriteria).
9. **Traject naar 1.0:** beta.6 = reliability/experience; RC → independent audit → stable 1.0 bij voldane §20-criteria.
10. **Bevestiging:** **geen** productbestanden gewijzigd; alleen dit rapport aangemaakt; alle WIP behouden; beta.4/RC13/RC14/beta.5 onaangeroerd.

---

*Einde Round 49. Wacht op expliciete toestemming voor Round 50 of implementatie.*
