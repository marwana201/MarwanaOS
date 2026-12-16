# Regression Report

## Direct door 5.11 geraakte zones

- `ui/chat_window.py::_conv_menu` — enige productcode-wijziging.
  Escape/focus contract via open_dialog ongewijzigd; command
  lambda-patroon behouden; `menu_item` pack-factory yerineert
  losse CTkButton+pack — visueel: transparent→PANEL_HOVER i.p.v.
  ACCENT-fill (bedoelde normalisatie).

## Suites (zie TEST_RESULTS voor exacte runs)

- Escape-bindings 52: **8/8 OK** — geen Escape-regressie.
- Icon-a11y 53: **8/8 PASS** — geen a11y-helper drift.
- Consistency 59: **17/17 PASS** — tokens/locale/motion intact.
- Dialog 54/55: eel OK; inventory-tests flaggen
  `connected_window.py` grab_set — **user-WIP drift, niet
  door 5.11**.

## Wat níét is gerund

- Geen GUI-acceptatie van _conv_menu (pixel-check optioneel).
- Geen volledige pytest-suite — scope was menu-skin.
