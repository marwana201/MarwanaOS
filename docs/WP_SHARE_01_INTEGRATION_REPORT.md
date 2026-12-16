# WP-SHARE-01 — Whiteboard Sharing & Public Viewer Integration Report

**Status:** CLOSED WITH LIMITATIONS
**Branch:** main · **Uitgangspunt:** `201c69e` → **HEAD:** `ed7cd83`
**Version:** `1.0.0-preview.1` (ongewijzigd) · Geen push, geen deploy, geen migratie uitgevoerd.

---

## 1. Commits

| Commit | Inhoud |
|---|---|
| `fde4895` | Backend: `publish_mode` (snapshot immutable / live updatable), `client_token`-idempotency (migraties 0010/0011), `/share/config`, canonieke `/les/<token>`-URL, client-link-tokens (≥256-bit, sha256-only), `X-MarwanaOS-Proxy-Key`-gated XFF-trust, share.html-i18n (**12 files, +537**) |
| `be20c77` | Desktop-client: `ShareService.publish_document`/`share_config`/`list_publications`, `AccountClient`-uitbreidingen, share_window beta-gate + lifecycle (**3 files, +111**) |
| `a8f373c` | Whiteboard share-module: `share/{canonical,i18n,publishflow,shareui}.js`, pdf/images asset-exports, **crafted** main.js + whiteboard_window.py (/__wb_share), fallback-handler, 3 JS-testsuites (**14 files, +2352**) |
| `0bd7471` | Publieke viewer: `shareapp/` frozen wb-app + viewer.{html,css,js}, unsupported-chip uitbreding naar conceptmap/geogebra-extensions (**65 files, +23846**) |
| `8f632bf` | `test_e2e_workflows.py` — 20 e2e-tests over volledige Connected API (**+689**) |
| `ed7cd83` | Docs: share deployment/security-referenties (**6 files, +681**) |

## 2. Architectuur

```text
Whiteboard (main.js ShareUI)
  → POST /__wb_share  (whiteboard_window.py dispatch, 40MB cap)
  → core.connected.share.ShareService → AccountClient
  → FastAPI /api/v1/share/* (auth-JWT, snapshots versies, tokens sha256)
  → share_storage (local disk / S3-compat)
Publiek: website /les/<token> → Pages-Function → backend
  → 307 → /shareapp/viewer.html?token=… (of backend /les/ self-hosted)
  → viewer.js → wb/app (frozen read-only renderer) → GET /api/v1/public/share/<token>
```

**Publish-model:** desktop makes canonical JSON → `publish`-actie → `create_document(publish_mode)` + `create_link` in één logische stap. `client_token`/`link_token` maken retries idempotent (Render cold-start). `online`-status pas na echte HTTP-200 op de publieke URL. Snapshot = immutable (`snapshot_immutable` op save); live = `save_live` met optimistic concurrency (`base_version`).

**Tokens:** link-tokens ≥43 base64url-tekens, client-gegenereerd toegestaan; alleen sha256 opgeslagen; replay op zelfde doc = idempotent, andere doc = `token_in_use` (409). Vroeg getoonde URL is operationeel zodra backend de link registreert.

## 3. Objecttypeninventaris (WP §3)

| Objecttype | Canonical | Viewer-rendering | Status |
|---|---|---|---|
| `wb.shape` (draw/highlight/geo/line/arrow/text/note/image) | ✓ record+props | ✓ frozen QD-engine | OK |
| `wb.asset` (beeldassets, incl. `wb-asset:`-IDB-resolutie bij publish) | ✓ inline dataURL | ✓ | OK |
| `wb.math` (~27 types, incl. animation-objecten) | ✓ extensions.math.objects | ✓ frozen math/-module (20 files) | OK |
| `wb.pdf` (PDF-pagina-laag) | ✓ + blob als wb.image | ✓ pdfLayerFor | OK |
| `wb.image` (formule/pdf-caches) | ✓ ref+dataURL | ✓ ShareImageArchive | OK |
| `extensions.conceptmap` | ✓ pass-through | ✗ geen renderer in frozen wb-app | **WARN** — chip added |
| `extensions.geogebra` | ✓ pass-through | ✗ (preview-image rejst als wb.shape mee) | **WARN** — chip added |
| onbekende `o.kind` / shape-`type` | ✓ nooit weggelaten | chip + console.warn | OK (veiligheidswaarschuwing behouden) |

**Gedane uitbreiding:** `viewer.js unsupportedReport()` telt nu ook `extensions.conceptmap` (nodes) en `extensions.geogebra` (objects) — voorheen onzichtbaar stil. Canonieke data blijft onaangeroerd.

**Bewuste beperking:** de shareapp-wb-app is een bevroren snapshot (geen `conceptmap/`-module). Volledige conceptmap-weergave vereist een WP-SHARE-02-port van `conceptmap/{model,render,interact}.js` (1745 ln) + GeoGebra-renderer — data gaat niet verloren, er wordt expliciet voor gewaarschuwd.

## 4. Backend & deploymentcontracten

