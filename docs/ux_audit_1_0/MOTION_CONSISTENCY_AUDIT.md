# VLOEIENDHEID 1.0 — MOTION & TRANSITION CONSISTENCY AUDIT

Audit-only. Inventaris van alle motion-systemen, hun adopters, en
consistentie-analyse. Geen code-wijzigingen.

---

## 1. De twee motion-systemen

### Systeem A — `ui/motion.py` (panel/toplevel helpers)

6 public helpers, allen na `motion_enabled()`-check, `speed`-map
(fast=120/normal=190/calm=300ms), `_steps()` scaling via
`perf_profile.animation_budget()`:

| Helper | Doel | Easing | Kanaal |
|---|---|---|---|
| `fade_in` | toplevel fade-in | linear | `-alpha` |
| `slide_fade_in` | fade + vertical slide | ease-out cubic | alpha+geometry |
| `slide_fade_out` | fade-out + drop, exact-once callback | smoothstep | alpha+geometry |
| `slide_rise` | geometry-only rise | ease-out cubic | geometry only |
| `slide_drop` | geometry-only drop | ease-in quadratic | geometry only |
| `animate_popup` | standard dialog entrance (dy=-14) | via slide_fade_in | alpha+geometry |
| `slide_widget` | numeric place/pack animate | ease-out cubic | place option |

Design-notitie (code-comment): `slide_rise/drop` zijn **bewust
geometry-only** — "`-alpha` per frame forces expensive layered-window
updates". Dit is een bewuste perf-keuze, geen inconsistentie.

### Systeem B — `ui/animation_engine.py` (window tween engine)

`AnimationEngine(owner, settings)` — per-venster instance in
`register_window`:
- `run(key, update, complete, steps=12)` — cosine-ease
  `(1-cos(pi·t))/2`, key-cancellable, `settings()` per run;
- `slide(key, widget, y0, y1)` — place-y tween;
- `SPEEDS` = zelfde map (fast 120/normal 190/calm 300) — **consistent**;
- `shutdown()` cancelt alle jobs.

**Overlap:** motion.py en animation_engine.py implementeren
onafhankelijke tween-logica met **andere easing** (cubic/smoothstep/
quadratic vs cosine) en **andere API** (widget-helpers vs key-callbacks).
Beide respecteren `motion.enabled`+`speed`. → Gedupliceerde
primitieven, coherent contract, geen gedeelde easing-library.

### Systeem C — app-eigen animaties (bypass)

Apps met eigen `after`-loops of hover-animaties die motion.py NIET
gebruiken. Inventaris per app (uit grep):

| App | motion.py-adoptie | Opmerking |
|---|---|---|
| calendar | 1 call | minimaal |
| marwana_ai | 2 calls | panel animaties |
| marwana_chat | 5 calls | dialogs/popups |
| math_studio | 4 calls | windows/panels |
| settings | 5 calls | panels |
| teacher_workspace | 1 call | open-anim |
| teaching_library | 1 call | open-anim |
| **overige ~12 apps** | **0** | calculator, notes, terminal, file_manager, task_manager, system_monitor, display_guard, classroom_mode, classroom_timer, lesson_planner, math_toolbox, ahk_center, model_catalog |

**bevinding:** Motion-adoptie is **~37%** van de apps. De niet-adopters
hebben óf geen animaties (calculator, terminal — appropriate) óf
**eigen animatie-paden** die de shared contract omzeilen. Dit is de
primair inconsistentie-risico: een app die zelf `after`-tweens
schrijft zonder `motion_enabled()`-check respecteert reduced-motion
**niet**.

## 2. Desktop-surface animaties (buiten apps)

| Oppervlak | Implementatie | Motion-aware? |
|---|---|---|
| Start Menu open | `slide_rise` (motion.py) | ✅ |
| Start Menu close | `slide_drop` (motion.py) | ✅ |
| Quick Settings | `_motion_enabled()` eigen check (quick_settings.py:25) | ✅ (schrijft waarschijnlijk zelfde config) |
| Notification Center | via desktop/NotificationCenter | check per_OPEN |
| Window Overview | window_overview.py | check |
| Command Palette | command_palette.py | check |
| Hover feedback | `animated_hover` in design.py (start_menu import) | design-level |
| Boot animation | boot_controller: `motion.enabled` AND NOT `boot.reduced_motion` | ✅ (twee flags) |

**Geverifieerd:** start_menu gebruikt shared helpers; quick_settings
heeft eigen motion-check (consistente config-bron, maar duplicate
logic); boot respecteert **beide** flags.

