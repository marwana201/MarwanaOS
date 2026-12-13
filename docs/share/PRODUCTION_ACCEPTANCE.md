# MarwanaOS Share — Productie-acceptatiechecklist

Handmatige tests door de owner, in volgorde. Alle tests gaan uit van
een MarwanaOS-accountlogin in Whiteboard en de-officiële website.

| # | Test | Verwacht resultaat |
|---|---|---|
| 1 | Whiteboard openen, inloggen via account | Accountstatus "ingelogd" in de Delen-dialoog |
| 2 | Les met meerdere pagina's, afbeeldingen, wiskunde en een achtergrondkleur → ⋮ → "Deel je les…" → **Momentopname** → Publiceren | Link `https://<site>/les/<token>` wordt getoond en gekopieerd |
| 3 | Link openen in een schone browser (geen account, geen MarwanaOS) | Lesviewer opent op het website-domein; **adresbalk blijft `/les/<token>`** |
| 4 | Pagina's doorlopen, zoom/pan, volledig scherm | Alle pagina's en objecten correct; achtergronden kloppen per pagina |
| 5 | Inhoudelijk visueel vergelijken met Whiteboard | Shapes, tekst, afbeeldingen, wiskundige objecten en constructies komen overeen |
| 6 | Zelfde les opnieuw delen → **Automatisch bijwerken** | Nieuwe link (of zelfde publicatie) met live-modus |
| 7 | Les bewerken en **opslaan** (flush) | Dezelfde live-link toont na refresh de nieuwe versie; niet-opgeslagen wijzigingen blijven privé |
| 8 | Oorspronkelijk document van de momentopname (test 2) wijzigen en opslaan | De momentopname-link blijft de oude versie tonen |
| 9 | "Gedeelde lessen" → publicatie **intrekken** → link opnieuw openen | Nette foutpagina "deze les is niet (meer) beschikbaar" |
| 10 | Publicatie met wachtwoord aanmaken en openen | Viewer vraagt wachtwoord; fout wachtwoord → nette weigering; uitgelogd na te veel pogingen (rate-limit) |
| 11 | Zelfde link op mobiel (smal scherm) en desktop | Viewer werkt op beide; paginanavigatie en zoom bruikbaar |
| 12 | Backend temporary onbereikbaar maken (of devtools offline) en link openen | Nette "tijdelijk niet beschikbaar"-pagina, geen blank screen of backend-details |
| 13 | Ongeldige token `/les/AAAA...(willekeurig)` | Nette foutpagina op website-domein, HTTP 404, `X-Robots-Tag: noindex` |

Acceptatie is pas "production ready" als tests 1–11 alle slagen in de
werkelijke productieomgeving (Pages-domein + Render-backend).

---

# SHARE-07 ADDENDUM — Startup-ervaring, early link & async publicatie

## Architectuur

Bij "Publiceren" genereert de desktop **vóór** hetzij contact met de
backend twee cryptografische sleutels:

- `doc_token` (uuid-v4) — idempotency-sleutel voor het document.
- `link_token` (32 random bytes → 43-char base64url, ≥256 bit) — de
  pubieke token in de URL.

Zodra `GET /share/config` de officiële `public_base_url` teruggeeft,
bouwt de client direct `…/les/<link_token>` — de link is zichtbaar en
kopieerbaar **voordat** de backend (Render cold start) klaar is. De
backend bewaart alleen de SHA-256-hash van de token; bij replay met
dezelfde `client_token`/`token` levert hij de bestaande publicatie
idempotent terug.

## Statusmachine (`share/publishflow.js`)

`preparing → starting_backend → publishing → checking_availability →
online`, met `retrying`, `failed`, `cancelled` als nevenstaten.

- `online` wordt **nooit** gezet op een backend-healthcheck — alleen
  als `check_public` de echte publieke URL (HTTP 200) laat laden via
  de Pages-Functions.
- Retries: exponential backoff (1.5s→30s) + jitter, max 14 pogingen
  voor publicatie, 8 voor beschikbaarheid. Geen oneindige loop.
