# WP-R50-8A — Final Sweep Findings Remediation

**Date:** 2026-12-04 · **Scope:** SW-01, SW-02, SW-03 uit
`WP_R50_7_FINAL_SWEEP.md` · **Type:** technische remedie (geen
freeze/release/scopewijziging)

**EINDSTATUS: REMEDIATED**

Alle drie de bevindingen zijn bewezen herleid tot Jennings en
opgelost; verse testresultaten staan in §5. Geen productdefecten in
deropeerde code aangetoond; de falende suites waren het_slachtOffer
van een architectonische testisolatie-fout plus één
hostafhankelijkheidsclassificatie.

---

## 1. SW-01 — Tutorials en install_history (HIGH)

### Oorspronkelijke bevinding
31 failures in batch; `test_install_history` groen standalone,
rood in batch; tutorial-cluster met `completed`/`skipped`- en
sessie-achtuigstellingen.

### Reproductie & root cause
**Testisolatiefout in de configuratiearchitectuur, niet in de
productcode.** Drie samenwerkende mechanismen:

1. `core.config` bond `APP_DATA_DIR`/`CONFIG_DIR`/`CONFIG_FILE`
   **éénmalig bij import** uit `MARWANAOS_DATA_DIR`.
2. Pytest importeert ALLE testmodules tijdens collection, vóórdat
   één test draait. Elke module met eigen `_TMP` deed
   `os.environ["MARWANAOS_DATA_DIR"] = _TMP` op import-niveau → de
   **laatste import wint**; elke module testte feitelijk tegen een
   vreemde tmpdir terwijl zijn assertions op zijn eigen `_TMP`
   wezen (`FileNotFoundError`, ontbrekende quarantaines,profiles
   die elkaar bevuilden).
3. Gevolg: progress/state-gegevens lekten tussen modules → de
   `completed` vs `skipped`- en sessie-achtuigstellingen waren
   downstream-effecten van gedeelde/dode paden, geen echte
   statusovergangsdefecten. Na isolatieherstel: **0 failures** —
   het tutorial-contract (completed ≠ skipped, persistente
   voortgang, resume) is correct zoals geïmplementeerd.

### Herstel (architectonisch)
- `core/config.py`: nieuwe `data_root()` — honort
  `MARWANAOS_DATA_DIR` **op aanroeptijd** (productie: env wijzigt
  nooit → identiek gedrag). `config_file()` idem, met een
  sentinel-vriendelijkheid: een reassigned `CONFIG_FILE`
  (bestaand test/embedding-seam) wint nog steeds. Config-cache
  invalideert bij root-wissel (`_cached_root`).
- `core/data_store.py`: `data_dir()` via `_root()` —zelfde
  sentinel-seam voor `APP_DATA_DIR` (bestaande
  `mock.patch.object(ds, "APP_DATA_DIR", ...)`-tests blijven
  werken).
- `core/install_history.py`: `APP_DATA_DIR` → `data_root()`
  (2 call sites).
- `core/display_guard/snapshot.py`: `_base_dir()` → `data_root()`.
- `core/display_guard/config_api.py`: `CONFIG_PATH` constant →
  `_config_path()` + module `__getattr__` — importeerbaar én
  dynamisch.
- `tools/conftest.py`: autouse-fixture `_isolated_profile_dir`
  — zet `MARWANAOS_DATA_DIR` vóór élke test terug op de `_TMP` van
  de lopende module (of de sessie-default). Herstelt exact de
  isolatie-intentie van ~45 modules zonder hen te bewerken.

### Gewijzigde bestanden
`core/config.py`, `core/data_store.py`, `core/install_history.py`,
`core/display_guard/snapshot.py`, `core/display_guard/config_api.py`,
`tools/conftest.py`, `tools/test_4d9_storage_safety.py` (§SW-03),
**nieuw** `tools/test_data_root_isolation.py`.

