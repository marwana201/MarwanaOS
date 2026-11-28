# MarwanaOS 1.0.0-beta.4 Release Notes

**Release Date:** November 2026
**Platform:** Windows x64 (portable, no installation required)
**License:** Proprietary

---

MarwanaOS is a Windows desktop environment for mathematics education: an
interactive whiteboard, math workspace, classroom tools, teaching
library, chat assistant, and owner broadcast system — all in one
portable application.

## About This Release

Feature and UX release. It builds on the beta.3 updater-hardening work
and adds the Marwana Chat quality pipeline, a new custom window chrome,
notification-center filters, configurable toasts, new settings options,
and polish across the built-in apps.

## What's New in beta.4

### Marwana Chat quality pipeline
- **Task-aware answers** — each answer is classified by intent and
  response type, then checked by deterministic math, structure and
  didactic validators plus an optional AI review.
- **Single bounded improvement round** — weak answers may be rewritten
  once and re-checked; the result is adopted, rejected or marked failed,
  with the proposal preserved for review — never silently applied.
- **Task metadata section** — a collapsible panel in the chat shows the
  detected task classification for transparency.

### Window & desktop experience
- **Custom window chrome** — app windows now have a drag bar with
  minimize / maximize / close and edge resizing.
- **Single-instance launch** — starting MarwanaOS while it is already
  running hands off to the existing instance instead of opening a
  duplicate.
- **Start in background** — new setting to launch without a visible
  window (useful with autostart); reopen via the global hotkey or
  Windows search.
- **Start menu shortcut creator** — create a shortcut directly from
  Settings.

### Notifications
- **Notification Center filters** — unread-only toggle and a
  per-category filter dropdown.
- **Toast size setting** — choose Compact, Normal or Large toasts.
- **Toast improvements** — countdown progress, hover-to-pause and
  smoother presentation.

### Apps & polish
- Improvements across the calculator, calendar, classroom mode and
  timer, display guard, file manager, lesson planner, math studio and
  math toolbox, notes, settings, system monitor, teacher workspace,
  teaching library, terminal, whiteboard shell and AHK center.
- Whiteboard shell visual refresh (card styling and accent colors).
- Remote broadcast poll interval reduced to ~60 seconds.
- New owner-recovery tooling for support scenarios.
- Updated English and Dutch locales.

## Upgrading to beta.4

- **From `1.0.0-beta.3`:** the in-app updater offers this release
  normally. The update uses the external-runtime updater with
  boot-marker verification, safe child termination, filesystem retries
  and rollback — introduced in beta.3.
- **From `1.0.0-beta.2.1` or older:** the in-app updater will **not**
  offer this update. This is intentional — the old updater predates the
  external-runtime fix and cannot safely perform the upgrade. Install
  beta.4 manually:

  1. Download `MarwanaOS-1.0.0-beta.4-win-x64.zip` from
     [Releases](https://github.com/marwana20/MarwanaOS/releases).
  2. Close MarwanaOS completely.
  3. Extract the ZIP and replace your existing installation folder
     (or extract to a new folder and update your shortcut).
  4. Start `MarwanaOS.exe` — it will report version `1.0.0-beta.4`.

  From beta.4 onward, all updates use the hardened external-runtime
  updater.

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

- This is a **beta release**. You may encounter bugs or incomplete
  features.
- AI-powered features (including the chat quality pipeline) require a
  local [Ollama](https://ollama.com) installation and are entirely
  optional; without it, answers simply skip the AI review stage.
- Owner broadcasts require internet access.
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
