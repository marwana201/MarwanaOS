# WP-DS-01 — Unified Design Foundation — Implementation Report

**Date:** 2026-12-12 · **Status:** implemented in working tree,
**uncommitted** (commit requires separate authorization).
Scope held: shared design foundation only — no launcher, no reskin,
no pane container, no module migration.

## 1. Existing design architecture (verified, built upon — not duplicated)

| Layer | File | Role |
|---|---|---|
| Tokens + widgets | `ui/design.py` (598→~700 ln) | Semantic `COLORS`, `SPACING`, `RADII`, `ELEVATION`, `SIZES`; `card/panel/section_label/icon_badge/empty_state/status_badge/list_row`; `primary/menu_button/icon_button/style_*`; `animated_hover` (motion-gated) |
| Glass surfaces | `ui/glass.py` | `GLASS_*` layered-surface tokens, `glass_frame()`, live accent, round-region |
| Motion | `ui/motion.py` | `motion_enabled()` (master reduced-motion gate), `SPEEDS` incl. `minimal`=60 ms, fade/slide helpers, perf-profile step scaling |
| Dialogs | `ui/dialogs.py` | `open_dialog`, `confirm_dialog` (modal contract) |
| Toasts | `ui/toast.py` + `core/notification_service.py` | In-app toast cards driven by the notification pipeline (history, filters, quiet hours, floors, event bus) |
| OS toast | `core/connected/toast.py` | Windows toast, Connected channel only |
| Connected palette | `ui/connected_common.py` | Connected-specific surfaces + pure business helpers — correctly NOT promoted (business logic stays) |

**Finding:** the shared component layer already exists and is widely
imported — WP-DS-01 extends it rather than creating a parallel system.

## 2. Definitive token structure

- Existing tokens unchanged: `COLORS` (semantic), `SPACING`, `RADII`,
  `ELEVATION`, `SIZES`, `font()`, accent derivation (`accent_soft()`
  live from `personalization.accent_color`, default `#568DD1`).
- **New theme layer in `ui/design.py`:**
  - `theme_name()` → `"dark"` (default) | `"light"`, read live from
    `config["appearance"]`; unknown values fail to dark.
  - `_THEME_TOKENS` — surface/text/border roles per theme. The dark
    entry references the existing constants (single source); the light
    entry is the Elegant Floating Glass light ramp (off-white desktop
    `#EDF0F4`, white floating surfaces, slate text, quiet borders).
  - `resolve(name)` — theme-aware lookup: theme token → semantic
    `COLORS`/`color()` (accent + status stay theme-independent) →
    default.
  - `theme_palette()` — snapshot for components that want the whole set.
- Light/dark key parity enforced by test. Accent/status colors are
  deliberately theme-independent (one meaningful accent `#568DD1`).

## 3. Shared components — inventory verdict

Already generic and promoted (no action): cards/panels, list rows,
buttons/icon buttons, entries/segmented/scroll styling, badges, empty
states, section labels, dialogs, toasts, animated hover.

**Promoted/added this WP:**
- `design.resolve()` / `theme_palette()` — the theme-aware token API
  new shared components should use.
- `ui.notify` — shared transient-notification API (below).
- `motion.INTERACTION_MS = 60` — explicit ~60 ms interaction-feedback
  baseline (= existing `SPEEDS["minimal"]`; reduced-motion still
  collapses to 0 via `motion_enabled()`).

Connected-specific helpers (`connected_common` conv/typing/member
logic) remain business logic — correctly excluded.

## 4. Toast & notification approach

- **`ui/notify.py` (new)** — one shared API:
  - `transient(title, body, *, source_app, priority, category,
    action_event, action_data, persistent)` → delegates to
    `notification_service.notify()` — the existing pipeline (toast
    card + history/center + settings filters + quiet hours + floors +
    event bus). Never raises.
  - `os_toast(title, body)` → `core.connected.toast.show()` — the OS
    channel, best-effort bool, documented no-deep-link limitation.
- Separation preserved: presentation (`ui/toast.py`), business
  (`notification_service`), API (`ui.notify`). No second inbox, no
  payload changes, Connected flows untouched.

## 5. Motion approach

Unchanged infrastructure, now documented: `motion_enabled()` master
gate (folds legacy `boot.reduced_motion`), speed tiers
fast/normal/calm/**minimal=60 ms**, `INTERACTION_MS` token for subtle
feedback, perf-profile step scaling, scroll-glide guard in
`animated_hover`. Users keep their motion setting; nothing new animates
by default.

## 6. Changed files

| File | Change |
|---|---|
| `ui/design.py` | +theme layer (`theme_name`, `_THEME_TOKENS`, `resolve`, `theme_palette`) — appended, existing content untouched |
| `ui/motion.py` | +`INTERACTION_MS` token + doc note |
| `ui/notify.py` | **NEW** — shared transient/OS-toast API |
| `test/test_design_system_wpds01.py` | **NEW** — 16 tests |

All edits additive; all pre-existing WIP in these files preserved.

## 7. Test results

- `test/test_design_system_wpds01.py` — **16/16 PASS** (theme
  resolution dark/light/unknown, dark==legacy constants, light token
  sanity, accent theme-independence, key parity, motion tokens/config,
  notify delegation + fail-closed, import integrity, no COLORS fork).
- Regression set (design tokens, dialogs 51/54/55, toast shutdown,
  i18n foundation, desktop i18n, consistency pack, app navigation,
  connected navigation): **127 passed, 5 failed, 2 errors** — all
  verified WIP/environment, **zero caused by WP-DS-01**:
  - `dialog_consistency_54/55` grab_set inventory — offenders are
    `ui/connected_window.py`/`connected_teams.py` (Connected WIP).
  - `test_toast_shutdown::test_multiple_toasts_and_dismiss` — **root
    cause verified**: uncommitted Increment-3.6 `_lesson_floor`/`_app_ok`
    gates in `core/notification_service.py` suppress one NORMAL toast
    in the test env (3→2 cards). WIP-attributable.
  - `consistency_pack_59` config-batching + locale keys —
    `settings.language_restart_notice` (settings tr-sweep WIP) and the
    known `connected.doc_fallback` WIP reference.
  - 2 ERRORs — `init.tcl` not found (system-Python Tk env issue,
    pre-existing).
- No new visible strings → locale parity unaffected.

## 8. Migration advice for existing apps

1. **New/shared components:** use `design.resolve("surface")` etc.
   instead of importing `PANEL`/`BG` constants — theme-correct today,
   light-ready tomorrow.
2. **Notifications:** replace ad-hoc `notification_service.notify(...)`
   calls with `ui.notify.transient(...)`; use `os_toast` only for
   OS-level alerts.
3. **Light mode rollout:** `appearance="light"` is honored by
   `resolve()`; apps migrate surface-by-surface (their call sites move
   from constants to `resolve()`). No big-bang reskin — per WP §7.
4. **MarwanAI/web surfaces:** WebView2 apps consume `tokens.css` —
   theme mapping is a later WP, not this one.

## 9. Git status

- HEAD `73a594d`, `origin/main` `7eedca7` — 14 unpushed commits,
  remote untouched; **no commit made**.
- Changed: `ui/design.py` (M), `ui/motion.py` (M), `ui/notify.py` (??),
  `test/test_design_system_wpds01.py` (??) + report doc.
- ~590 WIP entries preserved incl. MarwanAI ANIMATION_03, Connected
  tr-sweep, Increment-3.6, VLOEIENDHEID token WIP. No push/fetch/
  deploy/config changes.
