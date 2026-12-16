# VLOEIENDHEID 1.0 — PRIORITIZED FINDINGS REGISTER

Gecombineerde bevindingen uit alle audit-fases. Severity:
**P0** data-integrity/crash/a11y-blocker · **P1** significante
responsiveness/usability/consistency · **P2** merkbare UX-friction ·
**P3** minor polish.

Bevindingen zijn **code-objectief** (imports, grep-tellingen, config-
keys, function-signatures). Geen live-GUI-metingen (mutex-churn);
performance-cijfers zijn offline-metingen + geciteerde eerdere fases.

---

## P0 — critics / blockers

**Geen P0-bevindingen.** Geen crashes, data-integrity issues of
a11y-blockers objectief aangetoont. Soak-test onvolledig (Phase 3.5)
maar geen leak-bewijs.

---

## P1 — significante usability/consistency

### F-01 · Reduced-motion niet universeel (A-01, M-01) — ✅ RESOLVED Increment 1.0
- **Status:** implemented — `motion.enabled` canonical; `boot.reduced_motion` legacy alias folded at `_merge_config`; single Settings toggle; convergence writes. Tests: `tools/test_motion_unification.py` (13/13) + GUI 8/8. Zie `increment_1/`.
- **Component:** core/config + ui/motion.py + ui/animation_engine.py + apps/settings.py
- **Repro:** Settings → zet "Reduced motion" (boot) AAN, "Animations" (motion) AAN → open een dialog/panel → animeert.
- **Evidence:** `core/config.py:46-47` twee flags; `motion.py:16-24` leest alleen `motion`; `boot_controller.py:118` leest beide.
- **Impact:** Accessibility-users die reduced-motion ubiceren via boot-instelling krijgen **niet** reduced app/panel-animaties. WCAG-relevant.
- **Root cause:** twee onafhankelijke flags voor hetzelfde concept.
- **Aanpak:** `motion.enabled` als single source; `boot.reduced_motion` deprecaten of mergen (config-migration); OF motion.py ook `boot.reduced_motion` respecteren.
- **Dependencies:** settings.py UI (twee toggles consolidaten), boot_controller.
- **Risks:** users met bewuste "boot-reduced maar app-animated" setup — zeldzaam; migration moet prefs preserven.
- **Validatie:** zet reduced-motion, open Start Menu/dialog — geen animatie.

