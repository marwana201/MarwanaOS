# Connected — Stabilization Audit 1.0
## Offline Resilience, E2E Coverage & Desktop Integration

**Datum:** 2026-12-03 · **Type:** deep technical audit + safe validation · **Implementatie:** NIET geautoriseerd
**Baseline geverifieerd:** HEAD `6372ac0`, `main` = `origin/main`, working tree 168 status-entries (gewijzigd t.o.v. forensic audit — user-WIP aan release/testbestanden; Connected-code ongewijzigd sinds `aceafc2`).

> **Scope-beperking:** read-only + bestaande tests. Geen GUI-executie (input-injectie op primaire machine niet toegestaan), geen productiewijzigingen, geen nieuwe testcode. Bevindingen over GUI-gedrag zijn therefore **static + inference**, gemarkeerd als zodanig.

---

## 1. Executive Summary

MarwanaOS Connected is **functioneel completer en architectonisch volwassener** dan de "beta"-suggestie. De client-laag is systematisch opgebouwd: typed errors, automatische token-refresh met één retry, SSE met bounded backoff + polling-fallback, DPAPI-credentialopslag, en een never-raising status-prober. De backend heeft een consistente error-envelope, session-revocation-handhaving, rate-limiting en Alembic-migraties.

**Geen CRITICAL of HIGH defecten gevonden.** De voornaamste stabiliteitsgaten zijn:

1. **Productie-readiness** — backend is dev-georiënteerd (SQLite default, dev-JWT-secret default, geen TLS/monitoring/backup-strategie, geen deployment).
2. **Realtime single-process** — SSE/presence registries zijn per-proces; werkt correct single-process, degradeert (niet breekt) bij multi-worker.
3. **Validatiegaten** — GUI-scenario's nooit executie-getest; offline-scenario's alleen op client-mock-niveau; geen echte E2E tegen draaiende backend+kliënt.
4. **Feature-restanten** — user-@mentions, group-invitation type, project-level overrides (documented, geen defecten).

**Eindoordeel:** Connected is **technisch stabiel voor single-process development/mVP**, maar **niet production-ready** zonder deployment-werk en.Multi-process realtime vereist een architectuurbeslissing.

---

## 2. Current Repository Position

| Gegeven | Waarde |
|---|---|
| Branch / HEAD | `main` @ `6372ac0` (= origin/main) |
| Backend tests (verse run) | **318 passed**, 0 failed (55,6s) |
| Connected tests (verse run) | **66/66 OK** (13,9s) |
| Migrations | `0001`–`0009_collaboration` (head) |
| API routers | 20 (`backend/api/v1/`) |
| Services | ~20 (`backend/services/`) |
| Client modules | 21 (`core/connected/`) |
| Connected-code laatste commit | `aceafc2` (2026-12-02) — ongewijzigd sinds |
| Actieve WIP | Fase 2.6C math-visualization (uncommitted, andere track); user-wijzigingen aan release/testbestanden |

---

## 3. Offline Resilience Matrix

**Architectuur (VERIFIED IMPLEMENTED):**
- `HttpClient.request` (`core/connected/http.py:53-72`): `URLError/TimeoutError/OSError` → `OfflineError`; `HTTPError` → status-afhankelijke mapping; `JSONDecodeError`/onverwacht type → `ConnectedError("bad_response")`. Geen raw exceptions lekken naar UI.
- `SessionManager` (`session.py`): DPAPI `CredentialStore`, corrupt blob → clean start, persistence best-effort.
- `AccountAuthService` (`auth.py`): login/register offline → `AuthOutcome(offline=True)`; `restore_session` offline → **sessie behouden**; refresh rejected → sessie cleared; `kickoff_restore` background-thread met listener-notificatie; `_ensure_backend` spawn bounded lokale uvicorn (dev-only, 30s timeout, never raises).
- `ConnectionStatus` (`status.py`): 15s TTL-cache, never raises, states UNKNOWN/ONLINE/OFFLINE/BACKEND_ERROR.
- `ChatService._call` (`chat.py:76-110`): `_token_or_refresh` (auto-restore), `AuthError` → **exact één refresh + één retry**; `OfflineError` → `offline=True` flag.
- `ChatService._stream_loop` (`chat.py:260-302`): bounded exponential backoff 1→30s, status callbacks, mid-stream `AuthError` → refresh once, clean EOF → reconnect.
- UI (`ui/chat_window.py:150-166`): 30s polling-fallback (`POLL_FALLBACK_SECONDS`), i18n statuslabels (online/connecting/reconnecting/offline/signed_out), `offline` flag, silent refresh.

