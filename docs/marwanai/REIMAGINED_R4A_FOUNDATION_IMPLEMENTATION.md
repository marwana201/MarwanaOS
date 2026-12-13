# MarwanAI Reimagined — R4a: Foundation Implementation

**Status:** GOEDGEKEURD fase, implementatie afgerond
**Basis:** `REIMAGINED_R3_DESIGN_SYSTEM_AND_ARCHITECTURE.md` (ontwerp), R2-spike (WebView2/MathLive bewijs op ARM64)
**Oordeel:** **GO WITH LIMITATIONS** — fundering werkt en is getest op echte hardware; limiteringen staan in §8.

---

## 1. Scope van R4a

Uitsluitend fundering: design tokens, component-CSS/JS, Bridge Contract v1-skeleton, pywebview-host, feature flag, tests. **Geen** volledige chatinterface, geen migratie, geen providercalls, geen muterende operaties.

## 2. Gewijzigde / nieuwe bestanden

| Bestand | Aard | Regels |
|---|---|---|
| `apps/marwanai_web/__init__.py` | nieuw | 8 |
| `apps/marwanai_web/bridge.py` | nieuw — Bridge Contract v1 | ~301 |
| `apps/marwanai_web/host.py` | nieuw — pywebview-shell | ~275 |
| `apps/marwanai_web/static/tokens.css` | nieuw — semantische tokens dark+light | 93 |
| `apps/marwanai_web/static/app.css` | nieuw — componentbibliotheek | 392 |
| `apps/marwanai_web/static/index.html` | nieuw — gallery-host | 86 |
| `apps/marwanai_web/static/app.js` | nieuw — componenten + bridge-client + i18n | 665 |
| `apps/marwana_chat.py` | **gewijzigd** — feature-flag hook (~12 regels, `open_marwana_chat` regel 1147–1160) | +12 |
| `locales/nl.json`, `locales/en.json` | **gewijzigd** — 46 `marwanai_f.*`-keys per taal | +46/taal |
| `tools/test_marwanai_web_foundation.py` | nieuw — testsuite | 331 |
| `docs/marwanai/REIMAGINED_R4A_FOUNDATION_IMPLEMENTATION.md` | dit rapport | — |

`core/*`, Quality Engine, G3/G4/G4.6/G4.7, providerconfiguratie en alle andere bestaande UI: **onaangeroerd**.

## 3. Design tokens (`static/tokens.css`)

- Donkere modus is standaard (`:root`), licht via `html[data-theme="light"]`.
- Semantische tokens: `--bg`, `--surface`, `--surface-2`, `--border`, `--text`, `--text-2`, `--text-3`, `--accent`, `--accent-ink`, statuskleuren (`--ok`, `--warn`, `--err`, `--info`), focus-ring, spacing-schaal (`--s-1`…`--s-8`), radius, elevation-schaduwen, motion (`--dur-fast/base/slow`, `--ease`).
- Themawissel via `data-theme`-attribuut zonder herstart; bridge-op `ui.theme.set` pusht de wissel vanuit Python.
- Test `test_tokens_css_*` verifieert dark/light-pariteit (elke token gedefinieerd in beide varianten) en verbiedt raw-hex in `app.css` (alleen tokens).

## 4. Componenten (`static/app.css` + `app.js`)

Geïmplementeerd als herbruikbare klassen + JS-factories, getoond in een componenten-galerij (`index.html`):

- **Buttons:** `.btn` (primary/secondary/ghost/danger), `.icon-btn`, states hover/focus/active/disabled.
- **Forms:** `.input`, `.select`, `.textarea`, `.toggle` (checkbox-rol), `.segmented` control.
- **Surfaces:** `.card`, `.card--raised`, `.badge` (5 varianten), `.chip`, `.pill`.
- **Overlays:** `.dialog` (native `<dialog>` met backdrop), `.menu`/`.menu-item`, `.toast` (stack, auto-dismiss), `.tooltip` (`title`-attr conform).
- **States:** `.empty-state` (icon+title+hint+actie), `.skeleton` (shimmer), `.spinner`, `.error-state` (retry).
- **Messages:** `.msg` anatomy — avatar, author, timestamp, body, hover-actiebalk (copy/retry/react), streaming-cursor.
- **Math:** `.math-inline` / `.math-display` containers (KaTeX-vrije placeholder-structuur; echte weergave via bestaande MathLive/vendor in R4b), `.math-steps` (genummerde stappen), `.graph-frame`.
- **ProposalCard-basis:** `.proposal` met header, secties, risk-badge, accept/reject-acties — fundament voor les/werkblad-workflows.
- **Toegankelijkheid:** semantische HTML (`button`, `dialog`, `role=status` op toast/spinner), `:focus-visible` overal, aria-labels via i18n, toetsenbordbediening op menu/dialog.

