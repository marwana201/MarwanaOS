# VLOEIENDHEID 1.0 — PERFORMANCE BASELINE

Audit-only meting. **Eerlijkheidsverklaring:** live-GUI-meting was in
deze fase beperkt — de testmachine had continued instant-churn van
user-tooling (`main.py` source-runs + verify-scripts die instanties
spawnen/doden) en de single-instance mutex. Ik heb **geen** nieuwe
live-desktop-metingen geclaimd. Hieronder: (a) verse offline-metingen
van deze audit, (b) geciteerde metingen uit eerdere gefaseerde
performance-work (F1–F3.5), (c) code-gebaseerde Analyse van
warm-paths. Alle drie zijn gelabeld.

Machine-context (waar van toepassing): Samsung Galaxy Book4 Edge
Snapdragon X Plus ARM64, 16 GB, Windows 11. Python 3.13, .venv.

---

## A. Verse offline-metingen (deze audit, reproduceerbaar)

Gemeten op dev-machine (zelfde class hardware, source-run Python):

| Meting | Waarde | Methode |
|---|---|---|
| `import customtkinter` | **0.41 s** | perf_counter, cold-ish |
| `import core.config` | 0.002 s | idem |
| `load_config()` cold | **2.8 ms** | eerste call |
| `load_config()` warm | **0.65 ms** | subsequent — **config is cached** |
| `import ui.design` | 0.003 s | idem |
| `import ui.motion` | 0.010 s | idem |
| `import core.window_manager` | 0.035 s | idem |
| `scale_wallpaper(1920×1080, 'center')` | **~120–126 ms** | echte wallpaper.png, PIL |
| `scale_wallpaper` warm | ~119 ms | geen cache-hit — recompute elke call |

**Interpretatie:**
- Module-imports zijn verwaarloosbaar; `customtkinter` domineert
  startup-imports (0.41s — maarammed in frozen exe anders).
- `load_config()` is **warm-cached** (0.65ms) — de "config-read per
  animatie" uit architecture-audit is **geen warm-path probleem**;
  my earlier concern is hereby corrected (docs updated in findings).
- `scale_wallpaper` ~120ms is een **one-shot per compose** —
  `_compose_wallpaper` wordt gecachet (`_wallpaper_cache`), dus dit
  is geen per-frame kost. Maar: elke accent/language/wallpaper-wijziging
  triggerde hercompositie (~120ms + ambient render) — acceptabel,
  maar cold-compose is merkbaar als "settings feel"-lag.

## B. Geciteerde metingen uit eerdere fases (same machine)

Uit `docs/PERFORMANCE_VERIFICATION_PHASE_1_5.md`,
`PERFORMANCE_OPTIMIZATION_PHASE_2/3.md`,
`PERFORMANCE_PHASE_3_5_FINAL.md` — deze zijn **eerder gemeten**,
niet door mij herhaald:

| Meting | Waarde | Bron |
|---|---|---|
| Startup (cold) | **11.6 s** | Phase 1.5 baseline |
| Idle desktop RAM (tree) | **~327 MB** | Phase 1.5, 5 runs 326–327 |
| Idle desktop CPU | **~3.1% van één core** /30s | Phase 3.5 F2 |
| Whiteboard host+WebView2 | **~613 MB summed WS**, ~98–110 MB priv python-host, ~290 MB priv WebView2 | Phase 1.5/3 |
| Widget-dispatcher | 1s tick, per-widget intervals (sys 5s/agenda 60s/notif 30s) | Phase 2 |
| Clock/battery | 15s tick, job-replacement | Phase 2 |
| Display-guard watcher | 2.5s | Phase 2 |
| Soak test | **onvolledig** — grow-analyse open | Phase 3.5 |

**Wat deze cijfers NIET zijn:** geen P95-frame-metingen, geen
scroll-latency, geen multi-app-workload meting uit deze audit.

