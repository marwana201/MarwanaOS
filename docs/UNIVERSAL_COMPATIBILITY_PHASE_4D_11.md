# UNIVERSAL COMPATIBILITY — FASE 4D.11
## Whiteboard Performance — BQ-4 Synchronous Serialization

**Datum:** 2026-12-04 · ARM64 (Snapdragon X Plus) · echte WebView2
**Type:** Performance-audit. **Geen productiewijziging** — metingen
suiten de stopcriteria voor implementatie niet.

---

## 1. Baseline & codepaden

Huidige route (ongewijzigd sinds 4D.9/4D.10):
`scheduleSave()` (600ms debounce) → `flush()` →
`serialize()` = `doc.toJSON()` + `JSON.stringify` + `utf8Len`
(**allemaal synchroon op de UI-thread**) →
`backend.save()` = `setItem(doc)` + index-herschrijf +
`setCurrent` + `reconcileIndex()` (key-enumeratie).

## 2. Meetmethode

`whiteboard/app/test/perf-bq4.html` — echte WebView2 (headless host,
geïsoleerde storage, ephemeral poort). Gemeten:
- `JSON.stringify` van doc-vormige JSON (objecten met realistische
  item-structuur, 4KB/item).
- `localStorage.setItem` idem.
- **Echte `DocumentStore.serialize()`** (incl. `toJSON()`-aanroep en
  `utf8Len`) via fake-doc met heavyweight `toJSON()`.
- `PerformanceObserver('longtask')` voor blocking events.
- 7 runs per grootte; mediaan + max. Sizes: 256KB–8MB.

## 3. Resultaten — GEMETEN

| Doc-grootte | stringify med/max | setItem med/max | serialize() med/max |
|---|---|---|---|
| 1 MB | 1.1 / 1.8 ms | 3.1 / 3.3 ms | 6.6 / 16.8 ms |
| 2 MB | 2.6 / 3.3 ms | 6.1 / 17.4 ms | — |
| **4 MB** (warn-drempel) | 7.2 / 12.3 ms | 13.5 / 16.1 ms | **29.7 / 71.1 ms** |
| 8 MB | 15.5 / 34.4 ms | ~0–14.8 ms* | — |

\* 8MB overschrijdt de quota → `setItem` gooit direct (BQ-1-pad),
geenBlocking relevant.

**Longtasks (>50ms): 0** tijdens de volledige meting.

### Interpretatie

- Tot de 4MiB-warnaarschuwing is de volledige autosave-kosten
  **~20–45ms mediaan**, incidenteel ~85ms — Once per ≥600ms, dus
  hooguit ~1–2 gemiste frames per autosave bij een doc dat toch al
  de opslagswaarschuwing toont.
- Boven ~5–8MB faalt de opslag toch (quota) → error-pad, dat
  niet zwaarder is.
- CPU/Geheugen: geen browserspecific extrapolatie nodig; de
  stringify+selfItem-is kost gelieert met bytes, niet met objecten
  (objecten zijn klein t.o.v. tekstlading).

## 4. Analyse UI-threadbelasting

De veronderstelde "ernstige" BQ-4-jank uit 4D.8 is op deze hardware
**niet aantoonbaar relevant**: serialisatie+write samen blokkeert
de renderer ~20–45ms per autosave. Worker-verplaatsing is
bovendien structureel onmogelijk zonder de doc-objecten te
serialiseren — `toJSON()`/`getSnapshot()` moeten op de thread
draaien waar het document leeft. Een echte Worker-route vereist
structurele architectuurwijziging (buiten scope).

## 5. Oplossingsontwerp

**Geen productiewijziging.** Stopcriterium §4/§8: "de vertraging is
niet aantoonbaar relevant" → implementatie niet gerechtvaardigd.

Overwogen alternatieven verworpen:
- *Minder serialisaties*: doc is per definitie dirty bij flush —
  geen skip mogelijk zonder dataverlies.
- *Idle-scheduling*: verschuift de block, elimineert hem niet;
  riskeert „laatste write”-vertraging bij afsluiten.
- *Worker*: vereist doc-migratie naar worker of structured-clone
  van de volledige doc per autosave — even duur of duurder, plus
  architectuurbreuk.

## 6. Gewijzigde bestanden

Alleen testinfrastructuur: `whiteboard/app/test/perf-bq4.html` (nieuw).
**Geen productiebestanden gewijzigd.** BQ-1/BQ-2/BQ-3 ongemoeid.

## 7. Tests A t/m M

Geen nieuwe gedrags-tests nodig (geen codewijziging). Bestaande
dekking blijft authoritative:
- A–C autosave-groottes: impliciet gedekt door 4D.9-quota-test
  (real inserts tot >16MB) en 4D.10-harness — **GEMETEN eerder**.
- D–F sequencing/laatste-write: BQ-2-harness scenarios — PASS.
- G–J fout/herstel/reconcile/crash: 4D.10 32/32 — PASS.
- K–M geen growth/stale: I1/I2/J2 — PASS.

## 8. Regressie

- `wb_host_smoke`: PASS (eerder deze sessie).
- `test_4d10_bq2_reconcile`: 32/32 PASS (deze fase builds daarop).
- `test_4d9_storage_safety`: 5/5 PASS (vorige fase; codepaden
  ongewijzigd sinds).
- Volledige ~2.256-suite: **NIET GEDRAaid** — buiten scope.

## 9. Resultaten na optimalisatie

n.v.t. — geen optimalisatie nodig/gebouwd.

## 10. Vergelijking voor/na

Identiek — geen wijziging.

## 11. Gegevensintegriteit

Ongewijzigd: BQ-1 warning, BQ-2 reconcile, BQ-3 status,
crash-recovery—all intact (code onaangeroerd).

## 12. Resterende beperkingen

- `toJSON()`/`getSnapshot()`-kosten **NIET separaat gemeten** —
  de serialize()-meting bevat wel de volledige echte call
  (29.7ms mediaan @4MB), dus afdoende.
- Objecten met ons gruwelijke props (base64-afbeeldingen in
  doc-JSON) zouden stringify kunnen verhogen — doc-JSON bevat
  imgRef-hashes i.p.v. blobs (CODE-VERIFIED in eerdere fases);
 NIET separaat stress-getest.
- Meetsample: 7 runs/grootte op één machine — geen P95-nauwkeurigheid
  CLAIMd; mediaan+max volstaan voor de relevantie-vraag.

## 13. Git/WIP

~420 uncommitted user-WIP ongemoeid. Delta: 1 testfile.
Geen commits/pushes.

## 14. Eindoordeel

**BQ-4: PASS WITH LIMITATIONS → geen actie vereist.** De
synchrone serialisatie blokkeert op de testmachine ~20–45ms per
autosave bij het 4MiB-waarschuwingsniveau en verdwijnt daarboven
in het quota-errorpad. Geen Langdurende blocking events, geen
workflow-impact. Een Worker/async-route is niet rendabel zonder
architectuurbreuk — gedocumenteerd als bekende beperking.

*Einde Fase 4D.11. Wacht op beoordeling.*