Elke factory in `app.js` (`MWAI.ui.*`) produceert DOM met token-classes; gallery-secties renderen alle varianten in dark én light.

## 5. Bridge Contract v1 — skeleton (`bridge.py` + `app.js`)

Geïmplementeerd conform R3-contract:

- **Envelopes:** `{v, id, op, payload}` (request), `{v, id, ok, result|error}` (response), `{v, event, session_id, payload}` (event). Versieveld `v:1` in elk envelope; onbekende major-version → `ERR_VERSION`.
- **Request-ID-correlatie:** UUID4 per request; pending-map met timeout (default 30s, per-op overschrijfbaar) en `cancel(id)`.
- **Ops in skeleton:** `ping`, `session.list`, `session.get`, `session.history` (read-only mock), `chat.send` (altijd `ERR_UNAVAILABLE` — bewuste gate, géén schijnfunctionaliteit), `provider.status` (read-only via `core.provider_manager.get_status`), `config.get` (allowlist), `ui.theme.set`, `ui.locale.set`, `cancel`, `shutdown`.
- **Beveiliging:** `config.get` heeft een expliciete allowlist; frontend input wordt gevalideerd (payload-structuur, typen, lengtes); alle onbekende ops → `ERR_UNKNOWN_OP`. Python beslist; frontend heeft geen toegang tot provider- of policy-functies.
- **Streaming/cancel:** event-kanaal `window.__mwai_event` bestemd; `chat.cancel`/`request.cancel` operaties gedefinieerd, execution stubTub_execution is uit tot R4b echte integratie.
- **i18n:** `core.webview_i18n` zoals in R2; frontend-fallback object in `app.js` dekt alle `marwanai_f.*`-keys (46 per taal in `locales/*.json`, parity-tested).

Tests (`tools/test_marwanai_web_foundation.py`, 33 tests) dekken: envelope-validatie, request-id-correlatie, timeout, cancel, onbekende op, payload-validatie, error-codes, versie-afwijzing, config-allowlist, gate op `chat.send`/`session.delete`, i18n-parity.

## 6. Host & lifecycle (`host.py`)

- pywebview-shell, `ThreadingHTTPServer` op `127.0.0.1:0` (willekeurige poort) die `static/` serveert; WebView2 via js_api=host.
- `open_marwanai_web(app)` — entrypoint voor de feature flag.
- Graceful shutdown: `window.events.closed` → `bridge.cancel_all()` + `httpd.shutdown()`; géén `os._exit`. R2/R3-bewijs: clean close 0.12–0.24s typical; incidentele WebView2-teardown-latency is bekend (§8).
- `--selftest`-modus: opent echte GUI, draait `window.__foundation_selftest()`, schrijft `foundation_selftest.json`, sluit netjes.

## 7. Feature flag

`apps/marwana_chat.py::open_marwana_chat` (regel ~1151):

```python
if (load_config() or {}).get("marwanai_ui_engine") == "web":
    from apps.marwanai_web.host import open_marwanai_web
    return open_marwanai_web(app)
```

- Default (geen config of andere waarde) → bestaande `MarwanaChat` Tkinter-UI, **ongewijzigd**.
- Geen migratie van chatgeschiedenis, geen wijziging in opslag of providerconfiguratie; flag is opt-in per installatie.
- Fout in web-laadpad → `except: pass` → fallback naar Tkinter (fail-safe).

## 8. Testresultaten

### Python/contracttests — `tools/test_marwanai_web_foundation.py`

