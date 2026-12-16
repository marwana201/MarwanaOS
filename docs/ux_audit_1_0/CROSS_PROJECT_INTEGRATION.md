# VLOEIENDHEID 1.0 — CROSS-PROJECT INTEGRATION MAP

Contracten en dependencies tussen MarwanaOS-Connected, Math Studio,
Whiteboard, Display Guard, MARWANA AI, Updater en andere apps.
Audit-only — geen contract-wijzigingen.

---

## 1. Project-topologie

```
                    ┌─────────────────────┐
                    │   MarwanaOS Core    │
                    │  (desktop, WM,      │
                    │   registry, config) │
                    └──────────┬──────────┘
            ┌──────────────────┼──────────────────┐
            │                  │                  │
     ┌──────▼──────┐   ┌───────▼────────┐   ┌─────▼──────┐
     │ CustomTk    │   │  pywebview     │   │  Connected │
     │ apps (19)   │   │  host (white-  │   │  (verborgen │
     │             │   │  board)        │   │   laboratorium)│
     └──────┬──────┘   └───────┬────────┘   └─────┬──────┘
            │                  │                  │
     register_window    spawn+port+IPC      auth-gated
     +design tokens     +localStorage       apps
```

## 2. Contracts per project

### MarwanaOS Connected (verborgen)
- **Pad:** `apps/connected/` — eigen sub-project, `hidden=True` in registry.
- **Contract:** `requires_authentication` flag op AppDefinition;
  auth-gate (`ui/auth_gate.py`, `core/owner_recovery.py`,
  `owner_accounts.py`) — owner-student workspace model.
- **Dependency:** core auth/session + owner_accounts; UI via
  `ui/owner_*.py` (owner_chat, owner_console, owner_share,
  owner_workspaces, owner_notifications, owner_invitations,
  account_window, invitations_window, workspaces_window,
  share_window, chat_window).
- **Integration-punt:** aparte UI-laag (owner_*) boven op apps —
  geen window_manager-eigen windows? (owner-windows via CTkToplevel
  + register_window — consistent).

### Math Studio
- **Pad:** `apps/math_studio.py` (2053 regels) + `math_toolbox.py` +
  `core/math_*` (content model, verifier, task profile).
- **Contract:** CTkToplevel + register_window + fullscreen_start;
  math-document model (`_latest_math_document_id` in
  teacher_workspace); worksheet/assessment/answer-model.
- **Cross-refs:** Teacher Workspace deep-link (`_latest_math_document_id`),
  lesson_planner integratie; fullscreen presentation-screen
  (`attributes("-fullscreen")`).
- **Dependency:** core.math_* content-verification; design tokens.
- **Status:** **WIP** — user is actively rewriting (Fase 2.1);
  niet aangeraakt in deze audit.

### Whiteboard
- **Pad:** `apps/whiteboard.py` (Tk-side, 633) + `apps/whiteboard_window.py`
  (pywebview host, 421) + web-assets (main.js/editor.js — user WIP).
- **Contract:** spawn host-proces → poll poort → WebView2/localStorage;
  fallback systeembrowser; insert-IPC; Job Objects kill-on-close;
  persistent WebView2 user-data dir.
- **Cross-refs:** Teacher Workspace preset; classroom flows.
- **Dependency:** pywebview+WebView2 (platform), static server,
  browser fallback — **drie render-paden** (pywebview/browser-shell).
- **Integration-gap:** visual chrome is WebView2-native, niet
  MarwanaOS-glass — consistent contract maar inconsistent look
  (P3, gedocumenteerd).

### Display Guard
- **Pad:** `apps/display_guard.py` (2304 regels).
- **Contract:** CTkToplevel + register_window; display-watcher
  (2.5s tick in desktop); privacy/screen-guard features.
- **Dependency:** core display APIs; desktop watcher.
- **Status:** large app, eigen domain; geen cross-project contract
  issues gevonden in audit.

### MARWANA AI / MARWANA CHAT
- **Pad:** `apps/marwana_ai.py` (407), `apps/marwana_chat.py` (4307).
- **Contract:** CTkToplevel + register_window; chat met streaming +
  mathematics; local AI conversations.
- **Dependency:** local model/llm stack (external); chat_formatting,
  chat_window (owner kant).
- **Issue:** marwana_chat 46 hardcoded hex — biggest visual-drift;
  biggest app file (4307) — maintenance-size.

### Updater
- **Pad:** `core/update_*` + tools — update-check mechanisme.
- **Contract:** config-persistence + update-checks; **WIP test-failures**
  in update_* (pre-existing, unrelated — niet fixen).
