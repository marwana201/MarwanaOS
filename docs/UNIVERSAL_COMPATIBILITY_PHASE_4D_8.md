# UNIVERSAL COMPATIBILITY — FASE 4D.8
## Whiteboard Storage & Quota Audit

**Datum:** 2026-12-04 · **Machine:** Samsung Galaxy Book4 Edge (ARM64)
**Type:** Audit + gecontroleerde metingen. **Geen productiecode gewijzigd.**
Geïsoleerde testopslag (`%TEMP%/marwana_wb_*`), ephemere poorten,
productie-UDF (`whiteboard-webview`) ongemoeid. Geen commits/pushes.

---

## 1. Executive summary

| Bevinding | Ernst | Bewijs |
|---|---|---|
| **BQ-1: effective opslagplafond ≈ localStorage-quota per origin** — doc-JSON >~5–16MB → élke autosave faalt; doc onherstelbaar groot | **P1** | **GEMETEN** (deze fase) |
| **BQ-2: doc/index split-write → verweesd document mogelijk** | P2 | CODE-VERIFIED |
| **BQ-3: quota-falen is alleen UI-zichtbaar (chip "Opslaan mislukt"), niet via `/__wb_state` aan host rapporteerd** | P2 | CODE-VERIFIED |
| **BQ-4: `JSON.stringify` van volledige doc per autosave blokkeert renderer-thread → UI-jank bij grote docs** | P2 | CODE-VERIFIED |
| **BQ-5: leveldb commit-batching →ITIJDENT authentieke quota niet uit schijfgroei af te leiden** | — | GEMETEN (verklaart 4D.2-plafonds) |

**Eindoordeel:** localStorage-architectuur is voor normale lesdocumenten
(kleiner dan ~5MB) betrouwbaar betrouwbaar — crash-recovery, persistentie en
origin-stabiliteit zijn GEMETEN bewezen. Voor zeer grote documenten
bestaat een **hard opslagplafond** met correct maar laat-zichtbaar
foutgedrag. Geen dataverlies bij normale sizes; wel:data-loss bij
documenten > quota. Aanbeveling: document-grootte-waarschuwing +
optionele IndexedDB-migratie als post-1.0.0-ontwerp (aparte goedkeuring).

---

## 2. Opslagarchitectuur (T-BQ1)

| Aspect | Feit | Bewijs |
|---|---|---|
| Backend | `WebStorageBackend` → `localStorage`, prefix `marwanaos.wb.` | CODE-VERIFIED |
| Keys | `marwanaos.wb.index` (bibliotheek-index), `marwanaos.wb.current`, `marwanaos.wb.doc.<id>` per document | CODE-VERIFIED |
| Serialisatie | volledige `doc.toJSON()` → `JSON.stringify` per save; GEEN delta's | CODE-VERIFIED |
| Autosave | 600ms debounce → `DocumentStore.flush()` → `backend.save(json)` | CODE-VERIFIED |
| `save()` volgorde | 1) `setItem(docKey, json)` 2) index herschrijven 3) `setCurrent` — **doc eerst, index later** | CODE-VERIFIED |
| Foutpad | `flush()` catch → `lastError` + `_setState('error')` → UI-chip "Opslaan mislukt"; `console.error` | CODE-VERIFIED |
| Herstel | open → `currentId` → `load` → `fromJSON` (migreert v1→v2); fallback: nieuwste index-entry; onleesbaar → `lastError` + warn | CODE-VERIFIED |
| Crash-recovery | hard-kill → leveldb intact, doc_id stabiel, post-crash insert+shutdown OK | GEMETEN (4D.3) |
| Fysieke locatie | `<MARWANAOS_DATA_DIR>/whiteboard-webview/Local Storage/leveldb` (WebView2 UDF) | CODE-VERIFIED |

**Scenario-B analyse (doc OK, index faalt):** `save()` schrijft doc-key
eerst — als index-write subsequently faalt, blijft het doc fysiek
aanwezig maar **onvindbaar** in de bibliotheek (verweesd). Herstelpad:
`currentId` wordt ná index gezet — faalt index, dan blijft current
ook oud → doc is eerbaar alleen via raw leveldb of
volgende successfulle save (die index herschrijft uit huidige doc —
als doc-in-memory nog bestaat, repareert de volgende autosave de
index automatisch). Ernst P2, geen permanent verlies.

---

## 3. Werkelijke opslaglimieten (T-BQ2) — DEZE FASE GEMETEN

### Meetmethode
`tools/wb_storage_probe.py`-klasse hergebruikt; eigen inline-driver:
isolated `MARWANAOS_DATA_DIR`- Equivalent (`tempfile`), ephemere
WebView2-poort, `/__wb_insert` met **incompressibele** willekeurige
tekst (`random_text=True` — snappy kan niet comprimeren),-document
per batch ~0,8MB JSON.

