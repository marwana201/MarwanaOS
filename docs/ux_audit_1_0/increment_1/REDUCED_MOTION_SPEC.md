# VLOEIENDHEID INCREMENT 1.0 — REDUCED MOTION SPEC

Canonical specification van de unified motion preference na
Increment 1.0. Vervangt de informele twee-vlag-state.

---

## 1. Canonieke configuratie

```json
"motion": {"enabled": true, "speed": "normal"},
"boot":   {"enabled": true, "reduced_motion": false}
```

| Sleutel | Rol | Status |
|---|---|---|
| `motion.enabled` | **CANONICAL** — master switch voor alle nonessential interface motion (windows, panels, dialogs, hover, boot) | authoritative |
| `motion.speed` | Transition tempo: `fast`=120ms, `normal`=190ms, `calm`=300ms total duration | authoritative |
| `boot.enabled` | Boot-video/spiritus animatie on/off (orthogonal — boot is een media-sequentie, geen UI-motion) | authoritative |
| `boot.reduced_motion` | **LEGACY ALIAS** — invalideerin tot `motion.enabled`; bewaard in file voor deterministische migratie | deprecated, read-only |

## 2. Effectieve regel (merge-time)

`_merge_config` (core/config.py) berekent bij élke load:

```
effective_motion_enabled = motion.enabled AND NOT boot.reduced_motion
```

- `motion.enabled` in de **gemergde** config bevat reeds de
  effective waarde — élke reader die `load_config()["motion"]
  ["enabled"]` leest is automatisch compliant.
- `boot.reduced_motion` in de gemergde config bevat de
  **genormaliseerde raw** waarde (bool-afgedwongen, default False).

### Migratie-matrix (deterministisch)

| Op schijf | Effective `motion.enabled` |
|---|---|
| niets (defaults) | `True` |
| `motion.enabled=false` | `False` |
| `boot.reduced_motion=true` (en motion.enabled=true of afwezig) | `False` |
| `motion.enabled=true` + `boot.reduced_motion=true` (conflict) | `False` — reduced wint (fail-safe naar accessibility) |
| `motion.enabled="yes"` (invalid) | `True` (default) |
| `motion.speed="ludicrous"` (invalid) | `"normal"` |
| `boot.reduced_motion="maybe"` (invalid) | `False` (default) |

### Convergentie op write

- **Settings → Interface-animaties** toggle: schrijft
  `motion.{enabled,speed}` EN `boot.reduced_motion=false` →
  canonieke staat, legacy flag opgeruimd.
- **Quick Settings motion-tile**: zelfde convergentie.
- **Settings → Boot sectie**: preserveert bestaande
  `boot.reduced_motion`-waarde (schrijft hem terug) — een
  on-related boot-toggle kan de legacy preference **niet** resetten.
- **On-related save** (load→modify→save): effective waarde +
  raw flag beide bewaard → stabiel fixed-point, geen silent reset.

## 3. Gedeelde API (`ui/motion.py`)

| Functie | Contract |
|---|---|
| `motion_enabled() -> bool` | Master switch. `False` = geen nonessential movement; essential feedback (state changes, focus, selection, loading) blijft. |
| `motion_speed() -> str` | `"fast"|"normal"|"calm"` — genormaliseerd. |
| `transition_ms() -> int` | Totale transition duration: 120/190/300ms. |
| `SPEEDS` | Publieke timing-table `{fast:120, normal:190, calm:300}` — gedeeld met `AnimationEngine`. |
| `_steps(count)` | Past step-count aan via `perf_profile.animation_budget()` (LIGHT-profiel fewer steps). |

**Helpers** (allen motion-aware, `winfo_exists`-guarded, `after`-based,
cancellable by destruction): `fade_in`, `slide_fade_in`,
`slide_fade_out`, `slide_rise`, `slide_drop`, `animate_popup`,
`slide_widget`.

**`step_ms=None` contract:** slide_rise/slide_drop (en alle helpers
met `step_ms=None`) leiden de step-interval af van
`_duration()//steps` → respects de speed-preference. Hardcoded
step_ms is alleen voor specials.

## 4. Motion-disabled gedrag

Wanneer `motion_enabled()` `False` is:

- **Toplevel helpers** (`fade_in`, `slide_fade_*`, `slide_rise`,
  `slide_drop`, `animate_popup`, `slide_widget`): **onmiddelijke
  eindtoestand** — geen animatie, geen willekeurige delay.
  `slide_fade_out`/`slide_drop` vuren `on_done` exact-once direct.
- **`AnimationEngine.run`**: `update(1.0)` + `complete()` direct —
  geen tween.
- **`design.animated_hover`**: instant color swap (geen tween).
- **Window fade-in/out** (window_manager): alpha wordt direct 1.0;
  close-animatie overgeslagen.
- **Boot**: `boot.enabled AND motion_enabled()` → direct verify
  (geen awakening/momentum tween, geen audio-fade)... 
  *Let op:* `boot.enabled` blijft apart — user kan boot-video uit
  zetten zonder interface-motion te disabling. Motion-off disablet
  de boot-*animatie*-tweens maar niet de video zelf; `boot.enabled`
  is daarvoor de aparte switch.

**Behouden bij reduced motion:** state changes, focus indicators
(safe_focus), selection feedback, loading status, progress info,
clear open/close (instant i.p.v. animated). Geen arbitraire delays.

## 5. Easing-policy (F-04 resolutie)

| Component | Easing | Reden |
|---|---|---|
| `AnimationEngine` (window fade, generic tween) | cosine `(1-cos(πt))/2` | symmetric ease — calm window motion |
| `slide_fade_in`, `slide_rise`, `slide_widget` | ease-out cubic | entrances decelerate — natural settle |
| `slide_fade_out` | smoothstep | exits accelerate smoothly |
| `slide_drop` | ease-in quadratic | accelerating exit feels natural |
| `fade_in` | linear | alpha-only, easing onnodig |

**Besluit:** easing-curves blijven per-helper (bewust
interaction-specific); de **duplicatie** die F-04 trof was de
private `SPEEDS`-table + eigen duration-logica — die is nu
geünificeerd via `ui.motion.SPEEDS`/`transition_ms()`. Geen
easing-library abstraction nodig (YAGNI).

## 6. Consumer-dekking

| Consumer | Leest authority via | Status |
|---|---|---|
| ui/motion.py helpers | `motion_enabled()` intern | ✅ |
| ui/animation_engine.py | settings-callback → `load_config()["motion"]` (effective) | ✅ |
| core/window_manager.py | callback + direct read van `motion.enabled` (effective post-merge) | ✅ |
| main.py | idem | ✅ |
| ui/design.py animated_hover | `motion_enabled()` | ✅ |
| ui/desktop.py greeting | `motion_enabled()` | ✅ |
| ui/boot_controller.py | `motion_enabled()` (nieuw) | ✅ |
| ui/quick_settings.py | `motion.enabled` read/write + legacy clear | ✅ |
| apps/settings.py | `motion.*` write + legacy clear; boot-only toggle preserved | ✅ |
| Apps met motion.py-calls (8) | helpers → authority | ✅ |
| Apps zonder animatie (~15) | geen motion om te respecteren | ✅ (documented) |

## 7. Wat NIET is veranderd

- `motion.speed` semantics (fast/normal/calm = total duration)
- `_steps()` perf-budget scaling
- Helper-gedrag beyond step_ms-derivation (F-14)
- `boot.enabled` functionaliteit
- Geen nieuwe config-sleutels; geen verwijderde sleutels
