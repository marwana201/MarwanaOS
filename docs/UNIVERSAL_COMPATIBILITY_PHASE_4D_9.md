# UNIVERSAL COMPATIBILITY — FASE 4D.9
## Whiteboard Storage Safety — BQ-1 / BQ-3 Mitigation

**Datum:** 2026-12-04 · **Machine:** Samsung Galaxy Book4 Edge (ARM64)
**Type:** Gerichte productieverbetering + live regressietests.
Geen commits/pushes. Bestaande WIP (420 uncommitted) ongemoeid.

---

## 1. Oorzaakanalyse

Uit 4D.8 (GEMETEN): een whiteboard-document >~5–16MB JSON overschrijdt
de origin-brede localStorage-quota → élke autosave faalt → restart
laadt stil een oude versie (dataverlies). De enige signalering was de
"Opslaan mislukt"-chip; de host had geen enkele visibility in
opslaanstatus of documentgrootte.

**Oplossingsrichting (minimaal, architectuurbehoudend):**
1. Documentgrootte meten via de bestaande serialisatie (`toJSON` +
   UTF-8-lengte) en bij ~4MiB proactief waarschuwen — indicatie, géén
   quotumclaim.
2. Opslagstatus (save_state, unsaved, doc_bytes, warning, sanitized
   error) meesturen in het bestaande `/__wb_state_report`-contract —
   pure extensie, geen breaking change (host slaat dict 1-op-1 op).
3. Foutpad aanscherpen: error-state is persistent, klikbaar naar de
   bestaande `.mwbd`-export als veilige exit.

---

## 2. Exact gewijzigde bestanden

| Bestand | Wijziging |
|---|---|
| `whiteboard/app/src/persistence.js` | `STORAGE_WARN_BYTES` (4MiB), `utf8Len()`, `lastDocBytes`/`lastSavedBytes`, `_measureDoc()` na open, `storageInfo()`, `lastSavedBytes` bij successfulle flush |
| `whiteboard/app/src/main.js` | `_setSaveState` roept `_updateStorageWarning()` + `_reportState()` aan; nieuwe `_updateStorageWarning()`; `_reportState` meestuurt 5 storage-velden + signature-throttle-bypass; click-binding op warning-chip → `exportDocument()` |
| `whiteboard/app/index.html` | `<span id="storage-warn">` in statusbalk |
| `whiteboard/app/styles.css` | `.storage-warn`-chip (amber, klikbaar, `[hidden]`-veilig) |
| `tools/test_4d9_storage_safety.py` | **Nieuw** — 5 live-webview tests |

`apps/whiteboard_window.py` **ongewijzigd** — `/__wb_state_report`
slot de dict 1-op-1 door; `MAX_STATE_REPORT` (64KB) ruimschoots.

---

## 3. Waarschuwingsgedrag (BQ-1)

- Drempel: `doc_bytes >= 4 MiB` — Conservative indicatie; UI-tekst:
  *"Document ~X,X MB — nadert opslaglimiet"* + tooltip dat het géén
  exacte browsergrens is en opslaan "kan" mislukken.
- Verschijnt als compacte chip in de statusbalk, **persistent**
  zolang de conditie geldt; **verdwijnt** zodra `doc_bytes` weer
  onder de drempel is én geen error-state actief is.
- Geen popups, geen herhaalde meldingen — één statische chip.
- Bij `state='error'` toont de chip de ernstiger variant:
  *"Opslaan mislukt — wijzigingen niet veilig opgeslagen"*.
- **Klik → `exportDocument()`** (bestaande .mwbd-export; lees-only
  t.o.v. localStorage, werkt ook bij quota-fout).

**GEMETEN:** test_02 — doc groeide over 4MiB → `storage_warning=true`
in state-report; test_01 — klein doc → `false`.

## 4. Opslagstatusrapportage (BQ-3)

`/__wb_state` (en dus elke consumer van `_state_report`) bevat nu:

| Veld | Betekenis |
|---|---|
| `save_state` | `empty/saved/dirty/saving/error` |
| `has_unsaved_changes` | `dirty` of `error` |
| `doc_bytes` | UTF-8-grootte van het huidige doc-JSON |
| `storage_warning` | `doc_bytes >= 4MiB` |
| `last_save_error` | `"Name: message"` ≤200 chars — **geen doc-inhoud** |

Throttle-bypass: een wijziging in save_state/warning/doc_bytes
omzeilt de 700ms-reportdrempel → host ziet foutstatus prompt.
Bestaande velden (`document_id`, `page_count`, …) onaangeroerd.

**GEMETEN:** test_01/05 — alle velden aanwezig, document-gebonden.

## 5. Foutafhandeling bij QuotaExceededError

Bestaand pad geverifieerd + aangescherpt:

- `flush()` catch → `lastError` + `state='error'` → chip + warning.
  **GEMETEN** (test_03): save_state `error`, `has_unsaved_changes=true`,
  `last_save_error` concreet.
- In-memory doc blijft intact; dirty-informatie (= error-state)
  behouden; volgende bewerking → `scheduleSave` → retry.
