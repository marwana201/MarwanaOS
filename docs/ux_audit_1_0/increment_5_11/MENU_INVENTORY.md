# Menu Inventory

## Native tk.Menu (OS-themed, niet skinbaar)

| Locatie | Soort |
|---|---|
| `ui/desktop.py:1587` | taskbar-pin overflow |
| `ui/desktop.py:1729` | pin context menu |
| `ui/desktop.py:1769` | taskbar context (+tint/effect/density submenus) |
| `ui/desktop.py:2166` | power menu |
| `ui/desktop.py:2227` | desktop context menu |
| `apps/marwana_chat.py:565,608` | chat context (M6-6 WIP) |
| `apps/math_studio.py:347,1366` | studio menus (B6 WIP) |
| `ui/desktop_widgets.py:549` | widget context menu |

→ Alles `Menu(tk, tearoff=0/False)` + `tk_popup` — native Win32.

## Custom CTk menu-oppervlakken

| Locatie | Type | Actie 5.11 |
|---|---|---|
| `ui/chat_window.py::_conv_menu` | dialog-als-menu, filled ACCENT pills | **Gemigreerd → menu_item()** |
| `ui/start_menu.py` | card-panel + `_quick_action` chips | Al consistent — geen migratie |
| `ui/quick_settings.py` | tile-panel + volume-row | Card-UI, geen menu-items — geen migratie |
| `ui/notification_center.py` | panel + outline action-pills | Bewuste "bulk action" stijl — geen migratie |

## Uitzonderingen (bewust)

- Start Menu/Quick Settings/Notification Center zijn **panelen**,
  geen dropdown-menu's — hun item-stijlen zijn al op design-tokens.
- Accent-accencteerd item in menus: accent alleen via selection/
  active-state (PANEL_ACTIVE), niet als fill — consistent met
  "restrained blue accent".
