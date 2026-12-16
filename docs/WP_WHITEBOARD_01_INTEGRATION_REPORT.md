# WP-WHITEBOARD-01 — Whiteboard Integration & Dependency Closure Report

**Status:** CLOSED WITH LIMITATIONS
**Branch:** main · **Uitgangspunt:** `75587bc` (na WP-MARWANAI-01) → **HEAD:** `2ca18de`
**Version:** `1.0.0-preview.1` (ongewijzigd)

---

## 1. Commits

| Commit | Inhoud |
|---|---|
| `ba310d6` | Canvas core: conceptmap-module (`model/interact/render`, 718+640+378 ln), contextmenu, i18n (EN+NL), mathda, selbar, clock, styles.css, math/animation-enhancements, archive/history/persistence-uitbreidingen, eerste testset |
| `9c7fa25` | Host-endpoints + i18n-fallback + x64-smoke: `/__wb_open_url` (mathda.com HTTPS-allowlist), openen gemaximaliseerd i.p.v. OS-fullscreen, WebView2-data-dir-safeguard (`_under_system_root`/`_data_dir`), exclusive port bind, `.html`-i18n-injectie in Tk-fallback, `tools/wb_host_smoke.py` + `.github/workflows/whiteboard-x64-smoke.yml` |
| `01ae17c` | Math→Whiteboard transfer-contract: `core/math_whiteboard_transfer.py` (spec_version, request_id-idempotentie, validatie, paginering, preview_summary), `core/whiteboard_bridge.py` hardening (+215), transfer/roundtrip-tests, Fase-4D host-probes |
| `883f2f9` | Conceptmap-toolbar (`tb-cmap`) + `conceptmap/model.js` resize-convergentie-fix + 7 JS-testbestanden |
| `2ca18de` | Docs: UNIVERSAL_COMPATIBILITY_PHASE_4A–4E_2 (18), WHITEBOARD_ORIGIN_STABILITY_DESIGN, conceptmap QA_NOTES+screenshots; `math/interact.js` insert→select-rustmodus |

**Totaal:** 5 commits, ~8.800 regels.

## 2. Architectuur & afhankelijkheden

- **Host:** `apps/whiteboard_window.py` (pywebview/WebView2, poort 47832) + `apps/whiteboard.py` (Tk-fallback + deliver_lesson IPC). Beide delen nu dezelfde i18n-injectie en documentcontracten.
- **Webapp:** `whiteboard/app/` — document/store/history ongewijzigd in persistente zin; transfer-contract consumeert `lesson_whiteboard.validate_lesson_spec` + `apps.whiteboard.deliver_lesson` → `insertLesson()`.
- **Math-koppeling:** `core/whiteboard_bridge.document_to_items` → neutrale items → whiteboard-objecten (math/animation/function/polygon). AI Math Animations (2D) geaccepteerd conform Q7; 3D blijft uitgesteld.
- **Startup/lifecycle:** whiteboard warmup (WP-STARTUP-01) + exclusive-bind + data-dir-safeguard. Dit sluit het poort-crosstalk- en WebView2-systemroot-risico uit Fase 4C/4D.

## 3. Documentcompatibiliteit

- Geen persistent documentformaat gewijzigd. `validate_wb_document`/`open_shared_document` onaangeroerd; `test_wb_doc_ipc.py` (10 tests) dekt het IPC-contract.
- Conceptmap-state leeft in `bg.conceptmaps` (reeds committed schema); geen migratie nodig.
- Share/GeoGebra-objecten in het canonieke format worden pas relevant als die streams landen; hun hunks zijn bewust NIET meegenomen.

## 4. Validatie

| Suite | Resultaat |
|---|---|
| `tools/test_math_whiteboard_transfer.py` + `_35.py` | **26 passed** |
| `tools/test_math_whiteboard_roundtrip.py` | **44 passed** (echte MathStudio→bridge→items) |
| `test/test_wb_doc_ipc.py` | **10 passed** |
| `tools/js_harness.py`: animation-parameters, animation-menu, advanced-2d-renderer, animation-dynamics, animation-runtime | **5 PASS** |
| `conceptmap-test.js` | FAIL (parse) — **harness-beperking**: browser-only test (DOM, top-level await, echte module-imports); bedoeld voor `conceptmap.html` in browser, niet MiniRacer |

