# MarwanaOS Share — Productie-deployment

Status: READY FOR OWNER DEPLOYMENT (WP-SHARE-09, geconsolideerde RC:
SHARE-02 t/m 08 inclusief SSRF-hardening).
Architectuur: bestaande FastAPI-share-backend (Render) + Cloudflare Pages
website + MarwanaOS-account/JWT. Geen tweede accountsysteem, geen D1/R2.

## Componenten en hun rol

| Component | Rol |
|---|---|
| FastAPI backend (`backend/`, Render `marwanaos-connected.onrender.com`) | Enige autoriteit: accounts/JWT, tokens (gehasht), publicatie, versies, intrekking, rate-limiting, documentinhoud |
| Cloudflare Pages (`marwanaos-website`) | Officiële website-ingang: `/les/<token>` + asset/API-proxies |
| Whiteboard desktop (`/\_\_wb_share` IPC → `core.connected.share`) | Publiceren, beheren, live-sync na `docStore.flush()` |
| Viewer (`backend/app/static/shareapp/`) | Read-only lessenviewer; wordt via de website proxied geserveerd |

## Backend (Render)

Deploymechanisme: Docker-image via `backend/Dockerfile.render`
(Render-service, root directory `backend/`, health check `/api/v1/health`).
Migraties worden **niet** automatisch gedraaid — handmatig `alembic upgrade head`.

### Deploymentvolgorde

1. Code deployen (nieuw backend-image).
2. Migraties draaien: `alembic upgrade head` → `0010_publish_mode`
   (nullable `publish_mode` op `shared_documents`) **en**
   `0011_client_token` (nullable `client_token` + unique index
   `(owner_user_id, client_token)` voor idempotente publicatie-replay).
   Bestaande rijen krijgen NULL → legacy Gedrag (updatable) blijft
   ongewijzigd; beide kolommen zijn niet-destructief toe te voegen.
3. Environment variables controleren/zetten (zie onder).
4. Health-check + smoke-test (zie PRODUCTION_ACCEPTANCE.md).

### Environment variables (prefix `MARWANA_`)

| Var | Vereist | Functie |
|---|---|---|
| `MARWANA_DATABASE_URL` | ja (prod) | Postgres/Supabase-URL; SQLite is dev-only |
| `MARWANA_JWT_SECRET` | ja (prod) | JWT-signing secret |
| `MARWANA_SHARE_PUBLIC_BASE_URL` | ja | Officiële website-origin, bijv. `https://marwanaos-website.pages.dev` (of custom domein). Share-links worden `{base}/les/{token}`. **Moet https zijn** — de desktop `check_public` accepteert alleen deze exacte origin (SHARE-08 SSRF-fix); zonder correcte waarde blijft elke publicatie op "Nog niet online" hangen |
| `MARWANA_SHARE_PROXY_KEY` | ja voor proxy-IP's | Gedeelde secret met Pages `SHARE_PROXY_KEY`. Zonder deze key wordt X-Forwarded-For nooit vertrouwd → alle websitebezoekers delen één rate-limit bucket |
| `MARWANA_SHARE_STORAGE_BACKEND` | ja (prod) | `supabase` voor hosted opslag |
| `MARWANA_SUPABASE_URL` / `MARWANA_SUPABASE_SERVICE_KEY` / `MARWANA_SHARE_STORAGE_BUCKET` | ja bij supabase | Bestaande share-opslagconfiguratie |
| `MARWANA_CORS_ORIGINS` | optioneel | Niet nodig voor share (alles same-origin via Pages) |

Let op: `share_public_base_url` moet **https** zijn — `production_warnings()`
flaggt anders.

## Cloudflare Pages (`marwanaos-website`)

Deploymechanisme: Git-integratie (repo `marwana201/marwanaos-website`,
static site + `functions/`). Geen build-stap nodig; `functions/` wordt
automatisch als Pages Functions meedeployed.

### Functions en routes

| Bestand | Route | Functie |
|---|---|---|
| `functions/les/[token].js` | `GET /les/<token>` | Token-validatie + metadata-check server-side; serveert geproxiede viewer-HTML of nette foutpagina |
| `functions/les-app/[[path]].js` | `GET /les-app/*` | Asset-proxy → `<backend>/shareapp/*` (GET-only, traversal-blok) |
| `functions/les-api/[[path]].js` | `GET /les-api/*` | API-proxy → `<backend>/api/v1/public/share/<token>[/content]` (regex-whitelist) |

`viewer.js` detecteert het `/les/`-pad zelf en gebruikt `/les-api`
als API-basis — geen inline configuratie nodig.

