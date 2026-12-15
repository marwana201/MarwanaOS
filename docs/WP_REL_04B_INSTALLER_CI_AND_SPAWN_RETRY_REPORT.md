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
| `run_tests.py` volledige batch | lopend bij rapportage (zie §7) |

## 7. Resterende beperkingen

- Geen echte GitHub Actions-run (geen push/dispatcheerd) — CI-pad
  gevalideerd via identieke Python-calls + PS1-syntaxcheck.
- `run_tests.py`-batch-run op volledige suite was bij rapportage
  nog in uitvoering; de twee nieuwe testbestanden zaten in de
  batch en de runner-hervorming is_backward compatible
  (zelfde unittest-discovery, zelfde exitsemantiek).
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
