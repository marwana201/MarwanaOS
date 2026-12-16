# VLOEIENDHEID INCREMENT 2.0 — SHARED COMPONENT SPEC (F-07)

Onderzoek concludeerde dat de component-laag **al bestaat** in
`ui/design.py` — F-07 is daarom een contract-documentatie + gerichte
adoptie, geen nieuwe framework-laag.

---

## Bestaande shared componenten (normatief contract)

| Component | Contract | Status |
|---|---|---|
| `card()` | PANEL surface, radius 12, hairline BORDER | ✅ bestad |
| `panel()` | BG_ALT flat surface, radius 12 | ✅ |
| `section_label()` | micro-bold uppercase MUTED | ✅ |
| `icon_badge()` | accent_soft() tile + ACCENT glyph | ✅ accent-live |
| `empty_state()` | icon + title + hint, centered | ✅ |
| `status_badge()` | pill; kinds neutral/accent/success/warning/danger; soft+text token paren | ✅ accent-live |
| `list_row()` | selectable row, hover/selection, badge, context-menu | ✅ |
| `style_button`/`primary`/`menu_button`/`icon_button` | button presets incl. hover tokens | ✅ |
| `style_segmented`/`style_entry`/`style_scroll` | normalized controls | ✅ |
| `animated_hover()` | color tween, motion-aware (Increment 1) | ✅ |

## Ontbrekende state-componenten — beoordeling

| Kandidaat | Apps met eigen empty/loading/error UI? | Besluit |
|---|---|---|
| `empty_state` | **bestaat al** — adopters variëren | documenteer als standaard |
| `loading_state` | per-app spinners/zachte loaders | **NIET toegevoegd** — geen gedeeld patroon om te unify; apps hebben diverso loading-gedrag (chat streaming, whiteboard canvas) |
| `error_state` | per-app inline errors | **NIET toegevoegd** — errors zijn context-specifiek (form validation, connection status) |
| Dialog foundation | apps gebruiken `animate_popup` (Increment 1) + eigen layout | **gedeeltelijk gedekt** — modal-contract is Increment-3-kandidaat (F-07-rest) |
| Menu foundation | CTkOptionMenu per app | **NIET toegevoegd** — menu's zijn app-specifiek |

**Conclussie F-07:** de shared component-laag is **volwassener dan
de audit veronderstelde**. De echte gap was geen ontbrekende
componenten maar **accent-noncompliance in bestaande factories** —
die is nu gefixt (icon_badge/status_badge/style_button resolven
accent_soft() live). Geen nieuwe componenten zonder multi-app
behoefte (spec §6).

## pywebview-contract

Whiteboard/Connected.web-inhoud heeft eigen rendering — CTk-
componenten zijn niet applicable. Design-contract (tokens,
accents) is gedefinieerd als **equivalenten** in hun CSS/theming,
niet gedeelde code — expliciete technology-grens, geen
voortaan-premisse.