- Foutclassificatie: offline/5xx/timeout → retry; auth (4xx,
  `no_session`) en validatiefouten → direct `failed`.
- Annuleren (knop of sluiten van dialoog): AbortSignal; als de
  publicatie al geregistreerd is wordt `revoke_link`(best-effort)
  aangeroepen. Sluiten tijdens publicatie annuleert — voorkomt
  half-geregistreerde publicaties.
- Tokens/URLs komen nooit in foutmeldingen of logs (`sanitize()`).

## Backend-wijzigingen (SHARE-07)

- `SharedDocument.client_token` + `ShareLink.token` (client-token) met
  idempotente replay in `create_document`/`create_link`
  (`uq_shared_doc_client_token`, per-owner uniqueness).
- `GET /share/config` → `{public_base_url}` (geauthenticeerd, geen
  secrets).
- Migratie `0011_client_token` (na `0010_publish_mode`).
- IPC-acties `config`, `check_public` (urllib GET, alleen https of
  localhost-http; geeft `{reachable, http_status}` terug, geen URL).

## Tests (geautomatiseerd)

- `share-publishflow` — **29/29**: happy path, cold start, early link
  vóór publish-ok, idempotente tokens, auth/4xx direct failed,
  beschikbaarheidsretry, onbereikbaar→failed+registered, annuleren
  pre/post registratie (revoke), token-lekkage, token-formaat,
  isRetryable-classificatie.
- `share-i18n` — 20/20 (13 nieuwe `flow_*`/hint-keys NL+EN).
- `share-canonical` — 49/49.
- Backend `test_share.py` + `test_migrations.py` — 42/42.

## Handmatige acceptatie (aanvulling op tabel hierboven)

| # | Test | Verwacht |
|---|---|---|
| 14 | Backend laten slapen (Render free tier), direct op "Publiceren" | Dialoog opent meteen; "Share-server wordt opgestart…" met pogingsteller; link verschijnt zodra config replying is met badge "Nog niet online"; status wordt "Online" als viewer laden kan |
| 15 | "Annuleren" tijdens opstarten | Publicatie gestopt; bij al-geregistreerde publicatie link direct ingetrokken |
| 16 | Publikatie-dialoog sluiten tijdens publicatie | Publicatie geannuleerd (geen halve publicatie) |
| 17 | Backend dood + website dood | Na begrensde retries "Publicatie mislukt" — geen oneindig spinneren |

## Beperkingen

- Geen hervatting na herstart van de app: sluit je Whiteboard terwijl
  een publicatie in behandeling is, wordt de publicatie geannuleerd;
  een net-gepubliceerde maar nog niet geverifieerde link kan
  server-side achterblijven (zichtbaar/verwijderbaar via "Gedeelde
  lessen").
- `check_public` vereist dat de website-functions deployed zijn;
  zonder website blijft de link "Nog niet online".

---

# SHARE-09 — Geconsolideerde RC: finale geautomatiseerde regressie

Alle suites zijn in de RC (`%TEMP%\marwanaos-share-rc` resp.
`%TEMP%\marwanaos-website-rc`) opnieuw gedraaid:

| Suite | Resultaat |
|---|---|
| Backend share+migraties | 42/42 |
| `test_share_check_public.py` (SSRF, SHARE-08) | 18/18 |
| `share-publishflow` | 29/29 |
| `share-i18n` | 20/20 |
| `share-canonical` | 49/49 |
| Cloudflare Functions (ESM-load + handler-smoke) | 3/3 OK, fail-closed |
| Exe build + smoke (post-SSRF-fix) | OK |

De SSRF-fix is bevestigd aanwezig in de RC
(`_share_public_origin`/`_url_matches_origin`/`_SameOriginRedirect`,
`apps/whiteboard_window.py`) en afwezig in de hoofdrepo-WIP — bij
release-overname de RC-versie gebruiken. Zie `SECURITY_REVIEW.md`
voor de resterende limitations (DNS-rebinding theoretical,
optionele proxy-key, geen restart-resume).
