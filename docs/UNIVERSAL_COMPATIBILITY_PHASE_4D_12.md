# UNIVERSAL COMPATIBILITY — FASE 4D.12
## Whiteboard Storage Architecture — Pre-Release Decision Audit

**Datum:** 2026-12-04 · **Type:** Architectuuraudit + beslisnotitie.
**Geen productiewijziging. Geen commits/pushes.**

---

## 1. Git-status & baseline

451 uncommitted bestanden (user-WIP, o.a. M6-6-Fase-4 math-rendering,
release R6 owner-gate, calendar, desktop-widgets). Workflows:
- `.github/workflows/whiteboard-x64-smoke.yml` — **untracked** (nog niet op remote)
- `.github/workflows/ai-tests.yml` — **untracked**
- `.github/workflows/release.yml` — **modified** (+9 regels)
- `origin/main` bevat **alleen** `release.yml` → x64-CI is nog
  **NIET daadwerkelijk gedraaid**.

## 2. Huidige architectuur (CODE-VERIFIED, consistent met 4D.8–4D.11)

`WebStorageBackend` → `localStorage` (WebView2-UDF, persistent,
private_mode=False):
- `marwanaos.wb.doc.<uuid>` — volledige doc-JSON per document
- `marwanaos.wb.index` — bibliotheekindex
- `marwanaos.wb.current` — huidige doc-ID
- `DocumentStore`: 600ms-debounce autosave → `flush()` →
  `serialize()` (sync `toJSON`+`stringify`+`utf8Len`) →
  `save()` = doc → index → current → `reconcileIndex()`
- Foutpad: `state='error'` + `lastError` + chip + host-rapport
- Waarschuwing: `STORAGE_WARN_BYTES` = 4MiB → `#storage-warn`-chip
- Export-escape: `.mwbd`-ZIP (document.json + afbeeldingen)

## 3. Samenvatting bevindingen 4D.8–4D.11

| Bevinding | Status | Bewijs |
|---|---|---|
| BQ-1 quota-plafond ~5–16MB | OPGELOST (waarschuwing+status) | GEMETEN |
| BQ-2 index/doc split-write | OPGELOST (reconcileIndex) | GEMETEN 32/32 |
| BQ-3 host-zichtbaarheid | OPGELOST (state_report velden) | GEMETEN |
| BQ-4 sync serialisatie | GEEN ACTIE (niet relevant) | GEMETEN ~20–45ms@4MB |
| Crash-recovery | PASS | GEMETEN (4D.3) |
| Origin-stability (47832) | PASS | GEMETEN (4D.5/4D.6) |

## 4. Architectuurvergelijking

| Criterium | A: localStorage (huidig) | B: IndexedDB | C: Host-side bestanden | D: Hybride |
|---|---|---|---|---|
| Capaciteit | ~5–16MB/origin (GEMETEN) | GROTER (browser-beheerd, NIET GEMETEN hier) | onbeperkt (schijf) | idem |
| Grote docs | hard plafond + warning | beter, maar NIET GEMETEN | geen plafond | complex |
| Crash-recovery | GEMETEN PASS | transacties á priori beter, NIET GETEST | atomic-write mogelijk, NIET GETEST | — |
| Async | sync stringify (GEMETEN ~30ms@4MB) | async API | async via host-IPC | — |
| Migratie | geen nodig | vereist read+write+rollback | vereist protocol+IPC | groot |
| Compatibiliteit | WebView2-native, x64/ARM64 zelfde | WebView2Chromium — idem | platform-onafhankelijk | — |
| Complexiteit | LOW (bestaand) | MID (nieuwe backend+ migratie) | HIGH (nieuwe IPC+beveiliging) | HOG |
| Regressierisico | geen | MID-HOOG | HOOG | HOOG |

