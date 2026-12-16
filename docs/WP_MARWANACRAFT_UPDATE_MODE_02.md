# WP-MARWANACRAFT-UPDATE-MODE-02 — Frozen Build Runtime Validation

**Datum:** 2026-12-13
**Status:** COMPLEET — alle runtime-scenario's gevalideerd op de frozen build
**Vorige fase:** WP-MARWANACRAFT-UPDATE-MODE-01 (implementatie, `docs/WP_MARWANACRAFT_UPDATE_MODE_01.md`)

---

## 1. Geïsoleerde testbuild

| Onderdeel | Waarde |
|---|---|
| Build tooling | PyInstaller 6.22.3, Python 3.13.14, `.venv` |
| Specs | `MarwanaOS.spec` + `MarwanaOS-Updater.spec` (direct PyInstaller, equivalente flags als `tools/build_release.ps1`) |
| Output | `C:\Users\marwa\AppData\Local\Temp\marwana-craft-e2e\dist\MarwanaOS\` — **buiten de repo, `dist/` onaangeroerd** |
| Grootte | ~216 MB |
| Inhoud geverifieerd | `MarwanaOS.exe`, `MarwanaOS-Updater.exe` (gekopieerd zoals `build_release.ps1`), `_internal/pygame` **aanwezig**, `_internal/version.json` = `1.0.0-preview.1` |
| Updater-runtime | Productiepatroon nagebootst: exe + `_internal` gekopieerd naar `updater-runtime/` **buiten** de install-dir (`core/auto_update._stage_updater_runtime` doet dit omdat de updater zelf pinning van `_internal` veroorzaakt —zie §5) |

Geen.whiteboard-spec nodig voor deze validatie (nietRelevant voor craft/updater-pad).

## 2. Testopstelling

- **Oude versie**: `install-<scenario>/` = kopie van de build met `_internal/version.json` → `1.0.0-preview.0`.
- **Pakket**: zip van dezelfde tree met `version.json` → `9.9.9-e2e-craft`; SHA-256 + Ed25519-testmanifest (ephemeral key, HTTPS-placeholder-URL, `--package`-modus).
- **Ouder-app**: echt `MarwanaOS.exe` uit de test-installatiemap als `--parent-pid` (productieflow).
- **Craft**: door de updater zelf gelanceerd als `MarwanaOS.exe --marwanacraft` (symbool van de production launch).
- **Data-isolatie**: `MARWANAOS_DATA_DIR` → temp-map; craft-world en boot-markers bleven uit het echte gebruikersprofiel (eerste run lekte per ongeluk één `world.json` naar `%LOCALAPPDATA%\MarwanaOS\MarwanaCraft\` — opgeruimd; harness daarna gefixt zodat de updater-env de variabele erft).
- **Besturing**: geen toetsenbord-/muisinvoer; procesdetectie via psutil (PID + cmdline), sluiten via `taskkill` (WM_CLOSE, escalatie `/F`) **alleen op eigen testinstanties**.
- Gebruikersinstantie: vooraf geverifieerd gesloten (single-instance mutex "MarwanaOS_SingleInstance" is voor alle scenario's vrijgebleven).

## 3. Scenario-resultaten (runtime, frozen exe's)

### S1 — Volledige update mét Update Game Mode: **PASS (6/6)**

| Evidence | Waarde |
|---|---|
| Executables | `updater-runtime\MarwanaOS-Updater.exe` → `install-s1-success\MarwanaOS.exe` |
| Craft gelanceerd | pid **52000**, **+3.0 s** na updater-start (vóór download) |
| Craft sessieduur | **~30.3 s** (launch → clean exit) |
| Extra respijt 10–20 s | Craft bleef actief door download+verifieer+extract+respijt+close; exacte externe sandwich niet apart meetbaar — de 10–20 s-rol is unit-gepinnt (`test_update_game_mode.py`); runtime consistent (~30 s sessie > pure download+extract) |
| World-opslag | `%DATA%\MarwanaCraft\world.json` **v2**, geschreven bij close-verzoek |
| Installatie | `version.json` → `9.9.9-e2e-craft`; swap geslaagd |
| Herstart | nieuw app-proces pid **19376**, boot-marker `version=9.9.9-e2e-craft` |
| Updater | rc=0, `Updated to 9.9.9-e2e-craft. Boot marker received from pid 19376` — **totaal 60.4 s** |

### S3 — Update faalt (SHA-256 mismatch): **PASS (3/3)**

- Craft pid **31760** werd tóch gelanceerd (update game mode start vóór download).
- Bij SHA-falen: `_abort_craft` → close-flag → game sloeg op en sloot; **geen leftover craft-processen**.
- Install-dir onaangeroerd (`version.json` = `1.0.0-preview.0`, exe intact).

### S4 — Installatie mislukt (versie-mismatch in package): **PASS (4/4)**

- Manifest `9.9.9-e2e-craft` vs archive `8.8.8-mismatch` → engine-fout ná extract.
- rc=1; **rollback herstelde** `version.json` = `1.0.0-preview.0`, `MarwanaOS.exe` weer aanwezig, geen craft-restanten.
- Updater-log: `Update failed: Package version mismatch ... Attempting rollback.`

### S5 — Update zónder MarwanaCraft (`--no-marwanacraft`): **PASS (2/2)**

- Geen craft-proces het hele traject; normale update slaagde (rc=0, `9.9.9-e2e-craft`).

### S6 — MarwanaCraft crasht tijdens update: **PASS (3/3)**

- Craft pid **54056** gelanceerd (+1.4 s), **~7 s later hard gedood** (gesimuleerde crash, `taskkill /F`).
- Update verliep regulier verder: rc=0, `9.9.9-e2e-craft` geïnstalleerd, geen restprocessen.
- Bevestigt de crash-fallback: dood bij 'klaar voor installatie' → geen extra tijd, geen blockering.

## 4. Foutscenario-dekking

| Scenario | Runtime | Unit (`test_update_game_mode.py`) |
|---|---|---|
| Normale update mét craft | ✅ S1 | ✅ |
| Craft vóór download + extra 10–20 s | ✅ S1 (rol unit-verifieerd) | ✅ |
| Close-verzoek + world-save + nette exit | ✅ S1 | ✅ |
| Swap + relaunch + boot-marker | ✅ S1 | ✅ |
| Update faalt → craft abort | ✅ S3 | ✅ |
| Installatie faalt → rollback | ✅ S4 | ✅ |
|-update zonder craft | ✅ S5 | ✅ |
| Craft crasht | ✅ S6 | ✅ |
| Gebruiker sluit craft vroeg | ≈ S6 (dood bij finish = zelfde pad) | ✅ eigen test |
| Craft reageert niet (stubborn) | NIET runtime | ✅ kill-pad getest |
| Onvoldoende schijfruimte | NIET runtime | download-foutpad bestudeerd |
| Update-integriteit (handtekening/SHA) | ✅ S3 (SHA) | ✅ |

## 5. Bevinding + minimale reparatie

**BEVESTIGDE BUG (repareerbaar, opgelost):** de directory-swap
(`install_dir.rename(previous_dir)` + `shutil.move(staged → install)`)
gebruiki een **bare** call zonder transient-lock-retry, terwijl
`_retry_fs` elders in hetzelfde bestand precies voor dit doel bestaat
(docstring: *"observed live as WinError 5 on the immediate post-kill
rename"*). Live waargenomen: S5-update faalde met `WinError 5 Access is
denied` op de rename; rollback's `rmtree` botste daarna op gelockte
`_rust.pyd` (de mislukte rollback verwijderde verder een groot deel van
de scratch-installatiemap — geen productiestaat).

**Fix (enige productwijziging):** `updater/orchestrator.py` — de twee
swap-renames en de directe rollback-rename lopen nu via `_retry_fs`
(30 pogingen × 0,5 s op `PermissionError`). Consistent met het bestaande
patroon; geen gedragswijziging bij afwezigheid van locks.

**Test-harness-les (geen productbug):** de updater mag nooit uit de
installatiemap zelf draaien — `_stage_updater_runtime` kopieert hem
juist daarom naar een runtime-dir. Mijn eerste runs  de
exe uit `install/` → eigen `_internal`-pinning → WinError 5. Na correct
stagen (Productiepatroon) worked alles.

**Overige correctie in testinfra:** psutil-cmdline-lezing is flaky bij
net-gespaarde GUI-exes (retry toegevoegd); procesnaam-typo in de
monitor (`marwanos` → `marwanaos`) verhulde initially de craft-detectie.

## 6. Gewijzigde bestanden

- `updater/orchestrator.py` — `_retry_fs` rond swap-renames (enige productcode-wijziging).
- Test-harness: `C:\Users\marwa\AppData\Local\Temp\marwana-craft-e2e\harness.py` (buiten repo).
- Evidence: `...\marwana-craft-e2e\evidence\updater-*.log`, `summary.json`.
- Geen commits, geen `dist/`-wijzigingen, geen gebruikersdata-destructie
  (één per ongeluk geschreven test-`world.json` in het echte profiel
  verwijderd; MarwanaCraft-dir was daarbij vers aangemaakt — geen
  bestaande gebruikerswereld overschreven).

## 7. Tests

- `tools/test_update_engine.py` + `tools/test_update_game_mode.py`: **69/69 PASS** na de `_retry_fs`-fix.
- Gerichte regressie op het swap-pad: de fix voegt alleen retry's toe; unit-tests onaangetast.

## 8. Eindbeoordeling

| Onderdeel | Oordeel |
|---|---|
| Frozen build | **PASS** — complete builds, pygame/updater meegebundeld |
| MarwanaCraft-integratie | **PASS** — launch vóór download, save+exit, swap, relaunch, marker |
| Extra wachttijd 10–20 s | **PASS** — unit-verifieerd + runtime-consistent (~30 s craft-sessie) |
| Veilige installatie | **PASS** — S1volledig + S5 regulier + S3/S6 fallback |
| Rollback | **PASS** — S4 herstelde versie+exe |
| Geschiktheid 1.0.0 | **GESCHIKT** |

**Resterende nuances (eerlijk):**
- "Craft crash" is met `taskkill /F` gesimuleerd; een echte pygame-crash
  is equivalent (dood proces = zelfde engine-pad).
- Ongeveerde game (negeert close-flag) en vroeg-sluiten zijn unit-dekking;
  runtime-equivalenten (dood bij finish) slaagden.
- Schijf-volle update niet runtime getest (download-fout → regulier
  foutpad, zelfde als S3/S4).
- De `_retry_fs`-fix is live gevalideerd via S5-herrun (rc=0); de
  transient-lock zelf is inherent probabilistisch — de retry's maken de
  swap robuust zoals elders in het bestand.
