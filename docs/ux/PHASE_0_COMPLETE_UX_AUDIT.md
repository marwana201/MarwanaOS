# Phase 0 — Complete UX Audit (Baseline)

Date: 2026-11-27 · Scope: full repository inventory, app registry, design
system, component census, UX findings. Read-only audit; no code changed.

---

## 1. Architecture overview

MarwanaOS is a **CustomTkinter desktop OS** (Python 3.12, Windows-first).

| Layer | Location | Role |
|---|---|---|
| Entry/shell | `main.py` (~460 ln) | Single-instance mutex, boot screen, desktop, hotkeys |
| Desktop shell | `ui/desktop.py` (506), `ui/taskbar.py`, `ui/start_menu.py` (278), `ui/command_palette.py` (237), `ui/notification_center.py` (596), `ui/toast.py` (529) | Wallpaper+greeting (PIL-composed), taskbar, start menu, Ctrl+Space palette, notification center/toasts |
| Window management | `core/window_manager.py` (871) | `register_window`, custom chrome bar (drag/resize/min/max/close), bottom switcher-bar with HOME, taskbar sync, fullscreen_start flag |
| App registry | `core/app_registry.py` (105) | `AppDefinition(name, icon, description, category, command, hidden, fullscreen_start)` — single source of truth |
| Design system | `ui/design.py` (324) | Palette tokens, `font()` scale, `card/panel/section_label/icon_badge/empty_state`, `primary()` button factory, `style_entry/scroll`, `animated_hover`, global scrollbar theme |
| Motion | `ui/motion.py`, `ui/animation_engine.py` | `motion_enabled()` gate, slide/fade helpers; hardware-constrained (user removed toast animations for stutter) |
| i18n | `core/i18n.py`, `locales/{nl,en}.json` (~950 keys each) | `T()`/`tr()` used in newer surfaces (owner console, settings) |
| Connected backend | `backend/` (FastAPI+SQLAlchemy+Alembic) + `core/connected/` (21 client modules) | Accounts, workspaces, share, chat, notifications, invitations |
| Owner security | `core/owner_auth.py`, `owner_recovery.py`, `audit_chain.py` | scrypt owner auth, transactional recovery (R2.x, verified), hash-chained audit |
| Updater | `updater/` + `core/auto_update.py`, `updater_app.py` | Signed-manifest update engine w/ rollback |

## 2. Application inventory (27 registered)

From `core/app_registry.py:49-78` — categories System/Productivity/Mathematics/Classroom/Tools/Settings:

| App | File | Lines | fullscreen_start | Notes |
|---|---|---|---|---|
| Display Guard | apps/display_guard.py | 1263 | ✓ | Largest app; privacy/power protection |
| Task Manager | apps/task_manager.py | 85 | ✓ | Process list |
| System Monitor | apps/system_monitor.py | 120 | ✓ | CPU/RAM |
| Owner Console | ui/owner_console.py | 1681 | – | Console 2.0: dashboard/broadcast/updates/security/audit/accounts |
| My Account | ui/account_window.py | 560 | – | NEW connected surface |
| Notifications | ui/notifications_window.py | 511 | – | NEW online inbox |
| MarwanaOS Share | ui/share_window.py | 637 | – | NEW share UI |
| Invitations | ui/invitations_window.py | 472 | – | NEW |
| Chat | ui/chat_window.py | 1266 | – | NEW online messaging |
| Workspaces | ui/workspaces_window.py | 857 | – | NEW |
| File Manager | apps/file_manager.py | 361 | ✓ | Row cap 400 added earlier |
| Terminal | apps/terminal.py | 172 | – | Recently hardened (winfo_exists guards) |
| Settings | apps/settings.py | 1721 | – | Largest settings surface; toast-size/shortcut additions |
| AHK Center | apps/ahk_center.py | 111 | – | hidden=True |
| Lesson Planner | apps/lesson_planner.py | 153 | ✓ | |
| Math Toolbox | apps/math_toolbox.py | 92 | – | |
| Classroom Timer | apps/classroom_timer.py | 164 | – | |
| Digital Whiteboard | apps/whiteboard_shell_v2.py | 2654 | ✓ | Largest app; `.mwb` compat critical |
| Teaching Library | apps/teaching_library.py | 197 | ✓ | |
| Classroom Mode | apps/classroom_mode.py | 84 | ✓ | |
| Teacher Workspace | apps/teacher_workspace.py | 251 | ✓ | Hub app |
| Notes | apps/notes.py | 214 | ✓ | Autosave |
| Calendar | apps/calendar.py | 184 | ✓ | |
| Calculator | apps/calculator.py | 92 | – | |
| Math Studio | apps/math_studio.py | 453 | ✓ | |
| MarwanAI | apps/marwana_ai.py | 385 | – | Ollama candidate research |
| MARWANA CHAT | apps/marwana_chat.py | 3245 | ✓ | Largest app; streaming chat |
| MarwanaCraft | apps/marwanacraft/ | – | – | hidden=True easter egg |

