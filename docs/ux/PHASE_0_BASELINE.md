# Phase 0 — Baseline

Recorded 2026-11-27 before any UX changes.

## Behavioral baseline (verified prior to transformation)

- 27 registered apps (24 visible + AHK Center & MarwanaCraft hidden).
- Boot → desktop → taskbar/start menu (Ctrl+Space palette) functional.
- Owner Console accessible post-recovery; audit chain intact.
- Recent hardening already landed: event_bus GUI-thread dispatch,
  toast size config, start-menu shortcut fixes, updater retry,
  marwana_ai/chat thread-safety, terminal winfo_exists guards,
  file_manager row cap.
- Tests: `tools/test_owner_recovery.py` 40/40 green; compileall clean;
  quality pipeline suites exist under `tests/quality_pipeline/`.
- Known perf state: search engine TTL-cached (sub-ms warm), start menu
  + palette debounce ~110–120 ms, config load per app launch,
  wallpaper composed once via PIL.

## Visual baseline

- Palette: near-black navy (`#070B12`/`#0A1018`/`#111B28`), cyan accent
  via `accent_color()` config, Segoe UI scale in `ui/design.py`.
- Hardcoded off-token hex values exist in ~dozen files (see audit §3).
- Representative screenshots: not captured in Phase 0 (launch cost);
  scheduled for Phase 2 verification — none fabricated.

## Regression baseline to preserve

- `recent_apps`/`favorites` config keys, registry `launch()` side effects.
- Keyboard: Ctrl+Space palette, start-menu arrows/Enter/Esc, per-app
  shortcuts, hotkeys in `main.py`.
- `.mwb` whiteboard files, notes autosave, calendar data, locales keys.
- Auth/JWT/share/workspace API contracts; updater signature checks;
  owner recovery journal flow.