### F-02 · ~63% apps omzeilt shared motion (M-02, M-06) — ✅ RESOLVED Increment 1.0
- **Status:** verified — secundaire audit toonde dat "bypass" apps zónder animatie bleken (polling/positioning, geen tweens); window-motion is gecentraliseerd in register_window+AnimationEngine. Per-app status in `increment_1/APPLICATION_MOTION_INVENTORY.md`. Geen mass-migratie (spec §4).
- **Component:** apps/* (12 apps met 0 motion.py calls)
- **Repro:** open calculator/notes/terminal/file_manager — eigen of geen animaties; reduced-motion respect.onbekend.
- **Evidence:** grep motion.py-adoptie = 7/19 apps.
- **Impact:** inconsistente motion-feel; apps met eigen after-loops kunnen reduced-motion bypassen.
- **Root cause:** geen enforced shared-motion contract; adoptie optioneel.
- **Aanpak:** per-app audit — shared helpers adopteren of "no animation" expliciet documenteren; verbied eigen after-tweens zonder motion-check.
- **Dependencies:** F-01 (één reduced-motion bron).
- **Risks:** laag — helpers zijn additive.
- **Validatie:** reduced-motion aan → open elke app → geen animatie.

### F-03 · Startup 11.6s cold (B, geciteerd) — 📊 MEASURED (Increment 5.6)
- **Status:** frozen exe `dist/MarwanaOS/MarwanaOS.exe` (1.0.0-beta.2.1,
  stale vs HEAD) gemeten: **warm launch→desktop-ready median 14.16s
  (12.04–14.88s, n=3)** via bestaand boot-marker handshake + nieuwe
  `tools/startup_benchmark.py`. Dominant: ~9.5s bewuste Signature Boot
  animatie (ontwerpbeschissing, geen defect); rest ~2.5–5.4s spawn+init.
  Geen optimalisatie gedaan (measure-first). Cold-start + current-source
  her-meting open. Zie `increment_5_6/` + `benchmark_warm3.json`.
- **Increment 5.7:** current-source diagnostic exe gebouwd (isolated
  `dist-diag57/`, PyInstaller 6.22.3, working-tree beta.5+WIP). Warm
  benchmark: **mediaan 11.464s (11.40–13.53, n=3)** vs 5.6's 14.158s —
  ~2.7s sneller, kleine-n caveat. BELANGRIJK: beide exe's zijn PE **x64**
  (Prism-emulatie), geen native ARM64 build mogelijk op deze machine.
  Boot-animatie ~9.5s = ~83% van startup (productbeslissing).
  Cold-start blijft OPEN. Zie `increment_5_7/`.
- **Component:** main.py boot-pad
- **Evidence:** Phase 1.5 baseline 11.6s; frozen exe + lazy imports al geoptimaliseerd.
- **Impact:** eerste-indruk UX.
- **Root cause:** niet in deze audit herhaald (bounded door eerdere fases).
- **Aanpak:** startup-breakdown meting (aangeraden in PERFORMANCE_BASELINE §F).
- **Dependencies:** frozen-exe environment.
- **Risks:** meting vereist controlled environment.
- **Validatie:** cold-start timing frozen exe.

---

## P2 — merkbare UX-friction / consistency

### F-04 · Tween-engines gedupliceerd (M-03) — ✅ RESOLVED Increment 1.0
- **Status:** `AnimationEngine.SPEEDS` dedupliceerd naar `ui.motion.SPEEDS`; easing-curves blijven per-helper (documented design). Test: identity-check in unification suite.
- **Component:** ui/motion.py vs ui/animation_engine.py
- **Evidence:** ander easing (cubic/smoothstep/quadratic vs cosine), andere API.
- **Impact:** subtiele inconsistentie; maintenance-duplicatie.
- **Aanpak:** één tween-primitive; motion.py helpers als wrappers.
- **Risks:** laag; beide motion-aware.
- **Validatie:** unit-tests per helper ongewijzigd behavior.

### F-05 · Hardcoded hex colors ~85 (V-01) — ✅ RESOLVED Increment 2.0
- **Status:** implemented — ~20 token-dupes gecentraliseerd naar nieuwe tokens (PANEL_ACTIVE_HOVER, DANGER_HOVER, DANGER_HOVER_STRONG, SUCCESS_SOFT, WARNING_SOFT); app-specifieke exceptions documented. Zie `increment_2/`.
- **Component:** apps (marwana_chat 46, settings 14, math_studio 13)
- **Impact:** token-drift; accent-noncompliance; dark/light theme-breuk.
- **Aanpak:** token-migratie per app (mechanisch); accent-aware literals fixen.
- **Risks:** visual regressies — per-app screenshot-review vereist.
- **Validatie:** grep literal-count daalt; visual smoke per app.

### F-06 · ACCENT_SOFT hardcoded blue (V-02) — ✅ RESOLVED Increment 2.0
- **Status:** implemented — `accent_soft()`/`accent_soft_hover()` live derivation; `ACCENT_SOFT` accent-aware alias; `color("accent_subtle")` live. Zie `increment_2/ACCENT_SYSTEM_SPEC.md`.
- **Component:** ui/design.py:28
- **Impact:** accent-wijzigingen reflecteren niet in soft-surfaces.
- **Aanpak:** ACCENT_SOFT derivatie uit accent (alpha-mix).
- **Risks:** low; tint-heileges.
- **Validatie:** accent-change → soft-surface tint volgt.

### F-07 · Geen shared dialog/modal contract (V-03, M-05) — ✅ RESOLVED Increment 2.0 (deels)
- **Status:** component-laag bleek volwassener dan verondersteld — empty_state/status_badge/list_row/factories bestaan al; accent-compliance gefixt. Dialog/modal-contract = Increment-3-kandidaat (rest). Zie `increment_2/SHARED_COMPONENT_SPEC.md`.
- **Increment 5.0:** per-app audit — 89 CTkToplevels/~50 files; `grab_set` in 6, `Escape` in 36 → modal/Escape-inconsistentie echt. Fix vereist per-app modal-classificatie → candidate 5.1+. Zie `increment_5_0/DIALOG_CONTRACT_AUDIT.md`.
- **Increment 5.1:** contract geïmplementeerd — `ui/dialogs.py::open_dialog`/`confirm_dialog` (ownership, expliciete modaliteit, guaranteed grab-release, Escape=cancel met unsaved-work guard, parent-destroy cleanup). Inventaris gehervalueerd: 68 call sites/42 files. 1 dialog gemigreerd (`owner_console::_confirm_dialog`). Zie `increment_5_1/`.
- **Increment 5.2:** Escape-sweep — **correctie:** `<Escape>`-alias is NIET dood op CTkToplevel (5.1-claim was headless focus-artifact). Echte defect: `CTkFrame.bind` proxy't naar focusloze canvas → panel-level Escape dood. **6 sites gefixt** (desktop clock, quick_settings, notification_center, recommendation_panel, start_menu, window_overview + dood Up/Down/Return-nav). ~10 sites verified-working unchanged. Tests: `test_escape_bindings_52.py` 8/8 + contract 8/8. Zie `increment_5_2/`.
- **Increment 5.4:** Tier-2 migratie — **owner_accounts 5/5 dialogs** + owner_console preview + chat_window ×3 + calendar ×2 + notifications prefs + teacher shortcuts + model_catalog + marwana_ai ×2 + widget-info = **14 dialogs op `open_dialog`**. Raw `grab_set` alleen nog in contract/palette/protected-WIP (test-afgedwongen). Escape=cancel overal; Escape kan nooit backend-mutaties bereiken. `ui/dialogs.py` ongewijzigd. Tests 9/9 + 8/8 + 8/8. Status: ** substantially resolved — GUI-verification PENDING-USER**. Zie `increment_5_4/`.
- **Increment 5.5:** post-WIP sweep — **0 migraties, correct outcome**. Alle 5 resterende grab_set-sites geauditeerd: contract, intentionele palette, of active WIP (marwana_chat_parts `??`, math_studio/command_palette `M`). 3 consent/confirm-dialogs + 3 extra toplevels in backlog met migratie-voorwaarden. Test `test_dialog_consistency_55.py` 5/5 — grab-inventory exact afgedwongen. **F-07-rest: resolved binnen safe scope; rest = post-WIP backlog**. Zie `increment_5_5/`.
- **Component:** apps' CTkToplevel dialogs
- **Impact:** per-app geometry/transient/grab varianten; inconsistente modal-feel.
- **Aanpak:** shared dialog-helper (transient+grab+animate_popup+focus).
- **Risks:** medium — dialogs zijn per-app custom.
- **Validatie:** dialog-consistency checklist per app.

### F-08 · Geen shared empty/loading/error states (V-04) — ✅ RESOLVED Increment 2.0 (als contract)
- **Status:** empty_state/status_badge bestaan al als shared contract; loading/error states zijn context-specifiek → geen generieke component gerechtvaardigd. Documented in `increment_2/SHARED_COMPONENT_SPEC.md`.
- **Component:** apps
- **Impact:** elke app own state-UI; inconsistent polish.
- **Aanpak:** shared state-componenten in design.py/glass.py.
- **Risks:** low.
- **Validatie:** state-component adoptie per app.

### F-09 · model_catalog.py ongeregistreerd (arch#2, V-05) — ❌ FALSE POSITIVE (Increment 4.0)
- **Status:** herclassificeerd — `open_model_catalog(parent)` maakt een
  `CTkToplevel(parent)` met `transient(parent)`: een **dialog**
  (Settings + chat-providers), geen hoofd-app-venster. Dialogen
  krijgen correct géén taskbar-knop/chrome — window-manager-
  semantiek, geen defect. Geen fix nodig.
- **Component:** apps/model_catalog.py
- **Originele claim:** foreign window — geen chrome/taskbar/snap.
- **Correctie:** transient dialogen zijn bewust uitgesloten van
  `register_window`; dragging/snap is niet van toepassing.

### F-10 · Whiteboard ~613MB WS (B, geciteerd) — ✅ ACCEPTED-LIMITATION (Increment 5.0)
- **Status:** WebView2+pywebview-host platform-cost, consistent met
  Chromium-norm voor canvas-webapp; geen growth-over-time bewijs;
  geen justified fix. Zie `increment_5_0/WHITEBOARD_MEMORY_INVESTIGATION.md`.
- **Component:** whiteboard pywebview-host
- **Impact:** RAM-pressure bij multi-app gebruik.
- **Root cause:** inherent WebView2 (~290MB priv) + python-host ~100MB.
- **Aanpak:** geen fix — platform-cost; Job Objects al orphan-safe.
  Optioneel: idle-unload van host.
- **Risks:** idle-unload complexity.
- **Validatie:** RAM-sampling met whiteboard open.

### F-11 · Geen presentation-focus mode (C-03) — ✅ RESOLVED Increment 3.3
- **Status:** `core/presentation_mode.py` + `DesktopMode`
  (NORMAL/PRESENTATION/FOCUS) geïmplementeerd; notification-
  floors (CRITICAL-only / HIGH+) via `notification_floor()`;
  most-restrictive-wint met les-floor (3.6). GUI-visuals
  PENDING-USER (classroom_manual_acceptance TEST 3–4).
- **Component:** desktop/UI-chrome
- **Impact:** widgets/taskbar zichtbaar tijdens projector-presentatie.
- **Aanpak:** "Presentatie-modus" die chrome/widgets minimaliseert.
- **Risks:** medium — chrome-verberging is invasief.
- **Validatie:** presentatie-mode → alleen content zichtbaar.

### F-12 · Touch-target consistency onbekend (A-02) — ✅ NOT-APPLICABLE (Increment 5.0)
- **Status:** compact-desktop-design (18–26px targets) is mouse-appropriate;
  geen touch-digitizer op Book4 Edge; touch-context niet van toepassing.
  Zie `increment_5_0/TOUCH_ACCESSIBILITY_REVIEW.md`.
- **Component:** apps CTkinter widgets
- **Impact:** sub-44px targets; touch-UX inconsistent.
- **Aanpak:** shared min-target token; per-app audit.
- **Risks:** layout-shifts.
- **Validatie:** target-size meting per widget.

### F-13 · Screen-reader platform-limited (A-03) — 📋 OPEN platform-limited (Increment 5.0)
- **Status:** Tkinter/CTkinter canvasItems hebben geen UIA-tree → platform-
  beperking, geen app-defect. Kleine app-level wins (icon-button accessible
  names) geïdentificeerd; NVDA-test vereist voor claim. Geen framework-
  migratie. Zie `increment_5_0/SCREEN_READER_ACCESSIBILITY_REVIEW.md`.
- **Increment 5.3:** app-level naming laag geleverd — `ui/a11y.py`
  (accessible_name-metadata + hover-tooltips), 12 icon-only controls
  gelabeld over 9 files, 9 nl+en locale keys, tests 8/8. **F-13 blijft
  OPEN platform-limited** — geen UIA/screen-reader claim. Resterend:
  ~20 protected-WIP icon buttons (post-WIP pass). Zie `increment_5_3/`.
- **Component:** Tkinter/CTkinter platform
- **Impact:** limited a11y-tree; geen screen-reader-first.
- **Aanpak:** document limitation; eventual pywebview-migration per
  app zou a11y-boost geven (toekomst).
- **Risks:** platform constraint — geen/simple fix.
- **Validatie:** NVDA-test (toekomst).

---

## P3 — minor polish / optional

| ID | Bevinding | Component |
|---|---|---|
| F-14 | Start Menu entrance ~48ms vs 190ms norm (M-04) — ✅ RESOLVED Increment 1.0 (speed-derived step_ms, defaults) | ui/start_menu.py |
| F-15 | "Classroom Mode" expectation gap (C-02) | apps/classroom_mode.py |
| F-16 | fullscreen_start op prep-apps heavy (C-04) | registry flags |
| F-17 | FAINT contrast ~4:1 check (A-04) | design tokens |
| F-18 | Geen "minimal motion" intermediate (A-05) | config |
| F-19 | Spacing/radii magic numbers floating (V-08) | apps |
| F-20 | Menu's per-app geen shared skin (V-07) | apps |
| F-21 | pywebview vs glass chrome contrast (V-06) | whiteboard |
| F-22 | recent_apps save_config per launch (arch#9) | app_registry |
| F-23 | config-read per animatie — **VERWORPEN**: load_config warm-cached 0.65ms | — |
| F-24 | Tween-step counts variëren (10/12/8/6) — by-design via _steps() | motion |

---

## Samenvatting per fase

| Fase | P0 | P1 | P2 | P3 |
|---|---:|---:|---:|---:|
| A Architecture | 0 | 1 | 4 | 4 |
| B Performance | 0 | 1 | 1 | 0 |
| C Motion | 0 | 2 | 2 | 2 |
| D Visual | 0 | 0 | 4 | 4 |
| E Classroom | 0 | 0 | 2 | 4 |
| F Accessibility | 0 | 1 | 2 | 2 |
| **Totaal** | **0** | **5** | **15** | **16** |

## Top-5 prioriteit (aanbevolen eerste increments)

1. **F-01** reduced-motion unificatie — accessibility + consistency, klein
   surface, hoge impact.
2. **F-05** hardcoded-color migratie (start met marwana_chat) —
  Largest drift, mechanisch.
3. **F-02** motion-adoptie per app —Consistency + reduced-motion dekking.
4. **F-09** model_catalog register_window — klein, foreign-window fix.
5. **F-11** presentation-focus mode — classroom UX differentiator.

- **Increment 5.8:** reassessment — alle open findings
  geverifieerd tegen current code; **56/56 tests fresh-green**;
  `tutorial.guide.*` locale gap = **RESOLVED** (7/7 nl+en);
  roadmap + dependency-classificatie in `increment_5_8/`.
  Volgende advance: 5.9 Small-Wins Consistency Pack (F-22,
  F-18, locale-parity test, F-17) — alle independent van HW-03.

- **Increment 5.9:** Small-Wins Pack geïmplementeerd — F-22
  save_config skip-if-unchanged; F-18 "minimal" motion tier
  (60ms); locale-parity test ving **59 echte ontbrekende keys**
  → nl+en vertaald; F-17 FAINT→FAINT_TEXT (≥4.5:1). 117 tests
  groen. Zie `increment_5_9/`.

- **Increment 5.10:** F-16 geauditeerd — **geen defect**:
  `_lazy()` defert alle 29 app-imports tot launch; desktop
  initialiseert geen apps; `fullscreen_start` is one-shot UX-vlag.
  Geherclassificeerd **ACCEPTED-PRODUCT-DECISION** (welke apps
  fullscreen? = productcall). 0 productcode-wijzigingen,
  6/6 + 35/35 tests groen. Zie `increment_5_10/`.

- **Increment 5.11:** F-20/V-07 — echte scope = 1 skinbare
  CTk-menu (`chat_window._conv_menu` accent-pills →
  `menu_item()`). Nieuw `ui/menu_skin.py` contract; native
  tk.Menu's = platform-limited. 10/10 + regressies groen;
  `connected_window.py` grab_set-drift gedocumenteerd als
  deferred user-WIP. Zie `increment_5_11/`.

## Bevestigde defects vs hypotheses

- **Bevestigd (code):** F-01, F-02 (deels), F-04, F-05, F-06, F-09,
  F-14, F-22.
- **Geciteerd (eerdere fase):** F-03 (startup), F-10 (whiteboard RAM).
- **Hypothese/te-verifiëren:** F-07/F-08 (per-app variatie detailed),
  F-12 (target sizes), F-13 (SR-support), F-11 (chrome-minimalisatie
  haalbaarheid), app-eigen animatie-bypass (M-06 detailed).
- **Esthetisch (niet beoordeeld):** geen visual-approval claims.
