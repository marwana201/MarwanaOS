# AI Math Animations — Actual-State Report

**Date:** 2026-12-11 · **Scope:** inventory/audit only — no code changes.
**Git state:** entire workstream is **uncommitted** (untracked + modified files).

## 1. What exists (verified in repo, not assumed)

A complete vertical slice for `MarwanaMathAnimation` specs:

| Layer | Files | State |
|---|---|---|
| Spec foundation | `core/math_animation.py` (326 ln) | format/schema validation, migration, JSON round-trip, bounds (256KB, 10min, 200 entities, 1000 events). No eval/exec. |
| Python engine | `core/math_animation_engine.py` (140 ln) | deterministic, renderer-agnostic `SceneState` runtime; interpolation/easing; no user code. |
| Studio integration | `core/math_animation_studio.py` (186 ln) | spec stored in ordinary Math Studio block — no second document DB. |
| Preview host | `apps/math_animation_preview.py` (79 ln) | **isolated loopback** `ThreadingHTTPServer` on 127.0.0.1:0, per-session `secrets.token_urlsafe(32)`, command allowlist, 256KB body cap, non-persistent, explicit dispose. Serves `whiteboard/app/animation-preview.html`. |
| Preview client | `core/math_animation_preview_client.py` (36 ln) | typed commands (init/update/parameter/play/pause/stop/seek/speed/dispose) + status. |
| Math Studio UI | `apps/math_studio.py` (+1344/−222 WIP) | insert-animation block action, edit dialog (title/duration/expression/parameter/loop), preview button, block summary. All `math_studio.animation_*` locale keys defined en/nl (22/22 parity). |
| JS runtime+renderer | `whiteboard/app/src/math/animation{Runtime,Renderer,Dynamics,Object,PreviewApp}.js`, `advanced2dRenderer.js` (all untracked) | Canvas2D renderer, rAF playback, poll/ack bridge to preview host. |
| Preview page | `whiteboard/app/animation-preview.html` (untracked) | canvas + transport controls, token from query param. |
| Transfer | `tools/test_math_animation_whiteboard_transfer.py` | spec → animation block round-trip covered. |

## 2. Test evidence

- `PYTHONPATH=. pytest tools/test_math_animation*.py -q` → **42/42 PASS**
  (spec, engine, preview host, preview client, studio, whiteboard transfer).
- JS tests exist (`whiteboard/app/test/animation-*-test.js`, 4 files,
  node-style scripts) — **not runnable here: `node` is not installed**.
  They are plain scripts that `throw` on failure; should be run in an
  environment with Node or the browser harness.
- All Python modules compile; `apps/math_studio.py` compiles with the
  +1344-line WIP diff.

## 3. Preview-isolation requirement — RESOLVED by design

The blocker referenced in the workstream brief (preview isolation) is
implemented: loopback-only bind, cryptographic per-session token required
on every poll/command/ack, command allowlist, payload re-validation via
`validate_or_raise`, size caps, non-persistent sessions, explicit dispose,
`beforeunload` cleanup. No document mutation path — previews are
non-persistent by contract.

## 4. Honest gaps / limitations

1. **No implementation report existed** — this document is the first
   consolidated state record.
2. **JS-side tests unverified locally** (no Node.js on this machine).
3. **No live render smoke test** — preview host + page exist but no
   automated browser-level verification was found; manual/browser check
   recommended.
3. **Integration wiring remains uncommitted** — the committed subset
   (WP-MATHANIM-COMMIT-01) covers the self-contained foundation: spec,
   engine, studio helpers, preview host/client, JS runtime/renderer,
   preview page and their tests. Still uncommitted: `apps/math_studio.py`
   animation UI (mixed with i18n + B6-MS work in 76 hunks),
   `core/whiteboard_bridge.py` animation items (mixed with Increment-3.5
   work), `objects.js`/`main.js` animation wiring (mixed with whiteboard
   i18n WIP), `test_math_animation_whiteboard_transfer.py` (depends on
   the uncommitted bridge change), `core/math_studio.py` +
   `tools/test_math_studio_editor.py` (unrelated corrupt-backup feature),
   `core/math_whiteboard_transfer.py` (Increment 3.5, no animation refs),
   `ui/animation_engine.py` (unrelated SPEEDS refactor),
   `math_studio_documents.json` (runtime artifact — must NOT be committed).
   A dedicated mixed-file WP is required for the integration layer.
4. Dual-engine parity (Python `math_animation_engine` vs JS
   `animationRuntime`) is covered by separate test suites, not a shared
   conformance fixture — drift risk is low but real.
5. `ui/animation_engine.py` change is unrelated cosmetic refactor
   (`SPEEDS` now imported from `ui.motion`) — verify it belongs before
   any commit bundling.

## 5. Status after WP-MATHANIM-COMMIT-01 (2026-12-11)

- **Committed:** Python foundation (spec/engine/studio/preview host +
  client), JS animation runtime/renderer/preview page, math index +
  objectRender exports, fixture, 5 Python test files (40 tests),
  4 JS test files. Two local commits; integration wiring documented
  above remains uncommitted pending a mixed-file WP.
- **Still needed:** JS test run in Node/browser env (incl. the excluded
  `animation-object-test.js` once `objects.js` wiring lands), one manual
  preview smoke test through Math Studio after integration commit,
  whiteboard-transfer test once bridge hunks commit.
