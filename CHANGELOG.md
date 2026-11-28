# Changelog

All notable changes to MarwanaOS are documented in this file.

This project uses [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

---

## [1.0.0-beta.4] — 2026-11-28

### Feature & UX Release

- **Marwana Chat quality pipeline** — answers are now classified by task
  intent and response type, checked by deterministic math/structure/
  didactic validators plus an optional AI review, and may be improved in
  a single bounded round. A collapsible task-metadata section shows the
  classification; improvement proposals are adopted, rejected or marked
  failed — never silently.
- **Custom window chrome** — app windows get a drag bar with
  minimize/maximize/close plus edge resizing.
- **Notification Center filters** — unread-only toggle and per-category
  filter dropdown.
- **Toast notifications** — configurable size (Compact/Normal/Large),
  hover-to-pause countdown and progress indication.
- **Settings additions** — toast size preference, "Start in background"
  (launch without a visible window, reopen via hotkey/search), and a
  Start-menu shortcut creator.
- **Single-instance enforcement** — a second launch hands off to the
  running instance instead of starting a duplicate.
- **Owner recovery tooling** — `core/owner_recovery.py` plus
  `tools/recover_owner.py` for owner-console recovery scenarios.
- **App-wide polish** — updates across calculator, calendar, classroom
  mode/timer, display guard, file manager, lesson planner, math studio,
  math toolbox, notes, settings, system monitor, teacher workspace,
  teaching library, terminal, whiteboard shell v2, AHK center,
  search engine, window manager, app registry, chat formatting, command
  palette, design tokens, desktop, motion, owner console, start menu,
  taskbar and locales (en/nl).
- **Broadcast poll** — remote broadcast check interval reduced to ~60s.

## [1.0.0-beta.3] — 2026-11-27

### Updater Reliability Release

- **Boot-marker startup verification** — after an update the new build
  must prove it reached a working desktop: it writes a signed boot marker
  (pid + version + timestamp) only after the main window is mapped. The
  updater waits up to 120 seconds and validates pid, version and
  timestamp; stale or recycled markers are rejected.
- **Fail-safe process detection** — parent-process exit is confirmed via
  a Toolhelp32 snapshot fallback, never assumed from a failed
  `OpenProcess`.
- **PE architecture detection** — the updater reads the executable's PE
  header, so x64 builds are correctly selected on ARM64 hosts running
  under emulation instead of failing with "no arm64 asset".
- **Child process termination before rollback** — if the newly launched
  app fails startup verification, the updater now terminates only the
  process object it launched (bounded `terminate()` → `kill()` →
  re-verify) before touching files, fixing locked-file rollback failures.
- **Transient filesystem-lock retries** — rollback and restore operations
  retry Windows sharing/access violations (WinError 5/32/33) with bounded
  backoff, strictly clean partial restores, and always preserve the
  backup and `.failed` quarantine.
- **Honest rollback reporting** — when the launched process cannot be
  confirmed terminated, rollback is skipped instead of risking a
  half-deleted installation.
- **External updater runtime** — the updater executable and its full
  `_internal` payload are now copied to a unique staging directory under
  `%LOCALAPPDATA%\MarwanaOS\updater-runtime` and launched from there.
  The updater no longer runs inside the installation it replaces, so its
  own image and DLLs cannot pin the install directory and block the
  directory swap (previously this could leave a gutted installation
  after a failed rollback).
- **Staging validation and fail-safe hand-off** — the staged runtime is
  verified (executable size + SHA-256, deterministic tree signature) and
  any staging or launch failure aborts the update with the application
  left running and the installation untouched. A guarded cleanup removes
  stale runtime directories and launch-failure leftovers.
- **First-upgrade gate** — the published manifest carries
  `minimum_version = 1.0.0-beta.3`, so beta.2.x installations are not
  offered this update automatically (their updater predates the
  external-runtime fix). Users on beta.2.1 must install beta.3 manually
  once; every update from beta.3 onward uses the hardened updater.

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
