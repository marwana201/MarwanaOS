# VLOEIENDHEID INCREMENT 2.0 — ACCENT SYSTEM SPEC

F-06 deliverable: consistente accent-propagatie. Vóór: `ACCENT_SOFT`
was hardcoded `#1B2A45` (altijd blauw) — accent-wijzigingen bleven
alleen in ACCENT zelf, niet in soft-surfaces.

---

## 1. Accent-bronnen

| Laag | Functie | Live? |
|---|---|---|
| Config | `personalization.accent_color` (default #568DD1) | persists |
| `core.config.accent_color()` | read per call | ✅ |
| `design.ACCENT`/`CYAN` | import-time snapshot | ❌ (restart) |
| `design.accent_soft()` | **live derivation** | ✅ per call |
| `design.accent_soft_hover()` | **live derivation** | ✅ per call |
| `design.ACCENT_SOFT` | import-time alias van accent_soft() | ❌ (restart) |
| `design.color("accent_subtle")` | live | ✅ per call |
| `COLORS["accent_subtle"]` | import-time snapshot | ❌ |

## 2. Afleiding

```
accent_soft()        = mix(BG_ALT #0D1520, accent, 0.20)
accent_soft_hover()  = mix(BG_ALT #0D1520, accent, 0.32)
```

Voor default accent #568DD1:
- `accent_soft()` → **#192E47** (legacy was #1B2A45 — zelfde
  donkere blue-tint familie, perceptueel equivalent)
- `accent_soft_hover()` → **#213C5E** (legacy hover #235066 —
  equivalent family)

Voor andere accentkleuren (rood #E05555, groen #4CC38A) produced de
mix corresponderende tint — **accent volgt nu consistent**.

## 3. Propagatie-dekking

| Oppervlak | Pad | Accent-aware? |
|---|---|---|
| Desktop widgets/taskbar | glass.py `GLASS_SELECTED = ACCENT_SOFT` (alias) + taskbar acrylic | ✅ via alias (restart) |
| Start Menu / panels | glass.popup_window → design tokens | ✅ |
| Quick Settings / NC / Overview | glass + design | ✅ |
| Apps (icon_badge, status_badge, style_button) | factories → accent_soft() live | ✅ new widgets |
| Apps met ACCENT_SOFT-import | calculator, lesson_assistant | ✅ via alias (restart) |
| accent_soft_hover() direct | calculator accent button | ✅ live |
| Ambient light | 72/28 accent-mix (Increment frozen) | ✅ apart pad |

## 4. Live-update gedrag

- **Nieuwe widgets** na accent-wijziging: factories +
  accent_soft()/color() resolven live → correcte tint.
- **Bestaande widgets**: CTk configure()-colors zijn sticky —
  consistent met bestaand ACCENT-gedrag (accent_color() docstring:
  "applies on next app start"). Geen stale-cache bug: caches zijn
  CTk-native, geen eigen cache-laag.
- **Config persistent**: ongewijzigd pad via personalization.

## 5. Leesbaarheid

Mix-ratio 0.20/0.32 over BG_ALT produceert altijd een donkere
tint (accent kan niet domineren) → tekst/accent-contrast op soft-
surfaces blijft gewaarborgd voor alle accentkeuzes. Geen opacity-
manipulatie op tekst — alleen surface-tints.

## 6. Uitzonderingen

- `COLORS["accent_hover"]` blijft de legacy `#6C9FDF`-conditional —
  accent-specifieke hover is complexer (afhankelijke van accent-
  luminance); documenteer als follow-up, niet in scope.
- `aurora_ambient` in COLORS is hardcoded #568DD1 — wallpaper-
  ambient pad is apart (Increment frozen), niet aangeraakt.