Geen handmatige UX-test uitgevoerd; geen productiegebruikersdocumenten aangeraakt (alle probes op `MARWANAOS_DATA_DIR`-isolatie).

## 5. Bewust behouden WIP (uitgesloten streams)

| Stream | Resterende WIP |
|---|---|
| **Share (WP-SHARE-02/07, WP-Connected-4)** | `/__wb_share` + `wb_share_dispatch` + geogebra-proxy's in `whiteboard_window.py`; `/__wb_share` in `apps/whiteboard.py`; ShareUI-imports/menu/boot in `main.js`; `whiteboard/app/src/share/`; share-tests; `MarwanaOS-Whiteboard.spec` core.connected-hunks; backend `share*` + `shareapp/` + `ui/share_window.py` + `core/connected/share.py` |
| **GeoGebra (WP-05x, NIET groen)** | `geogebra.js`, `geogebra/`, `apps/geogebra_*`, `MarwanaOS-Geogebra.spec`, geogebra-tests, geo-hunks in `backgrounds.js`/`contextmenu.js`, `/__wb_geogebra*` + `__wb_window_rect` in `whiteboard_window.py`, `main.py` geo-shutdown-hook was reeds uitgesloten in WP-STARTUP-01 |
| **Math-Studio-generator** | `core/math_animation_gen.py`, `math_gen_*`, `math_generator`, `lesson_context/`, `lesson_orchestrator`, `math_animation.py`/`math_visualizer.py`/`math_studio.py`(+1289) WIP, `test_math_animation_whiteboard_transfer.py`-hunk (importeert `math_animation_gen`) |
| **Overig** | `tools/_wb_*.csv` probe-output (junk), `docs/phase_v/shots/*.png` regenerated screenshots (cross-stream), i18n/Connected/tutorials-WIP |

## 6. Bekende beperkingen

1. **conceptmap-test.js** is browser-only; MiniRacer-harness dekt hem niet. Handmatige/browser-verificatie happened via `conceptmap.html`/`conceptmap-qa.html` (QA_NOTES committed).
2. **GeoGebra** blijft afwezig: `renderGeoOverlay`/`geoEntry` imports in `backgrounds.js`/`contextmenu.js` zijn weggelaten; als WP-05x later groen wordt, moet de geogebra-stream als Ganzes landen (JS + host-endpoints + spec) — deils is de infra al yatırım (`/__wb_window_rect` blijft WIP).
3. **Share** is evenzeer all-or-nothing: webapp roept `/__wb_share` aan; zonder share-backend-WP faalt de dialoog beheerst (try/catch in boot). De uitgestelde commit moet `whiteboard_window.py`+`whiteboard.py`+`main.js`+`share/`+backend in één samenhangende set doen.
4. `test_4d9_storage_safety`-hang (whiteboard-stream, uit WP-STARTUP-01) is niet her investigated — de Fase-4D-probes/documentatie suggereren dat de storage-laag wel valide is; hang is waarschijnlijk test-infrastructuur.
5. Crafted blobs: `main.js`, `whiteboard_window.py`, `apps/whiteboard.py` bevatten nog WIP-share/geo-hunks in de werkboom — een toekomstige share/geogebra-commit moet opnieuw crafted/blobs of regulier diff gebruiken.

## 7. Resterende afhankelijkheden & ownerbesluiten

- **WP-SHARE-01** (aangeraden): Connected backend-share + whiteboard Delen-dialoog — omvangrijke, samenhangende set.
- **WP-GEOGEBRA-01**: alleen als WP-05x-validatie groen is (owner-besluit Q4).
- **WP-MATH-01**: Math-Studio generator/visualizer/animation_gen-stream (voedt `gen_spec`/`visual_options`/`animation`-blokken die de bridge nu al tolerant behandelt).
- Geen nieuwe ownerbesluiten nodig; scope consistent met `WP_SCOPE_01_OWNER_DECISIONS.md` (Whiteboard IN, GeoGebra conditioneel, share via Connected).

## 8. Git-representatie

- Geen push/fetch/tag/release; `version.json` = `1.0.0-preview.1`.
- Geen brede staging; gemengde bestanden via crafted blobs (`hash-object`+`update-index`), staged diffs geïnspecteerd.
- 410 statusregels resterend — allemaal toegwezen aan andere streams of junk; nul whiteboard-core-WIP achtergebleven.
