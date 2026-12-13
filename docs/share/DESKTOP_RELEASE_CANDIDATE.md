# WP-MARWANAOS-SHARE-07/08/09 — Desktop Release Candidate

Geïsoleerde Share-releasecandidate (scenario C uit `RELEASE_PLAN.md`)
inclusief SHARE-07-ADDENDUM (async publicatie, early link,
statusmachine) en SHARE-08-hardening (SSRF-fix in `check_public`,
`open`-userinfo-weigering). SHARE-09 = consolidatie & deploy-readiness.
Eindstatus: **READY FOR OWNER DEPLOYMENT** (met de limitations uit
`SECURITY_REVIEW.md`).

> **SHARE-10:** de definitieve release-worktrees staan in
> `%TEMP%\marwanaos-share-release` resp.
> `%TEMP%\marwanaos-website-share-release` — zie `RELEASE_TAKEOVER.md`
> voor de gecontroleerde overname, testmatrix en uitrolvolgorde.

## RC-locaties

- **MarwanaOS:** `C:\Users\marwa\AppData\Local\Temp\marwanaos-share-rc`
  — git worktree, detached HEAD `73a594d` + Share-wijzigingen
  (uncommitted in de worktree; **geen** commit/tag).
- **Website:** `C:\Users\marwa\AppData\Local\Temp\marwanaos-website-rc`
  — git worktree, detached HEAD `93b1aaf` (`preview/next-01`) +
  `functions/` (untracked share-functions).

Beide worktrees zijn **reproduceerbaar**: alle wijzigingen zijn
bestandsgewijs Workers/objectief aan te tonen via `git -C <rc> diff` resp.
`git status` (website: `functions/` is untracked maar closed share-only).

## Bestanden in de kandidaat

### Nieuw (untracked in RC)

| Pad | Inhoud |
|---|---|
| `whiteboard/app/src/share/{canonical,shareui,i18n,publishflow}.js` | Share-conversie, dialoog/beheer, eigen NL/EN-i18n, async-publicatiestate-machine |
| `whiteboard/app/test/share-{canonical,i18n,publishflow}.{html,js}` | 98 frontend-tests |
| `backend/app/static/shareapp/` | Publieke viewer (ES-module app + `wb/` engine) |
| `backend/migrations/versions/0010_publish_mode.py` | `publish_mode`-kolom |
| `backend/migrations/versions/0011_client_token.py` | `client_token` + client-link-token (idempotency) |
| `tools/test_share_check_public.py` | SHARE-08 SSRF-regressietests (18 tests) |
| `docs/share/*.md` | Deploy/acceptatie/rollback/releaseplan/security-review/dit document |

### Gewijzigd t.o.v. HEAD `73a594d` (alleen Share)

| Bestand | Aard |
|---|---|
| `backend/api/deps.py` | `client_ip()` vertrouwt XFF alleen met `X-MarwanaOS-Proxy-Key` |
| `backend/api/v1/share.py` | publish-mode, `client_token`, `GET /share/config`, `/les/`-URL's |
| `backend/app/config.py` | **gesplitst** — alleen `share_proxy_key` (geen `database_connect_timeout`) |
| `backend/app/main.py` | **gesplitst** — alleen `/shareapp`-mount + `/s//les/`-redirects (geen DB-503-handler) |
| `backend/models/share.py` | `publish_mode`, `client_token`, constraint |
| `backend/schemas/share.py` | `publish_mode`, `client_token`, `LinkCreate.token` |
| `backend/services/share_service.py` | idempotente replay, snapshot-immutable, client-token-links |
| `backend/tests/{test_share,test_migrations}.py` | SHARE-02..07-tests, head-migratie |
| `core/connected/{client,share}.py` | `share_config`, `publish_document`, idempotency-params |
| `apps/whiteboard_window.py` | **gesplitst** — `wb_share_dispatch` (+`config`,`check_public`) + `POST /__wb_share` + **SHARE-08 SSRF-fix** (`_share_public_origin`, `_url_matches_origin`, `_SameOriginRedirect`, `ProxyHandler({})`, `open`-userinfo-check; geen `__wb_open_url`, geen maximize-wijziging) |
| `apps/whiteboard.py` | **gesplitst** — alleen `POST /__wb_share`-fallback (geen i18n-injectie) |
| `whiteboard/app/src/main.js` | **chirurgisch** — `ShareUI`+`shareT`-import, 2 menu-items, boot-wiring (geen i18n/presenter/blank-screen/submenu-WIP) |
| `whiteboard/app/src/persistence.js` | `saveListeners`-hook |
| `whiteboard/app/styles.css` | **gesplitst** — alleen het `WP-SHARE-02/07`-CSS-blok |
| `MarwanaOS-Whiteboard.spec` | `core` + `collect_submodules('core.connected')` |

