# VISUAL_QUALITY — Increment 3.4 Phase G

## Elegant Floating Glass — conformiteit

| Principe | Toepassing in `lesson_status` |
|---|---|
| Premium/calm | Één statusregel + optionele env-regel + max 3 subtiele knoppen; geen kaarten, geen gradients, geen glows. |
| Beperkte accent | ACCENT alleen voor "actief"-status en primaire CTA; DANGER alleen voor "gepauzeerd"; MUTED voor idle/unavailable. |
| Leesbaarheid | `font("body","bold")` status, `font("micro")` env/notitie; TEXT op PANEL, geen dark-on-dark. |
| Functionele hiërarchie | Status → context → acties; knoppen 26px `font("micro","bold")`, ondergeschikt aan content. |
| Spacing | `wf._pad()` glass surface; `pady=(6,0)` voor actie-rij, `pady=(2,0)` voor foutregel — ademruimte zonder Waste. |

## Interactie

- Knoppen via bestaande `primary()` factory → consistente hover/active,
  `corner_radius=8`, `style_button` presets; explicit colors alleen waar
  statuskleur vereist is.
- Keyboard/focus: CTkButton-defaults (Tab-focus, Enter) — geen custom
  handling nodig; widget is niet modal.
- Foutfeedback: inline `_ls_note` in DANGER op micro — visible maar
  niet alarmerend; cleared bij volgende refresh.

## Responsive / scaling

- Widget is `resizable` met `min_size=(240,160)`; content gebruikt
  `fill="x"` knoppenrij en `anchor="w"` labels → krimpt mee, wraplength
  niet nodig (korte NL strings).
- Fractionele layout-coords → schaalt met desktop; preset gebruikt
  niet-overlappende zones (g EVERIFIEERD via `validate_layout` in tests).
- Geen absolute pixels in content → DPI/scaling-vriendelijk.

## Docent-simplicity tijdens les

Maximum 3 knoppen tegelijk (Pauzeren + Presentatie + Focus, of Hervat +
2 modes, of Desktop als mode actief). Geavanceerde actions (delivery,
einde les, content) blijven in apps/menus — widget toont ze niet.

## Wat NIET is gedaan (eerlijk)

- Geen GUI-visual verification (headless env) — zie GUI_VERIFICATION.md.
- Geen reduced-motion-specifieke code nodig: widget animeert niet;
  theme/animatie-instellingen van desktop gelden ongewijzigd.
- Geen touch/stylus-specifieke afhandeling (buiten scope).