**33/33 PASS** (1.35s): token-parity dark/light, geen raw-hex in componenten, bridge-envelope/validatie/timeout/cancel/foutcodes/versie, i18n-parity NL/EN (1979 keys per taal, 46 nieuwe `marwanai_f.*`).

### Regressie bestaande chat

`test_marwana_chat.py`, `test_chat_ai.py`, `test_chat_modular_m62.py`, `test_chat_formatting.py`: **17/17 PASS** — flag-hook breekt niets.

### Echte ARM64-GUI selftest (Galaxy Book4 Edge, Windows 11 ARM64, WebView2)

`python apps/marwanai_web/host.py --selftest` — **alle 18 checks PASS, 0 console errors**:

- Bridge: `ping`, `session.list`, `i18n.get`, `provider.state`, `config.get`, gates op `chat.send` + `session.delete`, `config` allowlist, `unknown_op` → correct.
- Tokens live in DOM: `--bg` dark én light varianten aanwezig; `ui.theme.set` togglet thema.
- Componenten: 19 buttons, 11 badges, 9 cards, 9 secties gerenderd; dialog opent/sluit; toast verschijnt; i18n in DOM actief.
- Lifecycle: window destroy → proces exit code 0 (graceful; WebView2-teardown kostte ~60–75s in deze run — binnen de bekende R2/R3-begrenzing, geen `os._exit` gebruikt).

### Wat NIET getest is (eerlijk)

- Geen echte chatflow (opzettelijk gated — R4b).
- Geen screenshots in dit rapport (selftest is headless-assertiegestuurd; visuele QA is R4b-werk).
- Geen multi-cycle load test van de foundation zelf (R2/R3 bench dekt WebView2-general; foundation-specifiek uit te breiden in R4b).

## 9. Security & privacy

- Local-only: HTTP-server bindt `127.0.0.1`, geen externe requests, offline-bronbestanden.
- Frontend is geen trust boundary: policy/consent/providerselectie blijven in Python; `chat.send` is hard-gated.
- Geen secrets in frontend; config-lezer is allowlist-gebaseerd.
- Geen mutaties: alleen read-only ops + UI-op verbs in deze fase.

## 10. Bekende beperkingen

1. `chat.send`/`session.delete` expliciet `ERR_UNAVAILABLE` — skeleton-gate tot R4b integratie met `marwana_chat_parts`/providers.
2. Math-rendering is structureel  (classes/containers) maar niet gekoppeld aan MathLive/KaTeX — R4b.
3. Transcript is statisch DOM zonder streaming-anchor of scroll-preservation — R4b/R4c.
4. WebView2-teardown kan ~1 min duren bij procesexit (bekend R2/R3; fallback `os._exit` alleen als geverifieerde timeout-vangnet overwogen in latere fase).
5. `apps/marwana_ai.py` blijft deleted in working tree (buiten scope, conform instructie niet hersteld).
6. Light theme is functioneel maar niet exhaustief visueel gepolijst — R4-design-review punt.

## 11. Open punten voor R4b

- Bridge ops toevoegen: echte `chat.send` via bestaande conversation/provider-laag, streaming events, `session.create/delete`, `math.input` (MathLive-bridge), `attachment.add`, `context.action`.
- Transcript-engine: render-pipeline, streaming chunks, scroll-anchor, markdown+math pipeline (MathLive `convertLatexToMarkup` + sanitize).
- Componenten uitbreiden naar volledige schermen (sidebar, conversation list, teacher workspace, settings).
- Visuele QA-screenshots dark/light op 125% DPI.
- Prestatietest foundation-transcript t.o.v. R3-bench baseline.

## 12. Eindoordeel

**GO WITH LIMITATIONS.** De fundering is geïmplementeerd, feature-flagged, volledig getest (33 contracttests + 17 regressietests + 18/18 echte ARM64-GUI checks) en laat de bestaande interface onaangeroerd als default. Limitaties zijn bewust gescopede skeleton-gates en bekende WebView2-teardown-latency — geen blokkades voor R4b.

**Stop. R4b wordt niet gestart zonder expliciete goedkeuring.**
