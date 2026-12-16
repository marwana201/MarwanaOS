# WP-U-7 — MarwanaOS Release Integration Audit (Unified Experience)

**Datum:** 2026-12-13 · **Type:** read-only audit · **Basis:** HEAD `449b608`

---

## 1. Git-integriteit

- **HEAD:** `449b608` `docs(unified-experience): close WP-U-6 documentation and readiness` — verwachte basis, intact.
- **UE-commitreeks:** 15 commits `7cbe0e5`→`449b608` + i18n-basis `a8112f2`/`6679d38` — allemaal aanwezig, lineair op `main`.
- **Status:** 682 regels (498 `??` / 183 `M` / 1 `D`) — consistente parallelle WIP; sinds U-6F alleen user's conceptmap/`main.js`-WIPgevorderd. Geen UE-relevante mutaties aan committed code.
- Gebruikerswijziging sinds U-6F: `whiteboard/app/src/main.js` conceptmap-imports + toolbar handler (Whiteboard-stream, uncommitted).

## 2. Testmatrix

### Werkboom (HEAD + parallelle WIP)

| Suite | Resultaat |
|---|---|
| settings_center + app_navigation + unified_launcher + design_system + design_tokens + motion_unification + i18n_foundation | **109/109 OK** |
| focus_pane_notes + lesson_planner_pane + teaching_library_pane + math_toolbox_pane | **85/85 OK** |
| connected_shell + navigation + ui_dedup + 13_4 + 13_5 + notif_sse | **84 OK (skipped=3, env)** — `test_connected_notif_sse` **gepassed** (KNOWN FLAKY, geen failure) |
| connected_12b + 13_1 + 13_2 + 13_3 | **100/100 OK** |
| tools/test_connected.py | **72/72 OK** |

### Clean checkout `449b608` (worktree `maros_u7`, verwijderd na gebruik)

| Controle | Resultaat |
|---|---|
| i18n_foundation + settings_center + app_navigation + launcher + 4 pane-suites + design/motion | **194 tests OK (skipped=3)** |
| connected_shell + navigation + ui_dedup | **34 OK (skipped=4 env)** |
| Module-imports: app_registry, app_navigation, nav_groups, focus_pane, app_loader, search_actions, start_menu, command_palette, a11y, settings, notes, lesson_planner, teaching_library, math_toolbox | **alle OK** |
| `import main` (startup-keten) | **OK** |
| `apps.whiteboard_window` (defect-B pad) | **OK** — `core.webview_i18n` aanwezig |
| `core.i18n` API: `tr`, `normalize_language`, `reload_translations`, `get_catalog`, `get_missing_keys` | **OK** |
| Locale-pariteit committed catalogs | **2881/2881 keys, exacte pariteit** |
| `apps.math_input_server` | **afwezig op HEAD** — untracked WIP, geen release-component |

## 3. Onderdeelresultaten

- **Desktop/navigatie:** `activate_app`-contract, nav groups, launcher, palette, recent-registration, window-reuse en pane-routing — gecommit en getest (109+85 headless; real-Tk-bewijs uit U-5H 24/24 en U-5I 22/22 rapporten).
- **Focus Pane:** 4 apps geverifieerd (85 tests); lifecycle/flush/conflict-contracten uit U-5B–U-5I ongewijzigd.
- **Central Settings:** 11/11 headless; `save_language`-pad importeert nu correct (defect A hersteld); deep-links + bad-page degrade gedekt.
- **i18n:** 17/17 in werkboom; in schone checkout **3 consumer-wiring-tests geskippt** — fixtures (`marwana_chat_parts/math_editor.html`, backend `i18n.js`-koppeling) zijn nog uncommitted WIP van andere streams → skips blijven correct, geen kunstoplossing.
- **Whiteboard/WebView:** importketen OK; payload NL/EN getest.
- **Connected:** dedup-tests + shell/navigation/13.x-suites groen; flaky SSE-test passed.

## 4. Aandachtspunten (§7 WP)

