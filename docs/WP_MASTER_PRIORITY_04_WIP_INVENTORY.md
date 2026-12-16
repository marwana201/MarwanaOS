# WP-MASTER-PRIORITY-04 — Remaining WIP Inventory & MarwanaOS 1.0.0 Stabilization Priorities

**Datum:** 2026-12-13 · **HEAD:** `4cfd5c2` · **Type:** read-only audit/inventarisatie

---

## 1. Executive summary

- **Committed basis is coherent:** HEAD `4cfd5c2` = beta.5 + Unified Experience (GESLOTEN) + i18n-infrastructuur + Classroom Timer-fix +/docs. Clean-checkout-gevalideerd (WP-U-7: imports, 194+34 tests, locale parity 2881/2881).
- **WIP-situatie:** 687 statusregels (185 M / 501 ?? / 1 D) verdeeld over **~12 parallelle streams**. Niets is "verdwaald" — alles is toedgewezen aan een stream uit eerdere audits.
- **Belangrijkste bevinding:** `version.json`-WIP staat op **`1.0.0-preview.1`** — de owner-koers is preview→1.0.0, niet beta.6. De WIP is grotendeels de "volgende feature-wave" (GeoGebra, MarwanAI, Tutorials, Release-management, Whiteboard-conceptmap, Math-generator, Connected-backend).
- **Route naar 1.0.0 is uitvoerbaar maar vereist owner's scope-besluit:** welke streams horen IN 1.0.0? De committed HEAD is op zichzelf al een coherent product; de WIPstreams moeten óf gecommit worden (per-stream WP's) óf expliciet buiten scope verklaard.
- **Eén echte code-defect** was verborgen in WIP en is inmiddels CLOSED (Classroom Timer, `4cfd5c2`). Geen andere releasekritieke defecten binnen committed code aangetoond (WP-U-7).

**Eindstatus: GO WITH LIMITATIONS** — route is duidelijk, maar owner-besluiten over scope en diverse streams zijn vereist.

## 2. Repository-baseline

| Item | Waarde |
|---|---|
| Branch / HEAD | `main` @ `4cfd5c2` (lokaal; `origin/main` `7eedca7`, ~18+ unpushed commits) |
| Status | 687 regels: 185 M / 501 ?? / 1 D |
| Top-directory verdeling | tools 221, docs 162, core 91, backend 58, whiteboard 56, ui 32, apps 26, tests 15, locales 2, overig ~50 |
| sinds vorige audit | +1 commit (`4cfd5c2` CT-fix), +1 report; user conceptmap-WIP in `whiteboard/app/src/main.js` gevorderd |
| gesloten WP's | UE (U-0→U-6F), i18n-foundation, WP-CT-01/02/03 — geen heropening nodig |

## 3. Inventarisatie per stream

### 3.1 Unified Experience — ✅ CLOSED (restanten = andere streams)
Committed t/m `449b608`. Rest in UE-bestanden: `settings.py` (+246: Tutorials/MarwanAI/Classroom/F-01/clamp), `desktop.py` (+449: taskbar/banner/tutorial/owner/presentation), `start_menu`/`command_palette` (`_ttag`), `app_registry` (GeoGebra/Release-hunks) — **allemaal andere streams, geen UE-restscope**.

### 3.2 Classroom Timer — ✅ CLOSED
`4cfd5c2` committed; residual: i18n-tr()-WIP in `apps/classroom_timer.py` → hoort bij i18n/UI-polish-stream.

### 3.3 Shared i18n — ✅ infra CLOSED, restanten klein
Committed `64d9c91`/`594fc4c`. Rest: `ui/notification_center.py` (+16/−12) + `ui/toast.py` (+2/−1) i18n-riders; `apps/marwana_chat_parts/math_editor.html` + `backend/app/static/i18n.js` + 4 HTML-wirings (consumer-wiring → activeert 3 skips); 14 `whiteboard.geo.*` locale-keys (→GeoGebra); talrijke app-i18n migraties (calculator/calendar/file_manager/etc.).

