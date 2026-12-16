# VLOEIENDHEID 1.0 — FINAL AUDIT REPORT

System-wide UX & performance audit van MarwanaOS (beta.6 dev →
road to 1.0). Audit-only — **geen implementatie**, geen redesign.
Deliverable-package: `docs/ux_audit_1_0/` (9 documents).

---

## 1. Wat is geïnspecteerd

| Domein | Bron | Diepgang |
|---|---|---|
| App-inventaris | `core/app_registry.py` | volledig (23+2 apps) |
| Window lifecycle | `core/window_manager.py` (1190 regels) | function-level |
| Motion-systemen | `ui/motion.py`, `ui/animation_engine.py` | volledig |
| Design tokens | `ui/design.py`, `ui/glass.py` | token-level |
| Desktop-shell | `ui/desktop.py`, taskbar, panels | structure-level |
| Apps | 19 CTkToplevel + whiteboard pywebview + model_catalog | representatief + grep-tellingen |
| Classroom | teacher_workspace, teaching_library, lesson_planner, classroom_mode/timer, math_studio, whiteboard | function-level |
| Performance-infra | `core/perf_profile.py`, perf-docs F1–F3.5 | geciteerd + offline meting |
| Reduced-motion | config.py, motion.py, boot_controller, settings | flag-level |
| Cross-project | Connected (owner_*), Math Studio, Whiteboard, Display Guard, MARWANA AI/CHAT, Updater | contract-level |

## 2. Wat is daadwerkelijk gemeten

**Verse offline-metingen (deze audit):**
- Module-imports: ctk 0.41s, wm 0.035s, motion 0.010s, design 0.003s.
- `load_config()`: cold 2.8ms / **warm 0.65ms (cached)** — corrigeert
  eerdere "config-read per animatie"-bezorgdheid.
- `scale_wallpaper(1920×1080)`: **~120ms** per compose (cached
  compose → geen per-frame kost).

**Geciteerde eerdere metingen (same machine, niet herhaald):**
- Startup cold 11.6s · idle RAM ~327MB · idle CPU ~3.1%/core ·
  whiteboard ~613MB WS / ~398MB priv.

**NIET gemeten (eerlijk):** frame-intervals/P95/P99, scroll-latency,
panel open/close timing, multi-app workload, live desktop captures —
allemaal geblokkeerd door instance-churn/mutex (zie §5).

## 3. Meetcondities & limitations

- Machine: Snapdragon X Plus ARM64, 16GB, Win11 (test-machine).
- Python 3.13 .venv, source-run voor offline-metingen.
- Live-GUI-meting **onmogelijk** in audit-venster: user-tooling
  (`main.py` ×N + verify-scripts) churned instanties; single-instance
  mutex verhinderde controlled launch. Geen competing instances
  gespawned (spec).
- Geen image-input → **geen visuele/screenshot-beoordelingen**;
  alle visual-bevindingen zijn code-objectief.
- Math Studio + whiteboard web-assets + glass.py + owner_accounts
  zijn **user-WIP** — current state is moving target, geen
  recommendations daarop.

## 4. Bestaande sterke punten

- **Window Manager is echte single-source** — chrome/snap/taskbar/
  switcher voor alle CTkToplevel apps.
- **perf_profile adaptive budgets** — LIGHT/BALANCED/HIGH, geen
  per-app duplicatie.
- **Job Objects** — pywebview/uvicorn trees kill-on-close, geen
  orphan-processen.
- **Motion-systemen motion-aware** — `motion.enabled`+`speed`
  consistent over motion.py én animation_engine; `_steps()` schaalt
  via perf-budget; geometry-only helpers voor cheap windows-moves.
- **Design tokens breed geadopteerd** — 21 apps importeren
  ui.design; Floating-Glass palet navy/charcoal + restrained accent.
- **Ambient light baked in wallpaper** — nul extra compositing.
- **Teacher Workspace is echte classroom-hub** — today's-lesson
  deep-link, window-presets, shortcut-documentatie.
- **focus.py lifecycle-safe helpers** — gedeeld correct patroon.
- **AppRegistry lazy + recent_apps tracking** — goed launch-contract.

## 5. Bevestigde defects (code-objectief)

| # | Ernst | Defect |
|---|---|---|
| F-01 | **P1** | Twee reduced-motion flags (`motion.enabled` vs `boot.reduced_motion`) niet synced — reduced-motion niet universeel |
| F-02 | P1 | ~63% apps (12) omzeilt shared motion — eigen/geen animaties, reduced-motion-onbekend |
| F-04 | P2 | Tween-engines gedupliceerd (motion.py vs animation_engine.py) |
| F-05 | P2 | ~85 hardcoded hex literals (marwana_chat 46) — token-drift |
| F-06 | P2 | ACCENT_SOFT hardcoded blue — volgt accent-config niet |
| F-09 | P2 | model_catalog.py ongeregistreerd — foreign window |
| F-14 | P3 | Start Menu entrance ~48ms vs 190ms norm |
| F-22 | P3 | recent_apps save_config per launch (sync disk-write) |

