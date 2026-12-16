# VLOEIENDHEID 1.0 — VISUAL CONSISTENCY AUDIT

Audit-only. Design-taal: **Elegant Floating Glass** — deep navy/charcoal,
restrained blue accents, glass surfaces, clear hierarchy. Geen
code-wijzigingen. Visuele self-inspectie van screenshots was **niet
beschikbaar** (geen image-input) — alle bevindingen zijn
code/objectief detecteerbaar, geen esthetische goedkeuring geclaimd.

---

## 1. Design-token infrastructuur (`ui/design.py`)

| Token-groep | Inhoud |
|---|---|
| Kleuren | BG_DEEPEST #070B12, BG #0A1018, BG_ALT #0D1520, PANEL #111B28, PANEL_HOVER #182636, PANEL_ACTIVE #1D3145, ELEVATED #1A2735, BORDER #20303F, BORDER_STRONG #2C4054, ACCENT_SOFT #1B2A45, TEXT #EAF3F8, MUTED #8FA9BB, FAINT #5E7386, SUCCESS #4CC38A, WARNING #FFB454, DANGER #FF6B6B, DANGER_SOFT #3A1E24 |
| Dynamisch | `CYAN`/`ACCENT` = `accent_color()` (live config accent) |
| Spacing | SPACING dict (scale) |
| Radii | RADII dict (corner radii) |
| Sizes | SIZES dict (component sizes) |
| Fonts | FONT_UI "Segoe UI", FONT_MONO "Cascadia Mono" |
| Elevatie | ELEVATION dict + GLASS_HIGHLIGHT #22334D |

**Adoptie:** 21 app-bestanden importeren ui.design; 11 gebruiken
ui.glass (floating glass panels). Token-systeem is breed aanwezig.

## 2. Objectief detecteerbare inconsistenties

### Hardcoded hex-kleuren (token-bypass)

| App | Aantal `"#RRGGBB"` literals | Ernst |
|---|---:|---|
| marwana_chat | **46** | hoog — chats is een hoofd-app |
| settings | 14 | médio |
| math_studio | 13 | médio |
| display_guard | 4 | laag |
| calculator | 3 | laag |
| marwana_ai | 2 | laag |
| classroom_timer | 2 | laag |
| terminal | 1 | laag |
| system_monitor | 1 | laag |
| notes | 1 | laag |
| lesson_planner | 1 | laag |
| **totaal** | **~85** | |

**Risico:** literals die DESIGN-tokens dupliceren (bv. eigen
`#111B28`-achtige panel-kleuren) drift bij token-wijzigingen;
literals die accent-hardcoderen (blauw) negeren accent-config.
Marwana_chat 46 literals is de uitschieter — biggest drift-risico.

### Venster-chrome consistentie

- `register_window` installeert custom chrome (titlebar, snap, round
  region) voor **alle** CTkToplevel-apps — consistent.
- `model_catalog.py` (raw Toplevel, geen register_window) — **geen
  chrome, geen taskbar-knop, geen snap** → visueel inconsistent
  "foreign" venster.
- pywebview-whiteboard: eigen window-chrome (WebView2 native) —
  **anders** dan CTkToplevel-glass, maar gerechtvaardigd
  (technisch pad verschilt); visueel contrast documenteren.

### Surface-typen in gebruik

- Desktop: wallpaper + baked ambient + floating widgets + acrylic
  taskbar HWND (Win32-layered).
- Panels: glass.py floating panels + CTkToplevel windows.
- Apps: CTkToplevel met design-tokens als basis.

**Hiërarchie-check (code-level):** wallpaper (deep) → widgets
(PANEL-glass) → windows (BG surface) → dialogs/popups (ELEVATED) →
taskbar (acrylic). Consistent met Floating-Glass-direction; geen
evidence van omgekeerde layering.

## 3. Component-consistentie (per categorie)

| Component | Gedeelde implementatie? | Opmerking |
|---|---|---|
| Buttons | design.py `primary`/`animated_hover` e.d. | deels shared; per-app custom buttons bestaan |
| Inputs | design entries + password_field.py (shared) | consistent pat |
| Cards/surfaces | PANEL/ELEVATED tokens + glass | consistent basis |
| Dialogs | CTkToplevel + animate_popup (7 apps) | **geen shared modal-contract** — per-app geometry/transient varianten |
| Status indicators | design SUCCESS/WARNING/DANGER | consistent tokens |
| Empty states | per-app | **geen shared empty-state component** — each app own |
| Loading states | per-app | idem |
| Error states | per-app | idem |
| Menus | CTkOptionMenu e.d. per app | geen shared menu-skin |
| Title bars | window_manager custom chrome | consistent (behalve model_catalog, pywebview) |
| Taskbar | single implementation | consistent |

**bevinding:** Component-vloer is tokens+glass; **plafond is per-app**
— dialogs, empty/loading/error states, menus hebben geen shared
componenten. Dit produceert subtiele maar reële "each app feels
slightly different" drift, vooral in dialogs en states.

## 4. Typography

- FONT_UI "Segoe UI" + FONT_MONO "Cascadia Mono" — shared.
- `font(size="body", weight, mono)` helper — adopters?
- design.SIZES scale aanwezig.
- **Check:** apps met eigen font-families/afwijkende sizes —
  niet exhaustief geteld; marwana_chat (grootste app) waarschijnlijk
  eigen typografie-keuzes.

## 5. Spacing & radii

- SPACING + RADII dicts in design.py — scale bestaat.
- **Check:** apps met magic-numbers (hardcoded padx=23 e.d.) —
  niet exhaustief geteld; gebruik van tokens is optioneel per app.

## 6. Kleuren-hiërarchie vs Floating Glass

- Accent dynamisch (`accent_color()`) — accent-wijzigingen propagate
  correct via token-laag.
- ACCENT_SOFT #1B2A45 is **hardcoded blue-tint** — accent-onafhankelijk;
  bij accent-wijziging naar bv. rood blijft soft-surface blauw —
  **subtiele inconsistentie** (soft-tint volgt accent niet).
- Ambient light 72/28 accent-mix — accent-consistent (2.4-frozen).

## 7. Bevindingen (visual-consistency)

| ID | Ernst | Bevinding |
|---|---|---|
| V-01 | P2 | ~85 hardcoded hex literals; marwana_chat 46 (grootste drift) |
| V-02 | P2 | ACCENT_SOFT hardcoded blue — volgt accent-config niet |
| V-03 | P2 | Geen shared dialog/modal-component — per-app varianten |
| V-04 | P2 | Geen shared empty/loading/error-state componenten |
| V-05 | P3 | model_catalog.py ongeregistreerd → foreign window-zicht |
| V-06 | P3 | pywebview-whiteboard native chrome vs glass-CTk — acceptabel maar documenteer |
| V-07 | P3 | Menu's per-app, geen shared skin |
| V-08 | P3 | Spacing/radii tokens optioneel — magic numbers Floating |

## 8. Wat NIET is bevonden

- Geen evidence van felle/neon-kleuren die Floating-Glass schenden —
  token-palet is navy/charcoal + restrained accent.
- Geen evidence van layout-chaos — apps zijn CTkToplevel op tokens.
- Geen esthetische goedkeuring geclaimd — visuele review vereist
  user-oordeel (geen image-input).

## 9. Authenticatie-status van bevindingen

Alle bevindingen zijn **code-objectief** (grep-tellingen, import-
adoptie, token-definities). Geen screenshot-gebaseerde claims.
Visuele "feel"-beoordelingen zijn uitdrukkelijk **niet** gemaakt.
