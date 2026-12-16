# VLOEIENDHEID INCREMENT 2.0 — VISUAL VERIFICATION

**Limitatie (eerlijk):** geen image-input — agent kan screenshots
niet visueel inspecteren. Verificatie is code-objectief +
widget-level + pixel-berekening. Geen aesthetic approval geclaimd.

---

## Wat is geverifieerd

### 1. accent_soft() afleiding (pixel-berekening)

| Accent | accent_soft() | Verwachting |
|---|---|---|
| #568DD1 (default) | **#192E47** | donder family ≈ legacy #1B2A45 |
| #E05555 (rood) | rode tint (rr>bb) | accent volgt |
| #4CC38A (groen) | andere tint ≠ rood | accent volgt |

Test: `test_custom_accent_changes_soft_color` + `test_default_
accent_soft_is_dark_blue_family` — **bevestigd**.

### 2. Widget-level GUI-verificatie

`tools/verify_motion_gui.py`-patroon hergebruikt niet nodig —
design factories zijn CTk-config calls; `test_design_tokens.py`
verifieert imports + factory existence + palette-bron-inspectie
(status_badge gebruikt SUCCESS_SOFT/WARNING_SOFT/accent_soft()).

### 3. Compile + import

Alle 8 gewijzigde files + test-file: `py_compile` OK;
`import apps.*` OK (geen circulaire imports, geen missing tokens).

### 4. Regret-tests

desktop_layout 10/10 · desktop4_taskbar 34/34 · desktop4_i18n 4/4 —
**groen** (design.py-token changes breken geen desktop-contracten).

## Wat NIET is geverifieerd (eerlijk)

- **Visuele screenshots** — geen image-input; user moet accent-
  wijziging + app-open zelf beoordelen.
- **Volledige desktop-run** — user-tooling actief
  (`_tmp_m61_gui.py`, uvicorn); geen competing instance.
- **Live accent-wijziging in situ** — code-pad geverifieerd
  (accent_soft() per call), maar CTk-widget sticky-kleur is
  platform-gedrag: bestaande widgets updaten niet zonder
  herconfiguratie — consistent met bestaand ACCENT-gedrag.

## Aanbevolen handmatige acceptatie (user)

1. Settings → Personalization → accent wijzigen (bv. naar rood)
   → herstart → controleer of soft-surfaces (icon_badges,
   accent buttons, status badges) de nieuwe tint volgen.
2. Open marwana_chat → error-status tekst is DANGER-rood
   (was #D99A9A zachtere tint — bewuste consistentie-keuze).
3. Settings → buttons met PANEL_ACTIVE hover → #28536F token
   (visueel identiek aan voorheen).