### Resultaten

| Run | Payload (geschat) | Eind-leveldb | Interpretatie |
|---|---|---|---|
| Probe v1 (`--quota --random`) | ~4MB (5 batches) | 1644KB→**7395KB bij shutdown** | commit-batching: writes deferred, flush bij clean exit |
| Inline run A | ~4,8MB (6 batches) | **4935KB** | idem |
| Inline run B | **~16MB (20 batches)** | **1645KB**, keys=1 | opslaan liep dood na ~5–16MB doc-JSON; restart: doc opent (laatste GOOD save), pages=1 |

**GEMETEN conclusie:**
- Er is een **effectief plafond**: zodra de volledige doc-JSON de
  localStorage-quota overschrijdt, faalt élke `setItem` — de doc in
  localStorage blijft bevroren op de laatste successfulle save.
  Restart laadt die oudere versie → **stil dataverlies** van alle
  latere bewerkingen (UI toonde "Opslaan mislukt", maar de wizard
  ziet na herstart gewoon een oude doc).
- De quota-grens zit tussen ~5MB en ~16MB doc-JSON (Chromium
  localStorage default ≈5MB/origin; WebView2-specifiek NIET exact
  vastgesteld — binary search niet nodig voor de conclusie).
- **Commit-batching is reëel**: leveldb op schijf loopt TIJDENS de
  sessie structureel achter (0–1KB bij 16MB payload) en flusht bij
  shutdown — de "plateaus" uit 4D.2/4D.3 waren dus **deels**
  batching, **deels** echte quota-failures. Onderscheid:
  shutdown-flushgrootte ≈ laatste good state.

### Onmiddellijke consequentie
Een_whiteboard-document groter dan ~5–10MB JSON kan **nooit** volledig
persisten — elke autosave gooit `QuotaExceededError` → state='error'.
Realistisch scenario? 800 objecten × 800 tekens ≈ 0,6MB/insert;
16MB ≈ 20 van die batches in ÉÉN doc — Poolsé, maar niet exotisch
bij exports/intensief gebruik. **P1-data-integriteit voor grandes
documenten.**

---

## 4. Foutafhandeling bij gedeeltelijke schrijfacties (T-BQ3)

| Scenario | Gedrag | Bewijs |
|---|---|---|
| **A: doc-save faalt** | bestaande localStorage-versie blijft intact (setItem is atomair per key); `state='error'` → chip "Opslaan mislukt"; `lastError` bewaard; volgende autosave retry't automatisch bij nieuwe edits | CODE-VERIFIED + GEMETEN (deze fase: doc blijftoudere versie) |
| **B: doc OK, index faalt** | doc fysiek present, onvindbaar in bibliotheek; `currentId` niet geüpdatet; volgende successfulle save repareert index automatisch | CODE-VERIFIED |
| **C: autosave tijdens afsluiten** | `flush()` is async maar `setItem` sync; shutdown padroept niet expliciet flush — laatste 600ms-window kan verloren gaan; leveldb commit batching kan Additional data buffered hebben | CODE-VERIFIED (RISICO: ≤600ms edits + buffered WAL) |
| **D: fout + herstart** | startup `load(currentId)` →älste good JSON; onleesbare JSON → `lastError`+warn → fallback recent/nieuw; geen corruptie van andere docs (per-key atomiciteit) | CODE-VERIFIED + GEMETEN (4D.3 crash-recovery) |

**Observability-gat:** `/__wb_state_report` bevat **geen** save-state
— host en tools kunnen "Opslaan mislukt" niet opvragen; alleen de
webapp-chip toont het. Bij quota-falen is de gebruiker alleen
visueel gewaarschuwd; er is geen proactieve "document te groot"-melding
vóór de fout. **P2**

---

## 5. Grote documenten & autosave (T-BQ4)

| Meting | Resultaat | Bewijs |
|---|---|---|
| Serialisatie | volledige `toJSON()`+`stringify` per autosave — O(doc-grootte) per 600ms debounce | CODE-VERIFIED |
| Blocking | `serialize()` is **synchroon** in de renderer-thread → bij 10MB+ doc bevriest de whiteboard-UI milliseconden per autosave | CODE-VERIFIED (RISICO P2: merkbare jank) |
| Frequentie | 600ms debounce — geen_queue-achterstand; mislukte saves worden niet opnieuw gescheduled zonder nieuwe edit | CODE-VERIFIED |
| Gemeten saves | 20 batches inserted zonder timeouts; inserts http=204 consistent | GEMETEN |

**Niet muteerchanging durante audit:** autosave-frequentie en
architectuur onaangeroerd.

---

