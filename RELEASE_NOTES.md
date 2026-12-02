# MarwanaOS 1.0.0-beta.4 Release Notes

**Release Date:** December 2026
**Platform:** Windows x64 (installer available)
**License:** Proprietary

---

## About This Release

Second public beta, building on beta.3. The focus of this release is
more precise formula editing and professional PDF export in Math
Studio.

## Highlights

### Math Studio
- **Inline formula chips** — every LaTeX formula inside a question,
  answer or explanation block is now shown as a clickable chip. Click
  it to edit exactly that formula segment in the MathLive editor
  without touching the surrounding text.
- **Formula-accurate PDF export** — worksheets and answer sheets can be
  exported to PDF with properly typeset formulas, rendered through the
  local browser engine. If formula rendering is unavailable, export
  automatically falls back to the standard renderer — no data is ever
  lost.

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
- **Math Studio** — structured worksheet blocks (questions, answers,
  explanations, points), LaTeX segments, undo/redo, autosave, PDF
  export, exam and grading mode.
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

### Updates & Reliability
- Signed in-app updates (Ed25519 manifest + SHA-256 verified package,
  automatic backup and rollback).
- Atomic writes for settings and documents; DPAPI-protected local
  credentials.

## System Requirements

- Windows 10 (64-bit, version 1903+) or Windows 11 (64-bit)
- x64 processor (Intel or AMD). Windows on ARM64 runs MarwanaOS via
  x64 emulation — physically tested on Snapdragon X Plus only.
- 4 GB RAM
- 300 MB disk space

## Getting Started

1. Download `MarwanaOS-1.0.0-beta.4-win-x64.zip` or
   `MarwanaOS-Setup-1.0.0-beta.4-win-x64.exe` from Releases.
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
- Whiteboard rich-text engine work is still in progress and is not part
  of this build.
- Whiteboard documents persist locally; cloud sync is not available.

## Reporting Bugs

Please report bugs via
[GitHub Issues](https://github.com/marwana20/MarwanaOS/issues).

---

**Thank you for trying MarwanaOS!**
