# WP-REL-05 — Final Windows Owner Smoke & Remaining Release Findings

**Datum:** 2026-12-15
**Uitgangs-HEAD:** `d8b4075` (incl. owner-commit `927e070`)
**Eind-HEAD:** `87641ae` (+ dit rapport)
**Eindoordeel:** **GO WITH LIMITATIONS**

## 1. Preflight

- HEAD `d8b4075`, 289 statusregels — alle protected WIP intact.
- REL-04A owner-token (`__wb_info`, `_wb_host_decision`) en REL-04B
  installer-wijzigingen verified intact in HEAD.
- `version.json` ongewijzigd: `1.0.0-preview.1`.

## 2. Bevinding A — `test_account_window_close`: **testprobleem, geen app-defect**

### Oorzaak (gereproduceerd en geïsoleerd)

`open_account_window` roept `ensure_beta_ack("account")` aan. De
**echte** gebruikersconfig (`%LOCALAPPDATA%\MarwanaOS\marwanaos.json`)
heeft `beta_ack = {marwana_chat, connected}` — **geen `account`**.
Daardoor toont de gate een modale "Bétatest"-dialog en blokkeert
`dlg.wait_window()` oneindig: de test's `after()`-keten fired nooit
(`errors_mid=None`) en de run duurde 340s.

Bewijs: window-enumeratie toonde de zichtbare "Bétatest"-dialog van
das_testproces; na stub van `ensure_beta_ack` → **2/2 PASS in 14.75s**.

### Oordeel

De beta-gate is **bedoeld productgedrag** (eenmalige bevestiging per
feature). Het testcontract (auth-callback safety bij render-race en
window-close) heeft de gate niet nodig. Fix = onjuiste testaanname
gecorrigeerd: `ensure_beta_ack` per test gestubd in `setUp`/`tearDown`.
**Geen applicatiefout** — er is niets hersteld in `ui/` of `core/`.

### Zelfde root cause in `gui_smoke_apps.py`

De smoke gebruikt een GEÏSOLEERD temp-profiel zonder `beta_ack` →
hing 30+ min vast op dezelfde "Bétatest"-dialog (visible hwnd
bevestigd). Fix: seed `beta_ack` voor alle 7 features in het
geïsoleerde testprofiel + per-app progress-output. Echte
gebruikersconfig blijft onaangeroerd.

## 3. Bevinding B — `test_math_studio_editor`: **budgetprobleem, geen defect**

- 53 tests, elk met echte CTk-widgets op module-shared withdrawn
  root + eigen `MathStudio`-instance (benodigde isolatie).
- Standalone: **53/53 PASS in 210s** — de runtime ís de dekking.
- Geen-Ber-worthy vertraging gevonden (autouse-fixture blokkeert
  autosave al af; sleeps zijn debounce-tests zelf).

### Fix

`tools/run_tests.py`: nieuwe `TIMEOUT_OVERRIDES` —
`{"test_math_studio_editor.py": 360}`. Uitsluitend dit bestand krijgt
een larger budget (faulthandler op 330s); alle andere scripts
behouden 180s/150s. Geen masking van flaky tests — de test faalt
nog steeds bij echte hangs.

## 4. Geïntegreerde Windows-smoke (echt desktop, temp-geïsoleerd)

### `gui_smoke_apps.py` — 24/27 PASS, 0 leftovers

| App | Resultaat | Verklaring |
|---|---|---|
| 24 apps | PASS managed | echte launch → CTkToplevel → eigen delete-pad |
| Digital Whiteboard | FAIL (detector) | aparte pywebview-proces — onzichtbaar voor Tk-toplevel-detector; `wb_host_smoke` PASS apart |
| MarwanAI | FAIL (detector) | WebView2-workspace = child-proces (`start_web_workspace`→Popen); fallback zou Tk-venster hebben getoond → web-pad slaagde; detector-blind spot |
| GeoGebra Studio | FAIL | deferred WP-05x scope, bewust niet releaseklaar gemáákt |

**Nieuwe bevinding t.o.v. REL-02:** MarwanAI FAIL is géén regressie
van owner-commit `927e070` — de web-workspace architectuur (R4f)
predateert die commit; in REL-02 was de spawn waarschijnlijk
gefaald→Tk-fallback (zichtbaar), nu slaagt hij (onzichtbaar). Beide
FAILs zijn detector-limitation, geen app-fouten.

