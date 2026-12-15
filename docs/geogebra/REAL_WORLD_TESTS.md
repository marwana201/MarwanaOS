# GeoGebra — echte desktop-validatie (WP-MARWANAOS-GEOGEBRA-04)

Datum: 2026-12-13. Omgeving: Windows desktop, pywebview + WebView2,
échte deployggb-engine via geogebra.org (internet beschikbaar).
Testdata: `MARWANAOS_DATA_DIR=%TEMP%\mw04-data` (geïsoleerd van
productie-data). Driver: HTTP-endpoints + `/__ggb_eval`
(`evaluate_js`) op de echte hosts — geen mocks.

> Eerlijkheidsnotitie: scenario's zijn via de echte engine-API
> aangestuurd, niet via muisklikken in de GUI. Wat hier "GESLAAGD"
> betekent: de echte GeoGebra-engine het gevraagde deed en de
> persistentie klopte. Pure GUI-interacties (slepen, dblklik) zijn
> afgedekt door de webapp-testsuite (84 scenario's), niet hier.

## Fase 1 — Engine end-to-end (echte GeoGebra)

| Stap | Resultaat |
|---|---|
| Host spawn (`python -m apps.geogebra_window`) | OK — `GGBPORT 47833`, WebView2 hidden |
| Engine ready (`__ggbSyncExport`/`__ggbSyncThumb` hooks) | OK na ~10–60s (cold cache langer) |
| Constructie maken via `api.evalCommand`: `f(x)=x^2-4`, `A=(-2,0)`, `B=(2,0)`, `a=Slider(-5,5,1)`, `g(x)=a*x+2` | **allemaal True** |
| Opslaan → `/__ggb_save` | OK — `.ggb` 4560 bytes, PK-zip, `geogebra.xml` bevat elements `f, A, B, a, g` (+ rest `s` uit eerdere run) |
| Download `/__ggb_download` | OK — identieke bytes, `PK\x03\x04`-magic |
| **Host kill → respawn → `/__ggb_load` → her-export** | **OK — objectlabels `A,B,a,f,g,s` identiek** |
| Overschrijven zelfde fileId (`id=` zonder prev) | OK — id behouden, mtime bumped, géén duplicaat (3 files stabiel) |
| Thumbnail `/__ggb_thumb` | OK — echte PNG 50 KB |
| `/__ggb_clone` | OK — byte-kopie → nieuw id `2b63fc8a9c6c`; `../x` → 400 |
| `/__ggb_import` | ongeldig payload → 400 `invalid_ggb`; echte `.ggb` → hersteld met fileId `imp-real`; herhaling → `exists:true` (geen overwrite) |
| Slechte fileId's (`../evil`) | 400 overal |

Nieuwe hook nodig gehad: `window.__ggbEvalCommand` /
`__ggbObjectNames` in `geogebra/app.js` (diagnostisch, zelfde
privileges als UI; localhost-webview).

## Whiteboard-route (deels live)

| Stap | Resultaat |
|---|---|
| Whiteboard-host + webapp laden | OK — `window.__wb` object |
| `geoFiles()` via `/__wb_geogebra` proxy | **OK — alle 6 echte constructies** |
| `geoInsertFile` in echt document | OK — shape + entry + echte thumb via proxy |
| Save→notify→pending→thumb-sync | Configureerbaar, maar zie incident hieronder |

## Incidenten gevonden tijdens validatie (allemaal verholpen)

1. **Poortcollisions op Windows (KRITIEK → verholpen).**
   `ThreadingHTTPServer.allow_reuse_address=True` laat op Windows een
   tweede bind op 47832/47833 *stilletjes* slagen. Twee hosts met
   aparte storage deelden het verkeer — requests splitsten
   onvoorspelbaar. Fix: `_ExclusiveServer(allow_reuse_address=False)`
   op beide voorkeurspoorten → bind-fout → `exit(2)` → parent
   hergebruikt correct (bestaand ontwerp). Live geverifieerd:
   tweede whiteboard-host geeft nu `WBERR … WinError 10048`.

2. **Onbeperkte geo-proxy (HOOG → verholpen).**
   `/__wb_geogebra/<sub>` proxiede élke subpath door naar
   `/__ggb_<sub>` — inclusief `/eval?expr=…` (willekeurige JS in de
   Studio-webview). Fix: GET-whitelist `files|thumb|download`,
   POST-whitelist `open|clone|import`. Overige → 404.

3. **Meerdere objecten op één fileId (MIDDEL → verholpen).**
   `geoPendingInsert` updatete alleen de eerste match; opslaan-als
   herleidde maar één object. Fix: `geoFindAllByFile` + alle matches
   thumb-swap/relink. 8 nieuwe testasserties (84/84 groen).

4. **`/ __ggb_eval` hangt als venster hidden is (LAAG, gedocumenteerd).**
   `evaluate_js` blokkeert zolang de WebView2-renderer het heavyweight
   deployggb-laadproces draait; `/__ggb_show` unblockte direct.
   Endpoint is diagnostisch-only; productiepaden (`/open`, `/load`)
   gebruiken eigen dispatch en zijn unaffected.

5. **Cross-instance testvervuiling (proces-les).** Tijdens de test
   draaide de échte MarwanaOS van de gebruiker; mijn-stripte hosts
   Quantity-bonden op dezelfde poorten. Gevolg: een test-insert landde
   in het échte document van de gebruiker als orphan-stash-entry.
   **Opg-geruimd** (entry verwijderd, stash=0, save gescheduleerd).
   Les: nooit testhosts op productiepoorten spawnen zonder de
   exclusieve-bind-fix; die is er nu.

## Fase 2 — Multi-monitor / DPI

- Machine heeft **1 monitor, 1536×864, scale 1.25** (uit
  `EnumDisplayMonitors` + WebView2 `device-scale-factor=1.25`).
- Live dock getest: `/__ggb_dock` met `x=-9999` → window.clamp via
  `_clamp_dock` (nieuwe `_virtual_screen()` via `GetSystemMetrics`
  76–79) → posities buiten beeld impossível; normale dock 900×700
  accepted en toegepast (innerWidth 771 CSS-px).
- JS-kant `geoOpenLive` gebruikt nu `availLeft/availTop` i.p.v.
  kale `availWidth` (per-scherm vs virtueel desktop).
- **NIET getest** (hardware afwezig): twee monitoren, gemengde
  resoluties, vensters over monitors slepen, andere DPI-schalen.
  Code is monitor-neutraal (virtuele-desktop-coördinaten + clamps),
  maar hardware-verificatie blijft open.

## Fase 4 — Prestaties (echte engine)

| Meting | Waarde |
|---|---|
| 80 objecten aanmaken (60 punten + 20 functies) | 2.5 s (~31 ms/obj) |
| `.ggb` export base64 | 0.08 s (7 KB) |
| Thumbnail genereren | 0.19 s (124 KB PNG) |
| `/__ggb_save` POST | 0.03 s |
| `/__ggb_load` POST (queued) | 0.06 s; engine-toepassing async |
| Her-export na reload | 0.01 s; 80/80 elements intact |
| Processen | 1 python-host + 5 msedgewebview2 (browser/gpu/network/storage/renderer) — normale single-instance footprint |

Great constructies: geen meetbare degradatie op 80 objecten;
GeoGebra's eigen renderer is de beperkende factor, niet onze brug.

## Fase 7 — Regressie (deze sessie)

| Suite | Resultaat |
|---|---|
| `geogebra.html` (webapp) | **84/84** |
| `test_geogebra_studio.py` | **19/19** |
| `history-unified` | 56/56 |
| `archive` | 33/33 |
| `math-integration` | 39/39 |
| `conceptmap` | **71 geslaagd / 10 mislukt + suite-crash — VOORAFGAANDE WIP-breakage, niet geo**: `#tb-cmap` heeft geen listener in `src/` (conceptmap is untracked WIP van een parallelle workstream; toolbar-knop is verplaatst naar het geoExtras-menu, test nog niet bijgewerkt). Geen geo-codepad aangeraakt. |

## WP-05A — Final hardening (dec 2026)

Kleine afgebakende fase: `/__ggb_eval`-bounding, shutdown-fix,
hardware-hercheck, regressie. Echte hosts, geen mocks.

### `/__ggb_eval` — begrensde executie (live geverifieerd)

| Scenario | Resultaat |
|---|---|
| Engine laden, venster **hidden** | `state=timeout` na ~5.2s, `ok=false`, `window_state=hidden` — **geen hang meer** (was: oneindige block) |
| Venster getoond + engine klaar | `state=ok`, ~0.6s, echt resultaat |
| `expr` leeg | `state=empty_expr`, `ok=false` |
| Ongeldige JS | `state=eval_error`, `ok=false` |
| 5 gelijktijdige evals | allemaal correct binnen ~0.1s |
| `timeout`-param | geclamped 1–60s (default 15s) |
| `/__ggb_load` (POST) | zelfde bounded helper — synchronische `evaluate_js` daar ook weg |
| `_autosave_on_close` | bounded (8s export / 5s thumb) — sluiten tijdens engine-load blokkeert niet oneindig |

Antwoordvorm: `{ok, result, state, window_state}` met
`state ∈ no_window|empty_expr|timeout|eval_error|ok`.
Een timeout rapporteert **nooit** succes. De Studio-UI blokkeert
niet — alleen de daemon-eval-worker kan "vastzitten" en wordt
automatisch losgelaten na de timeout (pywebview's evaluate_js
zelf is niet afbreekbaar; de HTTP-response wacht er niet op).

### `/__ggb_shutdown` — defect gevonden & opgelost

- **Voor**: POST → 204, maar proces bleef leven (port 47833
  LISTENING) — `destroy()` vanaf de HTTP-thread blokkeerde
  (zelfde GUI-thread-semantiek als `evaluate_js`).
- **Fix**: daemon tracht `destroy()`; **onafhankelijke**
  fallback-thread doet `os._exit(0)` na 5s als het proces nog
  leeft (works ook als `destroy()` hangt).
- **Live geverifieerd**: host + WebView2-processen weg <8s na POST.

### Fase 2 — hardware-hercheck

- `EnumDisplayMonitors`: **1 monitor** (1536×864, scale 1.25) —
  ongewijzigd. Dual-monitor-validatie blijft **open**
  (hardware-afwezig; geen simulatie gepresenteerd als test).
- Dock-pad opnieuw code-gereviewd: `_clamp_dock` +
  `_virtual_screen` + `availLeft/Top` intact.

### Fase 3 — UX / i18n

- `whiteboard.geo.*` (15 keys) + `whiteboard.ctx.geo`:
  **volledige pariteit** `locales/nl.json` ↔ `locales/en.json`.
- `i18n-nl.js` is NL-only by design (test/offline-fallback;
  de host-bridge `window.t` levert EN in productie).
- Geen reproduceerbare UX-defecten gevonden in de bestaande
  workflows (allen in WP-02/03/04 live gedekt).

### Fase 4 — Definitieve regressie

| Suite | Resultaat |
|---|---|
| `geogebra.html` | **84/84** |
| `test_geogebra_studio.py` | **19/19** |
| `history-unified` | 56/56 |
| `archive` | 33/33 |
| `math-integration` | 39/39 |
| Proxy-whitelist + exclusieve bind | intact (code + live-checks WP-04) |
| Conceptmap | **buiten scope** — ongetrackte WIP, niet aangeraakt |

## Bekende beperkingen (ongewijzigd + nieuw)

- `/__ggb_eval` is bounded (WP-05A) maar `evaluate_js` zelf is
  niet afbreekbaar — bij hidden+loading blijft de worker hangen
  tot de renderer vrij is; de HTTP-response komt na de timeout.
  Productiepaden (`/open`, `/load`, `/save`) gebruiken eigen
  dispatch en zijn unaffected.
- Multi-monitor/DPI-varianten:onverifieerd (1-monitor machine).
- GUI-wisselwerk (slepen/dblklik) niet desktop-geautomatiseerd;
  model-niveau afgedekt.
- `.ggb`-bestanden in `.mwbd` = eigen constructies van de gebruiker
  (licentie-ok, zie LICENSING.md).
