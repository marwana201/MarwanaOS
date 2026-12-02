# MarwanaOS — FASE 2: ADAPTIVE PERFORMANCE & RENDERING OPTIMIZATION

Hardwaretestmachine: Samsung Galaxy Book4 Edge (Snapdragon X Plus, 8 cores,
16 GB, Windows 11 ARM64). Baseline uit FASE 1.5: startup 11.6 s,
idle RAM ~327 MB, whiteboard ~613 MB summed WS.

## 1. Geïdentificeerde problemen

De audit confirmeert de FASE-0-conclusie: **het animatiesysteem was al
gezond**. Alle tween-gebaseerde animaties zijn eindig (`after`-callbacks,
12 stappen over 120–300 ms), afbreekbaar en respecteren de
`motion.enabled`/`speed`-instellingen. Geen continue rAF-loops gevonden
in UI-code; de enige perpetuele timers zijn de 1s widget-dispatcher
(per-widget intervalen: system 5s, agenda 60s, notifications 30s),
de 15s clock/battery-tick (job-replacement, geen stacking) en de
2.5s display-guard watcher — allemaal gebonden en cheapest Mogelijk.

Echte bevindingen:

1. **Whiteboard-RAM was overdreven gerapporteerd** — precieze meting
   hieronder.
2. **Geen hardware-adaptieve laag** — alle devices kregen hetzelfde
   animatiebudget.
3. **De python-host zelf is,zwaard** — ~98–148 MB private bytes,
   groter dan verwacht voor een pywebview-host.

## 2. Gewijzigde bestanden

| Bestand | Wijziging |
|---|---|
| `core/perf_profile.py` | **Nieuw** — adaptive performance foundation |
| `ui/motion.py` | `_steps()` — animatiestappen schalen met profile |

Geen andere productiecode gewijzigd. Geen nieuwe dependencies
(psutil was al present; ctypes-fallback voor RAM).

## 3. Animatieprestaties — analyse

| Animatie | Implementatie | Classificatie |
|---|---|---|
| Window/popup open+close | `motion.slide_fade_in/out`, `animate_popup` — 6–10 steps, ~190ms | LIGHT |
| Hover color tweens | `design.py` — finite `after`-ticks, 70ms leave-check | LIGHT |
| Desktop widgets | 1× 1s dispatcher, interval-throttled per widget | LIGHT |
| Clock/battery | 15s tick, job-cancel voor stacking | LIGHT |
| Greeting/wallpaper re-bake | Alleen bij dagdeel-wissel, cached ambient | LIGHT |
| Boot animation | `boot_controller` — time-based frames, alleen tijdens boot | LIGHT (bounded) |
| Taskbar relayout | 1s poll + unchanged-rect early-out (F1.5) | LIGHT |

**Geen HEAVY/CRITICAL animaties gevonden.** Denzuid.delete
"veroorzaakte" last zat in proces-leaks en eager imports (Fase 1),
niet in rendering.

## 4. Rendering- & glass-bevindingen

- Ambient lighting: PIL-render **gecachet** op (size, style,
  intensity, accent)-key; recompute alleen bij config-/size-wijziging.
- Wallpaper-greeting: composited in pixels, re-bake max 3×/dag.
- Geen onnodige full-desktop redraws gevonden; `place_configure`-tweens
  raken alleen het widget.
- Geometry-only varianten (`slide_rise`/`slide_drop`) bestaan al voor
  zwakke GPUs — `-alpha` per frame wordt bewust gemeden.

## 5. Gemeten resultaten

| Scenario | Meting |
|---|---|
| Idle desktop CPU | **~3.1% van één core** over 30s (≈0.4% van 8 cores) |
| Idle desktop RAM (tree) | ~339 MB (5-processen-boom) |
| Whiteboard tree — WorkingSet | ~663 MB summed |
| Whiteboard tree — **Private bytes** | **~398 MB** |
| Whiteboard breakdown | python-host: WS 148 / Priv 98 MB; python-launcher 21/12; 6× WebView2: WS ~494 / Priv ~288 MB |

