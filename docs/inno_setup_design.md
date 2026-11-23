# MarwanaOS Installer Design — Inno Setup 6

Status: DRAFT — wacht op beoordeling vóór implementatie.

## Doel
Professionele Windows-installatie voor MarwanaOS, brainstorm alongside de
bestaande portable ZIP. De installer installeert de PyInstaller-onedir
build (`dist\MarwanaOS\`) in `%ProgramFiles%\MarwanaOS`.

## Architectuur

```
MarwanaOS-Setup-1.0.0-beta.1.exe   (Inno Setup installer, ~91 MB bronzip)
        │
        ├─ installeert in {autopf}\MarwanaOS\
        │     ├─ MarwanaOS.exe
        │     ├─ _internal\        (PyInstaller runtime + assets)
        │     ├─ LICENSE, INSTALL.md, RELEASE_NOTES.md
        │     └─ unins000.exe      (Inno uninstaller)
        │
        ├─ Start Menu-snelkoppeling: MarwanaOS
        ├─ Optioneel bureaublad-snelkoppeling
        └─ Uninstallatie via Windows "Apps & Features"
```

Gebruikersgegevens blijven **altijd** in
`%LOCALAPPDATA%\MarwanaOS\` — buiten de installatiemap. De installer raakt
die map nooit. Update = installer opnieuw draaien over bestaande map
(bestanden overschrijven; AppData onaangeroerd).

## Inno Setup script (`installer\MarwanaOS.iss`) — ontwerp

```iss
#define AppName "MarwanaOS"
#define AppVersion "1.0.0-beta.1"
#define AppPublisher "Marwana"
#define AppExeName "MarwanaOS.exe"

[Setup]
AppId={{7D2E4A1B-…-…-…-…}}          ; vaste GUID, nooit wijzigen
AppName={#AppName}
AppVersion={#AppVersion}
AppPublisher={#AppPublisher}
DefaultDirName={autopf}\MarwanaOS
DefaultGroupName=MarwanaOS
PrivilegesRequired=admin             ; Program Files vereist admin;
                                      ; alternativ: PrivilegesRequired=lowest
                                      ; + DefaultDirName={localappdata}\Programs\MarwanaOS
OutputDir=installer\output
OutputBaseFilename=MarwanaOS-Setup-{#AppVersion}-win-x64
Compression=lzma2/ultra64
SolidCompression=yes
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
MinVersion=10.0
VersionInfoVersion={#AppVersion}
VersionInfoDescription=MarwanaOS Setup
UninstallDisplayIcon={app}\{#AppExeName}

[Files]
Source: "dist\MarwanaOS\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs

[Icons]
Name: "{group}\MarwanaOS"; Filename: "{app}\{#AppExeName}"
Name: "{group}\Uninstall MarwanaOS"; Filename: "{uninstallexe}"
Name: "{autodesktop}\MarwanaOS"; Filename: "{app}\{#AppExeName}"; Tasks: desktopicon

[Tasks]
Name: "desktopicon"; Description: "Bureaublad-snelkoppeling"; GroupDescription: "Extra:";

[Run]
Filename: "{app}\{#AppExeName}"; Description: "MarwanaOS starten"; \
  Flags: nowait postinstall skipifsilent
```

## Belangrijke beslissingen

| Beslissing | Keuze | Reden |
|---|---|---|
| Installatiemap | `{autopf}\MarwanaOS` (admin) of `{localappdata}\Programs\MarwanaOS` (geen admin) | Program Files is conventie; per-user optioneel voor school-PC's zonder admin |
| Gebruikersdata | Nooit in `{app}` — blijft `%LOCALAPPDATA%` | Updates/installer-uninstall Mag Settings/docs/whiteboards niet verwijderen |
| Upgrade | Installer opnieuw draaien (`ignoreversion`) | Eenvoudig, geen custom migratie nodig; AppData persistent |
| Architectuur | `x64compatible` | ARM64 draait via x64-emulatie; native ARM64 apart (toekomst) |
| Uninstall | Inno `unins000.exe` verwijdert alleen `{app}` | AppData blijft achter — uninstall-refunctie moet dit documenteren (bewust: geen dataverlies) |
| Code signing | Optioneel later (Authenticode-cert) | Geen cert aanwezig; SmartScreen-waarschuwing_expected bij beta — documenteren |

## Upgrade-scenario's

1. **Fresh install** → `{app}` + snelkoppelingen.
2. **Upgrade over bestaande install** → bestanden overschreven; `%LOCALAPPDATA%`
   onaangeroerd; geen downgrade-blokkade op installer-niveau (updater regelt
   dat op app-niveau).
3. **Uninstall** → alleen `{app}` weg; AppData blijft (documenteren in
   uninstall-pagina: "Je gegevens blijven bewaard in %LOCALAPPDATA%\MarwanaOS").

## Build-flow (reproduceerbaar)

```powershell
.\tools\build_release.ps1            # → dist\MarwanaOS\
.\tools\build_installer.ps1          # → installer\output\MarwanaOS-Setup-1.0.0-beta.1-win-x64.exe
```

`build_installer.ps1` controleert IsCC.exe (Inno Setup 6) en draait
`iscc installer\MarwanaOS.iss`. Installer is ~90–100 MB (lzma2-gecomprimeerd).

## Open punten voor beoordeling

1. Admin-install (`Program Files`) vs. per-user install (`%LOCALAPPDATA%\Programs`)?
   Aanbeveling: **admin + Program Files** (professioneler); per-user als fallback.
2. Bureaublad-snelkoppeling default aan of uit?
3. Authenticode-signing later nodig (SmartScreen) — cert is extern, niet in repo.
4. Moet de installerOffering "portable mode" detecteren ( zip-extract)
   of zijn installer en portable strikt gescheiden distributies?
