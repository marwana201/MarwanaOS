# WP-MATHANIM-PLAYBACK-01 — Whiteboard Playback Trigger

**Date:** 2026-12-12 · **Scope:** smallest remaining implementation gap
from `AI_MATH_ANIMATIONS_INTEGRATION_REPORT.md` blocker #2 —
"No playback-trigger UI in whiteboard — `playAnimation(id)` API exists
but nothing calls it yet". Uncommitted; no commit/push/release.

## Change

| File | Change |
|---|---|
| `whiteboard/app/src/math/animationObject.js` | New export `animationPlaying(o)` — reads the session map without creating a session (1 line, additive). |
| `whiteboard/app/src/contextmenu.js` | `openMathObjectMenu`: for `o.type === 'animation'` inserts **Play/Pause animation** (label flips on live session state) and **Stop animation** items between the Edit group and Properties. Routes to existing `app.playAnimation`/`pauseAnimation`/`stopAnimation` (main.js:2252–2255) — no new playback engine. |
| `locales/en.json`, `locales/nl.json` | +3 keys each: `whiteboard.ctx.anim_play` / `anim_pause` / `anim_stop` (alphabetical, EN/NL parity). |
| `whiteboard/app/src/i18n-nl.js`, `backend/app/static/shareapp/wb/app/src/i18n-nl.js` | Same 3 NL entries in both generated fallback catalogs (hand-synced; `tools/gen_wb_i18n_fallback.py` does not exist in repo — noted). |
| `tools/js_harness.py` | MODULES += `animationObject.js`, `contextmenu.js` (additive; existing tests unaffected). |
| `whiteboard/app/test/animation-menu-test.js` | **New** — V8 test, see below. |

## Design notes

- Playback items are **not** gated on `locked`: play/pause/stop is a
  runtime-preview action (position_ms is runtime state, already mutated
  by the render tick regardless of lock).
- The toggle label is evaluated at menu-build time via the real
  `animationPlaying()` — no stale state.
- Stop routes to `app.stopAnimation` which already resets
  `position_ms` and requests render.

## Verification

- `tools/js_harness.py` (V8/py_mini_racer, real ES modules):
  - `animation-menu-test.js` **PASS** — menu shows Play+Stop when
    stopped, Pause when playing; item `run()` callbacks route to
    `app.play/pause/stopAnimation(o.id)`; non-animation objects get no
    anim items.
  - Regression: `animation-runtime`, `animation-dynamics`,
    `animation-parameters` **PASS**.
  - `animation-object-test.js` still not runnable (needs `Page`/
    objects.js deps — pre-existing limitation, unchanged).
    `animation-preview-bridge-test.js` still Node-only (parse error
    in V8 — pre-existing).
- Python: `pytest tools/test_math_animation_{gen,engine,studio,
  preview,preview_client}.py` → **89 passed**.
- `locales/*.json` parse clean; +3 keys each, parity maintained.

## Limitations

- No real-browser visual QA (no Node/browser automation locally);
  menu composition is unit-verified in V8, pixel rendering not.
- Playback trigger is context-menu only; no toolbar/keyboard shortcut
  (was not in scope of the documented blocker).
- `contextmenu.js` and `i18n-nl.js` are untracked parallel WIP — this
  change rides on top of that WIP, nothing overwritten.

## Git

HEAD `73a594d`, `origin/main` `7eedca7` — no commit, no staging.
All parallel WIP preserved.
