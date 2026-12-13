# WP-MARWANAOS-SHARE-10 — Controlled Release Takeover

Definitieve, geïsoleerde release-worktrees voor owner-authorized
productiepublicatie. Geen nieuwe functionaliteit; uitsluitend de
gecontroleerde Share-wijzigingen uit de SHARE-07/08/09-RC's.

Eindstatus: **READY FOR OWNER RELEASE AUTHORIZATION** (met de
beperkingen uit `SECURITY_REVIEW.md`).

## Broncommits

| Repo | Bron-HEAD | Opmerking |
|---|---|---|
| MarwanaOS | `73a594db8671b7207629bf42d1756c7868945d86` (`main`) | identiek aan SHARE-07/08/09-RC |
| Website | `93b1aafdc9f8352cccd74cfdd8537098e3d43ef8` (`preview/next-01`) | **bewust gepind** — zie noot |

**Noot website:** de hoofdrepo is sinds de RC-build gevorderd naar
`f99f87f` (+2 SEO/documentatie-commits: Google-verificatiebestand,
SEO-polish, privacy-titels, `styles.css` +1 regel). De release is
expliciet op `93b1aaf` gepind omdat dat de door SHARE-07 t/m 09
goedgekeurde en geteste basis is. De functions zijn additief en
raaken de nieuwe commits niet, maar een bewuste(re)keuze voor
`f99f87f` + hervalidatie is een owner-beslissing.

## Release-worktrees

| Repo | Pad | HEAD | Inhoud |
|---|---|---|---|
| MarwanaOS | `%TEMP%\marwanaos-share-release` | `73a594d` detached | HEAD + exact de 29 SHARE-statusregels uit de RC |
| Website | `%TEMP%\marwanaos-website-share-release` | `93b1aaf` detached | HEAD + `functions/` (identiek aan RC) |

Verificatie: `git diff` van release-worktree is **byte-identiek** aan
de RC-diff; untracked directories (`shareapp/`, `share/`, `docs/share/`,
tests) vergeleken met `diff -r` — identiek (eneste `__pycache__`
uitgezonderd). RC-worktrees blijven onaangeroerd als referentie.

## Overgenomen bestanden (29 statusregels)

### Gewijzigd (17, alle Share-only na surgische splitsing)

`MarwanaOS-Whiteboard.spec`, `apps/whiteboard.py`,
`apps/whiteboard_window.py`, `backend/api/deps.py`,
`backend/api/v1/share.py`, `backend/app/config.py`,
`backend/app/main.py`, `backend/models/share.py`,
`backend/schemas/share.py`, `backend/services/share_service.py`,
`backend/tests/test_migrations.py`, `backend/tests/test_share.py`,
`core/connected/client.py`, `core/connected/share.py`,
`whiteboard/app/src/main.js` (+11 regels),
`whiteboard/app/src/persistence.js`, `whiteboard/app/styles.css` (+73).

### Nieuw (untracked)

`backend/app/static/shareapp/` (viewer),
`backend/migrations/versions/0010_publish_mode.py` +
`0011_client_token.py`, `docs/share/`,
`tools/test_share_check_public.py`,
`whiteboard/app/src/share/` (canonical, shareui, i18n, publishflow),
`whiteboard/app/test/share-{canonical,i18n,publishflow}.{html,js}`.

Website: `functions/les/[token].js`, `functions/les-app/[[path]].js`,
`functions/les-api/[[path]].js`.

## Uitgesloten WIP

Presenter-modus, blank-screen, notes focus pane, algemene
whiteboard-i18n (`src/i18n*`, `locales/*`, `data-i18n`, sidebar),
`database_connect_timeout`/DB-503-handler, `__wb_open_url`,
maximize-wijziging, menu-submenu's/contextmenu/wall-clock,
website-i18n-WIP, en alle overige ~650 WIP-statusregels in de
hoofdrepo's. Ongewijzigd ten opzichte van HEAD `73a594d` /
`93b1aaf`.

## SSRF-fix bevestiging

Aanwezig in release-worktree `apps/whiteboard_window.py`:
`_share_public_origin()` (L243), `_url_matches_origin()` (L261),
`_SameOriginRedirect` (L283), `_check_public_url(url, allowed_origin)`
(L298), `ProxyHandler({})` (L318). De kwetsbare één-argumentvariant
`_check_public_url(url)` ontbreekt. `MARWANA_SHARE_PUBLIC_BASE_URL`
moet de exacte officiële HTTPS-website-origin zijn — deze origin is
de enige toegestane bestemming voor `check_public`.

## Testmatrix (uit release-worktrees gedraaid)

| Suite | Resultaat | SHARE-09 |
|---|---|---|
| Backend share+migraties+check_public | **60/60** | 60/60 |
| `share-publishflow` | **29/29** | 29/29 |
| `share-i18n` | **20/20** | 20/20 |
| `share-canonical` | **49/49** | 49/49 |
| Cloudflare Functions (ESM-load + POST→405 + no-env→503) | **OK** | OK |
| PyInstaller-build | **OK** | OK |
| Exe-smoke (port 47998) | **OK** | OK |

Exe-smoke-details: `/app/index.html`, `shareui.js`, `i18n.js`,
`publishflow.js`, `canonical.js` → 200; `__wb_share status` →
`signed_in:false`; `config` → `no_session`; `bogus` → `bad_action`;
`check_public` (`javascript:` en `https://evil.example.com`) →
`unavailable/offline` (fail-closed, geen netwerktroef daring).
Geen afwijkingen t.o.v. SHARE-09.

## Executable

Gebouwd vanuit `%TEMP%\marwanaos-share-release` met
`.venv` PyInstaller 6.22.3:

- Locatie: `%TEMP%\wb-release-dist\MarwanaOS-Whiteboard\MarwanaOS-Whiteboard.exe`
- Buildpad: `%TEMP%\wb-release-build\`
- Inhoud: alle share-modules + `core.connected` hidden imports
  (spec ongewijzigd t.o.v. SHARE-07).

## Productie-uitrolvolgorde

1. Backend-code op Render deployen (release-worktree-inhoud).
2. `alembic upgrade head` → `0011_client_token` (na `0010_publish_mode`).
3. Render-env: `MARWANA_SHARE_PUBLIC_BASE_URL` (https, exacte
   website-origin), `MARWANA_SHARE_PROXY_KEY`, database/JWT/Supabase.
4. Pages-env (Production én Preview): `SHARE_BACKEND_URL`,
   `SHARE_PROXY_KEY` (identiek aan backend).
5. Website-publicatie (Pages) —.pin op `93b1aaf` of owner-besloten
   nieuwe basis.
6. Desktop-exe installeren (build hierboven of herbouw in releaseproces).
7. Acceptatiechecklist `PRODUCTION_ACCEPTANCE.md` tests 1–17.

## Terugrol

Zie `ROLLBACK.md`: backend image-tag terugzetten;
`alembic downgrade 0010_publish_mode` → `0009_collaboration`;
Pages deployment-rollback; desktop-exe terug naar vorige build.
Alle migraties zijn niet-destructief (nullable-kolommen).

## Openstaande owner-acties

1. Beslissing website-basis: `93b1aaf` (goedgekeurd) of `f99f87f`
   (actuele branch-head, vereist hervalidatie van functions).
2. Release-overname: de release-worktree-inhoud committen/mergen
   volgens owner-proces (deze WP committe niet).
3. Productie-uitrol volgens volgorde hierboven.
4. Handmatige acceptatie tests 1–17 in echte omgeving.
