# WP-MATHANIM-INTEGRATION-01 · Integration & Verification Report

Date: 2026-12-11 · Branch: `main` · Baseline HEAD: `dc3bc53`

## Commits

| Hash | Message | Files | +/- |
|---|---|---|---|
| `053224c` | `feat(whiteboard): register math animation objects and transfer items` | 5 | +100/−4 |
| `eb80456` | `feat(math-studio): add animation blocks with editor and isolated preview` | 5 | +364/−2 |

`origin/main` unchanged at `7eedca7`. **12 unpushed commits** total.

## Integration matrix

| File | Animation content staged | Excluded WIP (preserved) | Method |
|---|---|---|---|
| `apps/math_studio.py` | i18n+anim imports, BLOCK_LABELS/INSERT_ACTIONS entries, dispatch elif, `_sync_properties` animation panel, `add_animation`/`open_animation_preview`/`edit_animation` (verbatim, `_refresh_blocks`→`_render_blocks`), close() client dispose | tr() sweep (~120 hunks), B6-MS9 incremental rendering, Opgavengenerator 2.0, Increment-3.5 `_wb_preview_send` transfer, save-failed dialog | Crafted blob (HEAD+animation) |
| `core/whiteboard_bridge.py` | docstring kind, `_H["animation"]`, animation branch (`continue` before numbering) | MS21 numbering/`_block_head`/answer-steps, gen_spec/visualization bridge, isinstance guards, `_graph_numbers` refactor | Crafted blob |
| `core/window_manager.py` | `clamp_geometry_to_work_area` (self-contained, needed by editor dialog) | window-switcher removal, register_window clamp integration | Crafted blob |
| `core/math_content/model.py` | `BLOCK_TYPES`+`DEFAULT_ROLE` animation entries (pure 2-line diff) | — | Wholesale |
| `whiteboard/app/src/math/objects.js` | animationObject import, OBJECT_TYPES entry, createObject/hitTest/objectMathBounds cases | i18n `t()` label getters for all types | Crafted blob |
| `whiteboard/app/src/main.js` | H02 imports, H21 prune-on-switch, H25 RAF reset, H26 playback API+MATH_KINDS, H27 `case 'animation'` | PPT-control, i18n, clock/mathda/selbar, ~26 other hunks | Per-hunk `git apply --cached` |
| `locales/en.json`, `nl.json` | 23 `math_studio.*` keys (values byte-identical to working) | all other locale WIP | Crafted blobs |
| `tools/test_math_animation_whiteboard_transfer.py` | transfer regression (2 tests) | — | Wholesale |
| `whiteboard/app/test/animation-object-test.js` | object registration/playback/persistence test | — | Wholesale (dep now committed) |

**Excluded:** `core/math_studio.py` (corrupt-backup feature), `core/math_whiteboard_transfer.py` + all `test_math_studio_*`/`test_math_whiteboard_*`/`test_math_studio_e2e` (Increment 3.5), `ui/animation_engine.py`+`ui/motion.py` (SPEEDS refactor), `apps/whiteboard*.py`, `core/lesson_whiteboard.py`, `interact.js`, `formulaEditor.js`, `math_studio_documents.json`, `math_studio_v1_golden.json`, all other parallel WIP.

## Key crafting decisions

1. **`math_studio.py` was not hunk-separable** — animation code is fused with the tr() sweep, B6-MS9 and generator/transfer work inside shared hunks (H61 alone: +714 lines, 3 workstreams). Solved by extracting the animation region verbatim (working lines 2401–2647) onto HEAD. Only adaptation: `_refresh_blocks()`→`_render_blocks()` (B6-MS9 method doesn't exist at HEAD).
2. **`tr()` dependency**: animation code uses `tr()` but HEAD math_studio.py had zero i18n. Staged `from core.i18n import tr` (HEAD `core/i18n.py` `tr()` is signature-compatible) + 23 locale keys. The rest of the file's i18n sweep remains WIP.
3. **`objects.js` OBJECT_TYPES hunk mixed** animation entry with i18n label-getter rewrite → crafted blob keeps HEAD string labels + animation entry only.
4. **Caught during review**: first objects.js craft inserted the hitTest case into `recomputeDerived` (duplicate `switch` anchor) — fixed by anchoring on the `pr`-line unique to `hitTestObject`; verified no stray animation refs outside hitTest.
5. **Bridge numbering**: staged version emits `Animation: {title}` header and skips question numbering for animation blocks (matches working-tree `_NUMBERED_KINDS` behavior); `continue` skips the answer tail (animation blocks carry no answer content).

## Verification — clean HEAD worktree (`git worktree`, exact post-commit state)

- **Python**: `pytest` math-animation suite + transfer + content/studio → **79 passed, 1 failed**. The failure (`test_golden_v1_fixture_migration_preserves_all`) is **pre-existing**: committed test needs `tools/fixtures/math_studio_v1_golden.json` which is still untracked WIP — fails identically on plain HEAD, unrelated to these commits.
- **`apps.math_studio` imports cleanly** in the worktree (customtkinter, tr, all 12 animation-studio helpers resolve).
- **JS tests — real browser engine** (Edge WebView2 via pywebview, serving worktree): `animation-runtime`, `animation-dynamics`, `animation-object` (registration/hitTest/translate/playback/undo-redo/**Page persistence round-trip**), `formula-test` + `geo-deps-test` regressions — **all PASS**. `animation-preview-bridge` Node test can't run (no Node) but a faithful browser-equivalent replication **PASS** incl. source-isolation asserts. Staged `main.js` module-evaluates (boot fails only on missing app DOM, as expected).
- **E2E smoke**: block create→`edit_animation_spec`→validate→`set_animation_spec`→PreviewHost (init/play/seek/speed/pause, 5 commands acked, bad-token `invalid_token`, no document endpoints, clean dispose)→`document_to_items`→1 animation item with spec+params preserved→re-serialized document stable. **All PASS.**

## 42 vs 40 explanation

Earlier "40/40" excluded `test_math_animation_whiteboard_transfer.py` (2 tests) because the bridge lacked animation support. This WP committed that support, so all **42** now run and pass.

## Remaining blockers for AI Math Animations 1.0

1. **Increment-3.5 transfer rework** (`math_whiteboard_transfer.py`, `_wb_preview_send`, lesson-payload path) — separate WIP, not required for the basic chain.
2. **No playback-trigger UI** in whiteboard — `playAnimation(id)` API exists but nothing calls it yet (same in working tree; animations render at `position_ms`, preview page plays fully).
3. **Math Studio UI not click-tested** — headless env; editor dialog verified by import + code review only.
4. Pre-existing: uncommitted `math_studio_v1_golden.json` fixture vs committed test.

## Integrity

HEAD `eb80456`; `origin/main` `7eedca7` unchanged. 559 WIP entries preserved — every excluded file verified still `M`/`??`. No push/fetch/deploy/tag/amend/reset on the main repo. Temp worktree removed.
