# VLOEIENDHEID INCREMENT 1.0 — IMPLEMENTATION PLAN

Scope: F-01 (reduced-motion authority), F-02 (shared motion adoption),
F-04 (tween-engine duplication), F-14 (Start Menu entrance timing).
Audit-bron: `docs/ux_audit_1_0/PRIORITIZED_FINDINGS.md`.

---

## Bevindingen zoals teruggevonden in de audit

| ID | Ernst | Bevinding (uit register) |
|---|---|---|
| F-01 | P1 | Twee reduced-motion flags (`motion.enabled` vs `boot.reduced_motion`) niet synced; `motion.py` negeert boot-flag |
| F-02 | P1 | ~63% apps (12) omzeilt shared motion — eigen/geen animaties |
| F-04 | P2 | Tween-engines gedupliceerd (motion.py vs animation_engine.py) — ander easing, geen gedeelde primitive |
| F-14 | P3 | Start Menu entrance ~48ms vs 190ms norm |

## Geverifieerde actuele staat (pre-implementatie)

**Config:** `motion.enabled`+`motion.speed` (canoniek candidato) en
`boot.enabled`+`boot.reduced_motion` (legacy). Writers: settings.py
(2×), quick_settings.py (1×). Readers: motion.py, animation_engine
(callback), window_manager (callback + directe read), main.py
(callback + directe read), design.py, desktop.py, boot_controller,
quick_settings.

**Motion-inventaris (secundaire verificatie, correctie op audit):**
De audit telde "apps met 0 motion.py-calls" — maar de echte vraag is
of apps **animatie-code** hebben die de preference omzeilt. Secundaire
grep toonde: alle `.after()`-calls in niet-adopter apps zijn
**polling/data-refresh** (terminal 60ms, system_monitor 1s,
task_manager 5s, display_guard monitor-loops) of **one-shot
positioning** (classroom_mode delayed snap) — **geen animaties**.
Window-level fade-in/out is gecentraliseerd in `window_manager` +
`AnimationEngine` voor élke registered window. Conclusion: F-02 is
vooral een **documentatie + verificatie**-finding; mass-migratie
zou animaties *toevoegen* die spec §4 expliciet verbiedt.

## Ontwerpbeslissingen

### D1 — Canonieke authority: `motion.enabled`
`motion.enabled`+`motion.speed` remains the canonical section.
`boot.reduced_motion` becomes a **legacy alias** folded in at
`_merge_config` time: effective = `enabled AND NOT reduced_motion`.
Dit is de kleinste complete correctie: élke bestaande reader van
`motion.enabled` (7+ call-sites) wordt automatisch compliant zonder
per-site wijziging; de raw flag blijft bewaard zodat een
on-related save de preference niet silent reset.

### D2 — Migratie deterministic
- alleen `boot.reduced_motion=True` → effective disabled
- conflict (enabled=T, reduced=T) → **reduced wint** (fail-safe naar
  accessibility)
- invalid values → factory defaults (enabled=T, speed=normal,
  reduced=F)
- writes convergeren: settings/quick_settings clearen de legacy
  flag bij elke motion-write; boot-save preserveert de waarde

### D3 — F-04: timing table dedup, easing blijft per-helper
`AnimationEngine.SPEEDS` was een identieke kopie van `motion._SPEEDS`.
Fix: `SPEEDS` public in motion.py, engine importeert die. De
**easing-curves** (cosine vs cubic/smoothstep) blijven per-helper —
dat is een bewust design-verschil (window-tween vs panel-slide),
geen duplicatie van authority. Gedocumenteerd in REDUCED_MOTION_SPEC.

### D4 — F-14: speed-derived step timing
`slide_rise`/`slide_drop` hadden hardcoded `step_ms` (20/22) die de
speed-preference negeerden; start_menu overridde met steps=3,
step_ms=16 (~48ms). Fix: `step_ms=None` default →
`max(12, _duration()//steps)` (consistente afleiding als andere
helpers); start_menu gebruikt defaults → ~190ms @normal, en
respects fast/calm.

## Gewijzigde files

| File | Wijziging |
|---|---|
| `core/config.py` | `_merge_config`: motion/boot normalisatie + legacy fold |
| `ui/motion.py` | `SPEEDS` public, `motion_speed()`, `transition_ms()`, slide_rise/drop speed-derived step_ms |
| `ui/animation_engine.py` | `SPEEDS` import uit ui.motion (dedup) |
| `apps/settings.py` | save_motion cleart legacy flag; reduced_motion-toggle verwijderd; save_boot_options preserveert legacy |
| `ui/quick_settings.py` | `_set_motion_enabled` cleart legacy flag |
| `ui/boot_controller.py` | `motion_enabled()` als authority |
| `ui/start_menu.py` | slide_rise/drop defaults (F-14) |
| `tools/test_motion_unification.py` | NEW — 13 tests |

## Bewaarde contracten

- `AppRegistry.launch`, `register_window`, `open_x(app)` — ongewijzigd
- `motion.enabled`/`speed` config-sleutels — canoniek, ongewijzigd
- `boot.enabled` — apart legitime pref (boot-video on/off)
- `boot.reduced_motion` — blijft in config-file als legacy alias
- Alle motion helpers' signaturen — backwards compatible
  (step_ms default changed 20/22→None maar afleiding is equivalent
  bij normal speed: 190//5=38 vs oude 20/22... let op: oude defaults
  waren 20/22ms fixed → ~100-110ms totals; nieuwe afleiding geeft
  ~190ms. Dit is de F-14 bewuste wijziging — consistent met de
  190ms norm. Gedocumenteerd.)

## Wat NIET is gedaan (scope)

- Geen animaties toegevoegd aan apps die er geen hebben (spec §4)
- Geen tween-engine rewrite (F-04 was timing-table dedup, niet
  engine-vervanging)
- Geen redesign van Settings/Quick Settings layout
- Geen WIP-areas aangeraakt (math_studio, whiteboard, glass.py
  popup-ownership, owner_*)