## 6. Geciteerde bottlenecks (eerdere fases)

- **Startup 11.6s cold** — grootste bekende UX-kost.
- **Whiteboard ~613MB WS** — inherent WebView2; orphan-safe.
- **`scale_wallpaper` ~120ms/composes** — cold-compose lag bij
  personalization-wijzigingen (cached, geen structureel probleem).
- **Idle CPU 3.1%/core** — bounded contributors (1s widget-dispatch,
  15s clock, 2.5s watcher).
- **Soak-test onvolledig** — leak-bewijs open (code-caps verified).

## 7. Cross-application inconsistenties

- **Motion:** adoptie 37%; tween-engines gedupliceerd; Start Menu
  entrance-afwijking; app-eigen after-loops zonder motion-check.
- **Visual:** hardcoded colors; ACCENT_SOFT accent-noncompliant;
  geen shared dialog/state/menu-componenten; model_catalog foreign.
- **Window-types:** CTkToplevel (uniform) vs pywebview-whiteboard
  (native chrome) vs model_catalog (raw) — drie chrome-paden.
- **Reduced-motion:** twee flags, onvolledige dekking.
- **Classroom:** geen guided "Start les"-flow; geen presentation-
  focus mode; "Classroom Mode" expectation gap.

## 8. Priority recommendations (top-5)

1. **F-01** — reduced-motion unificatie (central config/motion fix).
2. **F-05** — hardcoded-color token-migratie (start marwana_chat).
3. **F-02** — motion-adoptie per app + reduced-motion dekking.
4. **F-09** — model_catalog register_window (trivial fix).
5. **F-11** — presentation-focus mode (classroom differentiator).

Volledige register met reproduction/evidence/root-cause/risks/
validation: `PRIORITIZED_FINDINGS.md` (0 P0 · 5 P1 · 15 P2 · 16 P3).

## 9. Dependencies & risks

- **F-01 fix:** config-migration moet user-prefs preserven; settings
  UI twee toggles consolidaten; boot_controller adapt.
- **F-05 fix:** visual regressions mogelijk — per-app screenshot-
  review vereist (user).
- **F-11 (presentation mode):** chrome-verberging invasief —
  designbeslissing + taskbar/widget-toggle contract nodig.
- **WIP-preservation:** math_studio, whiteboard-assets, glass.py,
  owner_accounts — recommendations accounting WIP-state.
- **Live-measurement debt:** frame/scroll/panel/multi-app metingen
  uit PENDING — implementatie-fase moet controlled environment
  met éne stable instance gebruiken.

## 10. Voorgestelde beta.6 implementatie-fases

| Fase | Scope | Findings |
|---|---|---|
| **β6.1 Motion & Accessibility** | reduced-motion unificatie; motion-adoptie per app; tween-engine consolidatie | F-01, F-02, F-04, F-14 |
| **β6.2 Visual Consistency** | hardcoded-color migratie; ACCENT_SOFT fix; shared dialog/state-componenten | F-05, F-06, F-07, F-08 |
| **β6.3 Window & Registry Hygiene** | model_catalog register; recent_apps debounce; fullscreen_start review | F-09, F-22, F-16 |
| **β6.4 Classroom UX** | presentation-focus mode; "Start les"-flow; Classroom Mode naming | F-11, C-01, C-02 |
| **β6.5 Performance Verification** | controlled-environment live-metingen (frames/scroll/panels/multi-app); soak-run | F-03, F-10 + measurement-debt |

Elke fase: focused tests + visual smoke (user) + frozen-exe validation
indien environment stabiel is.

## 11. Eerlijkheidsverklaring

- Geen fabricated scores — alle cijfers zijn gemeten of geciteerd.
- Geen visual-approval — geen image-input; visual-bevindingen
  code-objectief.
- Geen live-GUI claims — mutex-churn gerespecteerd, geen competing
  instances.
- WIP-areas (math_studio, whiteboard-assets, glass.py, owner_*)
  onaangeroerd.
- beta.5-artifacts en MORA onaangeroerd.
- De audit is **volledig read-only** — geen code-wijzigingen.

## 12. Stop-condition

Audit-package compleet (9/9 documents). **STOP** — geen
implementatie gestart. Bevindingen, prioritering en roadmap
gepresenteerd voor user-beslissing over β6-increments.
