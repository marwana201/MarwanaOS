# MarwanaOS

**Mathematics teaching software for Windows.**

MarwanaOS is a local-first Windows desktop environment for mathematics
teachers. It combines lesson planning, an interactive whiteboard, a math
studio, classroom tools and everyday desktop utilities into a single
portable application — built for the mathematics classroom.

> **Current Release:** 1.0.0 (Stable)
> **Platform:** Windows 10/11 x64
> **Website:** https://marwanaos-website.pages.dev/
> **License:** Proprietary — see [LICENSE](LICENSE)

---

## Features

- **Interactive Whiteboard** — Draw, annotate, and present mathematics concepts
  with a full-featured infinite canvas, shape tools, and undo/redo.
- **Math Studio** — Dedicated workspace for mathematical notation and computation.
- **Math Toolbox** — Quick-access mathematical tools and converters.
- **Lesson Planner** — Plan and organize mathematics lessons.
- **Teaching Library** — Manage and browse teaching resources.
- **Classroom Timer** — Visual countdown and interval timer for classroom use.
- **Classroom Mode** — Distraction-free presentation environment.
- **Notes** — Quick note-taking with local persistence.
- **Calendar** — Schedule and event management.
- **Calculator** — Full-featured desktop calculator.
- **File Manager** — Browse and manage local files.
- **Command Palette** — Quick application launch and system control via
  **Ctrl+Space** or the Search button.
- **Notification Center** — Centralized notification management with toast
  notifications and notification history.
- **Settings** — Appearance, notifications, language, and update management.
- **Automatic Updates** — Background update checking with desktop notifications.
- **Secure Owner Console** — Protected administrative interface.

## System Requirements

| Requirement       | Minimum                                      |
|-------------------|----------------------------------------------|
| Operating System  | Windows 10 (64-bit, version 1903 or later)   |
| Recommended       | Windows 11 (64-bit)                          |
| Architecture      | x64 (AMD64 / Intel 64)                       |
| ARM64             | Runs via Windows x64 emulation layer         |
| RAM               | 4 GB                                         |
| Disk Space        | 300 MB for the application                   |
| Display           | 1280 × 720 or higher                         |
| Network           | Optional (only for update checks)            |
| Python            | **Not required** for packaged releases       |

> **Note:** MarwanaOS runs on Windows ARM64 devices (such as Surface Pro with
> Snapdragon) through the built-in Windows x64 emulation layer. There is no
> native ARM64 build at this time.

## Quick Start

### Download and Run (Recommended)

1. Download `MarwanaOS-1.0.0-win-x64.zip` (portable) or
   `MarwanaOS-Setup-1.0.0-win-x64.exe` (installer) from the
   [Releases](https://github.com/marwana201/MarwanaOS/releases) page.
   Checksums are published in `SHA256SUMS.txt`.
2. Extract the ZIP to any folder (e.g., Desktop, Documents, or Program Files),
   or run the installer.
3. Run `MarwanaOS.exe`.
4. No installation or Python required.

See [INSTALL.md](INSTALL.md) for detailed instructions and
[the website](https://marwanaos-website.pages.dev/en/getting-started)
for setup help and documentation.

### Run from Source (Developers)

```powershell
py -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
python main.py
```

### Build a Portable Release

```powershell
.\tools\build_release.ps1
```

The release is created in `dist\MarwanaOS\`. Copy the entire folder to another
Windows computer and run `MarwanaOS.exe`. User data is stored per-user in
`%LOCALAPPDATA%\MarwanaOS`.

Build on the matching architecture: use 64-bit x64 Python for Intel/AMD Windows.
Native ARM64 builds require a native ARM64 Python runtime.

## Data Storage

All user data, preferences, and application state are stored locally in:

```
%LOCALAPPDATA%\MarwanaOS\
```

No data is transmitted to external servers. Network access is limited to
HTTPS update checks from GitHub.

## Updates

MarwanaOS checks for updates automatically at startup and can be checked
manually via **Settings → Check for Updates**. Signed releases are verified
with Ed25519 signatures, and update packages are validated against SHA-256
digests before installation. Installing an update launches the separate
`MarwanaOS-Updater.exe`, which backs up the current version, swaps files,
and rolls back automatically on failure. Your data in
`%LOCALAPPDATA%\MarwanaOS` is always preserved. See
[INSTALL.md](INSTALL.md) for details and [docs/release_pipeline.md](docs/release_pipeline.md)
for the release process.

## Bug Reports

Report bugs via [GitHub Issues](https://github.com/marwana201/MarwanaOS/issues).

Please include:
- MarwanaOS version (found in Settings → System)
- Windows version and architecture
- Steps to reproduce the issue
- Any error messages

## License

MarwanaOS is proprietary software. See [LICENSE](LICENSE) for full terms.

**You retain full ownership of all documents, lesson plans, and teaching
materials you create using MarwanaOS.**

## Changelog

See [CHANGELOG.md](CHANGELOG.md) for the full release history.