## 3. Reduced-motion dekking

| Pad | respecteert `motion.enabled`? | respecteert `boot.reduced_motion`? |
|---|---|---|
| motion.py helpers | ✅ | ❌ |
| animation_engine | ✅ (via settings callback) | ❌ |
| boot_controller | ✅ + ✅ | ✅ |
| quick_settings tile | ✅ (eigen check) | ? |
| app-eigen animaties | **onbekend per app** | ? |

**Kritieke bevinding:** `boot.reduced_motion` is een **aparte flag**
die door motion.py/animation_engine **niet** wordt gelezen. Settings
(Apps → Settings) toont **twee aparte toggles**: "Animations"
(motion.enabled) en "Reduced motion" (boot.reduced_motion). Een user
die reduced-motion aanzet in boot-instellingen maar Animations aanlaat
in motion-instellingen krijgt **animaties die niet reduced zijn** —
behalve bij boot. → **P1 accessibility/consistency finding**.

## 4. Easing-consistency matrix

| Interactie | Te }}>{ System | Easing | Duration |
|---|---|---|---|---|
| Panel open (dialogs) | motion.animate_popup | ease-out cubic | ~190ms |
| Start Menu open | slide_rise | ease-out cubic | ~190ms (3 steps ×16ms = ~48ms — **afwijkend!**) |
| Start Menu close | slide_drop | ease-in quad | ~190ms |
| Window tween | animation_engine | cosine | speed-map |
| Fade-in | fade_in | linear | speed-map |

**Afwijking:** Start Menu gebruikt `slide_rise(steps=3, step_ms=16)`
= ~48ms — significant korter dan de 190ms norm. Klein maar Merkbaar
inconsistentie in entrance-feel.

## 5. Cancellation & cleanup

- motion.py: `winfo_exists()` guards per tick — widget-death stopt
  animatie; geen expliciete cancel API (na destructie naturally stops).
- animation_engine: `cancel(key)` + `shutdown()` — key-based, clean.
- slide_fade_out: `fired` dict ensures **exactly-once** on_done —
  good defensive pattern.
- App-eigen animaties: per-app — geen shared cancel contract.

## 6. Durations consistent?

- Shared speed-map: 120/190/300ms — **consistent** over beide systems.
- Steps variëren (10, 12, 8, 6) maar `_steps()` schaalt via perf
  budget — intended.
- Uitzondering: start_menu 3×16ms (~48ms) — te kort voor norm.
- Uitzondering: `animate_popup` default dy=-14, steps=8 — consistent
  met dialog-norm.

## 7. Findings (motion-gerelateerd)

| ID | Ernst | Bevinding |
|---|---|---|
| M-01 | **P1** | `boot.reduced_motion` en `motion.enabled` zijn gescheiden flags; motion.py negeert boot-flag → reduced-motion niet universeel |
| M-02 | P2 | ~63% van apps omzeilt shared motion (0 motion.py calls) — eigen/geen animaties |
| M-03 | P2 | Tween-engines gedupliceerd (motion.py vs animation_engine.py) — ander easing, geen gedeelde primitive |
| M-04 | P3 | Start Menu entrance ~48ms vs 190ms norm — inconsistent feel |
| M-05 | P3 | Geen shared modal/dialog-motion contract — per-app varianten |
| M-06 | P2 | App-eigen `after`-animaties zonder motion_enabled-check → reduced-motion bypass (per-app te verifiëren) |

## 8. Praktisch shared motion contract (voorstel, geen implementatie)

1. **Eén reduced-motion bron** — `motion.enabled` als single source;
   `boot.reduced_motion` mergen of deprecaten (migration).
2. **Eén tween-primitive** — animation_engine.run als generic engine;
   motion.py helpers herimplementeren als thin wrappers eromheen
   (of omgekeerd) — één easing-set.
3. **Adoptie-inventory** — per app: of shared helpers gebruiken, of
   explicit "no animation" documenteren.
4. **Dialog contract** — `animate_popup` als standard voor alle
   CTkToplevel dialogs; window_manager Regents voor app-windows.
5. **Cancel contract** — key-based cancel beschikbaar voor elke
   shared animation; widget-death altjd safe-stop.

## 9. Wat NIET is bevonden

- Geen continue rAF-loops (bevestigd).
- Geen animation-stacking of runaway callbacks (bounded after-chains).
- Geen evidence dat animaties essentials vertragen — alle helpers
  fire-and-forget met on_done.