### 3.4 Desktop shell & startup — ⚠️ GROOT, P0-relevant
`main.py` +194, `ui/desktop.py` +449, `ui/boot_controller/renderer`, `core/window_manager.py` +95, `core/desktop_layout.py` +66, `ui/desktop_widgets.py` +383, `core/config.py` +109, `core/notification_service.py`, `core/storage.py`, `core/data_store.py`, `core/version.py`, `core/auto_update.py`, `ui/quick_settings.py` +126, `ui/window_overview.py` +94, plus i18n in ~15 UI/app-bestanden. **Gemengd**: tutorials/geogebra/owner/release/F-01-hunks interleaved → crafted-blob commits vereist. Startup is release-kritiek.

### 3.5 Connected & backend-share — P1
`core/connected/{client,config,http,share}.py`, `backend/` (share_service, deps, models, schemas, migrations untracked, tests +277), `ui/{lifecycle.py nieuw, share_window, chat_window, workspaces_window, notifications_window, invitations_window, account_window}` i18n. Connected zelf is CLOSED (13.x); dit is backend-share + i18n-afwerking.

### 3.6 MarwanAI — P1, owner-gate
`apps/marwanai_web/` (geheel untracked), `apps/marwana_chat_parts/` (untracked), `apps/marwana_ai.py` **deleted**, `apps/marwana_chat.py` **−4286-regel diff** (massieve refactor marwana_chat_parts), `spikes/marwanai_r2`, `marwana_chat_parts/math_editor.html`, ~15 marwanai-docs + `marwanai_1_0_integral_readiness_audit.md`. R4H GO WITH LIMITATIONS; ANIMATION_01–05 + IPC-guard uncommitted. Gebruikt `webview_i18n` (nu beschikbaar). **Largest single decision.**

### 3.7 AI Math Animations — P1
Committed basis `4d12e99`→`eb80456`. Residual: `core/math_animation*.py`, `core/math_visualizer.py` (+780), `core/math_whiteboard_transfer.py`, `core/animation_proposals.py`, `core/math_animation_{designs,gen}.py`, whiteboard `animation*.js` + `animation-preview.html`, `apps/marwana_chat_parts` animation-koppeling, ~8 tools-tests + docs (ANIMATION_01–05, PLAYBACK_01, INTEGRATION, COMMIT reports). Owner product-acceptance pending.

### 3.8 Whiteboard — P1, Actief
`whiteboard/app/src/*.js` (16 files: main +57, objects +65, formula +43, interact +60, instruments +159, library +72, archive +122, styles.css +394), `whiteboard/app/src/conceptmap/` (nieuw, user-actief), `whiteboard/app/src/i18n*.js` (untracked), `whiteboard/app/test/*-test.js` (3 new), `apps/whiteboard*.py` (+49/+404), `core/whiteboard_bridge.py` +215, `core/lesson_whiteboard.py`, quickdraw-packages, `tools/wb_*.py`, `docs/whiteboard_conceptmap`, `WHITEBOARD_ORIGIN_STABILITY_DESIGN.md`.

### 3.9 GeoGebra — P1, Actief (WP-05A)
`geogebra/` (app.css/js/index.html), `apps/geogebra_studio.py` + `geogebra_window.py` (untracked), `MarwanaOS-Geogebra.spec`, `docs/geogebra/`, geo-tests, 14 `whiteboard.geo.*` locale-keys, `app_registry` GeoGebra-swap-hunk, `main.py` geogebra-hunk.

### 3.10 Math Studio & generator — P1
`apps/math_studio.py` +1289, `core/math_studio.py`, `core/math_html.py` +313, `core/math_verifier.py`, `core/math_visualizer.py`, `core/math_{generator,gen_*,document_gen,render,ai_spec_extract,artifact_validator,lesson_ai_content}.py` (veel untracked), `math_studio_documents.json`, `apps/math_toolbox.py` +13 (residual), `apps/model_catalog.py`, ~15 tools-tests (math_gen3, math_generator, e2e, stress, incremental, storage_integrity, export_flow, whiteboard_roundtrip/transfer).

