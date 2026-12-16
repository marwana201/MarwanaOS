# F-20 Finding — Revalidatie

## Oorspronkelijk (V-07, P3)

> "Menu's per-app, geen shared skin"

## Geactualiseerde classificatie

**DEELS-OPGELOST / PLATFORM-LIMITED** — het echte aantal
skinbare menu-oppervlakken was klein:

| Categorie | Aantal | Skinbaar? |
|---|---:|---|
| `tk.Menu` native (taskbar, desktop-ctx, pin, power, chat×2, math_studio×2) | ~10 sites | **Nee** — Win32 native |
| Custom CTk-menu's | 1 (`chat_window._conv_menu`) | Ja → gemigreerd |
| Menu-achtige panel-UI (start/quick/notif) | 3 | Al op tokens |

## Bewijs dat scope klein was

- `grep tk.Menu` over apps/+ui/: alleen desktop.py (6),
  marwana_chat (2, WIP), math_studio (2, WIP).
- Custom CTk popups: alleen `_conv_menu` voldeed aan
  "menu met item-knoppen"-patroon; andere popups zijn dialogs
  of card-panelen.
- `_quick_action` (start_menu) had al.contract-achtige styling
  (transparent/PANEL_HOVER) — consistent, niet aangeraakt.

## Resterend

- Native tk.Menu's erft OS-theme — inconsistent met glass-design
  maar **onvermijdelijk** zonder custom-drawn menu-framework
  (te groot voor P3).
- Toekomstige custom menu's MOETEN `ui/menu_skin.py` gebruiken —
  contract + test handhaven dat.
