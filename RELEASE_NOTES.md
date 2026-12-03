# MarwanaOS 1.0.0-beta.5 Release Notes

**Release Date:** December 2026
**Platform:** Windows x64 (installer available)
**License:** Proprietary

---

## About This Release

Third public beta. This release hardens the in-app updater end-to-end
and fixes taskbar feedback in the lesson assistant.

## What's New in beta.5

### Updater reliability & security
- **External updater runtime** — the updater is now staged outside the
  installation directory (`%LOCALAPPDATA%\MarwanaOS\updater-runtime`)
  before launch. Previously the updater ran from inside the folder it
  was replacing, which could pin files and leave a broken installation
  after a failed update.
- **Staging integrity checks** — the staged updater executable is
  verified by SHA-256 and the full `_internal` payload tree by a
  deterministic signature (file count, sizes and paths). Any mismatch
  aborts the hand-off safely and leaves the installation untouched.
- **Failure cleanup** — if the updater fails to launch, its staged
  runtime is removed automatically; stale runtimes are cleaned up on
  startup. Cleanup never touches directories that may belong to a
  running updater.
- Signed updates (Ed25519 manifest + SHA-256 verified package,
  automatic backup and rollback) remain unchanged.

### Lesson Assistant
- **Empty-state feedback** — clicking the taskbar lesson-assistant
  button (◈) with no open suggestions now shows a transient toast
  ("Er zijn nu geen suggesties.") instead of doing nothing.
- **Visible error handling** — if the assistant panel cannot be opened,
  the failure is logged and reported to the user instead of being
  silently ignored.

### Desktop Environment
- Custom Windows shell: animated boot sequence, draggable desktop,
  start menu, taskbar, command palette, window overview, notification
  center and quick settings.
- Widgets with persistent layouts, personalization options and
  en/nl localization.
- Single-instance enforcement and crash-safe configuration recovery.

### For Mathematics Teachers
- **Whiteboard** — interactive canvas with pages, zoom/pan, object
  selection, magnetic alignment, rich text, MathLive formula editing,
  lesson mode and documents that persist across restarts.
- **Math Studio** — structured worksheet blocks, LaTeX segments,
  step-by-step equation solving (linear, quadratic, inequalities),
  undo/redo, autosave and PDF export.
- **Teacher Workspace** — lesson presets, lesson controller with
  context-aware recommendations, lesson planner, classroom timer and
  classroom mode.
- **Teaching Library** — categorized materials with favorites,
  metadata and notes.

### Connected Accounts (Preview)
- Account sign-in, workspaces, chat, share and owner broadcasts are
  implemented and security-reviewed, but the Connect backend is **not
  publicly hosted yet**. Connected shows an explicit preview notice and
  all local features keep working without it.
- Administrator sign-in for school/owner deployments is included.

## Upgrading to beta.5

- **From `1.0.0-beta.3` or older:** install beta.5 manually — download
  the ZIP, close MarwanaOS, extract and replace your installation
  folder (or extract to a new folder and update your shortcut).
- **From `1.0.0-beta.4`:** the in-app updater offers this release
  normally once the beta.5 manifest is published.
- From beta.5 onward, all updates use the hardened external-runtime
  updater described above.

## System Requirements

- Windows 10 (64-bit, version 1903+) or Windows 11 (64-bit)
- x64 processor (Intel or AMD). Windows on ARM64 runs MarwanaOS via
  x64 emulation — physically tested on Snapdragon X Plus only.
- 4 GB RAM
- 300 MB disk space

## Getting Started

1. Download `MarwanaOS-1.0.0-beta.5-win-x64.zip` or
   `MarwanaOS-Setup-1.0.0-beta.5-win-x64.exe` from Releases.
2. Extract the ZIP to any folder, or run the installer.
3. Run `MarwanaOS.exe`.

## Known Issues and Limitations

- This is a **beta release**. You may encounter bugs or incomplete
  features.
- **Connected accounts are preview-only** — no public server exists
  yet; the account window says so explicitly.
- AI-powered features (MARWANA AI, Marwana Chat assistant) require a
  local [Ollama](https://ollama.com) installation or a configured API
  key, and are entirely optional.
- Physical validation was performed on a Samsung Galaxy Book4 Edge
  (Snapdragon X Plus, Windows 11 ARM64 via x64 emulation) only; other
  hardware may vary.
- Dynamic construction geometry in the whiteboard (objects that stay
  linked to their anchor points) is planned for a post-beta.5
  enhancement and is not part of this build.
- Whiteboard documents persist locally; cloud sync is not available.

## Reporting Bugs

Please report bugs via
[GitHub Issues](https://github.com/marwana20/MarwanaOS/issues).

---

**Thank you for trying MarwanaOS!**