- **Dependency:** release artifacts (beta.5 frozen — niet aanraken).

### Overige apps (calculator, notes, terminal, file_manager,
task_manager, system_monitor, calendar, lesson_planner,
teaching_library, teacher_workspace, classroom_mode,
classroom_timer, math_toolbox, ahk_center, model_catalog,
marwanacraft)
- **Contract:** uniform — `open_x(app)` → CTkToplevel →
  `register_window(title)` → design tokens.
- **Uitzondering:** model_catalog.py (raw Toplevel, geen
  register_window — F-09).

## 3. Gedeelde infrastructuur (single-source contracten)

| Contract | Eigenaar | Consumenten |
|---|---|---|
| `register_window` / window_manager | core | alle CTkToplevel apps |
| design tokens (colors/fonts/spacing) | ui/design.py | 21 apps |
| glass panels | ui/glass.py | 11 files |
| motion helpers | ui/motion.py + animation_engine | 7 apps + desktop panels |
| perf_profile budgets | core/perf_profile.py | motion._steps |
| focus helpers | ui/focus.py | transient widgets |
| config (motion/boot/accent) | core/config.py | alles |
| app_registry launch | core/app_registry.py | desktop/start-menu/search |
| notification_service | core/notification_service | desktop/toast/center |
| ambient_light | ui/ambient_light.py | desktop wallpaper-compose |
| auth_gate / owner_* | ui/ + core/owner_* | Connected apps |

## 4. Cross-project findings

### XP-01 · Whiteboard is architecturale exception (P3, acceptabel)
- pywebview vereist eigen main thread → apart proces is **noodzakelijk**,
  geen designfout. Contract (spawn+port+IPC+fallback) is consistent.
- Visuele chrome inconsistent met glass — documenteer, geen fix nodig
  (technisch pad verschilt).

### XP-02 · Math Studio is WIP — niet evalueren (P3)
- User is Fase 2.1 rewrite aan het doen; audit Treats current state
  but geen recommendations op WIP-code.

### XP-03 · Connected apps hebben eigen UI-laag (owner_*)
- owner_* windows zijn CTkToplevel + register_window — **consistent**
  met app-windows; geen aparte chrome.
- auth-gate is central (auth_gate.py) — good single-source.

### XP-04 · motion/reduced-motion contract is cross-project
- F-01 (twee flags) **alle** projects die motion.py gebruiken;
  fix moet central (config/motion.py), niet per-app.
- → **Central fix, geen per-project migratie.**

### XP-05 · hardcoded colors zijn per-app (F-05)
- marwana_chat biggest; fix is per-app token-migratie —
  **geen central contract change**, wel shared token-use.

### XP-06 · model_catalog is registry-exception (F-09)
- Fix central: register_window adopteren — één file.

## 5. Gewenste central improvements (voor implementatie-fase)

| Improvement | Central component | Betrokken projects | Coordinatie |
|---|---|---|---|
| Unificeer reduced-motion | core/config + ui/motion.py | alle apps + boot | config-migration + settings UI |
| Shared dialog-helper | ui/ (nieuw of design.py) | alle apps met dialogs | per-app adoptie |
| Shared state-components | ui/design.py of glass.py | alle apps | per-app adoptie |
| Token-migratie | apps/* (per-file) | marwana_chat, settings, math_studio | mechanisch |
| model_catalog register | apps/model_catalog.py | 1 file | triviaal |
| Presentation-focus mode | ui/desktop.py + taskbar/widgets | desktop-level | designbeslissing nodig |

## 6. Compatibility-eisen

- **Public APIs preserved:** `register_window`, `AppRegistry.launch`,
  `open_x(app)` signatures — niet wijzigen.
- **Config-migration:** `boot.reduced_motion` merge moet existing
  user-prefs respecteren (ALS F-01 gefixt via merge).
- **pywebview-contract:** whiteboard spawn/port/IPC — niet wijzigen;
  visual chrome is out-of-scope.
- **WIP-preservation:** math_studio, whiteboard web-assets, glass.py
  popup-ownership, owner_accounts — niet aanraken.
- **beta.5-artifacts:** frozen — niet wijzigen.

## 7. Onbekenden / risks

- Connected-apps diepgaand niet geïnspecteerd (verborgen lab) —
  owner_* architectuur superficial.
- Updater WIP-test-failures — unrelated, niet(O)pgelost.
- Math Studio WIP — current state is moving target.
- WebView2 localStorage document-contract — niet geauditeerd
  (whiteboard domain).
