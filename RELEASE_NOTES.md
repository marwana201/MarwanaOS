# MarwanaOS 1.0.0 Release Notes

**Release Date:** December 2026
**Platform:** Windows x64 (installer available)
**License:** Proprietary

---

## About This Release

MarwanaOS 1.0.0 is the **first stable release** of MarwanaOS — a
local-first Windows desktop environment for mathematics teachers. After
five public betas, the core experience is declared stable: the desktop,
whiteboard, Math Studio, classroom tools and utilities are ready for
everyday teaching use.

## Highlights

### Stable apps
Digital Whiteboard, Settings, Calculator, Terminal, File Manager,
System Monitor, Task Manager, Display Guard, Calendar, Classroom Timer,
Teacher Workspace, Notes, Teaching Library, Math Studio, Lesson Planner
and Math Toolbox are stable in 1.0.0.

### Beta apps
- **MarwanAI** — renamed from MARWANA CHAT; now a regular app window
  with the same lifecycle as every other app.
- **MarwanaCraft** — sandbox survival game with an update mode that
  saves your world and closes safely during app updates.

### In development
Connected, My Account, MarwanaOS Share, Notifications, Chat and
Workspaces ship in 1.0.0 but are clearly labeled "in development" —
the Connect backend is not publicly hosted yet.

### App warnings
Apps that are not stable show a professional confirmation dialog before
they open. You can always continue, cancel, or dismiss the warning per
app; dismissed warnings can be reset in Settings → Apps.

### Whiteboard
Interactive canvas with pages, zoom/pan, object selection with magnetic
alignment, rich text, MathLive formula editing, concept maps, GeoGebra
Studio integration, persistent documents and true fullscreen that
covers the taskbar.

### Updater
Signed in-app updates (Ed25519 manifest + SHA-256-verified package),
external updater runtime, disk-space precheck, automatic backup,
boot-marker startup verification and rollback that restores a working
installation on any failure. User data in `%LOCALAPPDATA%\MarwanaOS` is
never touched.

### MarwanaCraft Update Mode
While an update downloads and verifies, MarwanaCraft can be played. The
world saves automatically; once the update is ready to install, an
active session gets a 30-second grace period, then the game closes
cleanly — always before any installation file is touched.

## System Requirements

- Windows 10 (64-bit, 1903+) or Windows 11 (64-bit), x64
- Windows on ARM64 runs via x64 emulation
- 4 GB RAM, ~300 MB disk space

## Installation

- **Installer (recommended):** run `MarwanaOS-Setup-1.0.0-win-x64.exe`.
- **Portable:** extract `MarwanaOS-1.0.0-win-x64.zip` anywhere and run
  `MarwanaOS.exe`.

Verify downloads with the SHA-256 checksums published on the release
page.

## Updating

Signed in-app updates: Settings → Check for Updates. The updater
verifies the manifest signature and package hash, keeps a backup of the
previous installation and rolls back automatically on failure.

## Known Limitations

- Connected accounts are in development; no public backend is hosted.
- MarwanAI and MarwanaCraft are beta.
- The installer is not Authenticode-signed; Windows SmartScreen may
  warn on first run.
- Dynamic construction geometry in the whiteboard is planned for a
  post-1.0.0 enhancement.

## Reporting Bugs

Please report bugs via [GitHub Issues](https://github.com/marwana201/MarwanaOS/issues).

**Thank you for using MarwanaOS!**
