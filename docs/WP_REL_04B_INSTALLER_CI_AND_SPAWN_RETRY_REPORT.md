# WP-REL-04B — Installer CI Canonical Version & Narrow Windows Spawn Retry

**Datum:** 2026-02-15
**Uitgangs-HEAD:** `a269890` (WP-REL-04A-compleet)
**Eind-HEAD:** `9c1a028`
**Eindoordeel:** GO

## 1. Scope

Twee gerichte fixes uit WP-REL-03 §6 + §8:

1. Installer-buildketen laten aansluiten op canonieke `version.json`
   in CI én lokale builds, met expliciete versie-mismatch-controles.
2. `tools/run_tests.py`: uitsluitend de aantoonbare transient
   `CreateProcess`/`ReadProcessMemory`-spawnfout gericht retryen.

## 2. Installer-versieafwijking — oorzaak en oplossing

### Oorzaak (uit WP-REL-03, bevestigd)

- `version.json` = canonieke bron: `1.0.0-preview.1`.
- `core/installer_script.py` bevatte al `render_installer_script`,
  `validate_rendered_script`, `installer_numeric_version` — maar
  werd **alleen** door `core/release_orchestrator.py` gebruikt in
  release-workspaces, **niet** door:
  - `.github/workflows/release.yml` (compileerde de getrackte
    `installer/*.iss` letter-for-letter → stale `AppVersion`
    `1.0.0-beta.5`), en
  - `tools/build_installer.ps1` (zelfde directe compile).

### Oplossing

- **`.github/workflows/release.yml`** — "Build Inno Setup installer"
  - "Run release tooling tests" voegt nu
    `tools/test_installer_version_consistency.py` toe aan de batch.
  - De build-stap rendert `installer/<name>.rendered.iss` via
    `python -m core.installer_script`-equivalent
    (`render_installer_script` + `validate_rendered_script`),
    compileert **uitsluitend** de rendered script via
    `iscc`-Equivalent, en faalt expliciet bij versie-afwijking of
    render-fout. De getrackte `.iss` blijft read-only template.
- **`tools/build_installer.ps1`** — rendert voor x64/arm64
  `<name>.rendered.iss` uit `version.json` + arch→template-mapping,
  valideert, compileert rendered script; output-namen blijven
  ongewijzigd (`MarwanaOS-<ver>-setup-<arch>.exe`).
- **`.gitignore`** — `installer/*.rendered.iss` genegeerd (gegenereerd
  artefact).
- **`tools/test_installer_version_consistency.py`** — 9 tests:
  render-roundtrip (x64/arm64 → `AppVersion "1.0.0-preview.1"` +
  `AppVersionNumeric "1.0.0.1"`), template onaangeroerd,
  mismatch-detectie, manifest.json-verwijdering.

### Resultaat-verificatie (lokaal, géén CI-run)

```
x64  → AppVersion "1.0.0-preview.1" / Numeric "1.0.0.1" / problems: []
arm64→ AppVersion "1.0.0-preview.1" / Numeric "1.0.0.1" / problems: []
PS1 syntax OK (powershell parser)
```

Echte GitHub Actions-run is **niet** uitgevoerd — geen push, geen
workflow-dispatch; CI-pad is syntactisch en functioneel
gevalideerd via dezelfde Python-functies die de workflow aanroept.

## 3. Root `manifest.json` — consumer-audit

**Geconcludeerd: veilig verwijderd** (`git rm`, staged D).

Audit-resultaten:

- `tools/generate_manifest.py` — **schrijft** het bestand
  (legacy beta.1 hash-manifest generator); geen lezer.
- `tools/sign_manifest.py` — generiek arg-based signing-tool,
  geen vaste consumer.
- `core/release_orchestrator.py` — consumeert
  `releases/<id>/manifest.json` (ander bestand, release-workspace
  artefact), **niet** de root-manifest.
- Geen imports, geen file-reads, geen CI-referenties naar root
  `manifest.json` (alleen documentatie-historie).

Documentatie-referenties zijn historisch en blijven correct als
beschrijving van wat er ooit was; het bestand zelf had nul actieve
consumers. Verwijdering voorkomt toekomstige verwarring met de
canonieke release-manifesten onder `releases/`.

## 4. `run_tests.py` — gerichte spawn-retry

### Foutpatroon (uit WP-REL-03 logs)

`Unable to create process ... ReadProcessMemory` → exit 101 in
~0.1s. CreateProcess faalde transient bij de .venv/python-shim na
~155 sequentiële subprocessen; de test executableerde nooit.

### Implementatie

- Detectie vereist **beide** markers in stderr
  (`Unable to create process` EN `ReadProcessMemory`/`WriteProcessMemory`)
  én niet-nul exit → partiële markers worden geweigerd.
- Max **2 retries** (3 pogingen totaal), **1.0s** backoff.
- stderr gecaptureerd per poging; alleen de laatste poging wordt
  afgespeeld → unittest-output blijft leesbaar in CI-log.
- Retry is **zichtbaar** in de output (`[run_tests] spawn-failure
  (poging X/3), retry over 1.0s ...`).
- Timeouts, assertion failures en alle andere procesfouten:
  **nooit** retried; exitstatus en foutinformatie behouden.

### Tests — `tools/test_run_tests_spawn_retry.py` (12/12 PASS)

