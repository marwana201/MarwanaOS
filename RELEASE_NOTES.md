# MarwanaOS 1.0.0-beta.3 Release Notes

**Release Date:** November 2026
**Platform:** Windows x64 (portable, no installation required)
**License:** Proprietary

---

## About This Release

Reliability release focused on the in-app updater. The update pipeline now
proves a successful startup before declaring an update complete, safely
terminates a failed new build, and retries transient file locks during
rollback — fixes proven in live end-to-end testing.

## What's New in beta.3

### Updater hardening
- **Boot-marker startup verification** — the updater now waits up to
  120 seconds for the new build to prove it reached a working desktop,
  validating process id, version and timestamp. An app that merely stays
  alive (for example on an error dialog) can no longer pass as a
  successful update.
- **Automatic rollback of failed startups** — when startup verification
  fails, only the process the updater itself launched is terminated
  (bounded terminate → kill → verify) and the previous version is
  restored from backup.
- **Transient file-lock retries** — rollback and restore now tolerate
  brief Windows file locks left behind by a just-terminated process,
  instead of failing mid-restore.
- **Correct architecture selection on ARM64 PCs** — the updater reads
  the executable's PE header, so x64 builds update correctly on ARM64
  laptops running under emulation.
- **Fail-safe process detection** — the old app's exit is confirmed via
  a system process snapshot, never assumed.
- **External updater runtime** — before starting an update, MarwanaOS
  now copies the updater and its complete runtime payload to a staging
  folder outside the installation and launches it from there. The
  updater therefore never holds its own files inside the folder it is
  replacing, eliminating a class of failures where the update could not
  swap directories and a failed rollback left a damaged installation.
  Staging is verified (checksum + tree signature) and cleaned up safely;
  if staging or launch fails, the update is aborted and the current
  installation keeps running untouched.

## Upgrading to beta.3 — important

**If you are running `1.0.0-beta.2.1`, the in-app updater will NOT offer
this update.** This is intentional: the beta.2.1 updater predates the
external-runtime fix and cannot safely perform this particular upgrade.
To move to beta.3:

1. Download `MarwanaOS-1.0.0-beta.3-win-x64.zip` from
   [Releases](https://github.com/marwana20/MarwanaOS/releases).
2. Close MarwanaOS completely.
3. Extract the ZIP and replace your existing installation folder (or
   extract to a new folder and update your shortcut).
4. Start `MarwanaOS.exe` — it will report version `1.0.0-beta.3`.

From beta.3 onward, all updates use the new external-runtime updater
with boot-marker verification, safe child termination and rollback
retries.

## Highlights (from beta.2, unchanged)

### For Mathematics Teachers
- **Math Studio ↔ Whiteboard bridge** — send whole worksheets, single blocks,
  graphs, figures, optional answers, and step-by-step algebra solutions to
  the interactive whiteboard as editable objects.
- **Exam & grading mode in Math Studio** — fullscreen student view plus a
  teacher grading assistant with normalized answer checking.
- **Teaching Library 2.0** — categories, favorites, metadata, notes,
  edit/delete.
- **Teacher Workspace hub** — one-click workspace presets (Preparation,
  Teaching, Presentation, Focus) with automatic window snapping.
- **Classroom Timer** — presets, volume, alarm, and progress bar in
  presentation mode.
- **Classroom Mode** — real lesson flow: auto-launches Display Guard,
  Timer, Toolbox and Whiteboard in a tiled layout.
- **Marwana Chat upgrades** — WYSIWYG math editor (LaTeX preview), lesson
  design prompt, and didactic coaching guidance for math explanations.

### Owner Broadcasts
- **Cross-machine announcements** — broadcasts published in the Owner
  Console are pushed to the official feed; every MarwanaOS install with
  internet receives them within ~5 minutes as notifications.

### Fluid Desktop Experience
- Consistent eased motion across the OS: boot sequence, app windows,
  command palette, notification center, toasts, and dialogs.
- Faster, smoother boot handoff to the desktop.

### Improvements & Fixes
- Universal search now covers the question bank, notes, lesson plans,
  worksheets, teaching materials, agenda items and whiteboards.
- File Manager: folder navigation, filter, and preview pane.
- Terminal is now a real command runner; Notes has debounced autosave,
  delete and favorites; Calendar supports edit/delete.
- Atomic writes for settings, display guard and game saves.
- In-app release notes viewer in Settings → Updates.

## System Requirements

- Windows 10 (64-bit, version 1903+) or Windows 11 (64-bit)
- x64 processor (Intel or AMD); on Windows on ARM the x64 build runs
  under emulation
- 4 GB RAM
- 300 MB disk space

## Getting Started

1. Download the latest `MarwanaOS-*-win-x64.zip` from
   [Releases](https://github.com/marwana20/MarwanaOS/releases).
2. Extract the ZIP to any folder.
3. Run `MarwanaOS.exe`.

## Known Issues and Limitations

- This is a **beta release**. You may encounter bugs or incomplete features.
- AI-powered features require a local [Ollama](https://ollama.com)
  installation and are entirely optional.
- Owner broadcasts require internet access and propagate within ~5 minutes.
- The x64 build runs under emulation on Windows on ARM devices; a
  native ARM64 build is not included in this release. The updater
  manifest may contain an `arm64`-labeled asset that points to the same
  x64 package — this is a compatibility alias for older updaters, **not**
  a native ARM64 build.

## Reporting Bugs

Please report bugs via
[GitHub Issues](https://github.com/marwana20/MarwanaOS/issues).

---

**Thank you for trying MarwanaOS!**