| Scenario | Huidige implementatie | Verwacht gedrag | Testdekking | Dataverlies/duplicaat-risico | Status |
|---|---|---|---|---|---|
| A. Start zonder internet | `kickoff_restore` → OfflineError → outcome.offline; backend_host spaunt alleen bij localhost | Login toont offline-status; app blijft bruikbaar | test_connected: `login_offline_keeps_local_state`, `restore_offline_preserves_session` | Geen | **VERIFIED TESTED** (client-niveau) |
| B. Connectiviteitsverlies terwijl ingelogd | Volgende call → OfflineError; sessie blijft in DPAPI | Vervolgacties falen graceful met offline-flag | idem + http offline-mapping tests | Geen | **VERIFIED TESTED** |
| C. Chat-request onderbroken | `_call` → OfflineError → `ChatResult(offline=True)`; UI toont fout, retry handmatig | Bericht **niet** queued — user moet opnieuw versturen | client-niveau only | **Mogelijk duplicaat** als user retry't na ambiguous timeout (server kan hem al hebben) — `client_key` uuid bestaat maar server-side dedup niet geverifieerd | **PARTIALLY VALIDATED** |
| D. Workspace-request faalt | Zelfde `_call`-patroon (facade) | Foutmelding, geen crash | backend workspace-tests (autorisatie) maar geen offline-client-test voor workspaces-specifiek | Geen | **IMPLEMENTED BUT UNVALIDATED** (offline-pad generiek, workspace-specifiek niet getest) |
| E. Share onbereikbaar | `share.py` facade → ConnectedError | Foutmelding | share backend-tests; client-offline niet specifiek | Geen | **PARTIALLY VALIDATED** |
| F. Notifications onbereikbaar | `notifications.py` → poll_unread → None; UI `notif.offline` string | Graceful "offline" indicatie | UI-code aanwezig; geen dedicated test | Geen | **IMPLEMENTED BUT UNVALIDATED** |
| G. Sessie verloopt offline | Access-token expired → `_token_or_refresh` → `restore_session` → refresh faalt offline → outcome.offline; **sessie NIET gewist** | Na herstel kan refresh slagen | `restore_offline_preserves_session` test | Geen | **VERIFIED TESTED** |
| H. Connectiviteit keert terug | SSE-loop reconnect Automatic (backoff); pollende calls slagen weer; status→online | Self-healing | SSE-loop code-path; geen dedicated reconnect-test | Geen | **IMPLEMENTED BUT UNVALIDATED** |
| I. Operatie vóór recovery klaar | `_token_or_refresh` blokkeert niet; call faalt gewoon met OfflineError | Fout i.p.v. queue | — | Geen | **VERIFIED IMPLEMENTED** |
| J. Backend tijdelijk onbeschikbaar | `ConnectionStatus` → BACKEND_ERROR/OFFLINE; `backend_host` probe; client calls falen typed | App blijft operabel, status correct | status.py never-raises + tests | Geen | **VERIFIED TESTED** |

**Offline Resilience-oordeel:** architectuur is **verrassend compleet** voor een "beta". De afwezige laag is **client-side queueing van mislukte writes** (send/share create) — reportsIEVE operaties vereisen handmatige retry. Dat is een **productbeslissing**, geen defect: chat `client_key` per send bestaat (uuid4) maar server-dedup is **UNVERIFIED**.