## C. Code-gebaseerde warm-path analyse (audit, geen live meting)

**Per-frame / per-tick costs (statisch):**
- `after`-tweens: 12 steps × 120–300ms = eindig, afbreekbaar — **geen
  continue rAF-loops** in UI-code (bevestigd Phase 2).
- `AnimationEngine.run`: cosine-ease, `settings()` callback per run
  (niet per tick) — bounded.
- Widget-dispatcher: 1s tick maar early-out per widget — cheapest path.
- Wallpaper: cached compose; invalidatie op config-change alleen.
- Ambient light: baked in wallpaper-pixels — **nul extra compositing
  per frame** (sterk ontwerp).
- pywebview-host: apart proces; UI-thread van tkinter niet belast
  door WebView2-rendering.

**Warm-path candidaten (statical, niet live-geverifieerd):**
1. `scale_wallpaper` ~120ms per compose — acceptable maar cold;
   tile-mode heeft eigen pad.
2. `register_window` → `_install_window_chrome` + region + bindings
   per window — one-shot per open, bounded.
3. `recent_apps` `save_config` per launch — sync JSON write;
   warm-cache maakt read cheap, write is disk-I/O ~ms — klein.
4. Marwana_chat 4307 regels / settings 2383 — grote modules;
   import-cost irrelevant (éénmalig), maar construction-cost per
   open niet gemeten.

## D. Meting-gaten (eerlijk)

| Gewenste meting | Status | Reden |
|---|---|---|
| Frame intervals / P95 / P99 | **NIET GEMETEN** | Geen live desktop; Tkinter presenteert geen frame-callbacks — zou custom instrumentation vereisen (toegestaan maar niet nodig voor audit-conclusie) |
| Scroll responsiveness | **NIET GEMETEN** | Zelfde — vereist live GUI |
| Panel open/close latency | **NIET GEMETEN** | Selfde |
| App cold/warm start | **Gedeeltelijk** — startup 11.6s uit Phase 1.5; per-app niet herhaald | Mutex-churn |
| Multi-app workload (3/5 apps) | **NIET GEMETEN** | Zou competing instances vereisen — spec verbiedt |
| CPU/RAM bij workload | **Gedeeltelijk** — idle + whiteboard uit eerdere fases | Geen live meting mogelijk |

**Conclussie:** De performance-baseline is **deels gemeten** (offline
module/render-tijden + geciteerde idle/startup-cijfers), **deels
code-gebaseerd** (warm-path analyse), en **eerlijk gelabeld** waar
live-meting ontbreekt. Geen verzonnen scores.

## E. Observed bottlenecks (prioriteit-kandidaten)

1. **Startup 11.6s cold** — grootste bekende UX-kost; frozen exe +
   lazy imports al geoptimaliseerd in eerdere fases; resterende
   breakdown niet in deze audit herhaald.
2. **Whiteboard ~613MB WS** — inherent WebView2; Job Objectsfix
   orphan; RAM is platform-cost, geen bug.
3. **`scale_wallpaper` ~120ms per compose** — cold-compose lag bij
   personalization-wijzigingen; canvas is cached dus geen structureel
   probleem.
4. **Geen RAM-leak bewijs** — Phase 3.5 soak onvolledig; code-caps
   verified (`_lesson_results` 50, `_lesson_rids` 200, `_pending` 2MB).
5. **Idle CPU 3.1%/core** —ycz; Largest contributors bounded.

## F. Recommended measurement plan (voor implementatie-fase)

Als Vloeiendheid 2.0 implementatie live-metingen nodig heeft:
- installeer `after`-callback instrumentation in `AnimationEngine.run`
  en widget-dispatcher (callback-interval stats, niet frame-presentation);
- meet panel open/close via `perf_counter` rond `open()`/`close()`;
- soak-run 60min met Private Bytes (niet WS) als leak-judge;
- multi-app workload: desktop + 3 apps + whiteboard, PS-sampling 30s.
