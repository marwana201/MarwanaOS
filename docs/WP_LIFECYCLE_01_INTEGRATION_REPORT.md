# WP-LIFECYCLE-01 — App Lifecycle & Registry Integration Report

**Status:** CLOSED WITH LIMITATIONS
**Date:** 2026-02-14
**Base HEAD:** `8cd5cb4` → **Final HEAD:** `6ba17e4` (3 commits)
**Scope:** app_lifecycle, install_history, shell-ownership, unified
app experience (single-instance/launch-phases), startup tooling,
lifecycle-tests.

---

## 1. Preflight

- Start-HEAD:`8cd5cb4` (na WP-MATH-ANIM-12). Bevestigd.
- Git-status: 268 → 255 regels na integratie.
- De lifecycle/registry-WIP bleek samen te vallen met de
  **WP-UNIFIED-APP-EXPERIENCE-01**-stroom (single-instance workspace,
  Win32-ownership, launch-phases) plus twee generieke infra-modules
  (`app_lifecycle`, `install_history`) die alleen door de
  (deferred) tutorials-stroom geconsumeerd worden.

## 2. Inventarisatie

| Bestand | Inhoud | Besluit |
|---|---|---|
| `core/app_lifecycle.py` (nieuw, 44 r) | runtime-handle naar shell/registry; `register_app_instance`/`get_registry`, guarded | **IN** |
| `core/install_history.py` (nieuw, 558 r) | install_history.json: write-once profile_class, first-seen backfill, boot-tellers, update-watermark; quarantine bij corrupt, weiger bij toekomstige schema's | **IN** |
| `core/window_manager.py` (+50) | `shell_owner_hwnd()` — titel-match "MarwanaOS", cached, hidden-mag | **IN** |
| `main.py` (+45/-0) | `register_app_instance` + `record_boot` hooks (crafted: tutorial-hooks verwijderd) | **IN-crafted** |
| `apps/marwanai_web/launcher.py` (+253) | single-instance workspace: focus i.p.v. respawn, `launch_in_progress`/`workspace_running`, marker-tick, owner-env | **IN** |
| `apps/marwanai_web/host.py` (+80) | child-side GWLP_HWNDPARENT op shell | **IN** |
| `ui/app_loader.py` (+72) | loader blijft leven tijdens subprocess-handshake (Tk-pump), echte fases via `report_status` | **IN** |
| `apps/whiteboard.py` (+144) | `_spawn_busy` re-entrancy, `_ui_tick`, owner-env, after-retry | **IN** |
| `apps/whiteboard_window.py` (+413) | `_find_wb_hwnd`, OS-fullscreen (`_toggle_os_fullscreen`, `_fs_on`-herstel), `_apply_owner_*` (crafted: geo-live-proxy uitgesloten) | **IN-crafted** |
| `apps/marwana_chat.py` (+5) | `launch_in_progress()`-guard | **IN** |
| `tools/test_unified_app_experience_01.py`, `test_install_history.py`, `test_startup_benchmark_56/57.py`, `app_cycle_stress.py`, `startup_benchmark.py` | lifecycle/startup-testinfra | **IN** |
| `tools/test_marwanai_web_r4f.py` | idempotency-test → single-instance | **IN** |

### Uitgesloten
- `core/app_registry.py` — GeoGebra-Studio-entry (WP-05x voorwaardelijk).
- `main.py`-tutorialhooks (`set_app_launcher`, `_maybe_show_tutorial_intro`,
  coordinator) — tutorials deferred.
- `apps/whiteboard_window.py`-geo-hunks (`_geo_*` proxy, `__wb_geogebra*`,
  `/__wb_window_rect`) — WP-GEOGEBRA-03.
- `ui/{desktop,start_menu,command_palette}.py`, `apps/{calculator,
  calendar,file_manager,notes,settings,math_toolbox}.py` — `_ttag`/tutorials
  en i18n-residuals (geen lifecycle).
- `core/broadcast_*`, `ui/owner_*` — broadcast-stream.
- `core/auto_update.py` — MarwanCraft update-mode (deferred).
- `apps/marwanacraft/*`, `tools/test_marwanacraft.py` — MarwanCraft.
- `config/example.json` — pure formatter-pass, geen semantiek.

## 3. Geïntegreerde architectuur

- **`app_lifecycle`**: shell registreert zichzelf bij startup;
  `get_registry()` delegeert read-only aan de live `AppRegistry` —
  geen tweede shell, geen Tk-afhankelijkheid, degradeert naar `None`.
- **`install_history`**: eigen JSON (`data/install_history.json`),
  onafhankelijk van `marwanaos.json` en tutorial-state; `record_boot()`
  draait op het desktop-ready-signaal (zelfde moment als boot-marker).
  Write-once `profile_class` + backfill-only `first_seen_*`;
  corrupt→quarantine; `schema_version`-toekomst → write-refusal.
- **Window-ownership**: `shell_owner_hwnd()` (exacte titel-match,
  zichtbaar heeft voorrang) → `MARWANA_OWNER_HWND` env → child
  (`whiteboard_window`, `marwanai_web/host`) zet `GWLP_HWNDPARENT` —
  subprocess-vensters volgen dezelfde z-order/ownership-regels als
  Tk-managed vensters. Fail-safe: `0`/`None` overal.
- **Single-instance**: `start_web_workspace` hergebruikt de draaiende
  workspace (`_focus_workspace` via Win32) i.p.v. respawn;
  `_spawn_busy` + `launch_in_progress()` vangen re-entrant clicks
  (dubbelklik tijdens handshake). `marwana_chat` respecteert de guard.