### Environment variables (Pages project settings)

| Var | Scope | Functie |
|---|---|---|
| `SHARE_BACKEND_URL` | Production én Preview | Bijv. `https://marwanaos-connected.onrender.com` (geen trailing slash nodig) |
| `SHARE_PROXY_KEY` | Production én Preview | **Moet identiek** zijn aan backend `MARWANA_SHARE_PROXY_KEY`. Genereer een lange willekeurige waarde; nooit committen |

Preview- en productie-omgevingen hebben aparte env-vars in Pages —
zet ze voor beide, of beperk share-testen bewust tot production.

## Frozen Whiteboard-executable

`MarwanaOS-Whiteboard.spec` bundelt `whiteboard/` (datas) plus
`core` + `collect_submodules('core.connected')` als hidden imports —
daarmee zijn `core.connected.share.ShareService`, JWT/session en de
`/__wb_share`-dispatch in de frozen exe aanwezig. De Share-UI is
zelfvoorzienend: `src/share/i18n.js` bevat eigen NL/EN-catalogi en
valt terug op NL; de algemene whiteboard-i18n-WIP is hiervoor **niet**
vereist (WP-SHARE-06).

Build (repo-root, .venv met PyInstaller):

```
.venv/Scripts/python -m PyInstaller MarwanaOS-Whiteboard.spec --noconfirm
```

Resultaat: `dist/MarwanaOS-Whiteboard/MarwanaOS-Whiteboard.exe`.
De exe wordt next to de hoofdbuild (`dist/MarwanaOS/`) gezet.

Let op: bij een locked `dist/` (OneDrive-sync of AV-scan) kan de
COLLECT-stap `PermissionError` geven — bouw dan met een externe
distpath, bijv. `--distpath %TEMP%\wb-dist`.

### Geverifieerde smoke-test (WP-SHARE-04, lokaal)

- Exe start, serveert `GET /app/index.html` → 200.
- `POST /__wb_share {"action":"status"}` → `{"ok":true,"signed_in":true}`
  (bestaande account-login herkend).
- `POST /__wb_share {"action":"list"}` → `{"ok":true,"data":[]}` —
  live backendbereikbaarheid bevestigd.
- `{"action":"bogus"}` → `bad_action` (netfe foutafhandeling).
- `GET /app/src/share/shareui.js` → 200 (share-assets gebundeld).

Let op: de host exit als zijn parent-proces verdwijnt (ontworpen
anti-orphan watchdog); smoke-tests moeten de exe dus vanuit een
levende parent starten.

## Productiechecklist (chronologisch, WP-SHARE-09)

1. **Backend-release voorbereiden** — RC-code op een reviewbranch of
   direct in Render; geen commit/push zonder owner-beslissing.
2. **Database migraties** — na deploy: `alembic upgrade head`
   (→ `0011_client_token`); vooraf snapshot/back-up van de
   share-tabellen (zie ROLLBACK.md).
3. **Render-configuratie** — `MARWANA_SHARE_PUBLIC_BASE_URL`
   (https, exacte website-origin), `MARWANA_SHARE_PROXY_KEY`,
   database/JWT/Supabase-vars zoals boven.
4. **Cloudflare-configuratie** — `SHARE_BACKEND_URL` +
   `SHARE_PROXY_KEY` (identiek aan backend) op Production én Preview.
5. **Website publiceren** — Pages-deployment van de website-RC
   (`functions/` included).
6. **Desktopversie bouwen** — RC-exe herbouwen
   (`PyInstaller MarwanaOS-Whiteboard.spec` in de RC) + smoke-test.
7. **Snapshot-publicatie testen** — acceptatiechecklist test 2, 5, 8.
8. **Live-publicatie testen** — tests 6–7.
9. **Revocatie & toegangsbeveiliging** — tests 9–10, 13.
10. **Cold-start & early-link-flow** — tests 14–17 (backend laten
    slapen, annuleren, failure paths).

## Openstaande owner-acties

1. Backend deployen + `alembic upgrade head` draaien.
2. `MARWANA_SHARE_PUBLIC_BASE_URL` en `MARWANA_SHARE_PROXY_KEY` op de
   Render-service zetten (backend).
3. `SHARE_BACKEND_URL` + `SHARE_PROXY_KEY` op Pages Production/Preview
   zetten en de website deployen.
4. Whiteboard-exe herbouwen in het releaseproces (spec is bijgewerkt;
   smoke-workflow `.github/workflows/whiteboard-x64-smoke.yml` dekt
   de host-start).
5. Handmatige acceptatie conform PRODUCTION_ACCEPTANCE.md.
