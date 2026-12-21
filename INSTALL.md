# Installing MarwanaOS

## Download

Download the latest release from the
[GitHub Releases](https://github.com/marwana201/MarwanaOS/releases) page:

**`MarwanaOS-1.0.0-win-x64.zip`** (portable) or
**`MarwanaOS-Setup-1.0.0-win-x64.exe`** (installer)

## System Requirements

- **Windows 10** (64-bit, version 1903 or later) or **Windows 11** (64-bit)
- **x64 processor** (Intel or AMD). ARM64 devices run MarwanaOS via Windows
  x64 emulation.
- **4 GB RAM** minimum
- **300 MB** free disk space
- No Python installation required

## Installation

### Option A: Installer (recommended)

Run `MarwanaOS-Setup-1.0.0-win-x64.exe` and follow the wizard.
MarwanaOS installs to `C:\Program Files\MarwanaOS` (admin) or offers a
per-user install. Start Menu and optional desktop shortcuts are created.

### Option B: Portable ZIP

MarwanaOS is also available as a **portable application** — no installer is needed.

1. **Extract** the downloaded ZIP file to any folder:
   - Your Desktop
   - Your Documents folder
   - `C:\Program Files\MarwanaOS` (no administrator rights needed to run)
   - A USB drive (for portable use)

2. **Run** `MarwanaOS.exe` from the extracted `MarwanaOS` folder.

3. MarwanaOS will start with its boot sequence and load the desktop.

> **Important:** Keep all files in the `MarwanaOS` folder together. Do not move
> `MarwanaOS.exe` out of the folder — it needs the accompanying files to run.

## User Data

All your data, settings, and documents are stored in:

```
%LOCALAPPDATA%\MarwanaOS\
```

This is typically located at:

```
C:\Users\<YourUsername>\AppData\Local\MarwanaOS\
```

Your data is **separate from the application folder**, so you can:
- Move the application folder without losing your data
- Run MarwanaOS from a USB drive on different computers (each computer
  maintains its own data)

## Updating

MarwanaOS checks for updates automatically at startup. You can also check
manually in **Settings → Check for Updates**.

To update:
1. When an update is available, **Settings → Check for Updates** shows the
   new version and release notes. Choose **INSTALL UPDATE**.
2. MarwanaOS closes and `MarwanaOS-Updater.exe` downloads the signed,
   SHA-256-verified package, backs up your current version, installs the
   update, and restarts MarwanaOS. If anything fails, the previous version
   is restored automatically.
3. Updates require the signed `updater_manifest.json`; the unsigned
   `version.json` file is used only to notify you that a check is possible.

To update manually (fallback):
1. Download the new release ZIP.
2. Close MarwanaOS.
3. Replace the contents of your MarwanaOS folder with the new files.
4. Start `MarwanaOS.exe`.

Your data in `%LOCALAPPDATA%\MarwanaOS` is preserved automatically.

## Uninstalling

1. Delete the `MarwanaOS` application folder.
2. Optionally, delete your user data at `%LOCALAPPDATA%\MarwanaOS`.

## Troubleshooting

### MarwanaOS does not start
- Verify you are running Windows 10 (1903+) or Windows 11, 64-bit.
- Make sure all files from the ZIP are extracted together.
- Try running `MarwanaOS.exe` as administrator if you placed it in a
  protected folder.

### Missing DLL errors
- Ensure you extracted the **complete** ZIP contents, not just `MarwanaOS.exe`.
- The `_internal` folder must remain next to `MarwanaOS.exe`.

### High memory usage
- MarwanaOS typically uses 200–400 MB of RAM. This is normal for a desktop
  application with multimedia boot and graphical tools.

## Running from Source

For developers who want to run from source code:

```powershell
# Clone the repository
git clone https://github.com/marwana201/MarwanaOS.git
cd MarwanaOS

# Create a virtual environment
py -m venv .venv
.\.venv\Scripts\Activate.ps1

# Install dependencies
pip install -r requirements.txt

# Optional: install multimedia dependencies
pip install pygame av

# Run MarwanaOS
python main.py
```

## Building a Release

```powershell
.\tools\build_release.ps1
```

The release will be created in `dist\MarwanaOS\` with all three
executables (`MarwanaOS.exe`, `MarwanaOS-Updater.exe`,
`MarwanaOS-Whiteboard.exe`), a merged `_internal` folder, documentation
and `SHA256SUMS.txt`.

For verification builds that must not touch `dist\`, pass a scratch
directory:

```powershell
.\tools\build_release.ps1 -DistPath dist_phase5
```
