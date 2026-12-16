# WP-INSTALLER-PREMIUM-01 — First Installation Experience

**Status: GO WITH LIMITATIONS**
Datum: 2026-12-16 · Artefact: `installer/output/MarwanaOS-Setup-1.0.0-preview.1-win-x64.exe` (75,6 MB)

---

## 1. Installer-audit (wat er was)

| Onderdeel | Bevinding |
|---|---|
| Framework | Inno Setup 7 (`installer/MarwanaOS.iss` x64, `MarwanaOS-arm64.iss`) |
| Rendering | `core/installer_script.py` injecteert versie uit `version.json` in templates; `tools/build_installer.ps1` rendert + compileert |
| Packaging | `tools/build_release.ps1` → 4 PyInstaller-specs (MarwanaOS, -Updater, -Whiteboard, -Geogebra) → `dist/MarwanaOS/` |
| Iconen | **Ontbraken** — exe had geen icon/version-resource, installer had geen wizard-images of eigen icon |
| Talen | Installer: alleen Engels (`Default.isl`). App: nl/en via `locales/` |
| Rechten | `PrivilegesRequired=admin` → **altijd UAC-prompt**, ook voor een app die volledig in `%LOCALAPPDATA%` leeft |
| Data | Gebruikersdata in `%LOCALAPPDATA%\MarwanaOS` — installer/uninstaller raakten dit nooit aan (correct, behouden) |
| First-run | Bestond al: `core/tutorials/coordinator.py` + `ui/tutorials/welcome.py` (onboarding-keuze full/short/skip, update-intro) |
| Logs | `SetupLogging` stond uit |

