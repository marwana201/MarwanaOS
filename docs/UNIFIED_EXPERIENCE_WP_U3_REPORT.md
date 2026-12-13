# WP-U-3 — Central Settings Experience — Implementation Report

**Date:** 2026-12-12 · **Status:** implemented in working tree,
**uncommitted** (commit requires separate authorization).

## 1. Architecture

The existing `apps/settings.py` **already is** the central Settings
experience — a 17-category sidebar app with search, lazy pages and full
i18n, registered as "Settings" in `app_registry`. WP-U-3 extends it with
the missing WP categories rather than building a parallel settings
backend (per "geen tweede instellingenbackend").

```
Unified Launcher ──activate_app("Settings")──> open_settings(app, page=None)
        kind="page", target_id=<category> ──> _settings_select_page
        (reuse: open window switches category in place)
```

- `open_settings(app, page=None)` — new optional deep-link parameter;
  unknown keys degrade to Home. Returns the window now (was `None`).
- `window._settings_select_page(key)` exposed for in-window navigation.
- New `AppRoute("Settings")` in `core/app_navigation.py`:
  `kind="page"` + `target_id=<category>` → `launch_kwargs={"page":...}`
  on fresh launch, `navigate` → `_settings_select_page` on reuse.

## 2. Category mapping (WP §3 → implementation)

| WP category | Implementation |
|---|---|
| **Algemeen** | NEW `general` page — language NL/EN (`config["language"]`, same key/behavior as Appearance; both stay consistent). Other "general" prefs don't exist as separate keys — not invented. |
| **Weergave** | existing `appearance` (language also lives here — same backing key, documented) |
| **Account** | NEW `account` page — live status via `account_auth` (signed-in name/email, listener-driven refresh), "Open My Account" via `activate_app`. No auth logic changed. |
| **Connected** | NEW `connected` page — local backend state (`backend_host.last_state()`), sign-in state, **presence preference** (`chat_service.settings()`/`update_settings(show_presence)` — the existing Connected pref, fetched/saved on worker threads), "Open Connected" via `activate_app`. |
| **Notificaties** | existing `notifications` (full prefs: quiet hours, filters, classroom_quiet, floors) |
| **Privacy en lokaal gebruik** | existing `privacy` (Display Guard) + `data` (backup/export) |
| **Over MarwanaOS** | existing `home` (version/platform) + `updates` (channel, update check) + `system` (diagnostics) + `settings.fb_*` feedback links |
| Owner Console | untouched — not in this UI |

Deep links now possible: `activate_app(app, "Settings", kind="page",
target_id="notifications")` opens/jumps straight to a category.

## 3. Reused services (no duplicates)

`core.config.load_config/save_config` (all existing keys),
`core.i18n.tr` + `reload_translations`, `account_auth`,
`backend_host.last_state`, `chat_service` settings API,
`core.app_navigation.activate_app`, `ui.design` shared factories.
New code adds **zero** config keys and zero storage.

## 4. Bugs fixed along the way (WIP-attributable)

- **`FAINT` import dropped by the tr-sweep** while new `_open_feedback`
  code still used it → Settings crashed with `NameError` on open.
  Restored `FAINT` to the design import (still exported).
- **`settings.language_restart_notice` missing from both catalogs** —
  referenced by `build_appearance`'s `save_language` (the known
  locale-parity WIP failure). Added the key → that parity failure is
  now resolved; only `connected.doc_fallback` remains (other WIP).

## 5. Localization

24 new `settings.*` keys in `locales/en.json` + `nl.json`, alphabetical
placement, parity-tested. All new UI strings go through `T()`.

## 6. Changed files

| File | Change |
|---|---|
| `apps/settings.py` | `page` param + `_settings_select_page` + `return window`; 3 new builders; 3 CATEGORIES + icons; FAINT import fix |
| `core/app_navigation.py` | Settings route (page launch_kwargs + in-window navigate) |
| `locales/en.json`, `locales/nl.json` | +24 `settings.*` keys each |
| `test/test_settings_center.py` | **NEW** — 12 tests |
| `docs/wp_u3/settings_{dark,light}_{home,general,account,connected}.png` | 8 screenshots, real Tk |

## 7. Test results

- `test/test_settings_center.py` — **12/12 PASS** (route registration,
  page kwarg mapping, in-window navigate reuse, activate_app targeted
  launch, signature/categories, locale parity, config roundtrip).
- `test/` full dir — **269 passed, 2 failed**: only the two known WIP
  `notif_sse` i18n failures (`connected.doc_fallback`, 109≠81 count —
  count now includes my new keys, still WIP-attributable).
- `tools/test_consistency_pack_59` — `settings.language_restart_notice`
  **resolved**; only pre-existing `connected.doc_fallback` remains.
- Real-Tk verification: all 4 pages built + screenshotted in dark AND
  light with zero exceptions; presence fetch/save verified to run off
  the UI thread.

## 8. Limitations

- Language exists in both General and Appearance (same `language` key —
  consistent, documented; a later WP could consolidate).
- Presence toggle requires sign-in; signed-out state shows a hint
  (existing auth gate untouched).
- "Over MarwanaOS" is covered by existing home/updates/system pages
  rather than a new duplicate page.
- Settings window itself uses the app's existing styling (dark
  constants in places) — full light-mode polish of this 2900-line WIP
  file is out of scope; shared factories it uses are theme-aware.

## 9. Git status

- HEAD `73a594d`, `origin/main` `7eedca7` — 14 unpushed commits,
  remote untouched; **no commit made**.
- ~605 WIP entries preserved (incl. MarwanAI ANIMATION_03/05, Connected
  WIP, backend share WIP). No push/fetch/deploy/config changes.