**Key-inzicht:** de gemeten pain points (quota, index-integriteit,
host-zichtbaarheid, perf) zijn in A **allemaal mitigreerd of
aangetoond niet-relevant**. B/C lossen een probleem op dat voor
1.0.0-doelgroep (lesdocumenten << 4MB) niet aantoonbaar bestaat,
tegen migratie- en regressierisico's.

## 5. Migratierisico's (indien someday B/C)

THEORETISCH uit te werken: doc-ID's behouden, index→records,
legacy-key migratie bestaat al (`_migrateLegacy`), `.mwbd`-export
als escape. Onderbroken migratie vereist rollback-pad; hero-test
verplicht. **Niet nodig voor 1.0.0.**

## 6. x64-CI-beoordeling

- `whiteboard-x64-smoke.yml`: checkout → setup-python 3.13 **x64** →
  deps → `wb_host_smoke.py` → orphan-check. Veilig: geen
  productiegegevens, geen secrets (`permissions: contents: read`),
  15min-timeout, draadt op `windows-latest` (x64-native).
- `release.yml` (+9 regels, modified): fail-closed gate — smoke
  moet PASS voor release-assets.
- `ai-tests.yml`: untracked, niet in detail_ge-audit deze fase.
- **Status: BLOCKED op push** — owner moet workflows committen;
  daarna workflow_dispatch/push-run constitueert pas x64-bewijs.
  Lokale ARM64-metingen ≠ x64-CI-PASS.

## 7. Definitieve architectuurbeslissing

## ✅ OPTIE A — BEHOUDEN

**Onderbouwing:**
- Alle Structurele risico's uit 4D.8 zijn gemitigeerd (BQ-1/2/3
  OPGELOST—GEMETEN); BQ-4 is gemeten niet-relevant.
- Capaciteit volstaat voor de didactische use-case met expliciete
  waarschuwing + `.mwbd`-export als escape.
- IndexedDB/host-side introduceren migratie- en regressierisico's
  zonder aantoonbaar bestaand probleem voor 1.0.0.
- "Een waarschuwing is geen onbeperkte opslag" — correct, maar de
  alternatieven bieden voor deze scope evenmin een *garantie*; ze
  verplaatsen het plafond alleen.

## 8. Voorwaarden voor 1.0.0 (alleen documentatie/proces)

1. Beperkingen expliciet in release notes: ~4–16MB doc-plafond,
   proactieve chip, .mwbd-export als backup-pad.
2. x64-CI: workflows pushen + smoke PASS vóór release (fail-closed
   gate bestaat al).
3. Volledige ~2.256-testsuite bij codefreeze (nog niet gedraaid).
4. Optioneel pre-1.0.0: IndexedDB/host-storage als **apart
   ontwerpproject** — geen blocker.

## 9. Openstaande risico's

- Exacte quota-grens per WebView2-versie varieert (5–16MB band) —
  RIICO, mitigated door warning.
- `setCurrent`-fout (stap 3) laat doc vindbaar-maar-niet-actief —
  klein, gedocumenteerd.
- x64-CI nog niet gedraaid — **grootste open validator**.
- Volledige testsuite niet recent gedraaid — codefreeze-vereiste.

## 10. Untersuchte bestanden

`whiteboard/app/src/persistence.js`, `main.js`, `index.html`,
`styles.css`, `apps/whiteboard_window.py`, `apps/whiteboard.py`,
`tools/wb_storage_probe.py`, `tools/test_4d9/4d10/4d11*.py`,
`whiteboard/app/test/storage-bq2.*`, `perf-bq4.html`,
`.github/workflows/{release,whiteboard-x64-smoke,ai-tests}.yml`,
docs 4D.8–4D.11.

## 11. Bevestiging

**Geen productiebestanden gewijzigd.** Enkele testfiles uit
eerdere fasenallen staan er nog (test-infrastructuur). Geen
commits, geen pushes, geen releases.

*Einde Fase 4D.12. Wacht op beoordeling.*