spawn-failure→success retried; timeout niet retried;
assertion niet retried; andere procesfout niet retried;
partial markers niet retried; zero-exit nooit retried;
retry-uitputting behoudt originele fout; exitstatus correct.

## 5. Gewijzigde bestanden

| Bestand | Wijziging |
|---|---|
| `.github/workflows/release.yml` | render+validate+compile rendered .iss; test in batch |
| `tools/build_installer.ps1` | render+validate rendered .iss (x64/arm64) |
| `.gitignore` | `installer/*.rendered.iss` |
| `manifest.json` | **verwijderd** (consumer-audit) |
| `tools/run_tests.py` | gerichte spawn-retry |
| `tools/test_installer_version_consistency.py` | **nieuw**, 9 tests |
| `tools/test_run_tests_spawn_retry.py` | **nieuw**, 12 tests |

Geen WP-REL-04A-bestanden, geen foreign WIP aangeraakt.

## 6. Testresultaten

| Suite | Resultaat |
|---|---|
| `test_installer_version_consistency.py` | **9/9 PASS** |
| `test_run_tests_spawn_retry.py` | **12/12 PASS** |
| Render-verificatie x64/arm64 | PASS, `problems: []` |
| `build_installer.ps1` PS1-parse | PASS |
| `test_manifest_pipeline.py` | **30/30 PASS** |
| `test_release_orchestrator.py` | **19/19 PASS** |
| `test_build_release_distpath.py` | **9/9 PASS** |
| `test_release_workspace.py` | **12/12 PASS** |
| `test_release_gates.py` | **22/22 PASS** |
| `test_release_integrity.py` | **20/20 PASS** (1 skip) |
| `test_release_signing.py` | **47/47 PASS** |
| `run_tests.py` volledige batch (212 scripts) | **205 ok / 7 failed** — zie §7 |

### Volledige batch: deferende failures (niet door deze WP)

De herschreven runner is end-to-end gevalideerd: **212 testbestanden
draaiden, de spawn-retry vuurde 5+ keer live en herstelde elke
poging** (o.a. `test_release_r6`, `test_math_studio_editor`).
Zonder retry zouden dat additional spawn-failures zijn geweest.

7 failures, alle verklaard en **geen** caused-by-deze-wijziging:

| Bestand | Status | Verklaring |
|---|---|---|
| `test_4d9_storage_safety.py` | `??` untracked | deferred WIP (browser-harness quota-test, timeout) |
| `test_dialog_consistency_54.py` | `??` untracked | deferred WIP |
| `test_dialog_consistency_55.py` | `??` untracked | deferred WIP |
| `test_fullscreen_lazyload_510.py` | `??` untracked | deferred WIP |
| `test_marwanacraft.py` | ` M` modified | bekende WIP-vs-WIP (WP-REL-02) |
| `test_account_window_close.py` | tracked-clean | **standalone reproducción**: 2 tests / 340s, `test_done_callback_survives_render_race` faalt (`errors_mid` = None) — pre-existing defect in committed code, raakt geen WP-REL-04B-bestand; overschrijdt bovendien het 150s faulthandler-budget |
| `test_math_studio_editor.py` | tracked-clean | **standalone 53/53 PASS in 210s** — langzame GUI-test overschrijdt het batch-tijdbudget (faulthandler exit op 150s), geen regressie |

`test_account_window_close.py` en `test_math_studio_editor.py` zijn
beide **headful GUI-tests** die structureel niet binnen het
per-script-budget passen; beide bestanden zijn ongemodificeerd
door deze WP (`git status` clean, geen scope-overlap).

## 7. Resterende beperkingen

- Geen echte GitHub Actions-run (geen push/dispatcheerd) — CI-pad
  gevalideerd via identieke Python-calls + PS1-syntaxcheck.
- De volledige batch toonde **5+ live spawn-failures** die de retry
  correct afving — het defect uit WP-REL-03 is in dit milieu
  structureel aanwezig, niet zeldzaam.
- `test_account_window_close.py` (standalone-failure) en
  `test_math_studio_editor.py` (batch-timeout) zijn pre-existing
  GUI-tijdbudget-problemen die owner-besluit vereisen (verhogen
  budget, splitsen of markeren als headful-only).
- Spawn-retry dekt **uitsluitend** de exacte shim-CreateProcess-fout;
  andere transient Windows-fouten (netwerk, antivirus-locks) worden
  bewust niet opgevangen.
- `installer/*.iss`-templates blijven tracked met stale
  `AppVersion`-waarden als template-documentatie; de render-laag
  overschrijft ze altijd — mismatch wordt door
  `validate_rendered_script` + CI-fout afgedwongen.

## 8. Git-overzicht

```
745a8f4 fix(test-infra): run_tests.py gerichte retry ...
9c1a028 ci(installer): canonieke versie uit version.json ...
```

`version.json` ongewijzigd (`1.0.0-preview.1`). Geen push, geen
tags, geen releases. Alle protected WIP intact.

## 9. Eindoordeel

**GO** — installer-CI gebruikt nu de canonieke versiebron met
explliciete falen bij afwijking; de enige aangetoonde transient
spawnfout is gerichter afgevangen zonder echte fouten te maskeren.
WP-REL-05 (owner-smoke) is de logische volgende stap.