**Risico's:** (1) ambiguous-timeout duplicaten bij send; (2) geen offline cache van read-data (conversations/messages) — elke offline-periode toont stale/empty state; (3) presence/typing ephemeral by design.

---

## 4. Error Handling & Recovery Matrix

**Backend → client → UI keten (VERIFIED IMPLEMENTED):**

| Laag | Implementatie | Evidence |
|---|---|---|
| Backend exceptions | `{"error":{"code","message","details"}}` envelope; `HTTPException` handler mapped codes (400/401/403/404/405/409/422/429/500); `RequestValidationError` → 422 `validation_error` | `app/main.py:33-87` |
| Backend auth | Bearer + **session-revocation check** (access-JWT alleen onvoldoende) + suspended-account reject | `api/deps.py:25-61` |
| Backend rate-limit | per-endpoint-class limits in config; 429 + Retry-After | `app/config.py:40-78` |
| Client mapping | 401→AuthError, 429→RateLimitedError(retry_after), ≥500→OfflineError, rest→ConnectedError(code,message); envelope geparsed | `http.py:150-172` |
| Client recovery | AuthError → 1× refresh + retry; SessionExpired → clear + re-auth | `chat.py:83-106`, `auth.py:178-190` |
| UI presentation | `_err(res, fallback)` patronen; i18n strings; offline-specifieke messages (`notif.offline`) | `chat_window.py`, `notifications_window.py:300,491` |

| Fouttype | Classificatie | UI-herstelinactie | Consistentie |
|---|---|---|---|
| Netwerk/timeout | OfflineError → "offline" | statuslabel + retry bij volgende actie | ✅ consistent |
| 401 ongeldig | AuthError → refresh-poging → SessionExpired | signed_out status | ✅ consistent |
| 403 autorisatie | ConnectedError("forbidden") | foutmelding | ✅ consistent |
| 404 | ConnectedError("not_found") | foutmelding | ✅ consistent |
| 422 validatie | ConnectedError("validation_error") + details | foutmelding (details usage UI: UNVERIFIED) | ⚠️ details-rendering per window variabel |
| 429 | RateLimitedError(retry_after) | foutmelding; **automatische retry-after NIET geïmplementeerd** | ⚠️ |
| 5xx | OfflineError("backend_error") | offline-status | ✅ |
| Corrupte response | ConnectedError("bad_response") | foutmelding | ✅ |
| DB-fouten backend | 500 → internal_error (geen stack naar client) | offline-error | ✅-sensitive info hidden |

** Bevindingen:**
- Fouten blijvenonderscheidbaar en sensitive info is hidden (error-envelope bevat geen stacktraces). **VERIFIED**
- Geen window vereist herstart na fout — facades returnen Result-objecten, UI blijft leven. **VERIFIED (static)**
- **Gat:** `RateLimitedError.retry_after` wordt gecaptured maar **geen enkele UI retry't automatisch** — user moet handmatig opnieuw proberen. Acceptabel, documenteer.
- **Gat:** 422 `details.errors` (pydantic) wordt client-side vernakeSidebar; of UI toont veldspecifieke fouten is **UNVERIFIED** per window.

---

## 5. Connected E2E Workflow Coverage Matrix

Backend tests dekken API-laag exhaustief (318 tests). Client-facades generiek getest. **Echte E2E (desktop UI → client → HTTP → backend → DB → response → UI) bestaat niet** — er is geen test die een draaiende backend + GUI-window combineert.

