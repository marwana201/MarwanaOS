# WP-CONNECTED-01 — Connected Core Integration & Dependency Closure Report

**Status:** CLOSED WITH LIMITATIONS
**Branch:** main · **Uitgangspunt:** `f1d6b42` → **HEAD:** `201c69e`
**Version:** `1.0.0-preview.1` (ongewijzigd)

---

## 1. Commits

| Commit | Inhoud |
|---|---|
| `abd0d18` | Backend: `database_connect_timeout` + 503 `database_unavailable`-mapping (crafted `main.py`/`config.py`), `infra_status.py`, `test_db_unavailable.py`, static `i18n.js` + invite/login/workspaces-pagina's (**9 files, +450**) |
| `924b6e0` | Core: bounded retry voor idempotente GET/HEAD (cold-start resilience, writes nooit geretried), `chat_sessions` MarwanAI-rename, notification `_lesson_floor` + app_filters-toast-gate (crafted: presentation-floor weggelaten) (**6 files, +432**) |
| `7e8fa46` | UI: lifecycle-hardening op alle Connected-vensters (`<Destroy>`→`_closed`, `_deliver`-guard, SSE-teardown, beta_gate, send-key dedup), `ui/menu_skin.py` F-20-contract, teacher_workspace i18n (**9 files, +540**) |
| `201c69e` | Docs: WP_CONNECTED 1–13 archief + UI-dedup screenshots (**25 files, +1954**) |

## 2. Architectuur & dependency map

De Connected-kern was **al committed** (WP-G8 dedup + eerdere streams): `core/connected/` facades (chat/workspaces/notifications/share/directory/collab/navigation), `connected_window.py` hub, backend FastAPI. Deze WP sloot de resterende hardening-WIP:

```text
ui/{chat,workspaces,account,invitations,notifications}_window + notification_center
  → core/connected/{chat,workspaces,notifications,...} facades (één service-laag)
  → core/connected/http.py HttpClient (retry: GET/HEAD only, 45s budget)
  → backend FastAPI /api/v1 (health/ready, 503 bij DB-outage)
core/notification_service → lesson_context floor + app_filters + quiet hours
```

Geen tweede backend- of navigatiearchitectuur toegevoegd; Connected isintegrated in de bestaande unified shell.

## 3. Backendcontracten

- `GET /api/v1/health`, `/ready` — ongewijzigd; `infra_status.py` probe't beide met latency + persistent state.
- Transiente SQLAlchemy-fouten → **503 `database_unavailable`** (classificeerbaar, geen connectie-details in response of logs).
- `database_connect_timeout` (default 10s) begrenst pooler-stalls.
- Public share-pagina's `/s/{token}`, `/invite`, `/login`, `/workspaces` — i18n via `data-i18n` + `/static/i18n.js` (NL default, EN opt-in, `?lang=` overschrijft).

## 4. Functionele dekking

- **Chat/gesprekken:** SSE-stream teardown op élke destroy-route (fix dubbbele/levende streams); per-conversation `client_key`-dedup; typing/presence ongewijzigd.
- **Workspaces/teams:** destroy-guard + `_deliver` op alle async-callbacks — geen TclError/dode-widget-toegang; permissions ongewijzigd.
- **Notificaties:** les-context-floor (`active`→high, `preparing`→normal), app_filters onderdrukken toast maar bewaren history/events; quiet hours ongewijzigd.
- **Lifecycle:** alle vensters markeren `_closed` op `<Destroy>` — consistente closingsemantiek.

## 5. NL/EN-status

- Backend-statische pagina's: volledige i18n-bedrading gecommit.
- Desktop-UI: `tr()`-calls waren al aanwezig; **locale-residuals (`en.json`/`nl.json`-diffs) blijven WIP voor WP-I18N-02** — de diffs zijn gemengde streams (marwanai-rename, `whiteboard.geo.*` = GeoGebra, `tw.*`, settings). `tw.*`-sleutels bestaan al op HEAD; ontbrekende nieuwe sleutels degraderen naar fallback, geen crash.

## 6. Validatie

