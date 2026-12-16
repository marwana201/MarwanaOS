# Changelog

All notable changes to MarwanaOS are documented in this file.

This project uses [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

---

## [1.0.0] — 2026-12-15

### First Stable Release

MarwanaOS 1.0.0 is the first stable release: a local-first Windows
desktop environment for mathematics teachers.

- **Release-status model** — every app now carries an explicit status
  (stable / beta / in development) from a single source
  (`core.app_status`). Non-stable apps show a per-app confirmation
  dialog before launch; preferences can be reset in Settings.
- **App identity** — MARWANA CHAT is now **MarwanAI** and behaves like
  every other app window (maximized start, standard lifecycle).
- **Whiteboard** — true OS-level fullscreen that covers the taskbar,
  GeoGebra Studio integration, persistent documents (IndexedDB),
  magnetic alignment, concept maps and MathLive formula editing.
- **MarwanCraft Update Mode** — the game can be played during update
  download/verification; the world is saved automatically, the game
  closes safely, and a fixed 30-second grace period applies only while
  a session is actually running.
- **Updater hardening** — signed manifest (Ed25519), SHA-256 package
  verification, safe extraction, disk-space precheck, atomic-ish
  directory swap, boot-marker startup verification and automatic
  rollback that never leaves a broken installation.
- **Unified app lifecycle** — single-instance enforcement, ownership
  tracking and unified window/fullscreen behaviour across apps.
- **Presentation & classroom** — presentation/focus mode, classroom
  presets, notification floors and Display Guard rewrite on a shared
  runtime.
- **Math animations** — engine tweens, didactic gates and a catalog of
  mathematical animations inside Math Studio/Whiteboard.
- **Localization** — full Dutch and English interface coverage.

### Known Limitations

- Connected accounts (My Account, Share, Chat, Workspaces,
  Notifications) are in development; the Connect backend is not publicly
  hosted. These apps are clearly labeled in the UI.
- MarwanAI and MarwanaCraft are beta.
- Dynamic construction geometry in the whiteboard is planned for a
  post-1.0.0 enhancement.
- Windows x64 only; Windows on ARM64 runs via x64 emulation.

---

## [1.0.0-beta.5] — 2026-12-03

### Third Public Beta

- Updater: external-runtime staging — the updater exe and its `_internal`
  payload are copied outside the installation before launch, eliminating
  the pinned-install-dir failure that could leave a gutted installation.
- Updater: staged-runtime integrity validation (SHA-256 for the exe,
  deterministic tree signature for `_internal`); launch-failure cleanup
  and stale-runtime cleanup on startup with a rename probe that never
  touches a possibly-running updater.
- Desktop: lesson-assistant taskbar button now shows a transient toast
  when no suggestions are open and surfaces panel errors instead of
  failing silently.
- Release metadata aligned to beta.5 (version, notes, installer).

### Known Limitations

- Connected accounts remain preview-only; no public backend is hosted.
- Dynamic construction geometry in the whiteboard is deferred to a
  post-beta.5 enhancement.
- Physically validated on Snapdragon X Plus (ARM64/x64 emulation) only.

---

## [1.0.0-beta.4] — 2026-12-02

### Second Public Beta

- Math Studio: inline formula chips — click any LaTeX formula inside a
  block to edit exactly that segment; token-level formula highlighting.
- Math Studio: formula-accurate PDF export via local browser rendering,
  with automatic Pillow fallback (no data loss).
- Release metadata aligned to beta.4 (version, notes, installer).

### Known Limitations

- Connected accounts remain preview-only; no public backend is hosted.
- Quickdraw rich-text engine work in progress (not in this build).
- Physically validated on Snapdragon X Plus (ARM64/x64 emulation) only.

---

## [1.0.0-beta.3] — 2026-12-02

### Public Beta Candidate

- Full product surface: desktop shell, ~25 apps, Whiteboard, Math
  Studio, Teacher Workspace, lesson controller, Connected accounts.
- Whiteboard documents now persist across restarts (private_mode off,
  stable storage path and preferred port).
- Math Studio block model v2: answer/explanation/points fields and
  LaTeX segment display.
- Lesson controller Fase 2.8: relevance-fingerprint suppression.
- Toast shutdown race guarded; account-window preview notice for
  Connected when no backend is reachable.
- Release metadata aligned to beta.3 (version, notes, installer).

### Known Limitations

- Connected accounts are preview-only; no public backend is hosted.
- Validated on Windows 11 ARM64 (x64 emulation) only.

---

## [1.0.0-beta.2.1] — 2026-11-25

### Patch Release

- **Release notes in Settings** — Settings → Updates gained a
  "Release notes" button opening the bundled `RELEASE_NOTES.md` in-app
  (works frozen and from source, NL/EN labels).

---

## [1.0.0-beta.2] — 2026-11-25

### Second Public Beta Release

### Added

- **Owner broadcast sync** — broadcasts published in the Owner Console are
  pushed to `broadcasts.json` on the official repository; every install
  polls the feed every ~5 minutes and receives them as notifications.
- **Math Studio ↔ Whiteboard bridge** — worksheets, blocks, graphs, figures,
  optional answers and algebra steps become editable whiteboard objects.
- **Exam & grading mode** in Math Studio (fullscreen student view +
  normalized answer checking).
- **Teacher Workspace hub** with workspace presets and window snapping.
- **Teaching Library 2.0** — categories, favorites, metadata, edit/delete.
- **Classroom Timer** presets, volume, alarm and presentation progress.
- **Real Classroom Mode** lesson flow with auto-launched tools.
- **Marwana Chat** — WYSIWYG LaTeX math editor, lesson-design prompt and
  didactic coaching guidance.
- **Universal search providers** for the question bank and user content.

### Improved

- Consistent eased motion across boot, windows, palette, notification
  center, toasts and dialogs (`ui/motion.py`).
- File Manager navigation, filter and preview pane.
- Notes debounced autosave, delete and favorites.
- Calendar edit/delete; Lesson Planner copy/export.
- Terminal is a real command runner; AHK Center hidden pending rebuild.
- Atomic writes for settings profiles, display guard config and saves.

---

## [1.0.0-beta.1] — 2026-11-23

### First Public Beta Release

This is the first publicly available release of MarwanaOS, a desktop
environment for mathematics teachers on Windows.

### Added

- **Desktop Shell** — Full desktop environment with taskbar, start menu,
  window management, and command palette.
- **Signature Boot 2.2** — Branded multimedia boot sequence with video and
  audio.
- **Interactive Whiteboard V2** — Infinite canvas with drawing tools, shapes,
  color picker, stroke control, zoom, pan, and undo/redo history.
- **Math Studio** — Dedicated mathematical workspace.
- **Math Toolbox** — Quick-access math tools and converters.
- **Lesson Planner** — Lesson planning and organization.
- **Teaching Library** — Teaching resource management.
- **Classroom Timer** — Visual countdown and interval timer.
- **Classroom Mode** — Distraction-free presentation mode.
- **Notes** — Local note-taking application.
- **Calendar** — Schedule and event management.
- **Calculator** — Desktop calculator.
- **File Manager** — Local file browsing.
- **Settings** — Appearance themes, language selection (English/Dutch),
  notification preferences, and update management.
- **Notification System** — Toast notifications, notification center, and
  notification history with Event Bus integration.
- **Automatic Update Checker** — Background HTTPS update checks with desktop
  notifications.
- **Owner Console** — Secure administrative interface with provisioning-token
  registration, scrypt-hashed authentication, session management, rate
  limiting, and anti-tamper detection.
- **Broadcast System** — Owner-to-installation notification broadcasts.
- **Event Bus** — Central publish-subscribe event system for all application
  and system events.
- **Window Manager** — Application window lifecycle, focus management, and
  Z-order control.
- **Internationalization** — English and Dutch language support.
- **Portable Deployment** — Single-folder Windows x64 distribution via
  PyInstaller. No Python installation required.
- **Data Isolation** — All user data stored in `%LOCALAPPDATA%\MarwanaOS`.
- **Ed25519 Release Signing** — Cryptographic release manifest verification
  infrastructure.

### Known Limitations

- This is a beta release. Stability and completeness are not guaranteed.
- Native ARM64 builds are not available. ARM64 devices use Windows x64
  emulation.
- Ed25519 release signing is implemented but the first beta manifest is not
  yet signed (signing key generation is a manual offline process).
- The AI-powered features (Marwana AI, Marwana Chat) require a local Ollama
  installation and are optional.
- MarwanaCraft is an experimental recreational feature.