1. **3 i18n-skips** — correct actief; owning streams hebben nog niet gecommit.
2. **`config_file`-diagnostic** — onschadelijk bevestigd: op HEAD `config_file` ontbreekt → try/except degradeert naar `<unavailable>`; in werkboom (WIP config.py) werkt hij fully. Nevenbevinding: `open()` zonder close → `ResourceWarning` (cosmetisch).
3. **`test_connected_notif_sse`** — KNOWN FLAKY, deze run gepassed; geen structurele regressie.
4. **Classroom Timer `CTkProgressBar.cget("value")`** — **BEVESTIGD REËEL DEFECT** (committed code, `apps/classroom_timer.py:171`): customtkinter 6.0.0 `cget("value")` → `ValueError` → `update()`-callback crasht na 200ms → presentatiemodus-voortgangsbalk bevriest. **Pre-existing, niet door UE-commits geïntroduceerd**; Classroom Timer is deferred pane-kandidaat → classificatie IMPORTANT (geen UE-blocker).**
5. **Nieuwe import/startupfouten** — geen gevonden; `import main` + alle UE-modules schoon.
6. **Committed vs releasekandidaat** — committed state is self-consistent; alle bevindingenbaseerd op HEAD + WIP gescheiden.

## 5. Releasekritieke afhankelijkheden (parallelle streams)

| Stream | Classificatie | Toelichting |
|---|---|---|
| MarwanAI (`apps/marwanai_web/` untracked, `marwana_ai.py` deleted-WIP) | **IMPORTANT** | Eigen commit-WP nodig; gebruikt `webview_i18n` (nu beschikbaar). Blocking voor MarwanAI-release, niet voor UE. |
| GeoGebra (`geogebra_studio`, geo-locale-keys, WP-05A) | **IMPORTANT** | Actief; registry-swap nog WIP. |
| Tutorials (`_ttag`-resten in desktop/start_menu/palette, settings-CATEGORY) | **IMPORTANT** | Engine-WIP; UE-bestanden dragen tutorial-hunks. |
| Whiteboard-rest + conceptmap (user WIP `main.js`, objects.js, i18n-JS) | **IMPORTANT** | Backend/JS-stream; `webview_i18n`-dep opgelost. |
| Release/Owner Console, backend-share, Display Guard | **DEFERRED/IMPORTANT** | Eigen domeinen; geen UE-coupling. |
| VLOEIENDHEID F-01 (config.py-motion, settings-motion-hunks) | **DEFERRED** | Config/Settings-restanten. |
| `main.py`-diffs (tutorial/geogebra/owner/release) | **IMPORTANT** | Startup-file met cross-stream hunks — Crafted-commit WP vereist. |
| core WIP (config, window_manager, desktop_layout, notification_service, storage, version, auto_update) | **IMPORTANT** | Startup/core-laag; alleen committed versies zijn release-gevalideerd. |

**Geen RELEASE-CRITICAL gevonden:** committed HEAD is startup-consistent (`import main` OK, registry/apps aligned).

## 6. Voorgestelde herstelwerkpakketten

1. **WP-CT-01** — Classroom Timer `cget("value")`→`progress.get()` (1-regel fix + test).
2. **Per-stream commit-WPs** — MarwanAI, GeoGebra, Tutorials, Whiteboard/JS, Release/Owner, backend-share, Display Guard, F-01, core/startup-WIP (-crafted blobs vereist).
3. **WP-I18N-CONSUMER-01** — commit `math_editor.html` + backend i18n-koppeling → activeert 3 skips.
4. Optioneel: `config_file`-diagnostic opschonen (`with open(...)`) — cosmetic.

## 7. Eindbeoordeling

- **UE-integratie: GO** — geen releasekritieke regressies; alle committed UE-tests groen in werkboom én schone checkout; beide eerdere ImportErrors hersteld.
- **MarwanaOS 1.0.0: GO WITH LIMITATIONS** — de releasekandidaat op HEAD is UE-consistent, maar (a) Classroom Timer-defect, (b) substantiële uncommitted cross-stream WIP in startup/core-laag (`main.py`, `core/config.py`, `window_manager`, enz.) die bij elke toekomstige commit-cyclus opnieuw crafted-isolatie vereist, en (c) de 3 i18n-skips. Geen van deze blokkeert de UE-integratie zelf.

*Audit read-only uitgevoerd; werkboom onaangeroerd; test-worktree verwijderd.*