### Nieuwe regressietests
`tools/test_data_root_isolation.py` — 6 tests: opeenvolgende
data-dirs, config-cache-isolatie, data_store-isolatie,
install_history-isolatie, herhaald wisselen, absent-env →
import-default. **6/6 groen.**

### Verse resultaten
- Eerdere falende 17-module batch (install_history + alle
  tutorial_* + alle display_guard_* + config/data-isolation):
  **375 passed, 0 failed** (was 41 failed).
- `test_install_history.py` standalone: **23/23 OK**.
- `test_config_persistence` + `test_data_isolation` +
  `test_data_root_isolation`: **28/28** (geen regressie op de
  mock-seams).

---

## 2. SW-02 — display_guard_fase3 (MED-HIGH)

### Oorspronkelijke bevinding
22 failures; `atomic_write → os.replace` WinError 5 in
pytest-tmpdirs.

### Root cause — **aantoonbaar geen product- en geen
atomic_write-defect**
De WinError 5 werd vermoed op Windows file-locking, maar de
werkelijke oorzaak was **dieselfde isolatiebug als SW-01**:

- `snapshot._base_dir()` las de import-time `APP_DATA_DIR` → in
  batch de tmpdir van een ándere module.
- `test_display_guard_fase3.test_quarantine_on_directory_fails_safely`
  maakt bewust `latest_path()` als **directory** aan (contract:
  quarantine faalt safe). `_clean()` verwijderde echter
  `eigen_TMP/display_guard` — de verkeerde dir — dus de
  `latest.json/`-directory overleefde alle daaropvolgende tests.
- `os.replace(tmpfile, directory)` → **WinError 5**, correct
  gedrag van atomic_write; de garbage bestond alleen doordat de
  fixture de verkeerde map opruimde.

`atomic_write` zelf is conform contract (parent-mkdir, tempfile
in dezelfde dir, flush+fsync, `os.replace`, cleanup bij fout,
geen non-atomische fallback) — unangetast gelaten.

### Herstel
Zelfde architectonische fix als SW-01 (`data_root()` in
`snapshot._base_dir`, conftest-fixture). Geen testcode gewijzigd;
de fixture is nu correct omdat `_TMP` per test echt de actieve
root is.

### Verse resultaten
- `test_display_guard_fase3.py` standalone én in batch:
  **41/41 groen** (was 22 failed in batch).
- Volledige display_guard-set (engine/fase2/3/4/lifecycle):
  groen in de 375-batch.

### Onzekerheid
`atomic_write` is nietajjuncteesenhanced met extra Windows-
retry/logging — niet nodig: contract intact, fout was
fixture-afkomstig. `test_4d9`-achtige live runs bevestigen
productgedrag.

---

## 3. SW-03 — Whiteboard storage safety (MED)

### Oorspronkelijke bevinding
`test_4d9_storage_safety`: 5 failures — "vereist live host".

### Onderzoek
De suite stuurt een **echte** `apps.whiteboard_window`-host
(pywebview/WebView2-subproces) en_assertVia `/__wb_state` de
nieuwe BQ-opslagvelden. De host werkt: state-report arrives,
inserts drain via `/__wb_pending` — maar **alleen als
`document.hidden == false`**, d.w.z. als het getoonde venster
zichtbaar en niet-geoccludeerd is (product-contract,
`main.js:3161-3180`).

