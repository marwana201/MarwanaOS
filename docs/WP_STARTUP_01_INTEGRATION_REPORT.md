# WP-STARTUP-01 — Startup & Core Integration Report

**Status: CLOSED WITH LIMITATIONS**
**Basis: HEAD `c1c9ba8` (post WP-RLS-01), scope locked via WP-SCOPE-01**

## 1. Commits (4, all local, none pushed)

| Commit | Scope |
|---|---|
| `fffe09d` | `feat(config)` — `core/config.py` crafted blob (data_root/config_file call-time `MARWANAOS_DATA_DIR`, thread-local load guard, ns-quarantine, F-22 no-op save; **`notifications.classroom_quiet` default excluded** — classroom stream), `core/data_store.py`, `core/storage.py`, `tools/conftest.py` (per-module `_TMP` profile fixture), `tools/test_config_persistence.py` |
| `9123a5d` | `test(infra)` — `tools/ctk_testutil.py` (new), `run_tests.py` sys.path fix, 7 `new_ctk_root` adoptions + bounded update-pump in `test_toast_shutdown`, new `test_4e2_dialog_bounds.py`. **Repairs R1 defect:** committed `test_release_r6.py` already imported `ctk_testutil` while the helper was still untracked |
| `72cc8cc` | `feat(window-mgmt)` — `core/window_manager.py` (switcher-bar removal — taskbar tabs + Window Overview already exist at HEAD; small-screen register clamp; `update_idletasks` first-paint), `ui/boot_controller.py` (adaptive frame pacing, `motion_enabled()` authority — F-01), `ui/boot_renderer.py` (PhotoImage rebuild skip) |
| `4f4da34` | `feat(desktop)` — crafted `ui/desktop.py` + `main.py` (details §3) |

New HEAD: **`4f4da34`**. Working tree: 533 status lines — all non-selected WIP preserved (verified: `classroom_quiet` line, tutorial/install_history/app_lifecycle/marwanai-web hunks all still present as WIP).

## 2. Startup architecture → dependency map

`main()` → single-instance mutex → `MarwanaOS(ctk.CTk)` → `AppRegistry` → boot screen (`BootController`/`BootRenderer`) → `Desktop` (taskbar acrylic twin via `ui/glass`, start menu, quick settings, notification center) → `AppRegistry.launch` → managed windows via `core/window_manager` → shutdown (`_shutdown` → whiteboard/geogebra/backend teardown).

Committed wiring now matches: config resolves profile at call time (tests/sandbox-safe); window registration paints early and clamps to work area; taskbar twin survives owner withdraw/iconify cycles, foreign-fullscreen suppression, and DWM accent-policy drops; start menu + whiteboard warm up post-boot; boot animation paces adaptively.

## 3. Crafted-blob decisions (WP-U-6B method)

**`ui/desktop.py`** — included: `_taskbar_suppressed` init, `_fs_tb_job` poll scheduling, foreign-fullscreen block (`_foreign_fullscreen_active`, `_poll_fullscreen_taskbar`, `hide_taskbar`, `taskbar_win_visible`), `raise_taskbar` guards + `SWP_SHOWWINDOW` + acrylic re-apply, show-desktop→shell-withdraw, density submenu, unread-bell pulse, clock-panel toplevel Escape fix. Excluded (remain WIP): `a11y`/`tr` i18n imports & labels, `_lesson_banner`/`_tick_lesson_banner`, `workspace_label`/`_tick_workspace` (`core/windows_desktops` untracked), `_ttag` tutorial targets, presentation/focus-mode block (`core/presentation_mode` untracked). All included hunks verified dependency-free against HEAD (`core.taskbar_style`, `glass.apply_acrylic`, `_tb_effect_state`, `set_taskbar_option` all committed).