| Workflow | Preconditions | Backend requests | Verwacht outcome | Failure path | Bestaande tests | Ontbrekende tests |
|---|---|---|---|---|---|---|
| C1 Account/auth | account bestaat | register/login/refresh/logout/me | tokens + session persisted (DPAPI) | offline → outcome.offline; bad creds → AuthError | test_auth_api (29), test_auth_ux (3), test_connected auth-classes, test_profiles (24) | GUI login-flow, session-expiry-mid-use E2E |
| C2 Chat | signed in, conversation | conversations/messages/send/SSE | realtime delivery + fallback poll | send fail → error, retry handmatig | test_chat (32 backend) + connected client | GUI send/receive, offline-during-chat E2E, duplicate-send |
| C3 Workspaces | member | CRUD/projects/resources/chat-link | role-based access | 403 non-member | test_workspaces (25) | GUI workspace flows, resource-edit E2E |
| C4 Invitations | inviter + invitee | create/list/accept/reject | token lifecycle, role grant | expired/invalid token → error | test_invitations (30) | GUI invite accept-flow |
| C5 Share | owner | create/view/password/revoke | permission-scoped access | revoked → denied | test_share (26) | GUI share-window flows, public-page E2E |
| C6 Notifications | user | list/prefs/read/unread | targeted delivery | backend down → offline msg | test_notifications (36) | GUI notification-center flows |
| C7 Cross-component | várias | account→chat/workspace/share/notify | consistent auth+state | session expiry shared | facade-shared `_call`/`_token_or_refresh` | **GEEN** integrated multi-window E2E |

**E2E-oordeel:** API-integratie is **VERIFIED TESTED** (318 backend-tests met echte DB). Client-facade-laag is **VERIFIED TESTED** (66 tests, mocks). **Product-E2E (GUI→backend) is IMPLEMENTED BUT UNVALIDATED** — nooit end-to-end gedraaid.

---

## 6. Desktop & GUI Integration Matrix

| Scenario | Static impl | Geautomatiseerde test | Import/smoke | GUI-executie | Herhaalde validatie | Status |
|---|---|---|---|---|---|---|
| Window lifecycle (open/close/reopen) | ✅ `*_window.py` ×8 | — | historisch | — | — | **IMPLEMENTED BUT UNVALIDATED** |
| Account-state sync | ✅ `add_listener`/`_notify`, `kickoff_restore` | client-tests | — | — | — | **VERIFIED TESTED** (client) / UNVALIDATED (GUI) |
| Session expiry in GUI | ✅ `_token_or_refresh` + signed_out status | client-tests | — | — | — | **PARTIALLY VALIDATED** |
| Multiple Connected windows | architectuur: shared singletons (session/chat_service) | — | — | — | — | **UNVERIFIED** — window-interactie (bv. chat+workspace) niet getest |
| Error presentation | ✅ `_err`, i18n, offline-flags | — | — | — | — | **IMPLEMENTED BUT UNVALIDATED** |
| Loading/empty states | ✅ (`_render_list`, status labels) | — | — | — | — | **UNVERIFIED** |
| Resize/navigation | customtkinter defaults | — | — | — | — | **UNVERIFIED** |
| Notifications↔desktop | ✅ notification_service + center | — | — | — | — | **PARTIALLY VALIDATED** |

**GUI-beperking expliciet:** deze ronde heeft **geen** GUI-executie gedaan (read-only + geen input-injectie op primaire machine). Alle GUI-statussen zijn static/inference. Vroegere "GUI-scenario's import-verified"-bevinding uit forensic audit blijft staan: **nooit executie-getest**.

---

## 7. Security & Authorization Findings

| Controle | Implementatie | Status |
|---|---|---|
| Authentication enforcement | `get_current_auth` vereist bearer + **unrevoked+unexpired session**; suspended→401 | **VERIFIED TESTED** (test_security 15, test_auth_api 29) |
| Authorization boundaries | services doen membership/role checks (workspace 403s tested, chat require_member+guard) | **VERIFIED TESTED** |
| Workspace access | non-member 403s op detail/members/projects/activity (H-rapport + tests) | **VERIFIED TESTED** |
| Share permissions | token+password scopes, rate-limited public endpoints | **VERIFIED TESTED** (test_share 26) |
| Invitation validation | token lifecycle, type whitelist, acceptance revalidation | **VERIFIED TESTED** (test_invitations 30) |
| Session invalidation | revoke_session, logout-all, refresh-rotation, reuse-detection (H/docs) | **VERIFIED TESTED** |
| Token handling | access 15min, refresh 30d rotation, DPAPI-at-rest client-side | **VERIFIED IMPLEMENTED** |
| Admin access | aparte admin_routers + admin_deps + admin_session | **VERIFIED TESTED** (test_admin 42) |
| Public endpoints | `/s`,`/i`,`/login`,`/w`,`/c` = static pages only; data via token-API | **VERIFIED IMPLEMENTED** |
| Sensitive info in logs/errors | error-envelope geen stacks; `client_ip` direct-peer only | **VERIFIED IMPLEMENTED** |
| Cross-user access zonder authz | backend-tests dekken 403-paden | **VERIFIED TESTED** |