- **Migraties:** 0010 (`publish_mode`) → 0011 (`client_token` + owner-scoped unique index). Beide overwrite-vrij, nullable — backwards compatibel. **Moeten bij deploy gedraaid worden.**
- **`/share/config`**: geeft `share_public_base_url` terug (geen secrets) voor de desktop-"early link".
- **Canonieke URL:** `/les/<token>` (website) + backend `/les/` en `/s/` (307 → viewer) voor dev/self-hosted.
- **Proxy-auth:** `client_ip()` vertrouwt XFF/CF-Connecting-IP alleen met geldige `X-MarwanaOS-Proxy-Key` (`share_proxy_key`, constant-time-ish, leeg = nooit trust). **Render + Pages-Function moeten dezelfde key geconfigureerd hebben, anders vallen alle visitors in één rate-limit bucket.**
- **`share_public_base_url`** moet HTTPS zijn (config-waarschuwing afgedwongen).
- **Rate limits:** share-view 60/min, password 10/min per client-IP.

## 5. Validatie

| Suite | Resultaat |
|---|---|
| `backend/tests/test_share.py` (+15 nieuwe publish/idempotency-tests) | **42 passed** (incl. migrations) |
| `backend/tests/test_e2e_workflows.py` | **20 passed** |
| `py_compile` staged Python | OK |
| `canonical.js` + `publishflow.js` MiniRacer-load + `validateCanonical` smoke | **OK** (onbekend kind geduld, format-version gevalideerd) |
| `import app.main` | OK (dev-config warnings only) |
| JS-browser tests (`share-*-test.html`) | **Niet gedraaid** — browser-runner suites; canonieke+p adherentie headless gevalideerd |

Geen productiebackend, migratie, deploy of live share-data aangeraakt.

## 6. Crafted-blob isolatie

- **`apps/whiteboard_window.py`**: HEAD + alleen share (`MAX_SHARE_PAYLOAD`, `wb_share_dispatch`, `_check_public_url`, `/__wb_share`-handler). Uitgesloten: alle geogebra-proxy/notify/window-rect, OS-fullscreen-refactor, `_fs_on`-herstelpad, imports `subprocess`/`urllib`.
- **`whiteboard/app/src/main.js`**: HEAD + ShareUI-import, 2 menu-items, boot-blok. Uitgesloten: geogebra (imports/bind/export/import/drainQueue), IndexedDB-persistence (`createPersistentBackend`, `offloadStoreAssets`, storage-warnings, `await backend.load`), `setAssetSrcResolver`, `_prefetchPdfImages`-bootfix, math-select-tellfix, `origin_bytes`-reporting.
- **`pdf/images.js`** heel meegenomen (assetRefHash e.a. = canonical-dep; hunks zijn uniform asset-gerelateerd).
- **`backend/app/main.py`** hele bestand was één schone share-hunk.

## 7. Bewust behouden WIP (niet-share streams)

- **GeoGebra** (WP-05x): `geogebra.js`, geo-hunks in whiteboard_window/main.js, `apps/geogebra_*.py`, `__wb_geogebra*`, `__wb_window_rect`, geo-registry.
- **IndexedDB-documentopslag**: `persistence.js`-hunks, `images.js`, `contextmenu.js`, `backgrounds.js`, `conceptmap/model.js`, quickdraw `shapes.js`/`index.js`, `animationPreviewApp.js`, archive/storage-tests —ssen met de asset-archiefstream.
- **i18n-locales**: `locales/*.json`-residuals → WP-I18N-02 (share.html gebruikt self-contained `i18n.js`-dict; witbehoefte is nihil).
- **Overig**: `classroom_quiet`-config, presentation/display-guard/tutorials/install_history/`deps`-rest, `nul`-artifact (0-byte, niet gecommit).

## 8. Bekende beperkingen & vervolg-WP's

1. **WP-SHARE-02 (conceptmap/weergave):** conceptmaps en GeoGebra-objecten renderen niet in de publieke viewer — data-preservatie + warning-chip zijn gemonid; volledige renderer-port is apart WP.
2. **`shareapp/wb/app/src/share/canonical.js`** is een snapshot-kopie zonder de `wb-asset:`-resolutie — alleen viewer-sidefuncties worden gebruikt (`canonicalPageToPageJson`/`canonicalImages`); drift-risico documenteren of bij WP-SHARE-02 synchroniseren.
3. **`nul`-bestand** in `shareapp/wb/app/src/` (Windows-artifact) blijft untracked — opruimen bij volgende whiteboard-WP.
4. **Browser-tests** van de share-JS-suites zijn niet in CI gemigreerd;(headless) MiniRacer-dekt alleen module-load/validatie.
5. **Live-share E2E** (desktop→backend→viewer roundtrip) is API-getest maar niet end-to-end met echte WebView2 — optionele handmatige controle: publiceer een les met conceptmap+formule, open `/les/<token>` incognito, verifieer weergave + warning-chip.

## 9. Deploymentvoorwaarden (geen execute)

1. `alembic upgrade head` (0010+0011) op de Render-DB.
2. `SHARE_PROXY_KEY` identiek op Render-backend én Cloudflare Pages-Function.
3. `SHARE_PUBLIC_BASE_URL=https://<domain>` correct HTTPS.
4. Pages-routes `/s/*` en `/les/*` → backend (of backend direct serveren).
5. Share-app static mount is conditioneel (`is_dir()`) — werkt direct na deploy.

**Eindstatus: CLOSED WITH LIMITATIONS** — Share-kern is volledig geïntegreerd; resterende gaten (conceptmap-rendering, browser-testautomatisering) zijn expliciet aan WP-SHARE-02 toegewezen.