## 6. Herstelbaarheid & integriteit (T-BQ5)

| Test | Resultaat | Bewijs |
|---|---|---|
| Opslaan + heropenen (zelfde origin) | PASS — doc_id stabiel | GEMETEN (4D.1/4D.5) |
| Host-restart zelfde port+storage | PASS | GEMETEN (deze fase: restart doc opent) |
| Crash-herstel | PASS — leveldb intact | GEMETEN (4D.3) |
| Mislukte doc-opslag → restart | laadt laatste good versie; mislukte edits verloren maar geen corruptie | GEMETEN (deze fase, impliciet) |
| Mislukte index-opslag | doc verweest; repareerbaar bij volgende save | CODE-VERIFIED |
| doc_id/pagina/object-integriteit | `fromJSON` migreert v1→v2; onleesbare doc → fallback | CODE-VERIFIED |

Bestaande `wb_crash_recovery.py` dekt hard-kill scenarios — niet
herhaald (reeds bewezen).

---

## 7. Risicobeoordeling & classificatie (T-BQ6)

### Bevestigde bevindingen

| ID | Prioriteit | Korte omschrijving |
|---|---|---|
| **BQ-1** | **P1** | Effectief opslagplafond ~5–16MB doc-JSON; grootsche documents niet persistent; verloren edits bij restart |
| **BQ-2** | P2 | doc/index split-write → tijdelijk verweesd document bij index-faal |
| **BQ-3** | P2 | save-state niet via `/__wb_state` rapporteerd; geen proactieve grootte-waarschuwing |
| **BQ-4** | P2 | Synchrone full-doc `stringify` per autosave → UI-jank bij grote docs |
| **BQ-5** | — | leveldb batching verklaart schijfgroei-plafonds; quota alleen via shutdown-flush of state-'error' detecteerbaar |

### Oplossingsrichtingen (aparte goedkeuring vereist — GEEN implementatie)

1. **Minimaal (P1-mitigatie):** save-state toevoegen aan
   `/__wb_state_report` (1 veld) + webapp-drempel: bij doc-JSON >
   ~4MB proactieve chip "Document nadert opslaglimiet". Voorkomt
   verrassing; verliest nog steeds data >quota.
2. **Groot (structureel):** IndexedDB of host-side bestandsopslag
   (JSON per doc onder UDF) — Footer architecture-wijziging, vereist
   eigen ontwerpfase + migratiepad (Optie D uit origin-design
   sluit hierop aan). Niet voor 1.0.0 zonder aparte audit.
3. **BQ-4 mitigatie:** autosave only bij `dirty` + flop-gate op
   doc-grootte (>8MB → autosave interval naar 5s of explicit-save-
   only met waarschuwing). Klein, maar verandert storage-gedrag.

### Is localStorage toereikend voor 1.0.0?

**Voor normale lesdocumenten: JA** — alle persistentie-, crash- en
origin-risico's zijn gesloten of acceptabel. **Voor exceptioneel
grote docs: NEE** — hard plafond met stil-verlies na restart.
Aanbeveling: BQ-1/BQ-3 als P1-fix vóór 1.0.0 (waarschuwing + state-
rapportage), structurele oplossing post-1.0.0.

---

## 8. Niet-uitgevoerde tests

- Expliciete binary-search van exacte quota-grens (5–16MB band breed
  genoeg voor de conclusie; Ignite niet:noodzakelijk).
- Fault-injection op index-write (scenario B) — code-path is
  eenduidig; runtime-injectie vereist JS-hook die er niet is.
- UI-jank-meting bij 10MB+ doc (GEMETEN niet; CODE-VERIFIED mechanisme).
- Multi-document quota-deling (index+docs tellen mee voor één quota —
  logisch, niet separaat gemeten).

## 9. Gewijzigde bestanden

**Geen** — pure audit. Gebruikte testdata: `tools/_wb_quota_probe.csv`
(nieuw, thermisch), tempfile-opslag automatisch opgeruimd door probe.
Productiecode, tests en WIP ongemoeid (373+ uncommitted).

## 10. Git-status & WIP

Ongewijzigd t.o.v. 4D.7: user's WIP (tutorials, math_studio MS9/MS10,
release R6, whiteboard G0-D, chat M6-6) ongemoeid. Geen commits/pushes.

---

## 11. Eindoordeel

**Whiteboard-opslag is voor 1.0.0-doelgroep Zeitraum toereikend**
met één belangrijke caveat: het ~5–16MB documentplafond is een
**P1-known-risk** dat preferable een expliciete gebruikerswaarschuwing
verdient (BQ-3-minimale fix is klein en safe). Verdere structurele
oplossing (IndexedDB/host-storage) is een apart ontwerpproject.

*Einde Fase 4D.8. Wacht op beoordeling.*
