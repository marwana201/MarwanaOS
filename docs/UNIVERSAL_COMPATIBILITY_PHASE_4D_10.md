# UNIVERSAL COMPATIBILITY — FASE 4D.10
## Whiteboard Storage Integrity — BQ-2 Fix

**Datum:** 2026-12-04 · ARM64 testmachine
**Type:** Gerichte bugfix + live fault-injection. Geen commits/pushes.

---

## 1. Oorzaakanalyse BQ-2

`WebStorageBackend.save()` volgorde: `setItem(doc)` → `_writeIndex()` →
`setCurrent()`. Faalt stap 2, dan is het doc fysiek present maar
ontbreekt het in `marwanaos.wb.index` → onvindbaar in de bibliotheek;
`currentId` blijft ook ongewijzigd (stap 3 overslagen). Eerder geforceerd
herstel via "volgende successfulle save" was **onvoldoende**: `save()`
herschrijft de index uit `_index()` + het huidige doc — het verweesde
doc komt daar NIET in voor. Alleen `open()` had een reconciliatie-naslag
ontbroken.

## 2. Reproductie (vóór fix — CODE-VERIFIED + GEMETEN in 4D.8)

Fault-injectie in de nieuwe harness: `_writeIndex` gooide → doc Key
bestond fysiek, index miste de entry, `currentId` null. Browser-harness
`whiteboard/app/test/storage-bq2.{html,js}` draait op de échte
WebView2-localStorage van een geïsoleerde origin.

## 3. Gekozen ontwerp: reconciliatie (geen migratie)

`WebStorageBackend.reconcileIndex()` — idempotent, gooit nooit:

1. Enumereert alle `marwanaos.wb.doc.*`-keys (localStorage.key()).
2. Vergelijkt met index-IDs; verwijdert stale regels waarvan de
   doc-key echt verdween (regels zonder bruikbare id blijven staan —
   geen dataverlies).
3. Voor elke verweesde doc-key: parse doc-JSON, eist
   `document_id === key-id` (corrupt/mismatch overgeslagen), voegt
   `{document_id, document_name, modified_at}` toe.
4. Ruimt `currentId` op als die naar een verdwenen doc wijst.
5. Schrijft index alleen bij werkelijke drift.

**Aanroeppunten:** `DocumentStore.open()` (startup-genezing) én
`DocumentStore._reconcileIndex()` na élke flush-poging ( succes én
fout — fout-geval geneest direct als de index-write de boosdoener was;
succes-geval heeltältere verweesden direct, geen herstart nodig).

Kosten: key-enumeratie per autosave — triviaal; index-write alleen
bij drift. Geen API-contractwijziging, geen nieuw opslagformaat,
backend-interface uitgebreid met optionele methode (MemoryBackend
wordt geraakt via `typeof === 'function'`-guard).

## 4. Gewijzigde bestanden

| Bestand | Wijziging |
|---|---|
| `whiteboard/app/src/persistence.js` | `reconcileIndex()`, open()-hook, `_reconcileIndex()` + flush-punten |
| `apps/whiteboard_window.py` | `MARWANAOS_WB_PAGE` env (testpad, gevalideerd `/app/*.html`) |
| `whiteboard/app/test/storage-bq2.html` + `.js` | **Nieuw** — 32-check browser-harness met fault-injection |
| `tools/test_4d10_bq2_reconcile.py` | **Nieuw** — Python-driver |

## 5. Testresultaten A t/m J —allen GEMETEN (live WebView2)

| Test | Scenario | Resultaat |
|---|---|---|
| A | Normale opslag: doc+index+current correct | **PASS** (A1–A4) |
| B | Index-write faalt: doc fysiek, index misse, current null | **PASS** (B1–B5) |
| C | Herstart: open() vindt verweesde doc via gereconcilieerde index | **PASS** (C1–C2) |
| D | Reconciliatie: alleen geldige docs hersteld; corrupt + id-mismatch NIET geïndexeerd | **PASS** (D1–D6) |
| E | Multi-doc: fout raakt alleen nieuwe doc; A+B onaangeroerd | **PASS** (E1–E2) |
| F | Herhaalde fouten: key-count 3→4 stabiel, index 3→3, geen duplicaten | **PASS** (F1–F3) |
| G | Herstel: volgende saveconsistent; index consistent A–D | **PASS** (G1–G2) |
| H | Hernoemen/verwijderen/heropenen intact | **PASS** (H1–H3) |
| I | Autosave: exact 1 indexregel, indexgroei gestopt | **PASS** (I1–I2) |
| J | Crash-reload (nieuwe store-instantie): consistent, geen verweesden | **PASS** (J1–J2) |

**Totaal: 32/32 PASS in 43s.**

## 6. Regressie

- `wb_host_smoke.py`: **PASS** (rc=0 graceful; één eerdere run gaf
  rc=1 transient — directe rerun PASS, geen weesprocessen).
- Bestaande JS-harnessen (`test/*.html`) ongewijzigd; `persistence.js`
  blijft backwardscompatibel (nieuwe optionele methode, geen
  signature-wijzigingen).
- Volledige ~2.256-suite: **NIET GEDRAaid** (scope).

## 7. Achterwaartse compatibiliteit & gegevensintegriteit

- Bestaande docs/index onaangeroerd; reconcile voegt alleen toe wat
  fysiek als doc-key bestaat met valide, id-consistente JSON.
- `currentId`-cleanup alleen bij echt ontbrekende doc-key.
- Bekend randgeval: faalt `setCurrent` (stap 3) terwijl index slaagde,
  dan is het doc wél vindbaar in de bibliotheek maar niet auto-geopend
  — kleiner dan BQ-2, gedocumenteerd als limitation.

## 8. Resterende beperkingen

- Reconcile herstelt index-regels, maar een doc dat zó corrupt is dat
  JSON.parse faalt, kan niet met naam/modified_at worden geïndexeerd
  (bewust — niet gisseren over metadata).
- `MARWANAOS_WB_PAGE` is een testpad; in productie staat de env var
  niet (default index.html). Validate-et-beperkt tot `/app/*.html`.

## 9. Git/WIP

Ongewijzigd: ~420 uncommitted user-WIP. Delta: 2 prod-bestanden
(persistence.js, whiteboard_window.py) + 3 testbestanden. Geen commits.

## 10. Eindoordeel

**BQ-2: OPGELOST — GEMETEN.** Een mislukte indexwrite produceert
geen onvindbaar document meer: reconciliatie geneest direct bij de
volgende save-poging én bij elke startup. Geen dataverliesrisico
toegevoegd; normale autosave blijft cheap.

*Einde Fase 4D.10. Wacht op beoordeling.*