Hidden: AHK Center, MarwanaCraft. `launch()` writes `recent_apps` (max 6) to config on every launch.

## 3. Component inventory

**Centralized (ui/design.py):** palette constants, `font()` scale
(display30/title20/heading15/body13/small11/micro9), `card`, `panel`,
`section_label`, `icon_badge`, `empty_state`, `primary()` (kinds:
primary/accent/ghost/danger), `menu_button`, `style_entry`,
`style_scroll` + import-time scrollbar theme, `animated_hover`.

**Shell components:** taskbar window-tabs + HOME + switcher-bar per window,
custom chrome (drag/resize/min/max/close), start menu cards w/ fav+context
menu, palette rows, notification cards + detail popup, toasts (3 sizes,
priority colors, action buttons), boot sequence (frozen — do not touch).

**Duplicated/parallel implementations found:**
- Hardcoded hex colors across apps/ui: `#8FA9BB`×65, `#1D3145`×60,
  `#FF6B6B`×58, plus off-palette `#234668`×41, `#0D1724`×36,
  `#0E7490`×29, `#E5E7EB`×25, `#FFFFFF`×21, `#F3F4F6`×17, `#D7F1F6`×15,
  `#FF9B9B`×21, `#D99A9A`×18 … → many apps bypass design tokens.
- Per-app status colors (`#4CC38A`/`#FFB454`/`#FF6B6B`) hardcoded in
  owner_console, settings, marwana_ai instead of SUCCESS/WARNING/DANGER.
- New connected windows (account/share/chat/workspaces/invitations/
  notifications_window) were built recently — likely consistent-ish but
  unverified against token usage.
- i18n `T()` adoption is partial: owner console + settings use it; most
  apps still hardcode Dutch/English strings.

## 4. UX audit findings

**Strengths (preserve):**
- Single-instance mutex + fail-closed patterns; transactional owner
  recovery with journal/rollback (verified R2.5 GO).
- Debounced search in start menu (120ms) and palette (110ms) — already
  avoids per-keystroke rebuilds; scroll-into-view on keyboard nav exists.
- `fullscreen_start` flag gives consistent app sizing; switcher-bar +
  HOME solves multi-window navigation.
- Design tokens exist and are used by shell + newer surfaces.

**Findings / risks:**
1. **Token leakage** — ~20+ hardcoded hex values duplicating or diverging
   from palette; risk of visual drift (e.g. `#234668`, `#0D1724` variants).
2. **Start menu rebuild cost** — `render()` destroys+rebuilds ALL card
   widgets per debounced keystroke and per category switch; `load_config()`
   called inside `render()` AND `grid()` (favorites) — repeated config IO.
   Acceptable at 60 results but wasteful; palette similar.
3. **No shared component for list rows/tables** — each app rolls its own
   rows; inconsistent hover/selection/focus states.
4. **Inconsistent i18n** — mixed hardcoded strings; nl/en coverage uneven.
5. **Window chrome is custom** (overrideredirect) — dialogs inside apps
   keep native titlebars (documented limitation); potential focus/z-order
   quirks remain unverified across all 27 apps.
6. **Whiteboard (2654 ln) & MARWANA CHAT (3245 ln)** — largest surfaces,
   highest regression risk; need careful, minimal-touch reskin.