**Bevindingen:**
- Geen security-defect gevonden. **VERIFIED**
- **Let op (geen defect):** `jwt_secret` default is dev-only-insecure — `is_production_like` flag bestaat maar **geen hard startup-fail**; production deploy MOET env secret setzen (documented in .env.example). **Productiebeslissing.**
- **Let op:** `registration_enabled=False` default — productie moet expliciet aanzetten. **By design.**
- Client-side DPAPI credentials: correct voor Windows-single-user; geen plaintext tokens in config. **VERIFIED**

---

## 8. Realtime Architecture Assessment

**Huidige architectuur (VERIFIED IMPLEMENTED):**
- **3 aparte in-process registries:** `chat_events.py`, `collab_events.py`, `notification_events.py` — elk `dict[user_id, set[queue.Queue]]`, bounded queues, SSE publish.
- Presence/typing: ephemeral in-memory dicts, bounded (50k), never persisted — **by design** (`chat_events.py:1-23`).
- Client: `stream_sse` blocking generator op worker-thread; `ChatService._stream_loop`/`CollabService.start_stream` met backoff + UI-polling fallback (chat 30s).
- Event delivery: at-least-once hints; clients altijdfetchen als truth (dedup client-side door seq/state) — **duplicate events harmless**.

| Vraag | Antwoord |
|---|---|
| Wat is gegarandeerd? | Single-process: delivery aan verbonden clients, reconnect, fallback-polling, presence ephemeral. |
| Wat is best-effort? | Presence/typing (verdwijnen bij restart), SSE delivery (polling dekt), event ordering over reconnect (clients refetchen). |
| Wat breekt bij multi-worker? | SSE-events reach**en** alleen clients op hetzelfde proces; andere workers' clients krijgen events niet → **degraded realtime, polling-fallback redt reads**. Presence per-proces uneven. |
| Sticky sessions voldoende? | **Gedeeltelijk** —Realtime werkt als alle SSE-van een user op één worker landt, maar publish vanaf ándere workers komt niet aan. **Onvoldoende voor echte multi-worker.** |
| Is Redis nodig? | **Niet automatisch.** Voor single-process uvicorn (huidige dev) is current design correct. Voor multi-worker/HA: shared pub/sub (Redis Streams/NATS) of accept degraded-realtime+polling. **Productiebeslissing** — kleinste reliable architecture = single-worker + process-manager, of Redis pub/sub abstraction. |
| Resource cleanup | `unsubscribe` on disconnect; bounded queues; `_presence` TTL-sweep. **VERIFIED** |

**Oordeel:** architectuur is **correct voor beoogde single-process deployment**. Multi-worker vereist expliciete keuze; geen defect.

---

## 9. Database & Production Readiness

**Huidige state (VERIFIED):**
- SQLAlchemy + Alembic; `app/db.py`: `pool_pre_ping`, SQLite `WAL` + `foreign_keys=ON` + busy-timeout 30s, `check_same_thread=False`.
- Migrations `0001`–`0009`: tested upgrade→downgrade→upgrade op **PostgreSQL 16.4** + SQLite (H-rapport + test_migrations).
- Config via `MARWANA_*` env (`.env` file, pydantic-settings); `database_url` default sqlite dev.db.
- Transactions: services commit in route, events na commit (chat router docstring) — **correct patroon**.

**Production Readiness Gap Analysis:**

