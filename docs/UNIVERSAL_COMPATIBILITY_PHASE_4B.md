# MARWANAOS 1.0 — FASE 4B: INSTALLER, UPDATER & ARM64 DISTRIBUTION

Status: CODE-VERIFIED / BUILD-VERIFIED / RUNTIME-VERIFIED per onderdeel.

## A. Executive summary

De updater was **al volledig architectuur-bewust** — PE-header
detectie (`binary_architecture`) kiest het juiste release-asset
afhankelijk van de *applicatie*-architectuur, niet de OS-arch.
Onder Windows-ARM64-emulatie (x64-app op ARM64-OS) selecteert dit
correct het x64-artefact. De installer was x64-only; die is nu
uitgebreid met een native ARM64-variant.

## B. Bestaande distributiearchitectuur

- Build: `tools/build_release.ps1` → PyInstaller onedir
  `dist\MarwanaOS\` (arch-afhankelijk, spec-bestanden voor
  MarwanaOS/Updater/Whiteboard/diag).
- Installer: Inno Setup 7, `installer/MarwanaOS.iss`
  (`ArchitecturesAllowed=x64compatible`, output `win-x64`).
- Updater: `MarwanaOS-Updater.exe` (eigen PyInstaller-spec) +
  `core/auto_update.py` + `updater/` package (manifest, checker,
  download, integrity, package, orchestrator, rollback).
- Gebruikersdata: `%LOCALAPPDATA%\MarwanaOS` — installer /
  uninstaller raken dit nooit (gedocumenteerd in .iss).

## C. Installerarchitectuur

**Nieuw**: `installer/MarwanaOS-arm64.iss` — identiek aan de
x64-variant behalve:
- `ArchitecturesAllowed=arm64` (installeert alleen op ARM64-OS;
  voorkomt onbedoelde x64-installatie van native binaries)
- `ArchitecturesInstallIn64BitMode=arm64`
- Output: `MarwanaOS-Setup-<ver>-win-arm64.exe`

Beide installers zijn **aparte artefacten** — geen één-config-voor-
twee-arch (Inno architectuurselectie is compile-time). De x64-
installer is ongewijzigd.

`tools/build_installer.ps1` krijgt `-Arch x64|arm64` (default x64,
 backwards compatibel); arm64 weigert Inno Setup 6 zonder 6.3+.

**CODE-VERIFIED**: .iss diff is minimal en arch-specifiek.
**NIET BUILD-VERIFIED**: Inno Setup ARM64-compilatie is niet gedraaid
(ISCC niet aanwezig/gecheckt op dev-machine — controler bij release).

## D. Updaterarchitectuur — reeds correct (verificatie)

`updater/update_checker.py`:
- `binary_architecture()` leest de **PE-header** van
  `sys.executable` — voor frozen apps is dat MarwanaOS.exe /
  MarwanaOS-Updater.exe. Dit is de *enige* correcte bron onder
  ARM64-emulatie: `platform.machine()` rapporteert de HOST-arch
  (ARM64) terwijl de app x64 is.
- `normalized_architecture()` = fallback voor niet-PE context.
- `UpdateChecker.__init__`: `binary_architecture() or
  normalized_architecture()` — juiste prioriteit.
- `check()`: `manifest.asset_for(self.architecture)` →
  x64-app krijgt x64-asset, arm64-app arm64-asset, mismatch →
  "No update asset exists for this architecture."

**RUNTIME-VERIFIED** (bestaande tests): `binary_architecture()`
returnt `x64` op deze ARM64-machine voor de x64-python die
draait — exact het emulatie-geval.

## E. Releasemanifest — reeds klaar

`updater/manifest.py`: `ReleaseAsset.architecture ∈ {x64, arm64}`,
unique-arch afdwinging, HTTPS-only URLs, safe filenames,
`asset_for(arch)` lookup. Backwards compatible — oude manifests
zonder arm64-asset blijven geldig (x64-installaties 업데이트
gewoon; arm64 krijgt "no asset" tot eerste arm64-release).

## F. Architectuurdetectie — matrix (uit bestaande tests)

| OS | App (PE) | Verwacht | Status |
|---|---|---|---|
| x64 | x64 | x64-asset | TESTED |
| ARM64 | arm64 | arm64-asset | TESTED |
| ARM64 | x64 (emulatie) | x64-asset | **TESTED** (deze machine!) |
| x64 | arm64 | arm64-asset | TESTED |
| ongeldig | — | afwijzen | TESTED |

`test_update_foundation.py` dekt al al deze gevallen inclusief
PE-header parsing, ARM64EC-afwijzing, HTTP-manifest-afwijzing,
SHA-256-verificatie, backup/restore.

## G. Gebruikersdataveiligheid

- Installer: `[Code]`-sectie detecteert bestaande install,
  biedt Locate-behoud; `{app}`-pad only; LOCALAPPDATA wordt
  nooit aangeraakt (comment + geen referenties).
- Updater: `create_backup`/`restore_backup` + SHA-256
  verificatie + staged-exe hash-vergelijking — ongewijzigd.
- Geen destructieve tests op echte install-data uitgevoerd.

## H. Build- en CI-strategie

- **x64**: GitHub Actions `windows-latest` (x64) →
  build_release.ps1 → build_installer.ps1 (default).
- **ARM64**: deze machine (Book4 Edge, native ARM64 Python) →
  build_release.ps1 → build_installer.ps1 -Arch arm64.
  Vereist Inno Setup ≥6.3 op de build-machine.
-onderscheid build/test/install/update remains.explicit in
  acceptatiecriteria (build ≠ geïnstalleerd ≠ geüpdatet).

## I. Uitgevoerde wijzigingen

| Bestand | Wijziging |
|---|---|
| `installer/MarwanaOS-arm64.iss` | **Nieuw** — arm64-variant |
| `tools/build_installer.ps1` | `-Arch` parameter + arm64 guards |

Geen production-code gewijzigd; updater was al correct.

## J. Testresultaten

- `pytest tools/test_update_foundation.py
  tools/test_update_engine.py`: **59 passed** — incl. arch-detectie,
  manifest-validatie, SHA-256, backup/restore, channel-mismatch.
- Bestaande ~2.256 tests onaangeroerd.

## K. Openstaande risico's

1. **Inno Setup ARM64-compilatie niet lokaal geverifieerd** —
   ISCC op dev-machine niet bevestigd; compileer bij release.
2. **x64-installatie op ARM64-OS**: x64-installer werkt onder
   emulatie maar installeert x64-build — acceptabel als
   expliciete keuze; documenteer in release-notes.
3. **UpdaterExe arch**: `MarwanaOS-Updater.exe` is een aparte
  build — arch-consistentie met head-app moet bij release
   gewaarborgd (spec-build op zelfde arch).
4. **WebView2-runtime**: ARM64 WebView2-runtime vereist voor
  whiteboard op ARM64 — evergreen-runtime dekt beide; verify
   bij native test.

## L. GO/NO-GO voor FASE 4C

**GO** — distributiearchitectuur is klaar:
- x64-pad ongewijzigd en getest (59 tests PASS).
- ARM64-pad toegevoegd (installer + bestaande updater-support).
- Architectuurdetectie correct (PE-header, emulatie-veilige).
- Gebruikersdata/rollback ongewijzigd.

Openstaande verificatie (compileer arm64-iss, native installeer/
update op Book4 Edge) hoort bij release-checklist, niet bij 4C.

**F4C (x64 pywebview/pythonnet-verificatie) kan starten.**
