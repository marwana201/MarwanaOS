# WP-WHITEBOARD-02 — Whiteboard Persistence & Asset Archive Integration Report

**Status:** CLOSED WITH LIMITATIONS
**HEAD:** `02000f0` → **`7256368`** · 1 code-commit + rapport · geen push.

---

## 1. Inventarisatie

De whiteboard-WIP bestond uit drie streams: **persistence/assets** (deze WP),
**GeoGebra** (WP-05x deferred), **math-animations/construct** (WP-MATH-ANIM
stream, actief user-WIP) en een kleine **conceptmap-wrap-fix**.

Al gecommit vóór deze WP: `pdf/images.js` asset-archief-backend
(`wb-asset:`-refs, `ensureAssetObjectUrl`, `isAssetRefSrc`), `archive.js`
met `ARCHIVE_READ_VERSIONS {1,2}`, shareapp-viewer (WP-SHARE-01/02/03).

## 2. Geïntegreerd (`7256368`, 9 files, +668/-49)

| Onderdeel | Inhoud |
|---|---|
| `persistence.js` | `IndexedDbBackend` — volledige documentpayload in IndexedDB (`marwanaos-whiteboard-documents`), kleine sync `_index` voor bibliotheek; `createPersistentBackend()` met automatische localStorage→IDB migratie (`migrateWebStorageDocuments`) en localStorage-fallback; `WebStorageBackend.usageBytes()`; `ORIGIN_WARN_BYTES`; async backend-API (`load/save/rename/remove`); `DocumentStore.storageInfo()` → `origin_bytes`/`last_save_error`. |
| `images.js` | `wb-asset:`-src's resolven via `ensureAssetObjectUrl` → blob-URL voor transform/canvas. |
| `quickdraw shapes.js`/`index.js` | `setAssetSrcResolver`-hook + cache-invalidatie bij src-wissel (dataURL→ref en terug). |
| `main.js` (**crafted blob**) | `createPersistentBackend()` in boot, async backend-calls (`await list/load/rename`), asset-offload debounce (400ms) + eenmalige sweep, quota/origin-opslagwarning-UI, `setAssetSrcResolver(ensureAssetObjectUrl)`, `_prefetchPdfImages()` in boot (formule-caches na heropenen). |
| `package.json` | `{"private":true,"type":"module"}` voor node-tests. |
| Tests | `storage-indexeddb-migration-test.js` (node, door WIP aangeleverd), `archive-compat-test.js` dynamische versiegrens, `tools/test_wb_storage_persistence.py` (nieuw). |

### Crafted-blob details (main.js, 23 hunks)
- **Overgenomen (13):** imports (setAssetSrcResolver, createPersistentBackend, offloadStoreAssets/ensureAssetObjectUrl), `_assetTimers`, asset-offload in prefetch + sweep in `_wire`, quota/origin warning-UI, 4× `await` op backend-calls, `origin_bytes` in status-signature + payload, `setAssetSrcResolver` + `createPersistentBackend` + `_prefetchPdfImages` in boot.
- **Uitgesloten (10):** alle GeoGebra-hunks (imports, geoOverlay, menu, _geoStatus/_geoChanged/export/import/bind/focus/drainQueue) en de `_lastMathCount` select-mode-fix (aparte whiteboard-core stream).
- Geen enkel geo-symbool in de gecachte versie; parse-case verified.

## 3. Opslagarchitectuur

```
WhiteboardDocument.toJSON() → DocumentStore.serialize()
  → IndexedDbBackend.save()  → IDB store 'documents' (volledige payload)
  → _index (memory, sync list()) + currentId in localStorage
Opslaan faalt → lastError → storageInfo() → save-status chip
  (quota-specifieke melding + origin-brede indicatie)
```

- **Geen tweede persistentielaag:** zelfde `DocumentStore`/backend-contract;
  IDB is alleen een andere backend. `.mwbd`-export ongewijzigd.