### 3.11 Tutorials — P1/P2
`core/tutorials/` + `ui/tutorials/` (untracked), `_ttag`-hunks in desktop/start_menu/palette/settings/notes/apps, `build_tutorials`+`_catalog` in settings.py, ~15 tools-tests (catalog_p7, engine, gui_smoke, i18n, tour, targets, onboarding, desktop_p8, app_launch, notes_target, guide_panel_fix), `experiments/tutorial_spotlight_poc`.

### 3.12 Release Management & Owner Console — **P0 voor 1.0.0**
~25 `core/release_*.py` (untracked), `ui/release_manager_window.py`, `ui/beta_gate.py`, `ui/owner_*.py` (6 files modified), `core/release_approval*`, `updater/{manifest,orchestrator}.py` +189, `updater_app.py`, `version.json`→preview.1, `.github/workflows/release.yml`, `installer/*.iss` + `MarwanaOS-Geogebra.spec`, `tools/release_manifest.py`, `tools/sign_manifest.py`, ~30 `tools/test_release_*.py`, `docs/release/*` (~10 reports). **Direct determines of/how 1.0.0 ships.**

### 3.13 VLOEIENDHEID F-serie — P2
`core/config.py` motion-F01-block (remainder), settings motion-hunks, `ui/menu_skin.py` (F-20/V-07), `tools/animation_preview_qa.py`, `tools/verify_motion_gui.py`, `ui/animation_engine.py`-residual, `ui/motion.py`-residual.

### 3.14 Overige apps & platform — P2/P3
- **Display Guard:** `apps/display_guard.py` +561, `core/display_guard/*` (7 files), `core/volume.py` + `pycaw` dep — P2.
- **MarwanCraft update-mode:** `apps/marwanacraft/game.py` +1455, 2 docs — P3 (easter egg).
- **App-i18n migraties:** calculator/calendar/file_manager/lesson_assistant/math_studio/notes(residual)/system_monitor/task_manager/teacher_workspace/terminal/classroom_mode — P2 riders.
- **`ui/` residuals:** account/chat/invitations/notifications/owner/share/workspaces/quick_settings/window_overview/desktop_editor/recommendation_panel/toast/notification_center — i18n + lifecycle.
- **`core/` residuals:** ai_lab, ai_providers/*, ai_tools/*, chat_sessions, lesson_{content,context,generator,workflow,orchestrator,profiles}, teacher_intel, presentation_mode, app_lifecycle, github_client, install_history, installer_script, windows_desktops — mixed streams (AI-suite, lesson-controller, installer).
- **`experiments/`** (quickdraw-prototype, tutorial_spotlight_poc) — P3.
- **Junk (geen commit):** `"X`, `_selftest_*.txt`, `%TEMP%ggb-host.log`, `backend/*.log`, `backend/*.db-shm/wal`, `dist_preview/`, `math_studio_documents.json` (eval?), `.github` leftovers.

## 4. Prioriteiten voor 1.0.0

| Pri | Streams/WP's | Reden |
|---|---|---|
| **P0** | **Owner scope-besluit** + **Release-management/Owner-Console commit-WP** + **startup/core-WIP commit-WP** (main.py, desktop.py-rest, config, window_manager, boot_*) | Bepaalt of/how 1.0.0 shipped; startup is release-kritiek; `version.json`→`1.0.0-preview.1` is WIP |
| **P1** | MarwanAI commit-WP (owner-gate) · AI Math Animations residual commit-WP · Whiteboard WIP commit-WP's · GeoGebra WP-05x afronding · Math Studio/generator commit-WP · Connected-backend-share commit-WP · Tutorials commit-WP (indien in scope) · i18n-residual riders (notification_center/toast/math_editor/backend-i18n) | Features die in de 1.0.0-productvisie thuishoren; elk heeft eigen WP's nodig |
| **P2** | VLOEIENDHEID F-01/F-20 · Display Guard · app-i18n migraties · lesson_controller/AI-suite residuals | Waardevol, niet strikt blockerend |
| **P3** | MarwanCraft update-mode · experiments/ · junk-cleanup | Post-1.0.0 |

## 5. Risico- en afhankelijkhedenkaart

**Meest verweven bestanden (crafted-blob commits vereist):**
- `main.py` — tutorial + geogebra + owner + release + startup-hunks.
- `apps/settings.py` — tutorials + marwanai + classroom + F-01 + clamp-rest.
- `ui/desktop.py` — taskbar/banner/lesson/tutorial/owner/presentation/clock-i18n.
- `core/app_registry.py` — geogebra-swap + release-comment.
- `core/config.py` — F-01 motion + settings/connected/owner-mechanisms.
- `locales/*.json` — geo-keys (+16 now) + evt. nieuwe streams.
- `apps/classroom_timer.py` — i18n-WIP (fix al committed).

**Cross-stream afhankelijkheden:**
- `webview_i18n` consumers: whiteboard_window (committed), math_input_server (untracked), marwanai_web (untracked) — infra gereed.
- 3 i18n-tests skippen tot `math_editor.html` + backend-i18n committen (WP-I18N-CONSUMER-01).
- GeoGebra registry-swap vereist `geogebra_studio`+locale-keys+main.py-hunk coherent.
- MarwanAI ≈ marwana_chat_parts + marwana_ai.py-deletion + marwana_chat.py-refactor — **moet als één WP**.
- Release-management graceert  alles: `.github`, installer, updater, version.json.

**Tests die op uncommitted code vertrouwen:** tools/test_release_* (~30), test_math_gen*/studio_*, test_tutorial_*, test_geogebra_*, wb_*-tools, marwanai web-suites — al plentiful maar uncommitted.

