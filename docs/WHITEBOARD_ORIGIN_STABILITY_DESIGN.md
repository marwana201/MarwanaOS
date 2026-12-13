# Whiteboard Origin-Stability — Structureel Oplossingsontwerp (B-3)

**Status:** Ontwerp — geen implementatie. Wacht op afzonderlijke goedkeuring.
**Bewijsniveau:** CODE-VERIFIED + GEMETEN (4D.1–4D.3); WebView2-mogelijkheden
gedeeltelijk THEORETISCH waar niet runtime-getoetst.

---

## 1. Huidige architectuur (vastgesteld)

| Component | Feit | Bewijs |
|---|---|---|
| Host-poort | `apps/whiteboard_window.py:346-365`: `sys.argv[1]` of `0`; kandidaten `[47832, 0]` — vaste voorkeur, ephemeral fallback | CODE-VERIFIED |
| Fallback-server | `apps/whiteboard.py:46,535`: `WB_PREFERRED_PORT=47832`, bij `OSError` → poort `0` | CODE-VERIFIED |
| Origin | `webview.create_window(f"http://127.0.0.1:{port}/app/index.html")` — origin = `http://127.0.0.1:PORT` | CODE-VERIFIED |
| Opslag | `private_mode=False` + `storage_path=_webview_storage()` → `<MARWANAOS_DATA_DIR>/whiteboard-webview` (dev: `%LOCALAPPDATA%/MarwanaOS/whiteboard-webview`) | CODE-VERIFIED |
| localStorage | origin-keyed binnen de gedeelde UDF; sleutelprefix `marwanaos.wb.` | CODE-VERIFIED |
| Index/docs | index + per-doc keys; autosave 600ms debounce; `DocumentStore.flush()` → `state='error'` bij fout | CODE-VERIFIED |
| port-0 in productie | kan voorkomen als 47832 bezet is (vreemd proces OF eigen tweeling-host) → andere origin → docs onzichtbaar | GEMETEN (4D.1 T-B2) |

**Kernprobleem:** localStorage is per-origin gesleuteld. De origin bevat de
poort. Elke poortwissel = lege bibliotheek, terwijl data fysiek intact
blijft in dezelfde UDF. Tweeling-hosts (dubbele bind op Windows
`SO_REUSEADDR`) splitsen data over twee origins.

**Extra dimensie (CODE-VERIFIED):** de fallback-pad in `apps/whiteboard.py`
(directe browser i.p.v. pywebview-host) gebruikt een ándere storage-context
(externe browserprofile) — docs gesplitst over UDFs.

---

## 2. Opties

### Optie A — Vaste origin via stabiele poort + single-instance-coördinatie

Host bindt **altijd** poort 47832. Bij bezetting:
- Health-check op `GET /__wb_pending`: als responderende host een
  MarwanaOS-whiteboard is → hergebruik (geen tweede host).
- Anders (vreemd proces) → **geen** port-0-host spawnen; degradeer naar
  fallback-server + zichtbare waarschuwing. Docs blijven op origin A
  onaangeroerd.

| Criterium | Beoordeling |
|---|---|
| Behoud bestaande docs | ✅ origin nooit verwisselt zolang 47832 vrij is |
| Achterwaartse compat | ✅ ports >47832 in UDF blijven existirend maar onbereikbaar |
| Upgradeveiligheid | ✅ |
| Gedeeltelijke migratie | n.v.t. — geen migratie |
| Dubbele docs | ✅ single-instance voorkomt splitsing |
| Gelijktijdige processen | ✅ expliciet afgehandeld |
| Rechten/profielen | ✅ |
| Onderhoudbaarheid | ✅ klein |
| Testbaarheid | ✅(kernel: bind-fail + health-probe)isoleerbaar |
| Dataverlies-risico | ✅laagst; backup van UDF blijft triviaal |
| Zwakte | ❌ als 47832 permanent bezet → whiteboard onbruikbaar (zichtbaar, niet data-verlies) |

### Optie B — Persistente voorkeurspoort in config

Registreer de laatst gebruikte poort in config.json; host tracht
`[47832, last_used, 0]`. Voorkomt herhaalde origin-wissels bij
seriële port-conflicten, maar **voorkomt port-0 niet** — origin blijft
kwetsbaar. Puur mitigatie, geen fix.

**Oordeel: afkeuren als-oplossing; hoogstens supplement op A.**

### Optie C — Stabiele virtuele origin (WebView2 host-mapping)

Wijs een vaste hostname toe, bv. `https://whiteboard.marwanasos/`, via
`CoreWebView2.SetVirtualHostNameToFolderMapping` of custom scheme, naar
`http://127.0.0.1:{port}` ongeacht de backend-poort. De origin wordt dan
**poort-onafhankelijk** → ÉCHTE fix voor origin-shift.