| Vereiste | Huidig | Gap |
|---|---|---|
| PostgreSQL | tested 16.4, `database_url` configureerbaar | **deployment absent** — geen hosted PG, connection-string management |
| TLS | CORS/HTTPS niet geforceerd; `share_public_base_url` http default | **ontbreekt** — reverse-proxy/TLS termination vereist |
| Secrets | env-based, dev-defaults flagged (`is_production_like`) | **gedeeltelijk** — geen secret-manager, geen startup-hard-fail op insecure defaults |
| Env config | `.env` + `MARWANA_*` | **OK** — documentatie in `.env.example` |
| Logging | `core/logger.py` desktop-side; backend logging **minimal** | **gap** — structured logging/aggregation ontbreekt |
| Monitoring | `health` + `ready` endpoints bestaan | **gedeeltelijk** — geen metrics/tracing/alerting |
| Health checks | `/health`, `/ready` (db-ready check) | **VERIFIED** |
| Backup strategy | `core/backup.py` desktop-side; **backend DB backup absent** | **gap** |
| Restore strategy | — | **gap** |
| Migrations during deploy | Alembic chain tested | **OK** — runbook vereist |
| Startup/shutdown | `backend_host` dev-supervisor; uvicorn prod-standard | **gedeeltelijk** — graceful-shutdown/signal handling niet geverifieerd |
| Multi-worker realtime | single-process registries | **architectuurbeslissing nodig** |

**Oordeel:** backend is **production-capable code**, maar **production-unready deployment**. Alle gaps zijn operationeel, geen code-defecten.

---

## 10. Test Coverage Gap Analysis

**Bestaande dekking (verse runs):**
- `backend/tests` — **318 tests, 17 files**: auth_api(29), admin(42), chat(32), collaboration(20), concurrency(3), database(4), email_flows(7), invitations(30), migrations(2), notifications(36), profiles(24), security(15), share(26), text_limits(7), auth_ux(3), workspaces(25). **API+DB integratieniveau, echte SQLAlchemy-DB.**
- `tools/test_connected.py` — **66 tests, 12 classes**: config, http-client (incl. offline-mapping), credentials (DPAPI+memory), session-manager (corrupt-recovery), account-client, auth-service (login/restore/refresh/offline), connection-status, admin-client, admin-auth, admin-account, B1-regression, account-experience, greeting.
- Overlap: minimaal (client-mocks vs backend-real).

| Type | Dekking | Status |
|---|---|---|
| Unit | core-services, algebra, updater-integrity | ✅tools 2.256 tests |
| API-integratie | backend/tests 318 | ✅ |
| DB-integratie | SQLite + PG16.4 migrations | ✅ |
| Auth/authz | security+auth+admin tests | ✅ |
| Offline/recovery | client-mock offline tests | ⚠️ **alleen client-niveau** |
| Connected workflow E2E | — | ❌ **afwezig** |
| GUI smoke | — | ❌ **afwezig** (nooit executed) |
| Multi-process SSE | — | ❌ **afwezig** |
| Deployment validatie | — | ❌ **afwezig** |

**Ontbrekende tests die materiaalk_UNLOCKen:**
1. **E2E-workflow tests** (API-level, géén GUI): register→login→chat-send→workspace-create→invite-accept→share→notify — één script tegen TestClient+SQLite.
2. **Offline-scenario API-tests**: backend kill mid-request, client retry behavior (client-side, mocked HTTP met Ramp/vertraagde responses).
3. **Multi-process SSE test**: 2 uvicorn workers, event published op A → client op B (documents degraded-realtime).
4. **GUI smoke (handmatig, geen auto)**: checklist per Connected-window — open, load, send, error-state, close, reopen.
5. **Deployment dry-run**: backend op PG + env-production-flags + health/ready + migration-runbook.

**Aanbeveling:** voeg **E2E API-workflow suite** toe (grootste confidence-winst per effort); GUI-smoke als gedocumenteerde handmatige checklist; multi-process test alleen als multi-worker deployment overwogen wordt.

---

## 11. Consolidated Risk Register

