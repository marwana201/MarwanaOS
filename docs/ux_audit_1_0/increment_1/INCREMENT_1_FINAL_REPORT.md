# VLOEIENDHEID INCREMENT 1.0 — FINAL REPORT

Motion & Accessibility Unification. Implementatie van audit-findings
F-01, F-02, F-04, F-14. Road to MarwanaOS 1.0.0 (geen beta.6).

---

## 1. Wat is geïmplementeerd

### F-01 — One reduced-motion authority ✅

**Kern:** `motion.enabled` is nu de canonieke preference voor **alle**
interface-motion. `boot.reduced_motion` is een legacy alias die bij
`_merge_config` deterministic opgevouwen wordt:

```
effective = motion.enabled AND NOT boot.reduced_motion
```

**Waarom deze aanpak:** élke bestaande reader (7+ call-sites:
motion.py, animation_engine-callback, window_manager ×2, main.py ×2,
design.py, desktop.py, boot_controller, quick_settings) leest
`motion.enabled` — merge-normalisatie maakt ze **automatisch**
compliant zonder per-site edits. De kleinste complete correctie.

**Migratie (alle cases getest):**
- alleen legacy flag → disabled ✓
- conflict → reduced wint (fail-safe) ✓
- invalid values → defaults ✓
- unrelated save → preference preserved ✓
- write-convergentie → legacy flag opgeruimd ✓

**Settings UI:** "Interface-animaties" toggle is nu de **enige**
motion-preference; de "Boot-beweging verminderen" toggle is
verwijderd. Boot-sectie preserveert de legacy waarde bij
on-related toggles (geen silent reset).

### F-02 — Shared motion adoption ✅ (als verificatie, geen mass-migratie)

Secundaire verificatie toonde dat de audit-telling "12 apps omzeilen"
in werkelijkheid **apps zonder animatie** waren — `.after()`-calls
zijn polling/positioning, geen tweens. Er was **geen bypass-code**
om te fixen:

- Window fade-in/out: gecentraliseerd in `register_window` +
  `AnimationEngine` — élke app erft de shared contract.
- 8 apps + panels gebruiken shared helpers direct.
- notes/teaching_library/design-hover: motion-aware via
  `animated_hover`/`motion_off()`.
- ~15 apps: **geen animatie** — spec §4 verbiedt animaties
  toevoegen voor adoptie-targets.

Volledige per-app status: `APPLICATION_MOTION_INVENTORY.md`.

### F-04 — Tween-engine duplicatie ✅

`AnimationEngine.SPEEDS` was een identieke private kopie van
`motion._SPEEDS`. Nu: `SPEEDS` public in `ui.motion`, engine
importeert die (`test_engine_uses_shared_speed_table` verifieert
identity). Easing-curves blijven per-helper — bewust
interaction-specific design, geen authority-duplicatie.
Gedocumenteerd in REDUCED_MOTION_SPEC §5.

### F-14 — Start Menu entrance ✅

`slide_rise`/`slide_drop` hadden hardcoded `step_ms` (20/22) die de
speed-preference negeerden; start_menu overrolde met steps=3,
step_ms=16 (~48ms). Nu: `step_ms=None` default →
`max(12, _duration()//steps)` (~190ms @normal, consistent met de
norm); start_menu gebruikt defaults. Respecteert fast/calm.

## 2. Gewijzigde files

| File | Wijziging |
|---|---|
| `core/config.py` | `_merge_config` motion/boot normalisatie + legacy fold |
| `ui/motion.py` | SPEEDS public, motion_speed(), transition_ms(), step_ms-derivation |
| `ui/animation_engine.py` | SPEEDS uit ui.motion (dedup) |
| `apps/settings.py` | single toggle; legacy-aware writes |
| `ui/quick_settings.py` | legacy-clear bij write |
| `ui/boot_controller.py` | motion_enabled() authority |
| `ui/start_menu.py` | defaults (F-14) |
| `tools/test_motion_unification.py` | NEW 13 tests |
| `tools/verify_motion_gui.py` | NEW GUI-verificatie 8 checks |

## 3. Test-resultaten

- **Nieuw:** 13/13 unification tests + 8/8 GUI checks PASS
- **Regressie:** window_manager 16/16, desktop_layout 10/10,
  desktop4_i18n 4/4, desktop4_taskbar 34/34, boot_smoke OK
- **Pre-existing fail:** config_persistence corrupt-file test
  (1/11) — existed vóór increment, unrelated WIP, niet aangeraakt

## 4. Eerlijk open

- **Geen volledige desktop-run** — user-tooling actief
  (`_tmp_m61_gui.py`, uvicorn); standalone CTk-verificatie dekt
  dezelfde code-paden. Handmatige acceptatie-checks in
  GUI_VERIFICATION.md.
- **Whiteboard WebView2-canvas** animaties leven in web-pad —
  respecteren Tk-preference platform-grens (gedocumenteerden
  exception).
- **MarwanaCraft game-loop** is content-animation, geen UI-motion.
- **`settings.reduced_motion` i18n-key** is now unused (harmless,
  locales behouden voor compat).

## 5. Findings-register update

| ID | Vorige status | Nu |
|---|---|---|
| F-01 | open P1 | **RESOLVED** — canonical authority + migration |
| F-02 | open P1 | **RESOLVED** — verified: geen bypass-code; inventoried |
| F-04 | open P2 | **RESOLVED** — SPEEDS dedup; easing per-helper documented |
| F-14 | open P3 | **RESOLVED** — speed-derived timing, ~190ms norm |

## 6. Stop-condition

Increment 1.0 compleet. **STOP** — geen Increment 2 (Visual
Consistency) gestart. Report ter review.
