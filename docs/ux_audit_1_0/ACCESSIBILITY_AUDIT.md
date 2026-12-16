# VLOEIENDHEID 1.0 — REDUCED MOTION & ACCESSIBILITY AUDIT

Audit-only. Verifieert reduced-motion propagatie, focus/keyboard,
contrast/DPI, touch targets. Geen code-wijzigingen.

---

## 1. Reduced-motion architectuur

**Config-bronnen (TWO, niet synced):**
```python
"motion": {"enabled": True, "speed": "normal"},        # core/config.py:46
"boot":   {"enabled": True, "reduced_motion": False},  # core/config.py:47
```

**Consumers:**
| Component | Leest `motion.enabled` | Leest `boot.reduced_motion` |
|---|---|---|
| `ui/motion.py::motion_enabled()` | ✅ | ❌ |
| `ui/animation_engine.py` (via settings cb) | ✅ | ❌ |
| `ui/boot_controller.py` | ✅ | ✅ |
| `ui/quick_settings.py::_motion_enabled` | ✅ (eigen check) | ? |
| `apps/settings.py` | ✅ (schrijft motion) | ✅ (schrijft boot.reduced_motion) |

**Kritieke defect:** Settings toont **twee aparte toggles**:
- "Animations" → `motion.enabled`
- "Reduced motion" → `boot.reduced_motion`

Een user die **alleen** "Reduced motion" (boot) aanzet maar "Animations"
(motion) aanlaat, krijgt:
- ✅ reduced boot-animatie
- ❌ **volledige motion.py/animation_engine animaties** (dialogs,
  panels, window-tweens) — **NIET reduced**

En andersom: "Animations" uit maar "Reduced motion" uit → boot animeert
wel (motion.enabled check in boot_controller dekt dit — `animated =
motion.enabled AND NOT reduced_motion` — dus boot is veilig in
beide richtingen, maar **apps/panels zijn alleen gedekt door
motion.enabled**).

→ **P1 finding: reduced-motion is niet universeel.** Er zijn twee
onafhankelijke flags; de accessibility-relevante flag
(`boot.reduced_motion`) wordt door het merendeel van de animatie-
infrastructuur **genegeerd**.

## 2. Motion-speed Setting

- `motion.speed`: fast=120 / normal=190 / calm=300ms — **één scale**
  gedeeld door motion.py én animation_engine (SPEEDS identiek).
- "calm" is **geen** reduced-motion — alleen tragere animaties.
  Geen "off" speed-optie; reduced = `enabled=false` (snelle cut).
- **bevinding:** geen intermediäre "minimal motion" optie — binary
  aan/uit. P3.

## 3. Focus & keyboard navigatie

- `ui/focus.py::safe_focus/schedule_focus` — lifecycle-safe focus met
  TclError-guard + destruction-cancel — **goed patroon**, gedeeld.
- `register_window` installeert keyboard bindings: Alt-Left/Right
  snap, Alt-Up maximize, Alt-Shift-corners — **window-level keyboard
  nav aanwezig**.
- Focus-return via `_activate_window`.
- **Check (niet geverifieerd):** per-app keyboard-navigation depth
  (tab-order, focus-visible indicators) — CTkinter heeft limited
  default focus-rings; custom indicators per app.

## 4. Contrast & leesbaarheid

Token-palet (design.py):
- TEXT #EAF3F8 op BG #0A1018 — **zeer hoog contrast** (~15:1) ✅
- MUTED #8FA9BB op BG — ~7:1 ✅
- FAINT #5E7386 op BG — ~4:1 ⚠️ (grens voor kleine tekst)
- ACCENT (dynamic) op BG — afhankelijk van accent-keuze ⚠️
- WARNING #FFB454, SUCCESS #4CC38A, DANGER #FF6B6B — saturated,
  leesbaar op dark ✅

**bevinding:** Baseline-contrast is **goed** (licht op donker).
FAINT is de zwakste — gebruikt voor secondary text; controleer of
FAINT niet voor body-text wordt gebruikt (P3 check).

## 5. DPI scaling

- CustomTkinter `dpi_scaling` auto-detect; Windows per-monitor-V2
  awareness via manifest (aangenomen — niet geverifieerd).
- `_install_round_region` Win32-calls — DPI-aware.
- **Check:** apps met fixed pixel-sizes die op 150%/200% scaling
  breken — niet exhaustief geteld; CTkinter scaling dekt merendeel.

## 6. Touch targets

- Desktop is **laptop-primary** (Galaxy Book4 Edge heeft touch).
- CTkinter button heights ~30-36px default — **onder 44px WCAG**
  guideline; taskbar/panel targets larger.
- Whiteboard (web-canvas) — touch-native.
- **bevinding:** touch-target consistency is **onbekend per app** —
  geen shared min-target contract; CTkinter default is smallest.
  → P2 accessibility check.

## 7. Animatie-toegankelijkheid (beweging-triggered)

- Geen vestibular-triggerende animaties (geen parallax, geen
  zoom- sickness patterns) — motion is subtiel (slide/fade ±28px).
- `-alpha` fades + geometry slides — **geen** rapid flashing
  (WCAG 2.3.1-safe).
- Slide-afstanden klein (dy -28 tot +20px) — **niet** triggering.
- **bevinding:** motion-design is vestibular-safe; enige issue is
  **het niet-respecteren van reduced-motion** (P1).

## 8. Screen reader / semantics

- CustomTkinter/Tkinter heeft **beperkte** accessibility-tree
  exposure — screen-reader support is **weak by platform**.
- Geen ARIA-equivalent; widget-labels via text.
- **bevinding:** screen-reader accessibility is **platform-limited** —
  geen MarwanaOS-specifiek gap, maar honesty: OS is **not
  screen-reader-first**. → P2 (documented limitation, geen defect).

## 9. Findings (accessibility)

| ID | Ernst | Bevinding |
|---|---|---|
| A-01 | **P1** | Twee reduced-motion flags (`motion.enabled` vs `boot.reduced_motion`) niet synced; motion.py negeert boot-flag → reduced-motion niet universeel over apps/panels |
| A-02 | P2 | Geen shared min-touch-target contract; CTkinter defaults <44px |
| A-03 | P2 | Screen-reader support platform-limited (Tkinter) — geen MarwanaOS-specifieke mitigation |
| A-04 | P3 | FAINT #5E7386 ~4:1 contrast — check body-text usage |
| A-05 | P3 | Geen "minimal motion" intermediate option — binary on/off |
| A-06 | ✅ | Focus helpers lifecycle-safe; window-level keyboard nav (Alt-snap) aanwezig |
| A-07 | ✅ | Motion-design vestibular-safe (small slides/fades, geen flashing) |
| A-08 | ✅ | Baseline contrast licht-op-donker excellent (~15:1 body) |

## 10. Verificatie-limieten

- Geen screen-reader getest (geen NVDA/JAWS session).
- Geen 200% DPI scaling screenshot reviewed.
- Geen touch-target meting per widget (code-only).
- Geen contrast-ratio computed per component (tokens only).