| Criterium | Beoordeling |
|---|---|
| Behoud docs | ✅ structureel — origin stable over poort/herstart/upgrade |
| Achterwaartse compat | ⚠️ bestaand UDF heeft data onder `http://127.0.0.1:47832`; nieuwe origin = lege start → vereist éénmalige migratie/seed |
| Upgradeveiligheid | ⚠️ injectie in pywebview-6.x vereist controller-toegang; niet bevestigd beschikbaar via publieke API |
| Gedeeltelijke migratie | ⚠️ complex — data moet van oude origin naar nieuwe |
| Dubbele docs | ⚠️ seed zonder migratie → lege library, oude data nog aanwezig maar onzichtbaar |
| Gelijktijdige processen | ✅ |
| Rechten/profielen | ✅ |
| Onderhoudbaarheid | ⚠️ pywebview-versieafhankelijkheid |
| Testbaarheid | ⚠️ vereist runtime-verificatie van mapping op x64+ARM64 |
| Dataverlies-risico | ⚠️ migratiefout = zelfdeSYMPTOM als nu (data intact, onbereikbaar) |

**Oordeel: beste eindtoestand, hoogste complexiteit. Phasen: eerst A
(nu), C als aparte migratiefase met runtime-PoC op beide architecturen.**

### Optie D — App-level export/import als herstelpad

Webapp exporteert bibliotheek als JSON via host-endpoint
(`/__wb_export` → bestand in data-dir), import keert om. Herstelt
toegang bij origin-wissel zonder storage-te gek decomposed. Vereist
nieuwe endpoints + UI — scope-groter dan A, complementair aan C.

---

## 3. Aanbeveling

**Fase 1 (nu, klein): Optie A** — single-instance + fixed port +
degra-de-warning. Verwijdert de enige aantoonbare productietrigger van
origin-shift (dubbele host / port-0-fallback in productie) zonder
architectuurwijziging.

**Fase 2 (apart goed te keuren): Optie C** — virtuale stabiele origin
met eenmalige geautomatiseerde migratie van `127.0.0.1:47832`-data.
Einddoel, maar vereist WebView2-runtime-PoC.

**Fase 3 (optioneel): Optie D** — export/import als gebruikers-herstelpad
(bv. na UDF-verlies of）.

Optie B vervalt.

---

## 4. Migratieplan (verplicht voor Optie C; deelbaar voor A→C-overgang)

Toepasbaar op elke storage-verplaatsing; invarianten:

1. **Detectie:** scan `MARWANAOS_DATA_DIR` + `%LOCALAPPDATA%/MarwanaOS` +
   tempfile-fallback; inventariseer `*/whiteboard-webview/Local Storage/leveldb`.
2. **Inventarisatie:** lees leveldb-origin-sleutels (prefix `_http://`) —
   scriptbaar via leveldb-reader of via kopie + WebView2-read.
3. **Classificatie:** per doc: `intact` / `gedeeltelijk leesbaar` /
   `ontbreekt` / `vermoedelijk in andere origin`.
4. **Back-up:** `robocopy` van volledige UDF-map naar
   `whiteboard-webview.bak-<timestamp>` VOORDAT enige write.
5. **Kopieer-strategie:** nooit in-place herschrijven van leveldb;
   migratie = export via webapp (JSON per doc + index) → import op
   nieuwe origin via `insertLesson`-achtig pad, of leveldb-key-rewrite
   offline (riskant — alleen na PoC).
6. **Integriteitscontrole:** na migratie: doc-aantal + per-doc SHA-256
   van genormaliseerde JSON vs bron.
7. **Herstel bij onderbreking:** `.bak` ongemoeid laten; migratiestate
   in `MARWANAOS_DATA_DIR/migration-state.json` (idempotent: bij
   herstart hervatten of terugdraaien).
8. **Idempotent:** elke doc-migratie keyed op doc_id; reeds gemigreerde
   docs overslaan.
9. **Single-flight:** lockfile + check op draaiende host
   (`/__wb_pending` health) — migratie weiger bij levende host.
10. **Gebruikersmelding:** bij onvolledige migratie: banner in webapp
    + status in host-log; nooit silent.

**Nooit:** origin-leveldb verwijderen voor validatie; nooit migreren
terwijl host draait; nooit doc-id's hergebruiken voor andere content.

---

## 5. Testplan (voor implementatie-fase)

| ID | Test | Verwacht |
|---|---|---|
| WB-M1 | Host starten terwijl 47832 door ándere app bezet | geen port-0-host; zichtbare degradatie; data onaangeroerd |
| WB-M2 | Tweeling-spawn race | max 1 host; 2e hergebruikt |
| WB-M3 | Restart op zelfde port | docs intact (bestaand, regressie) |
| WB-M4 | Migratie dry-run op kopie-UDF | alle docs validated, .bak intact |
| WB-M5 | Migratie onderbroken (kill halverwege) | hervatbaar, geen corruptie |
| WB-M6 | Migratie×2 (idempotent) | geen duplicaten |
| WB-M7 | Optie C PoC: mapping `whiteboard.marwanasos` | localStorage hit op correcte origin |
| WB-M8 | x64-emulatie herhaling van M1–M3 | PASS |

Acceptatie: 0 doc-verlies in alle scenario's; origin-stabiliteit
GEMETEN over ≥20 restart-cycli.

---

## 6. Risico's die dit ontwerp NIET dekt

- UDF-verlies (schijf/fout) → alleen robocopy-backup of Optie D.
- WebView2-update die storage-layout wijzigt → testpad WB-M4 dekt.
- Gebruiker met meerdere Windows-profilen → per-profiel UDF; migratie
  detecteert alle profielen (stap 1).