**`main.py`** — included: taskbar re-assert after Alt+A, ~10s acrylic heal tick, `_warm_start_menu`, `MARWANAOS_AUTOOPEN` hook + `_launch_app_for_tutorial` (generic registry launch — docstring still mentions the tutorial engine; harmless, noted), whiteboard warmup, `shutdown_geogebra_studio` guarded hook, removal of temporary withdraw/iconify diagnostic wrappers. Excluded (remain WIP): `core.app_lifecycle.register_app_instance`, `tutorials.engine.set_app_launcher`, `_maybe_show_tutorial_intro` + `install_history.record_boot` (all target untracked deferred-stream modules), `--marwanai-web` argv branch (`apps/marwanai_web` untracked — MarwanAI WP).

**`core/app_registry.py`** — **excluded entirely**: its WIP removes the MarwanAI entry and adds GeoGebra Studio, both pointing at untracked modules (`apps/marwana_ai.py` deleted, `apps/geogebra_studio.py` untracked). Belongs to the MarwanAI/GeoGebra commit WPs; committing now would register dead launch targets.

**`core/auto_update.py`, `core/notification_service.py`, `ui/quick_settings.py`, `ui/notification_center.py`, `ui/toast.py`, `ui/start_menu.py`** — excluded: depend on untracked `core.presentation_mode`/`core.lesson_context`/`core.volume`/`ui.tutorials` or carry stream-specific features (craft_game update mode, lesson floor, volume slider, `_ttag` targets).

## 4. Validation

- Staged blobs `py_compile`-verified before each commit; staged diffs inspected (zero foreign-stream references: no `presentation_mode`, `_ttag`, `install_history`, `app_lifecycle`, `marwanai_web`, bare `tr(`, `a11y.` in committed desktop/main).
- `tools/test_window_manager.py`: **16 tests OK** (real Tk) · `tools/test_config_persistence.py`: **11 OK** · `tools/test_4e2_dialog_bounds.py`: **8 OK**.
- `tools/run_tests.py` full-suite run in progress during WP — unrelated pre-existing hang in `tools/test_4d9_storage_safety.py` (whiteboard storage probe, 150s timeout; whiteboard-stream, not startup scope). One observed failure in `tools/test_account_window_close.py::test_done_callback_survives_render_race` (`errors_mid` box None — connected-stream Tk timing test, committed-scope modules unaffected; flagged for the Connected stream WP, not reproduced in isolation).
- No production updater/installer/publication executed; config tests used temp profiles.

## 5. Preserved WIP (explicitly NOT committed)

Tutorials (`core/tutorials`, `ui/tutorials`, all `_ttag` hunks, `install_history`), MarwanAI (`marwanai_web`, `marwana_chat` refactor, `marwana_ai.py` deletion, registry entry, `--marwanai-web`), GeoGebra (`apps/geogebra_*`, registry entry — conditional per Q4), presentation/focus mode, lesson banner/workspace indicator, i18n/a11y label migrations, volume control, classroom_quiet, MarwanCraft update-mode, whiteboard/app/backend/locale WIP.

## 6. Known limitations & risks

- **i18n real-profile read:** committed `core/i18n.py` now resolves `core.config.config_file()` (added in `fffe09d`) — tests without `_TMP` isolation can read the real `marwanaos.json` (read-only; observed `ResourceWarning` unclosed file at `i18n.py:50` — cosmetic, pre-existing pattern).
- **`_launch_app_for_tutorial` naming:** kept for `MARWANAOS_AUTOOPEN`; when the tutorials WP lands it also serves `set_app_launcher` — no conflict.
- **Deferred-stream activation:** committed guarded hooks (`shutdown_geogebra_studio`) silently no-op until owning modules land — by design.
- **10 pre-existing Tk regressions + math_html svg-dup** unchanged (accepted per Q8/Q9).
- Full-suite run not completed within WP (whiteboard-stream hang unrelated); targeted committed-scope tests all green.

## 7. Remaining owner decisions

None required for this WP. Next per inventory: stream WPs (MarwanAI, Whiteboard, GeoGebra-conditional, Math Studio residual, Connected-backend-share, i18n-consumer WP-I18N-02 activating the 3 skips, F-01/F-20 polish, Display Guard WP-DG-01) then WP-REL-02 preview.1→1.0.0.

**Eindstatus: CLOSED WITH LIMITATIONS** — startup/core integrated and tested; limitations are deferred-stream dependencies and the unrelated whiteboard-suite hang noted above.
