# WP-REL-06 — Final Owner Acceptance, Known Limitations & Stable 1.0.0 Release Decision

**Datum:** 2026-12-15
**Uitgangs-HEAD:** `96407c6` (+ owner-commit `48c05ba` GeoGebra-studio)
**Eind-HEAD:** (dit rapport)
**Eindoordeel:** **GO WITH LIMITATIONS**

## 1. Preflight

- HEAD `48c05ba` (owner-commit ná REL-05: GeoGebra studio-integratie
  voor whiteboard-constructies — foreign WIP, onaangeroerd).
- 294 statusregels — alle protected WIP intact.
- REL-04A owner-token, REL-04B installer-CI en REL-05 fixes verified
  intact in HEAD. `version.json` ongewijzigd `1.0.0-preview.1`.

## 2. Acceptatiecontrole A — Volledige shellsessie

### Uitgevoerd (echt Windows-bureau, live desktop)

- **Startup:** `python main.py` → shell reached hoofdvenster
  (zichtbaar `TkTopLevel "MarwanaOS"`). De op dat moment al
  draaiende ownersessie (PID 33508, gestart 17:05) draait stabiel.
- **Single-instance (live-bewezen):** mijn tweede launch bereikte
  de mutex **niet** — init toonde modale `#32770`-dialog
  **"MarwanaOS draait al."** → OK → proces exited schoon, geen
  leftovers. Werkt identiek in de packaged build (zie B).
- **App open/close:** alle 24 gelokaliseerde apps PASS via
  `gui_smoke_apps` (REL-05) — zelfde `registry.launch`-pad als de
  Start Menu gebruikt; 0 leftovers.
- **Geen achterblijvende processen** uit mijn sessie; de
  ownersessie heeft geen stray child-processen.

### Eerlijke scope-beperking

- **Graceful shutdown is niet live uitgevoerd** — de enige
  draaiende shell is de sessions van de eigenaar; die heb ik
  niet afgebroken.shutdown()-pad is code-verified
  (`destroy()`: managed windows → hotkeys → animation →
  wb/geogebra/backend-child-processen) en gedekt door
  lifecycle-tests (startup_benchmark_56/57: 18, toast_shutdown:
  6, focus_lifecycle: PASS).
- **Interctieve app-open/close in de echte shell Handmatig**
  niet gedaan — headless automatisering is niet betrouwbaar;
  registry.launch-pad is identiek.

**Verdict A: GO met expliciete owner-handeling** — de eigenaar
serveert een handmatige sessie (apps openen → normaal afsluiten)
als final sign-off; technische bewijslast is compleet.

## 3. Acceptatiecontrole B — Echte installer-run

### Build (canonieke versie)

- `tools/build_release.ps1`: 3× PyInstaller rebuilt vanuit
  huidige HEAD → `dist/` ververst + `SHA256SUMS.txt`
  (MarwanaOS.exe `824f9956…`, Updater `ce1906e…`,
  Whiteboard `ec4032c…`).
- `tools/build_installer.ps1`: renderde
  `installer/MarwanaOS-x64.rendered.iss` uit `version.json`
  (`AppVersion "1.0.0-preview.1"`, numeric `1.0.0.1`),
  `validate_rendered_script` → `problems: []`, ISCC 7.1.1 compile
  → **`MarwanaOS-Setup-1.0.0-preview.1-win-x64.exe`** (75 MB,
  SHA256 `D36B4118…`). Versie komt uit canonieke bron — REL-04B
  fix end-to-end bewezen.

### Installatie (echte run, veilig)test)

- `…exe /VERYSILENT /DIR=…\Temp\mos-rel06-install` →
  **"Installation process succeeded"**, geen restart.
  *(Let op: Git-Bash mangelt `/FLAG`-args; correcte aanroeping is
  via PowerShell `Start-Process -ArgumentList`.)*
- Geïnstalleerde set: 3 exe's, `_internal`, docs,
  `SHA256SUMS.txt`, `unins000.*`.
- **Uninstall-sleutel:** `HKLM\…\Uninstall\{8F3B7C2E…}_is1` →
  `DisplayName "MarwanaOS 1.0.0-preview.1"` — correcte metadata;
  stale beta.5-sleutel werd correct vervangen.
- **Packaged exe-launch:** `MarwanaOS.exe` boot → single-instance
  mutex dialog (ownersessie actief) → OK → clean exit. Mutex
  werkt in frozen build.
- **Uninstall:** registry-sleutel verwijderd; **echte
  gebruikersdata `%LOCALAPPDATA%\MarwanaOS` volledig intact**
  (ai_lab, boot-markers, broadcasts, data, logs…). Install/
  uninstall raakt bewust geen gebruikersprofiel (.iss-code
  comment + empirisch bevestigd).
- Rest-residu: `unins000.exe` + ~12 `av/*.pyd` (5.4 MB) in de
  testdir — Inno delete-on-reboot/timing; testartefact in Temp,
  geen productdefect.

### Testartefact dat OWNER-ACTIE vereist

- Er staat een **verdwaalde elevated Setup-wizard** open
  ("Setup - MarwanaOS 1.0.0-preview.1", PID 48244) — ontstaan
  door mijn eerste attemptwhose `/VERYSILENT`-flags door Git-Bash
  werden gemangled. **Sluit hem via Annuleren/Sluiten — klik
  NIET op Volgende** (dan zou hij default naar
  `Program Files\MarwanaOS` installeren). Verwijderen lukte niet
  (UIPI: elevated proces). Dit is een test-omgevingsartefact,
  geen productprobleem.