| ID | Severity | Component | Finding | Evidence | Status | User impact | Blocks 1.0? |
|---|---|---|---|---|---|---|---|
| R1 | **HIGH** | Deployment | Geen production backend deployment (SQLite dev, dev-JWT, geen TLS/monitoring/backup) | `config.py` defaults, `main.py` description "not for production" | IMPLEMENTED BUT UNVALIDATED | Connected features onbereikbaar voor echte users | **JA** — Connected is client-only zonder backend |
| R2 | MEDIUM | Realtime | SSE/presence single-process; multi-worker degradeert | `chat_events.py`, `collab_events.py`, `notification_events.py` | Architectural limitation | realtime mist events bij multi-worker (polling dekt reads) | Alleen als multi-worker gekozen |
| R3 | MEDIUM | Validation | Geen product-E2E (GUI→backend) ooit gedraaid; GUI-scenario's import-only | forensic + deze audit | Missing validation | integratie-defecten kunnen onopgemerkt door UI | **JA** — confidence-gat |
| R4 | MEDIUM | Offline | Failed writes niet gequeued; ambiguous-timeout duplicaat-risico (send) | `chat.py:193-200` client_key per send, server-dedup UNVERIFIED | Missing functionality/validation | user moet handmatig retry'en; evt. duplicaat bericht | Productbeslissing |
| R5 | MEDIUM | Test infra | Offline-tests alleen client-mock; geen real-network-failure E2E | test_connected.py mock-based | Missing validation | echte failure-modes ongetest | Neen, maar versterkt |
| R6 | LOW | Features | User-@mentions ontbreken; group-invitation type gecommentarieerd; project-level overrides | `invitation.py:34`, chat_service | Missing functionality | UX-gaps in chat/workspaces | Neen — feature, geen defect |
| R7 | LOW | Ops | `tools/` test+adhoc rommel; build/dist dirs; repo-hygiëne | R49 §13 | Technical debt | onderhoudsvertraging | Neen |
| R8 | LOW | Security | `jwt_secret` dev-default zonder hard startup-fail | `config.py:21,80-86` | Product decision | insecure prod-config mogelijk | Mitigeren via deploy-checklist |
| R9 | INFORMATIONAL | Docs | Connected docs ~60 bestanden, indexing ontbreekt | docs/connected/ | — | — | Neen |
| R10 | INFORMATIONAL | Client | `RateLimitedError.retry_after` niet auto-toegepast | `http.py:163-169` | Missing polish | user manual retry bij 429 | Neen |

**Bevestigde defecten:** 0. **Architectonische beperkingen:** R2. **Ontbrekende functionaliteit:** R4 (queueing), R6. **Ontbrekende validatie:** R3, R5. **Productbeslissingen:** R4 (queueing?), R8 (startup-fail?), R2 (multi-worker?).

---

## 12. Recommended Stabilization Roadmap

Dependency-aware volgorde naar stable 1.0:

1. **S1 — E2E API-workflow suite** (geen GUI): scripted flows tegen TestClient+SQLite — dekt C1–C7 kernels. *Voorwaarde voor confidence.*
2. **S2 — Offline/recovery API+client tests**: real network failures (mocked slow/reset), retry/refresh paths, duplicate-send dedup verifiëren (`client_key` server-side).
3. **S3 — GUI smoke checklist** (handmatig, gedocumenteerd): per Connected-window open/load/action/error/close/reopen op testmachine.
4. **S4 — Productiebeslissingen:** (a) queueing failed-writes ja/nee; (b) jwt-secret startup-fail ja/nee; (c) single-worker vs multi-worker+Redis.
5. **S5 — Deployment readiness:** PostgreSQL staging, TLS reverse-proxy, secrets externalisatie, health/ready monitoring, backup/restore runbook, migration-deploy procedure.
6. **S6 — Realtime architecture** (alleen als multi-worker): shared pub/sub abstraction of explicit single-worker+documented-limitation.
7. **S7 — Feature-restanten** (na stabilisatie): @mentions, group-invites, project-overrides — Klein,.
8. **S8 — Repo-hygiëne** (parallel, geen blocker): tools/ reorganiseren, build/dist archiveren.