### Website-RC

`functions/les/[token].js`, `functions/les-app/[[path]].js`,
`functions/les-api/[[path]].js` — ongewijzigd ten opzichte van de
hoofdrepo (reeds share-only).

## Uitgesloten WIP (bewust)

- Presenter-modus, blank-screen, notes focus pane.
- Algemene Whiteboard-i18n (`src/i18n.js`, `i18n-nl.js`, `locales/*`,
  `data-i18n` in `index.html`, `sidebar.js`, host `webview_i18n`) —
  Share gebruikt `share/i18n.js` (eigen NL/EN-catalogus).
- `backend/app/static/i18n.js` + `share.html`-i18n-attributen
  (legacy-pagina; `/s/` en `/les/` redirecten naar `/shareapp/`).
- `database_connect_timeout` + DB-503-handler in `app/main.py`.
- `__wb_open_url` (MathDa), maximize-statt-fullscreen-wijziging.
- Menu-submenu's, contextmenu, wall-clock, selection-bar e.d.
- Alle overige ~600 WIP-statusregels in de hoofdrepo.

## Build & testresultaten (RC)

| Check | Resultaat |
|---|---|
| `pytest backend/tests/test_share.py test_migrations.py` + `tools/test_share_check_public.py` (RC, SHARE-09) | **60/60** (42 + 18) |
| `share-publishflow` (RC, port 8623) | **29/29** |
| `share-i18n` (RC) | **20/20** |
| `share-canonical` (RC) | **49/49** |
| Cloudflare Functions (RC-website, browser-ESM-import + handler-smoke) | 3/3 modules laden; `onRequestGet`/`onRequest` exporteren; POST→405; zonder backend→503 fail-closed |
| `PyInstaller MarwanaOS-Whiteboard.spec` (in RC, post-SSRF-fix) | **OK** → `dist/MarwanaOS-Whiteboard/` |
| Exe-smoke (port 47999) | `/app/index.html` 200; `shareui.js`, `i18n.js`, `publishflow.js`, `canonical.js` 200; `__wb_share`: `status`→`signed_in:false`, `config`→`no_session`, `bogus`→`bad_action`, `check_public` op `javascript:`→`bad_url` |

Handmatige browsertest van de volledige app in de RC is **niet**
aangetoond: de browser-dev-server heeft de product-backend nodig
(`127.0.0.1:8000` was offline); module-parse is impliciet bewezen
door de test-suites (`shareui.js` wordt daar geïmporteerd). De
gebouwde exe is gesmookt zoals hierboven.

## Reproduceerbaarheid

```bash
# MarwanaOS-RC (vanuit de hoofdrepo, geen commits nodig):
git -C <hoofdrepo> worktree add --detach <rc-pad> 73a594d
# …share-bestanden/selectieve hunkskopiëren zoals in dit document…
cd <rc-pad> && python -m PyInstaller MarwanaOS-Whiteboard.spec

# Website-RC:
git -C <website-repo> worktree add --detach <rc-pad> HEAD
cp -r <website-repo>/functions <rc-pad>/functions
```

De handmatige *selectie* is het enige niet-automatische deel; de
gehanteerde hunk-selectie is hierboven exact gespecificeerd.

## Resterende blockers

- **Geen** technische blockers voor backend/website/desktop-RC.
- **Let op bij release-overname:** de SSRF-fix in
  `apps/whiteboard_window.py` bestaat alleen in deze RC — de
  hoofdrepo-WIP bevat nog de kwetsbare `_check_public_url`. De
  RC-versie moet integraal worden overgenomen, niet de WIP-versie.
- Productieacceptatie (echte Render cold start, Pages-functions,
  accounts) kan alleen door de owner in de echte omgeving — zie
  `PRODUCTION_ACCEPTANCE.md` tests 1–17.
- Bekende beperking: geen hervatting van een lopende publicatie na
  herstart van de desktop-app (wordt geannuleerd; evt. registered
  publicatie is via "Gedeelde lessen" te beheren).

## Owner-acties (releasevolgorde)

1. **Backend** (Render): RC-code deployen → `alembic upgrade head`
   (nu t/m `0011_client_token`) → env `MARWANA_SHARE_PUBLIC_BASE_URL`
   (https, = website-origin) + `MARWANA_SHARE_PROXY_KEY`.
2. **Website** (Pages): RC deployen → env `SHARE_BACKEND_URL` +
   `SHARE_PROXY_KEY` (Production én Preview).
3. **Desktop**: RC-exe builden/hergebruiken → acceptatiechecklist
   `PRODUCTION_ACCEPTANCE.md` (incl. SHARE-07-addendum tests 14–17).