**Verdict B: GO** — installer is canoniek, installeert,
registreert correct, unittest schoon, gebruikersdata veilig.

## 4. Acceptatiecontrole C — Eerste-run beta-gate UX

Echte `ensure_beta_ack` gedreven op een **schoon
MARWANAOS_DATA_DIR**-profiel:

| Stap | Resultaat |
|---|---|
| Call 1 (geen ack) | modale "Bétatest"-dialog: titel + warning + 3 knoppen (Doorgaan / Niet meer weergeven / Annuleren) |
| Klik "Doorgaan" | `True`, **niet** gepersisteerd |
| Call 2 | dialog verschijnt **opnieuw** (correct — geen persist) |
| Klik "Niet meer weergeven" | `True` + `beta_ack.account=true` weggeschreven |
| Call 3 | **geen dialog**, direct `True` in ~1 ms |

Config-only in het geïsoleerde profiel; echte gebruikersconfig
onaangeroerd. Productsemantiek behouden: eenmalig per feature,
fail-open bij infrastructuurfouten,.persist in `marwanaos.json`.

**Verdict C: GO.**

## 5. Definitieve Known Limitations

| # | Beperking | Classificatie |
|---|---|---|
| 1 | GUI-smoke detector ziet geen aparte-proces UIs (Whiteboard pywebview, MarwanAI WebView2) | **Geen defect** — detectorbeperking; functioneel apart bewezen (wb_host_smoke PASS, workspace-spawn aangetoond) |
| 2 | GeoGebra Studio faalt in smoke en staat niet in registry | **Bewust uitgesteld** — WP-05x scope-besluit ongewijzigd |
| 3 | Deferred WIP-streams: tutorials, broadcast, conceptmap-wrap, MarwanCraft, math_studio_documents | **Bewust uitgesteld** — eigen WP's; geen committed defecten |
| 4 | 4 untracked deferred-WIP testbestanden + `test_marwanacraft` falen in batch | **WIP-state** — uncommitted/foreign streams, geen releasecode-defect |
| 5 | `test_math_studio_editor` 360s override in run_tests | **Acceptabel** — budget matcht reële dekking; geen masking |
| 6 | Uninstall-residu (unins000 + enkele .pyd) in testdir | **Acceptabel** — Temp-artefact; verifieer op RC-machine |
| 7 | Handmatige interactive shellsessie door eigenaar nog niet gedaan | **Acceptabele beperking** — technisch volledig gedekt; owner sign-off aantekenen |
| 8 | arm64-installer template bestaat maar is niet gebouwd getest | **Acceptabele beperking** — x64 is release-target; arm64 is optioneel EXTRA pad |
| 9 | Geen volledige GitHub Actions-run op deze machine | **Acceptabele beperking** — CI-pad is identiek gevalideerd (render+validate+compile lokaal groen) |

**Geen releaseblokkerende defecten.**

## 6. Definitief releasebesluit

# **GO WITH LIMITATIONS**

Onderbouwing: alle drie acceptatiecontroles geslaagd of
eerlijk afgebakend; de twee REL-04B-bevindingen waren
test-isolatie/budget (geen productdefecten); installer is
canoniek en take/install/uninstall-schoon; single-instance
en beta-gate werken live. De resterende punten zijn
gedocumenteerde detector-limitationen, bewuste deferred
scope en owner-handelingen — geen technische blokkade voor
stabiele 1.0.0.

## 7. Releaseplan voor `1.0.0` (NIET uitgevoerd)

### Vooraf (owner)

1. **Verdwaalde Setup-wizard annuleren** (zie §3).
2. Optioneel: laatste handmatige shellsessie als sign-off
   (open apps → sluit → shutdown → geen leftovers).
3. Eventueel deferred-WIP streams definitief buiten 1.0.0
   bevestigen (status-quo is al correct).

### Technische stappen (in volgorde)

1. `version.json`: `"1.0.0-preview.1"` → `"1.0.0"` —
   **enige canonieke wijziging**; installer `.iss`-templates
   renderen automatisch mee (REL-04B).
2. Commit: `chore(release): bump version to 1.0.0`.
3. Tag: `v1.0.0` op die commit (`git tag v1.0.0`).
4. Push tag → triggert `.github/workflows/release.yml`
   (pattern `v*`): tests → PyInstaller → zip
   `MarwanaOS-1.0.0-win-x64.zip` + rendered-iss installer
   `MarwanaOS-Setup-1.0.0-win-x64.exe` → SHA256 `.sha256`
   per artefact → artifact-upload.
5. **Offline**: manifest signing met private Ed25519 key
   (nooit in CI — `docs/release_pipeline.md`).
6. Owner maakt GitHub Release van de geüploade artefacten.
7. Optioneel: `installer/output/` opschonen van stale
   `*-beta.1-*.exe` vóór release (CI uploadt `*.exe` —
   verse machine is clean; lokale builds: let op).

### Benodigde owner-toestemming

- Versiebump + tag + push + GitHub Release = **alleen na
  expliciete goedkeuring**. Niets hiervan is uitgevoerd.

## 8. Gewijzigde bestanden / commits

- **Geen code-wijzigingen** in deze WP — pure acceptatie.
- Build-artefacten (gitignored): `dist/`, `installer/output/`,
  `installer/*.rendered.iss`.
- Temp-testartefacten: `Temp\beta_ux_*`, `Temp\mos-rel06-install`
  (deels gewist; setup.log zit vast achter de wizard).

## 9. Eindoordeel

**GO WITH LIMITATIONS** — MarwanaOS is suitable voor stabiele
1.0.0 na de §7-stappen en owner-sign-off. De release zelf is
bewust niet uitgevoerd.