## 6. Voorgestelde uitvoeringsvolgorde (WP-suggesties)

| # | WP-ID | Doel | Scope | Afh. | Commit-strategie | Risico |
|---|---|---|---|---|---|---|
| 1 | **WP-SCOPE-01** | Owner scope-besluit 1.0.0 | welke streams IN | — | besluit, geen code | — |
| 2 | **WP-RLS-01** | Release-management + Owner Console commit | core/release_*, ui/release_manager_window, owner_*, beta_gate, updater/*, version.json, installer, .github, ~30 tests, docs/release | owner-gate | eigen stream, grotendeels additive | M |
| 3 | **WP-STARTUP-01** | Desktop/startup/core-WIP commit | main.py, ui/desktop.py-rest, boot_*, window_manager, desktop_layout/widgets-rest, config-rest, storage/data_store/notification_service/version/auto_update — **minus** tutorials/geogebra/owner/release/F-01-hunks | WP-SCOPE-01 | crafted blobs per bestand | **H** (meest verweven) |
| 4 | **WP-MARWANAI-01** | MarwanAI module commit | marwanai_web, marwana_chat_parts, marwana_ai.py-del, marwana_chat.py, spikes?, animation-koppeling, i18n-consumer (math_editor.html) | owner-gate R4H | één coherent commit of splits | **H** |
| 5 | **WP-ANIM-01** | Math Animations residual commit | core/math_animation*/visualizer/whiteboard_transfer, whiteboard animation JS, tests, docs | WP-MARWANAI-01 (deels) | per-laag | M |
| 6 | **WP-WB-01** | Whiteboard WIP commit(s) | whiteboard/app/*, apps/whiteboard*, core/whiteboard_bridge, lesson_whiteboard, wb-tools, i18n.js, geo-keys? | — | JS en Python gesplitst | M |
| 7 | **WP-GGB-01** | GeoGebra afronding + commit | geogebra/, geogebra_*.py, spec, registry-swap, main.py-hunk, geo-locales, tests | WP-STARTUP-01 (registry/main) | coherent set | M |
| 8 | **WP-MATH-01** | Math Studio/generator commit | math_studio*, core/math_{gen*,render,document_gen,verifier,visualizer,ai_spec*}, math_studio_documents.json?, tests | WP-ANIM-01 (visualizer-deel) | per-module | M |
| 9 | **WP-CONN-01** | Connected-backend-share commit | backend/*, core/connected-rest, ui/lifecycle+share/chat/workspace-windows-i18n | — | backend vs client gesplitst | M |
| 10 | **WP-TUT-01** | Tutorials commit (indien in scope) | core/tutorials, ui/tutorials, _ttag-hunks, settings-tutorials-hunks, tests, experiments? | WP-STARTUP-01 | coherent | M |
| 11 | **WP-I18N-02** | i18n residuals | notification_center, toast, app-i18n migraties, classroom_timer-i18n, math_editor/backend-i18n (indien niet in WP-MARWANAI/CONN) | WP-MARWANAI-01, WP-CONN-01 | riders per stream of eigen commit | L |
| 12 | **WP-F01-01** | VLOEIENDHEID F-01/F-20 | config-motion-rest, menu_skin, settings-motion, animation_preview_qa | WP-STARTUP-01 | klein | L |
| 13 | **WP-DG-01** | Display Guard commit | apps/display_guard, core/display_guard/*, volume.py+pycaw, tests | — | eigen stream | L |
| 14 | **WP-REL-02** | 1.0.0 release-uitvoering | version.json final, tag?, installer-build, release-gates | alle P0/P1-WP's | release-WP | — |
| 15 | **WP-P3-01** | Post-1.0.0 backlog | MarwanCraft update-mode, experiments, junk-cleanup | — | — | L |

**Niet meer aan te raken voor 1.0.0:** Unified Experience (gesloten), WP-CT, i18n-foundation, Connected-13.x, website (live), golden-fixture, beta.5-release.

## 7. Release-blockers & onzekerheden

1. **Owner scope-besluit is de enige harde gate** — zonder.choice is "commit alles" onrealistisch; zonder.choice is "release committed HEAD" mogelijk maar uitspreekt preview.1-doel.
2. **`apps/marwana_chat.py` −4286-regel diff** —Largest refactor; unclear of voltooid zonder owner/beoordeling.
3. **`main.py`/startup-WIP is de meest verweven** — highest crafted-blob risk; een mislukte isolatie kan startup breken (mitigatie: clean-checkout test per blob, zoals U-reeks).
4. **`version.json`→`1.0.0-preview.1` is WIP** — de release-flow (WP-RLS-*) moet dit consistent maken.
5. **~30 release-tests + tooling uncommitted** — release-infra is de definitie van done voor 1.0.0.
6. **Junk-files** (`"X`, `_selftest_*`, logs, db-shm/wal, dist_preview/) — opruimen before release, geen commits.
7. Onzeker: of `math_studio_documents.json` en `backend/*.db*` artifacts zijn of mee moeten.

## 8. Eindadvies

Route: **WP-SCOPE-01 (owner) → WP-RLS-01 + WP-STARTUP-01 → P1-stream WP's (MARWANAI/ANIM/WB/GGB/MATH/CONN/TUT) → WP-I18N-02/F01/DG → WP-REL-02**. De committed basis is stabiel; elke stream is afgebakend en testbaar; risk =_marwana_chat.py_ en startup-crafted-blobs, beide mitigeerbaar met clean-checkout-validatie per WP.

**Eindstatus: GO WITH LIMITATIONS** — duidelijke route, maar owner-besluiten (scope + MarwanAI/release-acceptatie) en de tungste crafted-blob-WP's moeten eerst.
