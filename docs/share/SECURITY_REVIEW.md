# MarwanaOS Share — Security Review (WP-SHARE-08)

Onafhankelijke beveiligingscontrole van de SHARE-releasekandidaat
(`%TEMP%\marwanaos-share-rc` @ `73a594d` + website-RC @ `93b1aaf`).
Alleen lokale tests/mocks; geen externe scans, geen secrets.

## Samenvatting

| Ernst | Aantal | Status |
|---|---|---|
| Critical | 0 | — |
| High | 1 | **Opgelost** (SSRF in `check_public`) |
| Medium | 0 | — |
| Low | 2 | Opgelost (userinfo in `open`) / geaccepteerd (zie restricties) |
| Informational | 4 | Gedocumenteerd |

**Eindoordeel: SECURITY GATE PASSED WITH LIMITATIONS** — alle hoge
risico's opgelost en geregressietest; resterende restricties zijn
bewuste ontwerpadensies of niet-uit-te-sluiten theoretische risico's.

---

## 1. SSRF — `check_public` (High → opgelost)

** Bevinding (vóór fix):** `_check_public_url()` accepteerde élke
`https://`-URL (willekeurige host, poort, pad) plus `http://localhost`.
urllib volgde redirects automatisch naar willekeurige bestemmingen,
en environment-proxy's (`HTTPS_PROXY`) konden het verkeer omleiden.
Een imitteerde webview-context had een interne/netwerk-orakel
(`reachable` + `http_status`) op arbitrary hosts.

**Fix (alleen in RC):**
- Bestemming strikt LIMITED tot de official `share_public_base_url`
  (via geauthenticeerde `share_config` → `_share_public_origin()`).
- `_url_matches_origin()`: identieke scheme + hostname + poort
  (default 443/80), geen userinfo, geen alternating notaties.
- `_SameOriginRedirect`: redirects alleen binnen dezelfde origin;
  een redirect naar een andere host/poort wordt **niet** gevolgd
  (3xx ≠ 200 → publicatie blijft "Nog niet online", nooit onterecht
  `online`).
- `ProxyHandler({})`: environment-proxy's genegeerd → deterministische
  directe verbinding.
- Body wordt nooit gelezen; timeout 8s; URL/token nooit in output.

**Residual:** DNS-rebinding van de official domain is theoretisch
(TTL-wissel na validatie) — vereist compromise van de eigen DNS en
levert hooguit een reachable/status-orakel op de eigen site; geaccepteerd.
De gevalideerde host wordt niet extra gepind (complexiteit niet
rechtvaardigd voor een read-only statuscheck).

**Tests:** `tools/test_share_check_public.py` — **18/18** (host/port/
scheme/userinfo/private-IP/loopback/link-local/redirect-matrix,
zonder netwerk voor de mayoría; redirect-e2e op lokale servers).

## 2. URL- en redirectafhandeling

- `open`-actie: http/https-only, hostname vereist — **fix:**
  userinfo (`user:pass@host`) nu ook geweigerd.
- Pages `/les/[token].js`: token strikt base64url-gevalideerd;
  metadata-fouten → nette pagina's; viewer-HTML wordt escaped
  (`esc()`) en CSP is restrictief (`default-src 'self'`, geen inline
  script, `frame-ancestors 'none'`). Geen open redirect.
- Backend `/s/` + `/les/` → 307 naar `/shareapp/viewer.html?token=`
  — token alleen in query op eigen origin; viewer gebruikt 'm
  client-side voor de token-API.

## 3. Share-tokenbeveiliging

- Client-link-token: `crypto.getRandomValues(32)` → 256 bit,
  base64url (43 chars); backend eist 43–128 `[A-Za-z0-9_-]`.
- Opslag: **alleen SHA-256-hash** (`token_hash`); plaintext token
  wordt éénmalig getoond (LinkCreatedOut) — server kan 'm later
  niet teruggeven.
- Backend-fallback: `secrets.token_urlsafe(32)`.
- Resolutie via hash-index; revoked/expired/unknown/doc-inactive
  → uniforme `share_unavailable` (geen oracle).
- Geen tokens in logs/events (`_event` bewaart alleen hash-prefixen
  en metadata); `X-Share-Password`-bucket gebruikt `hash_token(token)[:16]`.
- Passwords: bcrypt-hash, per-IP+token rate-limit (10/min), header
  (nooit URL).
- `client_token` (idempotency-uuid): plaintext kolom, **per-owner**
  unique constraint; lookup altijd `owner_user_id`-gescoped →
  cross-owner replay kan nooit een fremde publicatie raken.
  (Informational: het is een idempotency-sleutel, geen credential.)