7. **Display Guard (1263 ln)** — partially inspected only.
8. **Performance unknowns** — no baseline measurements yet; `launch()`
   does synchronous `load_config`+`save_config` per app launch.
9. **MORA**: not present in repo → document as future integration, no
   fabricated module.
10. **Backend/connected**: FastAPI backend + `core/connected` clients +
    6 new UI windows — Phase 7 scope is real, not assumed.

## 5. Performance findings (static)

- `AppRegistry.launch`: config read+write per launch (small, but on UI thread).
- `universal_search` per keystroke after debounce — engine itself was
  TTL-cached earlier (78ms→0.1ms); verify still true.
- Wallpaper composed via PIL once per set — OK; greeting re-composed on
  entrance anim (bounded).
- `animated_hover` spawns per-widget `after` tweens — cheap, motion-gated.
- Toast/notification rebuilds: `_render_notifications` destroys all cards
  per state change — fine at inbox scale.
- AI/chat: streaming already off-thread with `_post` guards (recent fixes).

## 6. Accessibility findings

- Contrast: TEXT `#EAF3F8` on BG `#0A1018` ≈ 15:1 — excellent; MUTED
  `#8FA9BB` on PANEL `#111B28` ≈ 7:1 — good; FAINT `#5E7386` ≈ 4.5:1 —
  borderline for micro text.
- Keyboard: palette/menu fully keyboard-navigable; app internals vary.
- Focus visibility: custom chrome + CTk focus rings inconsistent.
- Reduced motion: `motion_enabled()` gate exists; toast animations
  already removed for hardware.
- Font scaling: fixed px sizes; no user font-size setting found.

## 7. Critical dependencies / must-not-touch

- `core/window_manager.py` register/resize/drag/switcher logic.
- `core/app_registry.py` contract (name/icon/category/command/flags).
- `ui/boot*.py` — Signature Boot frozen.
- `core/owner_*`, `core/audit_chain`, `updater/` — security boundaries.
- `apps/whiteboard_shell_v2.py` `.mwb` format + geometry engine.
- `locales/*.json` key contract.
- `backend/` API contracts + `core/connected` client signatures.
- `main.py` single-instance mutex + hotkey bindings.

## 8. Existing tests

- `tools/test_*.py` (~45 files): window_manager, owner_recovery,
  owner_broadcast, security_center, update_engine, whiteboard_*,
  chat_*, notification_system, connected, i18n-adjacent, etc.
- `tests/quality_pipeline/` (10 files) + `tools/run_tests.py` runner.
- Baseline: last full runs green (owner_recovery 40/40; compileall clean).

## 9. Recommended implementation order

1. **Phase 1** — evolve `ui/design.py` tokens toward Balanced Futuristic
   (single authoritative palette; add spacing tokens; keep API stable).
2. **Phase 2** — shell: desktop/taskbar/start menu/palette (highest
   visibility, moderate risk).
3. **Phase 3** — window chrome polish (already custom; refine only).
4. **Phase 4-6** — apps in ascending risk: small utilities first
   (calculator, timer, notes, calendar, file_manager, terminal,
   task_manager, system_monitor), then teacher workspace, then
   marwana_ai/chat, whiteboard last.
5. **Phase 7** — connected windows (new code, likely easiest to align).
6. **Phase 8** — settings reorganization (preserve all keys/callbacks).
7. **Phase 9-11** — perf measurements, a11y pass, final polish + reports.

## 10. Risk assessment

- **High**: whiteboard_shell_v2, marwana_chat, settings (1721 ln),
  owner_console (1681 ln) — large, feature-dense, regression-prone.
- **Medium**: display_guard, desktop/window_manager interplay.
- **Low**: small apps (<250 ln) — safe token swap.
- Every phase: compile-check + targeted tests + screenshot where possible.

## 11. Unresolved questions

- Exact accent color: config-driven `accent_color()` — verify current
  value vs proposed `#3185F5`; keep configurable.
- Light theme: none exists → prepare token architecture, don't ship it.
- MORA: absent → document only.
- Visual baseline screenshots: deferred to Phase 2 (app launch heavy);
  no fabricated captures in this report.