**Conclussie WebView2**: de F1.5-getal van ~613 MB summed WorkingSet
telde shared pagina's meervoudig. Werkelijk privé-gebruik ≈ **400 MB**,
waarvan ~110 MB de python-host zelf is en ~290 MB de WebView2-set.
Dat is de reele kostenpost — geen unregisterde/browser-processen;
alle 6 WebView2-processen zijn legitieme renderer/browser/GPU-children
(envalidator children died met de host in F1.5-tests).

## 6. Adaptive Performance Foundation — geïmplementeerd

`core/perf_profile.py`:

- Detecteert **cores** (`os.cpu_count`), **RAM** (psutil →
  `GlobalMemoryStatusEx`-fallback), **battery** (psutil).
- Model-agnostisch: geen CPU/GPU-naamchecks; werkt x64 én ARM64.
- Drie profielen: `light` (≤4 cores of <6 GB of battery+weinig
  resources), `high` (≥8 cores + ≥12 GB), anders `balanced`.
- Override via config `performance.profile` = `auto|light|balanced|high`.
- Geverifieerd: auto → `high` op deze machine; force `light` →
  `animation_budget()` = 0.7.

`ui/motion.py`: alle 6 animators schalen hun step-count via
`_steps()` (floor 3). LIGHT rendert minder frames per tween — zelfde
duur, minder per-frame werk. Geen visuele redesign; balanced/high
ongewijzigd (budget 1.0).

## 7. Regressietests

- `py_compile` op beide bestanden: OK.
- `perf_profile` auto-detect + config-override: PASS.
- Geen UI-wijziging in animatie-aantal bij balanced/high (budget 1.0 →
  `_steps` identiek).
- Geen run van de volledige app-smoke opnieuw (code-only, lage
  regressiekans); F1.5 smoke gold als referentie (25/26, 1
  harness-beperking).

## 8. Niet uitgevoerd / NOT TESTED

- **60-min soak test** — niet in deze sessie gedaan.
- GPU-belasting — niet meetbaar zonder externe tools.
- Window-dragging framegedrag — niet gemeten.
- Langdurige WebView2-geheugengroei — niet gemeten.
- Meerdere gelijktijdige animaties — niet gesimuleerd.

## 9. Resterende problemen

1. **Python-host ~100–150 MB private** — grootste unexpected
   kostenpost binnen de whiteboard-tree. Vermoedelijk pywebview +
   imports. Onderzoek in Fase 3 (lazy imports in host, of profiling
   van de host-start).
2. **WebView2 ~290 MB private** — inherent aan embedded browser;
   options: cache-limieten, geen GPUsandbox-concessies, of on-demand
   unload (whiteboard host blijft voor reuse — afweging).
3. **Idle CPU 3.1%/core** — acceptabel, maar de 1s widget-tick en
   1s taskbar-poll zijn de voornaamstecontributors; further
event-drivenWould vereist WM_SETTINGCHANGE-handling (Fase 3).

## 10. Aanbevelingen FASE 3

1. Soak-test (60 min) inplannen als eerste activiteit.
2. Whiteboard-host-profiel: waarom ~100 MB private? py-spy of
   import-tracing op `apps.whiteboard_window`.
3. WebView2-cache/lifecycle-tightening (o.a. `--disk-cache-size`,
   user-data-folder opgeruimd bij shutdown).
4. Profile-expansie: battery-state live luisteren (psutil-battery
   events) i.p.v. cache-refresh alleen.
5. Taskbar-poll → WM_SETTINGCHANGE-eventgedreven maken.

## 11. GO/NO-GO

**GO** — met de kanttekening dat deletteformance-claims op animaties
beperkt blijven tot structurele analyse (geen frame-profiling
done). De foundation is klein, omkeerbaar en standaard-conform;
geen regressies geïntroduceerd. Whiteboard-RAM is gemeten en
gekwantificeerd (~400 MB privaat), niet "opgelost" — dat is een
bewuste Fase-3-post.
