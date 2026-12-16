# Implementation

## Nieuwe bestanden

- `ui/menu_skin.py` (~95 regels): tokens + 4 factories.
  Lazy font-resolutie i.v.m. Tk-root-afhankelijke CTkFont.
- `tools/test_shared_menu_skin_511.py`: 10 tests.
- `docs/ux_audit_1_0/increment_5_11/`: 12 docs.

## Gewijzigde bestanden

- `ui/chat_window.py`: `+from ui.menu_skin import menu_item`;
  `_conv_menu`-knoppen → `menu_item(menu, label, command=…)`.
  ACCENT-pills + vaste width=180 + eigen fonts vervangen door
  contract; `open_dialog`-gedrag (modal=False, escape_closes,
  focus_force) ongewijzigd.

## Bewust NIET gedaan

- Geen `primary()`/design-helper overschrijving — `menu_item`
  is pursooijk menu-specifiek.
- Geen ttk.Style/thema-ingreep — native menus blijven OS-themed.
- Geen dropdown-framework — scope was 1 echte afwijking.
