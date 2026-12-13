; MarwanaOS Installer — Inno Setup 7
; Builds MarwanaOS-Setup-<version>-win-arm64.exe from the PyInstaller onedir build.
; ARM64-native variant: requires Inno Setup 6.3+ (arm64 architecture support).
; User data in %LOCALAPPDATA%\MarwanaOS is NEVER touched by install/uninstall.

#define AppName "MarwanaOS"
#define AppVersion "1.0.0-beta.5"
#define AppVersionNumeric "1.0.0.5"
#define AppPublisher "Marwana"
#define AppExeName "MarwanaOS.exe"
#define AppId "{{8F3B7C2E-4D5A-4E6B-9C1D-2A7F5E8B3D4C}"

[Setup]
AppId={#AppId}
AppName={#AppName}
AppVersion={#AppVersion}
AppVerName={#AppName} {#AppVersion}
AppPublisher={#AppPublisher}
DefaultDirName={autopf}\MarwanaOS
DefaultGroupName={#AppName}
PrivilegesRequired=admin
PrivilegesRequiredOverridesAllowed=dialog
OutputDir=output
OutputBaseFilename=MarwanaOS-Setup-{#AppVersion}-win-arm64
Compression=lzma2/ultra64
SolidCompression=yes
ArchitecturesAllowed=arm64
ArchitecturesInstallIn64BitMode=arm64
MinVersion=10.0
VersionInfoVersion={#AppVersionNumeric}
VersionInfoDescription={#AppName} Setup {#AppVersion}
UninstallDisplayName={#AppName} {#AppVersion}
UninstallDisplayIcon={app}\{#AppExeName}
CloseApplications=yes
RestartApplications=no
WizardStyle=modern

[Languages]
Name: "english"; MessagesFile: "compiler:Default.isl"

[Tasks]
Name: "desktopicon"; Description: "Create a &desktop shortcut"; GroupDescription: "Additional icons:"

[Files]
Source: "..\dist\MarwanaOS\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{group}\{#AppName}"; Filename: "{app}\{#AppExeName}"
Name: "{group}\Uninstall {#AppName}"; Filename: "{uninstallexe}"
Name: "{autodesktop}\{#AppName}"; Filename: "{app}\{#AppExeName}"; Tasks: desktopicon

[Run]
Filename: "{app}\{#AppExeName}"; Description: "Launch {#AppName}"; Flags: nowait postinstall skipifsilent

[Code]
// MarwanaOS stores ALL user data in %LOCALAPPDATA%\MarwanaOS.
// The installer and uninstaller intentionally never reference that folder,
// so settings, documents, whiteboards and security tokens survive
// installs, upgrades and uninstalls.

function InitializeSetup(): Boolean;
var
  InstallDir: string;
begin
  // Detect a previous installation and offer to keep its location.
  // Per-machine installs register under HKLM, per-user installs under HKCU.
  InstallDir := '';
  if not RegQueryStringValue(HKLM, 'SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall\' + '{#AppId}_is1', 'InstallLocation', InstallDir) then
    RegQueryStringValue(HKCU, 'SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall\' + '{#AppId}_is1', 'InstallLocation', InstallDir);
  if InstallDir <> '' then
    WizardForm.DirEdit.Text := InstallDir;
  Result := True;
end;

function PrepareToInstall(var NeedsRestart: Boolean): String;
begin
  // Refuse to install onto a path we cannot write (e.g. wrong drive perms).
  if not DirExists(ExpandConstant('{app}')) then
  begin
    if not ForceDirectories(ExpandConstant('{app}')) then
    begin
      Result := 'Cannot create installation directory: ' + ExpandConstant('{app}');
      exit;
    end;
  end;
  NeedsRestart := False;
  Result := '';
end;
