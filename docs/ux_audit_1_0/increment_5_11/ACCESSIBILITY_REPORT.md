# Accessibility Report — menu skin

## Wat de skin clínicamente waarborgt

- `disabled=True` → `state="disabled"` (CTk rendert disabled-visueel)
- Tekst via `TEXT`/`MUTED` op `PANEL_ACTIVE`-surface: contrast ≥4.5:1
  (zelfde tokens als 5.9 F-17-audit)
- Focus/Escape: erft van `open_dialog(escape_closes=True)` —
  ongewijzigd contract

## Eerlijke grenzen

- **Geen arrow-key navigatie** in CTk-menu's — bestond nooit, is
  geen regressie maar ook geen Fonts-winst. Tk.Menu's hebben
  native pijltoetsen; CTk-dialog-menu's niet.
- Screen-reader: CustomTkinter exposeert geen UIA-namen voor
  menu-items (F-13 platform-limitation ongewijzigd).
- `_conv_menu` items hebben géén `accessible_name` — inline
  tekst is de naam; volstaat voor UIA-*
  text-content-lezers maar niet voor icon-only items
  (menu-items zijn tekst-only).
- Hover-state is visueel alleen; geen `aria`-equivalent in Tk.

## Conclusie

Geen a11y-regressie; incremental geen noemenswaardige winst
omdat menu's tekst-only zijn en op conform tokens zitten.