---

## 13. Immediate Next Development Task

**Voorstel: "Connected E2E API-workflow suite" (S1)**

- **Scope:** nieuwe testfile(s) `backend/tests/test_e2e_workflows.py` — scripted user-journeys via FastAPI TestClient + test-DB: register→login→chat(direct+group, send/read/react)→workspace(create+invite+resource)→share(create+public-view)→notifications(list/read). Max ~15 tests, hergebruikt bestaande fixtures/conftest.
- **Justificatie:** grootst confidence-gat (R3); bewijst dat componenten **samen** werken, niet alleen apart; vereist geen GUI, geen infra, geen productiewijziging; direct herbruikbaar als regressie-gate.
- **Dependencies:** geen — mevcut conftest/fixtures volstaan.
- **Acceptatiecriteria:** suite groen op SQLite én PostgreSQL 16.4; dekt minstens één happy-path per workflow C1–C6 + één cross-component flow (invite→workspace→chat); documenteert_eventuele_found defects zonder ze te fixen.
- **Files:** `backend/tests/test_e2e_workflows.py` (nieuw), eventueel `backend/tests/conftest.py` uitbreiden.
- **Required tests:** de suite zelf + bestaande 318 backend-tests blijven groen.

**Alternatief (kleiner):** GUI-smoke checklist-document aanmaken (`docs/connected/GUI_SMOKE_CHECKLIST.md`) — honourable mention, maar S1 levert meetbaar meer confidence.

---

## 14. Preservation Report

- **Geen** productcode gewijzigd, **geen** commits/pushes/merges, **geen** deletes, **geen** branch-wissel.
- Git-status onaangeroerd; alle WIP (math-visualization, screenshots, docs, backend logs) behouden.
- Alleen **één** nieuw bestand aangemaakt: dit rapport.
- Beta.4/beta.5/RC13/RC14-artifacts onaangeroerd.
- Uitgevoerde tests: read-only `pytest backend/tests` (318 passed) + `tools/test_connected.py` (66 OK) — geen state-verandering (test-DB's eigen fixtures).

---

## 15. Handover — Definitieve antwoorden

1. **Is Connected functioneel compleet?** **Ja, grotendeels** — alle backbone-features (auth, chat, workspaces, share, invitations, notifications, collaboration, admin) geïmplementeerd en API-getest. Restanten: @mentions, group-invites, project-overrides (feature-gaps, geen defecten).
2. **Is Connected technisch stabiel?** **Ja, single-process** — typed errors, refresh-retry, backoff-SSE, fallback-polling, session-revocation. Multi-worker realtime is Architectonische beperking, geen bug.
3. **Is Connected ECHT E2E gevalideerd?** **Nee** — API+client separat getest; product-E2E (GUI→backend) en real-network offline nooit gedraaid. **Grootste confidence-gat.**
4. **Is Connected production-ready?** **Nee** — backend deployment (PG, TLS, secrets, monitoring, backup) en realtime-architectuurbeslissing ontbreken. Code is production-capable, deployment niet.
5. **Drie belangrijkste risico's:** R1 production-deployment, R3 ontbrekende product-E2E, R2 realtime single-process (indien multi-worker).
6. **Wat eerst implementeren?** **S1 E2E API-workflow suite** — sluit het grootste validation-gat zonder infra/GUI/productierisico.
7. **Vóór stable 1.0:** E2E-suite groen, GUI-smoke uitgevoerd, offline-behavior validated, productiebeslissingen (queueing, secrets-fail, worker-model) genomen, deployment-runbook + staging-PG getest.
8. **Productbeslissingen vereist:** failed-write queueing (ja/nee), insecure-default startup-fail (ja/nee), single vs multi-worker realtime, feature-restanten prioriteit.

---

*Einde Stabilization Audit 1.0. Wacht op expliciete goedkeuring voordat implementatie begint.*