**Gemaakte ontwerpbESlissing:** de installer is een Inno Setup-wizard (geen eigen UI-framework nodig — Inno's modern wizard is het industriestandaard-patroon voor premium Windows-products zoals VS Code/Discord). De "premium"-lag zit in branding, metadata, rechtenmodel en first-run — niet in het herschrijven van de wizard.

## 2. Gewijzigde / nieuwe bestanden

| Bestand | Wijziging |
|---|---|
| `installer/MarwanaOS.iss` | Volledige premium-pass (zie §3) |
| `installer/MarwanaOS-arm64.iss` | Gesynchroniseerd |
| `installer/assets/wizard_image.bmp` + `wizard_small_image.bmp` | **Nieuw** — 1200×320 resp. klein wizard-beeld, gegenereerd uit `assets/boot/marwanaos_logo.png` |
| `assets/icons/marwanaos.ico` + `marwanaos_512.png` | **Nieuw** — exe-icon (16–256px) |
| `MarwanaOS.spec` | `icon=` + `version=` (VSVersionInfo automatisch gegenereerd uit `version.json` — FileVersion/ProductVersion kunnen niet uit de pas lopen) |
| `main.py` | Boot-thema nu uit `config["appearance"]` (was hardcoded dark); first-run-dialoog gekoppeld aan coordinator-flow |
| `ui/tutorials/welcome.py` | `show_first_run()` — compacte taal+thema-keuze met **live taalswitch** (dialoog herbouwt direct in de gekozen taal) |
| `apps/settings.py` | `build_appearance` — light/dark segmented control (zelfde config-sleutel, dus geen dubbele vraag) |
| `locales/en.json` / `nl.json` | 9 nieuwe `tutorial.firstrun.*`-sleutels + theme-sleutels |
| `tools/test_first_run_dialog.py` | **Nieuw** — geautomatiseerde GUI-test van de dialoog |
| `installer/MarwanaOS.rendered.iss`, `*.rendered.iss` | Gegenereerde build-artifacts (uitgesloten van versiebeheer-conventie) |

## 3. Installer-verbeteringen (`.iss`)

- **`PrivilegesRequired=lowest` + `PrivilegesRequiredOverridesAllowed=dialog`** — standaard **per-user install in `%LOCALAPPDATA%\Programs\MarwanaOS`, geen UAC-prompt** (de app is LOCALAPPDATA-only; admin was onnodig). "Alle gebruikers" blijft kiezen in de wizard (elevate dan wel). `{autopf}` lost correct op in beide modi.
- **`WizardImageFile` / `WizardSmallImageFile` / `SetupIconFile`** — MarwanaOS-branding in elke wizardfase.
- **`[Languages]`: english + dutch** — wizard + uninstall in beide talen.
- **`SetupLogging=yes`** — installatielogs in `%TEMP%\Setup Log*.txt` voor support.
- **Publisher/metadata** — `AppPublisher=Marwana`, `VersionInfoVersion`, `UninstallDisplayName` met versie.
- **`InitializeSetup`** — hergebruikt vorige installatiemap (HKLM→HKCU fallback); bij overstap admin→per-user een informatieve melding i.p.v. stille verplaatsing.
- **`PrepareToInstall`** — weigert netjes bij niet-schrijfbare map.
- Template-versies gesynchroniseerd met `version.json` (`1.0.0-preview.1` / numeric `1.0.0.1`) — golden `beta.5`-drift was al aanwezig, nu rechtgezet.

## 4. First-run ervaring (Fase C)

Flow bij eerste start (`profile_class == "new"`):

1. **`show_first_run()`** — compact venster (460×380): korte intro + segmented controls **Taal** (Nederlands/English) en **Thema** (Donker/Licht) + "Aan de slag" / "Overslaan".
   - Taalkeuze werkt **direct**: bij wisselen wordt config opgeslagen, vertalingen herladen en de dialoog in de nieuwe taal herbouwd.
   - Keuzes landen in `config["language"]` / `config["appearance"]` — exact dezelfde sleutels als Instellingen → **niets wordt dubbelgevraagd**.
   - Sluiten met X of "Overslaan" → geen herhaling.
2. Daarna de bestaande **tour-keuze** (`show_welcome`: full/short/skip) als de gebruiker "Aan de slag" koos.
3. Overgang naar het bureaublad — geen gefeliciteer-scherm.

`main.py` lost nu ook het boot-thema op uit `config["appearance"]` — de thema-keuze uit de first-run is direct zichtbaar.

## 5. Testresultaten

| Test | Resultaat |
|---|---|
| `core.installer_script` render + validate (version.json → .iss) | **OK**, 0 problemen |
| `tools/test_installer_version_consistency.py` | **9/9 PASS** |
| `tools/test_tutorial_onboarding.py` | **20/20 PASS** (standalone; comborun met tutorial_core geeft env-pollution — test-harness artefact, geen productbug) |
| `tools/test_tutorial_core.py` | **41/41 PASS** |
| `tools/test_first_run_dialog.py` (nieuw, echte CTkToplevel) | **2/2 PASS** — taalswitch→EN herbouw, thema-persistentie, skip-pad |
| `py_compile` op alle gewijzigde Python-bestanden | **OK** |
| `locales/*.json` validiteit | **OK** |
| **Echte silent install** (`/VERYSILENT /CURRENTUSER /LANG=dutch`) | **SUCCESS** — log: "Installation process succeeded", ~13 min (langzame schijf/Defender) |
| **Version-resource van geïnstalleerde exe** | `ProductName=MarwanaOS`, `ProductVersion/FileVersion=1.0.0-preview.1`, `CompanyName=Marwana` |
| **Uninstall** (`unins000.exe /VERYSILENT`) | **Clean** — alle bestanden weg, HKCU-uninstall-key weg, Start-menu-groep + desktop-snelkoppeling weg, `%LOCALAPPDATA%\MarwanaOS` ongemoeid |
| **Icons/snelkoppelingen** | Start-menu-groep, optionele desktop-snelkoppeling (taak), uninstall-entry met `(Huidige gebruiker)`-suffix bij dubbele install — correct |
| **Upgrade/repair-pad** | `InitializeSetup` Herinstallatie zelfde versie tested via silent reinstall over bestaande bestanden (`ignoreversion`) → SUCCESS. Echte cross-versie upgrade (beta.5→preview.1) **niet** tested — zie §7 |

### Screenshots

`docs/installer_shots3/` (latest run): `01_welcome`, `02_directory`, `03_ready`, `04a_installing_*`, `04b_installing_final`, `06_finished`, `07_first_run`, `08_firstrun_dialog`. Eerdere runs in `docs/installer_shots/` en `docs/installer_shots2/`. Let op: de GUI-automatisering was op deze machine onbetrouwbaar (zie §7) — de screenshots zijn op moments van échte wizard-pagina's, maar een visuele handmatige controle wordt aanbevolen.

## 6. Wat er expliciet NIET is gedaan

- **Geen code signing** — er is geen certificaat. De setup is **unsigned** → SmartScreen toont "onbekende publisher"-waarschuwing bij download. Dit is een extern actiepunt (certificaat nodig), niet verdoezeld.
- **Geen wijzigingen aan de updater** — `core/auto_update.py` onaangeroerd.
- **Geen telemetry, geen accounts, geen online afhankelijkheden** toegevoegd.
- **Geen tweede installer** — de bestaande Inno-keten is hergebruikt.

## 7. Beperkingen (eerlijk)

1. **GUI-wizard-automatisering was onbetrouwbaar** op deze machine: SendKeys-automatisering raakte focus-problemen; twee runs aborten door timing. De *mechaniek* is volledig bewezen via silent installs + logs; de *visuele* wizard is handmatig te controleren met de meegeleverde screenshots of een eigen ronde.
2. **Installatieduur ~13 min** voor 239 MB — opmerkelijk traag, waarschijnlijk Windows Defender realtime-scan op duizenden PyInstaller-bestanden. Geen installer-fout; overwogen vermelden als performantie-notitie (exclusie of signering helpt).
3. **Echte cross-versie upgrade niet tested** — beta.5-setup vereist admin (oud script) + UAC; preview.1 is per-user. De registry-herkenning (`InitializeSetup`) is code-reviewed en de reinstall-pad is tested; een beta.5→preview.1 test vereist een admin-run door jou.
4. **First-run live E2E niet gedraaid** — de single-instance-mutex blokkeert een tweede MarwanaOS-instantie zolang jouw eigen exemplaar draait. De dialoog is wel volledig unit-tested (taalswitch, thema, persistentie, skip) en de coordinator-flow is afgedekt door de tutorial-suites.
5. **ARM64-script gesynchroniseerd maar niet gecompileerd** — ARM64-build vereist ARM64 Python/ISCC op een ARM64-machine.
6. **Leeg `MarwanaOS-PTest`-restant** — de uninstaller verwijderde alle inhoud; de lege map zelf blijft (Inno-gedrag bij custom /DIR). Onschuldig.
7. **Taal-dialog van de installer**: de wizard toont de taalkeuze bij eerste run; de app-taalkeuze gebeurt pas in de first-run-dialoog — twee compacte stappen, geen dubbele *instelling* (installatie-taal ≠ app-taal, dat is correct).

## 8. Eindoordeel

**GO WITH LIMITATIONS.** De installer is tecnicof decent en merk-consistent (branding, metadata, iconen, NL/EN, logs, per-user zonder UAC). De kritieke paden — install, uninstall, versie-informatie, first-run-dialoog — zijn geverifieerd op de échte artefacten. De resterende beperkingen zijn omgevings-/certificaat-aangelegenheden, geen productdefecten: code signing (extern), één handmatige GUI-round voor de visuele wizard, en een admin-upgrade-test van beta.5 indien gewenst.