## 4. Authenticatie & autorisatie

- Alle `/share/*`-manage-routes: `get_current_auth` (bestaand
  account-JWT-systeem, geen tweede systeem).
- Owner-checks: `_owned_doc`, `create_link` (`owner_user_id`),
  `update/revoke` → `forbidden` bij niet-eigenaar.
- Publieke routes (`/public/share/{token}`): alleen token+optioneel
  wachtwoord; `link_save` eist `permission == editor` — onze
  publicatie-links zijn `viewer` → view-only afgedwongen.
- Rate-limiting: view 60/min, password 10/min per IP via `client_ip`
  (XFF alleen met `X-MarwanaOS-Proxy-Key` — niet te misbruiken
  zonder server-side secret).
- Geen credentials via proxy: functions forwarden alleen
  `X-Share-Password` + proxy-key + XFF; `Authorization`/cookies
  nooit.

## 5. Cloudflare Pages proxy

| Function | Beoordeling |
|---|---|
| `les/[token].js` | Token-regex, metadata-check, escaped HTML, strenge CSP, noindex/no-store, 405 voor non-GET |
| `les-api/[[path]].js` | Whitelist-regex `public/share/<token>[/content]` (charset sluit `..` uit), alleen GET, gefilterde response-headers, `no-store`, backend-error → 502 generiek |
| `les-app/[[path]].js` | `..`, `\`, `?#\0`, lege segmenten geweigerd; geforceerde MIME-map + `nosniff`; cache 1u (assets statisch); alleen GET |

- Geen open proxy (bestemmingen hardcoded op `SHARE_BACKEND_URL`).
- Geen backend-interne endpoints bereikbaar (whitelist + `/shareapp/`-prefix).
- `SHARE_PROXY_KEY` optioneel maar recommended — zonder key delen
  bezoekers één CF-IP rate-limitbucket (documented limitation).
- Informational: `les-app` staat percent-encoding toe in paden;
  backend `StaticFiles` normaliseert zelf (traversal-safe).

## 6. Publicatie- & retry-integriteit (`publishflow.js`)

- Idempotency: `doc_token`+`link_token` gaan mee op élke retry →
  backend replay retourneert dezelfde publicatie (getest).
- Dubbele klik: knop + radios + titel disabled tijdens flow;
  publisher is AbortSignal-gebaseerd (getest pre/post registratie).
- Annuleren ná registratie → best-effort `revoke_link`; vóór
  registratie → geen revoke nodig (getest).
- `online` alléén na `check_public` http_status===200 op de
  gevalideerde origin-URL — nooit op healthcheck (getest).
- Sluiten van dialoog → abort → cancelFlow (revoke indien nodig).
- Backoff: exp. 1.5s→30s + jitter, max 14 (publish) / 8
  (availability) pogingen — geen oneindige loop.
- Foutsanitize: URLs worden `<url>` in errors (getest).
- Limitation: geen hervatting na app-herstart — publicatie wordt
  geannuleerd; evt. registered restant is via "Gedeelde lessen"
  beheerbaar.

## 7. Productieconfiguratie-eisen

- Render: `MARWANA_SHARE_PUBLIC_BASE_URL` **moet** de definitive
  https-website-origin zijn (de SSRF-allowlist depends ervan);
  `MARWANA_SHARE_PROXY_KEY` verplicht voor correcte rate-limits.
- Pages: `SHARE_BACKEND_URL` (backend-origin), `SHARE_PROXY_KEY`
  (zelfde secret als backend).
- `alembic upgrade head` (t/m `0011_client_token`).

## 8. Gewijzigde bestanden (alleen RC)

- `apps/whiteboard_window.py` — SSRF-hardening `check_public`
  (+`_share_public_origin`, `_url_matches_origin`,
  `_SameOriginRedirect`), `open`-userinfo-check, `import urllib.request`.
- `tools/test_share_check_public.py` — **nieuw**, 18 tests.

**Let op:** de hoofdrepo-working-tree bevat nog de oude
`_check_public_url` (reikt elke https-host). De RC-fix moet bij de
echte release-overname worden meegenomen.

## 9. Testresultaten

| Suite | Resultaat |
|---|---|
| `tools/test_share_check_public.py` (nieuw) | **18/18** |
| `backend/tests/test_share.py` + `test_migrations.py` | 42/42 (ongewijzigd) |
| `share-publishflow` / `share-i18n` / `share-canonical` | 29/29, 20/20, 49/49 (ongewijzigd) |
| Exe-build + smoke | opnieuw uitgevoerd na fix (zie RC-doc) |