| Suite | Resultaat |
|---|---|
| `backend/tests/test_db_unavailable.py` | **2 passed** |
| `tools/test_http_retry.py` | **8 passed** |
| `tools/test_classroom_home_34.py` | **16 passed** |
| `tools/test_shared_menu_skin_511.py` | **10 passed** (1 flake bij eerste run, reproducibel groen) |
| Import-smoke: `core.connected.*`, alle UI-vensters, `ui.menu_skin` | **OK** |

Geen echte backend/prodcalls; `test_e2e_workflows.py` bewust uitgesloten (share-afhankelijk + migraties).

## 7. Bewust behouden WIP (WP-SHARE-01 + andere streams)

| Stream | Resterende WIP |
|---|---|
| **Share** | `core/connected/share.py`, `client.py` share-hunks, `ui/share_window.py`, `backend/api/v1/share.py`, `models/schemas/services/share*`, `share.html`, `shareapp/`, migraties 0010/0011, `deps.py` proxy-key, `config.py share_proxy_key`, `main.py /les/`+shareapp, `test_share.py`, `test_migrations.py`-hunk, `test_e2e_workflows.py`, `docs/share/`, whiteboard `share/` |
| **Presentation** | `core/presentation_mode.py`, `notification_service.py`-presentation-hunks, `test_classroom_notifications_36.py`, `test_presentation_mode.py` |
| **i18n** | `locales/*.json` residuals (WP-I18N-02) |
| **Overig** | tutorials, Display Guard, GeoGebra, Connected-onafhankelijke desktop/nav-hunks in andere bestanden |

## 8. Share-scheiding & contracten voor WP-SHARE-01

- Connected/share-facade (`core/connected/share.py`) is **committed en onaangeroerd** — WP-SHARE-01 kan darauf voortbouwen.
- `client.py` WIP voegt `publish_mode`, `client_token`, `share_config` toe — kegent documenteerde contracten: `POST /share/documents` (publish_mode snapshot|live, client_token idempotentie), `GET /share/config` (publieke basis-URL), `POST .../links` (token).
- Backend share-migraties 0010/0011 + `deps.py` proxy-key + `/les/`-route + shareapp-mount zijn de WP-SHARE-01-werkset — alle in WIP bewaard.
- De whiteboard-shareviewer (`shareapp/wb/`) bevat een **kopie** van de whiteboard-app; WP-SHARE-01 moet de canonical converter en objectdekking (formules, conceptmaps, onbekende-typen-waarschuwingen) eerst inventariseren —/documenteerd in share-WIP.

## 9. Bekende beperkingen

1. **Locale-residuals**: nieuwe `tr()`-sleutels uit deze WP (`tw.*`-extensies, eventuele chat/ws-sleutels) zijn niet vertaalde entries — ENG/NL vallen terug tot WP-I18N-02.
2. `test_classroom_notifications_36.py` kan niet gedraaid worden (vereist `presentation_mode`); dekking van de lesson-floor is gedeeltelijk via `test_classroom_home_34` + code-review.
3. `notification_service.py` bevat nog WIP-presentation-hunks in de werkboom; bij WP-PRESENTATION-01 moet de floor-combinatie (meest restrictieve wint) hersteld worden — de code-comment in de crafted versie beschrijft de les-floor-only variant.
4. Backend-retry is client-side (HttpClient); backend-cold-start wordt additionally opgevangen door `infra_status`-monitoring, geen server-side queue.

## 10. Resterende afhankelijkheden

- **WP-SHARE-01**: volledige share-werkset staat klaar in WIP (zie §8).
- **WP-I18N-02**: locale-hunks voor alle streams.
- **WP-PRESENTATION-01** (indien in scope): presentation_mode + floor-combinatie + test_classroom_notifications_36.
- Geen ownerbesluiten nodig; Connected is als kernclosures aangemerkt.

## 11. Git-representatie

- Geen push/fetch/tag; `version.json` = `1.0.0-preview.1`.
- Crafted blobs: `backend/app/config.py`, `backend/app/main.py`, `core/notification_service.py` — staged diffs geïnspecteerd, share/presentation-hunks weggelaten.
- Geen brede staging; alle Connected-non-share WIP is nu gecommit of expliciet aan WP-SHARE-01/WP-I18N-02/WP-PRESENTATION-01 toegewezen.
