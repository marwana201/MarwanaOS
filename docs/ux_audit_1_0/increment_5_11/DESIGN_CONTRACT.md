# Design Contract — `ui/menu_skin.py`

## Tokens (allemaal uit `ui/design.py`, nul eigen hex)

- Oppervlak items: `fg_color="transparent"`, hover `PANEL_HOVER`
- Active/selected: `PANEL_ACTIVE` (+ ACCENT_SOFT voor subtiele
  accent-rand waar nodig — via kwargs)
- Tekst: `TEXT`; muted varianten `MUTED`; danger: error-hover +
  error-tekst (enige hex's in module — semantische exception)
- Borders: `BORDER` hairline; surface `PANEL_ACTIVE` + radius 10

## Geometry

- Item: height 30, corner_radius 8, padx 12, pady 1
- Separator: 1px `BORDER`, pady 4
- Group label: `font("micro")`, MUTED, anchor w

## Interactie-contract

- `command` synchron — aanroeper doet `m.destroy()` in lambda
  (bestaand patroon behouden)
- `disabled=True` → `state="disabled"` (CTk standaard)
- Keyboard/Escape/focus: erft van container (`open_dialog`
  escape_closes, focus_force) — menu_skin verandert géén bindingen
- Font resolved **lazy** (`_item_font()`) zodat module-import
  zonder Tk-root werkt (pytest-friendelijk)

## Wat NIET in contract zit

- Iconen/uitlijning: menu-items zijn tekst; iconen via `text=`
  emoji-prefix (bestaande conventie)
- Submenu's: native tk.Menu heeft die; CTk-menu's zijn flat —
  submenu-indicator niet nodig
- Positioning/screen-edge:-open_dialog/tk_popup leftovers —
  ongewijzigd