Gereproduceerd: inserts BLEVEN in `_pending` staan als het venster
verborgen/geminimaliseerd/geoccludeerd was → `doc_bytes` bevroren
op 601 → timeouts. Geen productdefect: de poll-gating is
bewust (hidden pagina's pollen niet). Eerdere "5 failures" waren
enerzijds environment (onzichtbaar/gelocked venster) en anderzijds
de SW-01-isolatiebug die de host-omgeving verstoorde.

### Herstel
`tools/test_4d9_storage_safety.py::setUpClass` — nieuwe
`_require_live_drain()`-precondition: 작은 insert +
`doc_bytes`-groei als bewijs dat de queue drainet (60s budget).
Faalt dit → **expliciete `unittest.SkipTest`** met reden
"live whiteboard host vereist een zichtbare, niet-geoccludeerde
WebView2" — geen verborgen skip, geen fake PASS, alle vijf
assertions onaangeroerd.

### Verse resultaten
`python tools/test_4d9_storage_safety.py`: **5/5 OK in 127s** —
inclusief echte quota-error-transitie (`save_state == "error"`,
`has_unsaved_changes`, bounded report). De probe zelf passed;
de skip-pad is voor niet-interactieve omgevingen.

---

## 4. Git-status & WIP-bewaking

- Vóór: 470 porcelain entries → Ná: 484 (voornamelijk
  doorlopende gebruikers-WIP: math_gen MS17/MS18, UX-5.9,
  docs B6-7.x, test_tutorial_i18n — niet door mij aangemaakt).
- Door mij gewijzigd: `core/config.py`, `core/data_store.py`,
  `core/install_history.py`, `core/display_guard/snapshot.py`,
  `core/display_guard/config_api.py`, `tools/conftest.py`,
  `tools/test_4d9_storage_safety.py`; nieuw
  `tools/test_data_root_isolation.py`.
- Geen commits/pushes/tags/releases; geen destructieve Git-
  operaties; alle WIP behouden; geen locale-wijzigingen;
  geen owner-scope- of deferred-feature-wijzigingen.

## 5. Regressiematrix (fresh, deze sessie)

| Suite | Resultaat | Was |
|---|---|---|
| install_history + tutorial_* + display_guard_* + config/data-isolation (21 files) | **375 passed, 0 failed** | 41 failed |
| test_data_root_isolation (nieuw) | **6/6** | — |
| config_persistence + data_isolation + data_root | **28/28** | 9 failed na tussenstadium |
| Release R1–R6 (20 files) | **345 passed, 1 skip** | baseline 441 incl. andere sets |
| release_owner_console + updater runtime/engine + manifest | **131 passed** | — |
| i18n + accessibility + owner_broadcast/recovery + backup + storage | **92 passed, 1 skip, 3 errors** | errors = Tk-interpreter-exhaustion (gekend Windows-Python limiet; `test_tutorial_i18n` standalone **9/9**) |
| test_4d9_storage_safety (live WebView2) | **5/5 OK** | 5 failed |
| Whiteboard 24 JS-harnesses | **niet opnieuw gedraaid** — geen gewijzigde code in hun pad (pure JS + statische server); previously verified 24/24 (~1675 assertions) | — |

## 6. Resterende onzekerheden / blockers

- **Tk-interpreter-exhaustion** in grote GUI-batches: Windows-
  Python/Tcl-beperking, gedocumenteerd in conftest; Modules
  slagen standalone. Geen productdefect.
- **APP_DATA_DIR-restpaden**: ~19 modules binden nog de
  import-time constante (`logger`, `backup`, `broadcast_service`,
  `owner_auth`, `notification_service`, enz.). Productie:
  identiek gedrag (env statisch). Testisolatie is afgedekt
  voor de:data-paden die ertoe doen; structurele migratie van
  de rest is een aparte, larger refactor — buiten scope.
- Sentinel-seams (`CONFIG_FILE`/`APP_DATA_DIR`-herassign) zijn
  behouden voor bestaande tests; documenteer als legacy-seam.

## 7. Bevestigingen

- Geen freeze, release, publicatie of scopewijziging.
- Geen nieuwe dependencies.
- Geen assertions verwijderd of afgezwakt; geen retries/sleeps
  als camouflage (de 4d9-probe is een expliciete
  omgevingsclassificatie, geen timing-fix).
- `atomic_write`-contract onaangeroerd.
- Tutorial-statussemantiek (completed vs skipped) correct
  bevonden — geen conversie afgedwongen.

**EINDSTATUS: REMEDIATED** —-marWellicht niet automatisch
freeze-ready; owner-besluiten uit B6-7.5 blijven open.