- **Launch-phases**: `app_loader` pompt de Tk-loop tijdens blocking
  subprocess-spawns (`_ui_tick`, `_read_port(tick=)`) en toont echte
  startup-fases via `report_status()` — geen fake "ready".
- **OS-fullscreen (whiteboard_window)**: `_toggle_os_fullscreen` echte
  OS-fullscreen inkl. taskbar; `_fs_on`-state + restore-pad ruimt
  topmost/geometry op.

## 4. Registry & nav_groups

- `core/app_registry.py` ongewijzigd (behoudens uitgesloten geo-entry):
  MarwanAI, Whiteboard, Math Studio, Connected, Display Guard,
  Presentation-gerelateerde entries ongewijzigd aanwezig.
- `core/nav_groups.py` was clean — geen WIP; "MarwanAI"-key staat
  correct (WP-I18N-02).
- `test_app_registry` 13/13: registry-init, uniqueness, launch-targets.

## 5. Installatiegeschiedenis

- Record: `record_boot()` per desktop-ready boot (idempotent per
  proces; file is atomic via `storage.write_json`).
- Consumers: momenteel alleen de (deferred) tutorials-coordinator voor
  onboarding-classificatie; `install_history` is Future-Reuse voor
  Release Management (update-watermark). Geen data-verlies: eigen
  bestand, quarantine-beleid.
- Geen echte gebruikersdata aangeraakt in tests (`MARWANAOS_DATA_DIR`
  tmp-isolatie in test-suite).

## 6. Startup/shutdown-validatie

- Boot-pad: `register_app_instance` → guarded try (nooit blockkerend);
  `record_boot` → guarded try ná `write_boot_marker`.
- Fout in optionele componenten (tutorials, geo, owner-hwnd) kan de
  desktop niet blokkeren — alle hooks try/except.
- Shutdown: geen nieuwe threads zonder daemon/sluitpad;
  `close_all_managed_windows` ongewijzigd; proc_guard kill-on-close
  ongewijzigd.

## 7. Testresultaten

| Suite | Resultaat |
|---|---|
| `tools/test_unified_app_experience_01.py` | **13/13 OK** |
| `tools/test_install_history.py` | **23/23 OK** |
| `tools/test_marwanai_web_r4f.py` (pytest) | **16/16 PASS** |
| `tools/test_startup_benchmark_56.py` | **10/10 OK** |
| `tools/test_startup_benchmark_57.py` | **8/8 OK** |
| `tools/test_app_registry.py` | **13/13 OK** |
| `test/test_unified_launcher.py` | **21/21 OK** |

- Mock vs runtime: launcher/host/window_manager getest met fake
  Popen/Win32-mocks; `shell_owner_hwnd` en OS-fullscreen **niet** in
  echte Windows-runtime gevalideerd (0-fallback getest).
- `py_compile`/AST op crafted `main.py` + `whiteboard_window.py`: OK.

## 8. Gewijzigde bestanden & commits

| Commit | Inhoud |
|---|---|
| `7ff0ff8` | Lifecycle-infra: app_lifecycle, install_history, shell_owner_hwnd, main.py-crafted, 6 test/tooling-bestanden (**10 files, +2061**) |
| `5bfe96d` | Unified app experience: launcher, host, app_loader, whiteboard(.py crafted), marwana_chat (**6 files, +653/-103**) |
| `6ba17e4` | r4f-idempotency-test aligned |
| *(dit rapport)* | Integratierapport |

Crafted blobs: `main.py` (alleen lifecycle-hooks; tutorials
uitgesloten), `apps/whiteboard_window.py` (alleen unified-exp;
geo-live-proxy uitgesloten).

## 9. Behouden WIP

255 statusregels. Verified intact: GeoGebra (registry-entry,
geogebra.js/window/studio, geo-hunks in whiteboard_window/main.js/
backgrounds/contextmenu, geo-tests), tutorials (alle `_ttag`-calls,
core/tutorials, ui/tutorials, settings-panelen), broadcast/
owner-notifications, MarwanCraft, conceptmap-wrap-fix, alle
residual-i18n, math-anim residual (`animationInteractions.js`
ーー further WIP), user-data/temp-bestanden.

## 10. Beperkingen & aanbevelingen

- **`install_history` heeft nog geen product-consumer** — de
  tutorials-coordinator (deferred) is de enige lezer; de module is
 wel correct en getest. Release Management kan hem later voor
  update-detection/watermark gebruiken.
- **`shell_owner_hwnd`/OS-fullscreen/owner-hwnd** niet in echte
  Windows-sessie gevalideerd — Win32-mocks dekken logica; WP-REL-02
  moet een smoke-pass met pywebview-hosts doen.
- **`app_lifecycle` wordt alleen door tutorials gebruikt** — het
  registeren van de shell is onschuldig en klaar voor andere
  consumers.
- Residuele `_ttag`-WIP in ~8 app/UI-bestanden blijft bewust staan
  (tutorials deferred) — geen lifecycle-impact.
- `desktop_layout.py`-residual: worktree mist de `ai_access`-
  WidgetDef die in WP-PRESENTATION-01 is hersteld — committed
  versie is correct; residual is pre-craft artefact.

**Eindoordeel:** CLOSED WITH LIMITATIONS — lifecycle/registry-WIP
coherent geïntegreerd; unified-app-experience gesloten; Win32-
gedeelten mock-gevalideerd; tutorials-consumers deferred.