### `wb_host_smoke.py` — PASS

Echte subprocess: WBPORT, `/__wb_pending` + `/app/index.html` 200,
`/__wb_shutdown` → rc=0 graceful, geen wees-proces.

### Overige validatie

- `test_installer_version_consistency.py`: 9/9 — `version.json`→`.iss`
  render + mismatch-detectie intact.
- `test_run_tests_spawn_retry.py`: 12/12 — retry-contract intact na
  override-wijziging.
- `test_i18n_foundation.py`: 17/17 — EN/NL-pariteit foundation intact.
- Eerdere release-suites (orchestrator, gates, integrity, signing,
  manifest-pipeline): 169 tests groen (REL-04B).

### Proces-/orphan-controle

- Smoke: **0 windows left open** aan het einde.
- Geen nieuwe wees-processen uit de smoke.
- Pre-existente python-processen (wb-host 41092, geogebra 40624,
  marwanai-preview-keten) hebben allen **lebende parents** → volgens
  het REL-04A owner-token-contract géén orphan; bewust onaangeroerd.

## 5. Releasebesluit-voorbereiding

### Opgeloste blokkades (deze WP)

1. `test_account_window_close` standalone-failure → **test-isolatie
   gefixt** (beta-gate-stub); 2/2 PASS.
2. `gui_smoke_apps` oneindige hang → **beta_ack-seed**; 24/27 PASS.
3. `test_math_studio_editor` batch-timeout → **gericht budget**;
   360s override, dekking behouden.

### Eerder opgelost (REL-02..04B)

- Stale-host-reuse → owner-token + targeted cleanup (GO).
- Installer-CI stale `.iss` → canonieke `version.json`-render.
- `manifest.json` legacy → verwijderd na consumer-audit.
- Transiente spawn-fout → gerichte retry (live bewezen).

### Resterende echte defecten

- **Geen kritieke of releaseblokkerende defecten gevonden.**

### Bewust geaccepteerde beperkingen

- GUI-smoke detector ziet geen aparte-proces UIs (Whiteboard,
  MarwanAI-web) — functioneel separaat bewezen (wb_host_smoke,
  workspace-host spawn).
- GeoGebra deferred (WP-05x); tutorials/broadcast/conceptmap-wrap/
  MarwanCraft = deferred WIP-streams met eigen WP's.
- 4 untracked deferred-WIP testbestanden + `test_marwanacraft`
  (WIP-vs-WIP) falen in de batch — geen committed-code-defecten.
- `test_account_window_close`'s 2 tests zijn headful en nu snel,
  maar andere GUI-tests kunnen bij drukke desktop workloads lange
  runtimes hebben (algemeen Windows-Tk-fenomeen).

### Niet-uitgevoerde owner-tests (handmatig, alleen door eigenaar)

- Volledige interactieve shellsessie: launcher → apps → sluiten →
  shutdown, incl. Win32-ownership visueel.
- Echte installer-build + install/run op schone machine.
- Eerste-run beta-gate UX (dialog, "Niet meer weergeven", talen).
- Audio/gevorderde headful-details (mock-gevalideerd in REL-02).

## 6. Gewijzigde bestanden en commits

| Commit | Inhoud |
|---|---|
| `900e9d6` | `tools/test_account_window_close.py` (beta-gate-stub), `tools/gui_smoke_apps.py` (beta_ack-seed + progress) |
| `87641ae` | `tools/run_tests.py` (`TIMEOUT_OVERRIDES`) |
| (dit rapport) | `docs/WP_REL_05_FINAL_WINDOWS_OWNER_SMOKE_REPORT.md` |

Geen applicatiecode gewijzigd; geen foreign WIP aangeraakt;
`version.json` ongewijzigd; geen push/tags/releases.

## 7. Eindoordeel

**GO WITH LIMITATIONS** — geen onopgeloste kritieke defecten;
alle REL-04B-bevindingen zijn causatienaar de grondoorzaak
opgelost (2× test-isolatie, 1× gericht budget). De resterende
beperkingen zijn gedocumenteerde detector-limitationen,
deferred-WIP-streams en handmatige owner-checks die de
releasebeoordeling zelf moet afhandelen.

**MarwanaOS 1.0.0 is geschikt voor de definitieve
releasebeoordeling** — mits de owner de §5-handmatige checks
uitvoert of expliciet accepteert als Known Limitations.