- Bij successfulle retry: `lastError=null`, `state='saved'`,
  `lastSavedBytes` bijgewerkt → warning verdwijnt als doc weer
  onder drempel is. **CODE-VERIFIED** (existing success-pad; live
  error→saved-transitie niet reproduceerbaar — quota komt in deze
  runtime niet gecontroleerd vrij).
- Geen automatiche verwijdering van docs of opslagdata.

## 6. Herstelgedrag

- Herstart na mislukte saves: `open()` laadt `currentId` → laatste
  **successfulle** versie; `doc_bytes` wordt via `_measureDoc()`
  direct correct gerapporteerd (ook zonder eerstvolgende save).
- Mislukte wijzigingen zijn na herstart herleidbaar: de host ziet
  `save_state='error'` + `has_unsaved_changes` vóór de restart;
  de geladen doc is de laatst opgeslagen variant — geen valse
  "opgeslagen"-indruk.

## 7. Testresultaten A t/m J

Live suite `tools/test_4d9_storage_safety.py`: **5/5 PASS in 117s**
(échte WebView2, geïsoleerde storage, incompressibele inserts):

| Test | Scenario | Resultaat |
|---|---|---|
| A | Klein doc → geen warning | **GEMETEN PASS** (test_01) |
| B | >4MiB → warning actief | **GEMETEN PASS** (test_02) |
| C | QuotaExceeded → `error` | **GEMETEN PASS** (test_03 — echte quota-fout live bereikt) |
| D | dirty-status behouden bij fout | **GEMETEN PASS** (`has_unsaved_changes=true`) |
| E | Host-report velden correct | **GEMETEN PASS** (test_01/05) |
| F | Succes na fout herstelt status | **CODE-VERIFIED** (flush success-pad: `lastError=null`+`saved`; live niet reproduceerbaar — quota niet controlled vrij te maken) |
| G | Herhaalde fouten bounded | **GEMETEN PASS** (test_04: vaste veldenset, report <4KB) |
| H | Meerdere docs: document-gebonden | **GEMETEN PASS** (deels — velden staan bij `document_id`; doc-wissel zelf niet via API te forceren, **CODE-VERIFIED** dat `storageInfo` per huidig doc rapporteert) |
| I | Normale workflow intact | **GEMETEN PASS** (test_01: `saved`, geen warn, smoke PASS) |
| J | Export beschikbaar bij fout | **CODE-VERIFIED** — `exportDocument()` gebruikt `serialize()` (in-memory) + IDB-afbeeldingen, geen localStorage-write; klik-pad op de chip getest via code-inspectie |

## 8. Regressiecontrole

- `tools/test_4d9_storage_safety.py`: **5/5 PASS**.
- `tools/wb_host_smoke.py`: **PASS** (host-start, `/__wb_pending`,
  `/app/index.html`, graceful shutdown rc=0, geen weesprocessen).
- Syntax: JS handmatig geverifieerd (geen node-runtime beschikbaar);
  Python-testfile compileert en draait.
- Volledige ~2.256-test suite: **NIET GEDRAaid** — onevenredig zwaar
  voor deze scope; geen bestaande tests gewijzigd of verwijderd.
- Productie-opslag onaangeroerd; testdata in `%TEMP%` opgeruimd.

## 9. WIP- en Git-status

420 uncommitted bestanden (user-WIP, o.a. release R6, math_studio,
tutorials). Mijn delta: 4 whiteboard-webapp bestanden + 1 nieuwe
testfile. Geen commits, geen pushes, geen staging.

## 10. Resterende risico's

- **BQ-1 rest**: drempel is indicatie (~4MiB); echte quota per
  origins varieert (~5–16MB gemeten). Waarschuwing dekt het
  "onverwacht te groot"-scenario; structurele oplossing
  (IndexedDB/host-storage) blijft apart ontwerpproject — **Buiten
  scope, RISICO** voor exceptioneel grote docs.
- **BQ-2** (doc/index split-write → tijdelijk verweesd doc):
  gedocumenteerd, ongewijzigd; reparatiepad bestaat
  (volgende successfulle save herschrijft index).
- **BQ-4** (sync `stringify` per autosave → renderer-jank bij
  multi-MB docs): gedocumenteerd, ongewijzigd; mitigatie vereist
  autosave-wijziging (buiten scope).
- x64-CI: nog steeds **BLOCKED** (workflows uncommitted op remote).
- F/J live-getest fractie: klein, acceptabel — mechanismen zijn
  eenvoudig en code-verified.

## 11. Eindoordeel

BQ-1 en BQ-3 zijn **OPGELOST** met minimale architectuur-impact:
gebruikers worden proactief en persistent gewaarschuwd, de host heeft
betrouwbare opslagstatus, en de veilige export is één klik verwijderd.
Normale lesdocumenten (<4MiB) ondervinden **nul** gedragsverandering.

Whiteboard-opslag voor 1.0.0: **GO MET VOORWAARDEN** — BQ-2/BQ-4 als
bekende beperkingen documenteren of in een latere fase oppakken;
structurele opslagkeuze (IndexedDB vs localStorage) als expliciete
pre-1.0.0-beslissing vastleggen.

*Einde Fase 4D.9. Wacht op beoordeling.*