- **Assets:** inline dataURL's worden debounced geoffload naar het
  bestaande `pdf/images.js`-archief; objecten refereren `wb-asset:<hash>`;
  renderer resolved via `assetSrcResolver` → blob-URL. Ontbrekende blob →
  placeholder (geen crash).
- **Migratie:** eenmalig bij boot — alle localStorage-documenten worden
  gekopieerd en opgeruimd; bij IDB-fout blijft de bron intact en valt de
  backend terug op WebStorageBackend.

## 4. `.mwbd`-compatibiliteit

`archive.js` ongewijzigd (v1+v2 leesbaar). `archive-compat-test.js` gebruikt
nu `ARCHIVE_READ_VERSIONS` dynamisch i.p.v. hardcoded `2` — robuuster,
geen contractwijziging. `buildMwbdArchive`/`readMwbdArchive` onaangeroerd;
geo-export/import-hunksRemain WIP.

## 5. Tests & resultaten

| Test | Resultaat |
|---|---|
| `tools/test_wb_storage_persistence.py` (nieuw) | **6/6 groen** — WebStorage CRUD/index, IDB CRUD+sync-list, migratie succes+foutbehoud, createPersistentBackend IDB-pad, DocumentStore open/flush/storageInfo — alles met in-memory mocks |
| `tools/test_share_snapshot_parity.py` | **8/9 groen; 1 FAIL** — zie §7 |
| `storage-indexeddb-migration-test.js` | node-test meegecommit; **niet hier uitgevoerd** (geen node op PATH) — gedektEquivalent door Python-mocktests |
| Browser/WebView2-harnessen (storage-bq2.html e.a.) | niet gedraaid (geen browser-driver in deze sessie) |

## 6. Share-compatibiliteit

`shareapp/wb` is een frozen snapshot — onaangeroerd. De canonical
converter leest document-JSON dat qua format identiek is (`wb-asset:`-refs
bestonden al in committed `pdf/images.js`). Pariteitscontracten
(onbekende types → warning) ongewijzigd.

**Gevonden drift (gerelateerd, geen blocker):** `test_module_inventory_parity`
falt op de **untracked** math-WIP-bestanden `math/animationInteractions.js`
en `math/constructionGeometry.js` — de test scant de worktree en flagt
correct "nieuwe modules zonder shareapp-tegenhanger". Dit lost op zodra
WP-MATH-ANIM die files commit (dan ALLOWED_ABSENT of port-beslissing
nodig) — het is géén regressie van deze commit.

## 7. Bewust behouden WIP

- **GeoGebra:** `geogebra.js`, geo-hunks in `backgrounds.js`/`contextmenu.js`/
  `main.js`, geo-tests — WP-05x deferred.
- **Math-animations:** `animation*.js`, `animationInteractions.js`,
  `constructionGeometry.js` + 4 tests — WP-MATH-ANIM stream (user-WIP).
- **Conceptmap-wrap-fix:** `conceptmap/model.js` +6, `conceptmap-test.js`
  diagnostics, `conceptmap-repro.*` — aparte whiteboard-core bugfix,
  niet persistence-gerelateerd; voor owner-besluit (kleine fix + tests).
- Resterende ~308 statusregels: presentation/classroom/volume/
  windows_desktops, lifecycle/registry, tutorials, marwanacraft,
  math-anim-designs/engine/gen — verified intact.

## 8. Beperkingen

- Echte IndexedDB enkel mock-gevalideerd; node-test + HTML-harness
  dekking vereist een latere WebView2-run.
- Concurrente writes over twee tabbladen: IDB is per-origintransactioneel;
  er is geen cross-tab merge — zelfde contract als voorheen (localStorage
  was evenmin multi-tab-veilig). Geen regressie.
- Quota-fout-pad is-code + mocks getest; echte QuotaExceededError-trace
  pas in WebView2 te bewijzen.

**Stop — WP-PRESENTATION-01 niet gestart. Awaiting owner review.**
