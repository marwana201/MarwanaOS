# Increment 5.11 — F-20 Shared Menu Skin

**Datum:** 2026-12-05 · **Type:** contract + gerichte migratie

## Kernbevinding

V-07 ("Menu's per-app, geen shared skin", P3) had een **kleinere
werkelijke scope** dan de registry suggereerde:

- De meeste "menu's" zijn **native `tk.Menu`** (taskbar ×4,
  desktop-context, pin-menu, power-menu, marwana_chat ×2,
  math_studio ×2) — Win32-native, **niet te skinnen** via CTk.
- De custom CTk-menu's bleken schaars: precies **één** echte
  afwijking — `ui/chat_window.py::_conv_menu` met filled-ACCENT
  pill-knoppen i.p.v. menu-rijen.
- Panel-UI (Start Menu, Quick Settings, Notification Center) is
  card-layout op shared tokens — geen menu-skin nodig.

## Opgeleverd

- **`ui/menu_skin.py`** (nieuw): MENU_ITEM_STYLE/MUTED/DANGER,
  `menu_item()`, `menu_separator()`, `menu_group_label()`,
  `menu_surface_kwargs()` — canonieke geometry (h30/r8/px12) op
  design-tokens, géén eigen hex's (behalve danger-variant).
- **Migratie:** `_conv_menu` → `menu_item()` (accent-pills →
  consistente menu-rijen; dialog-contract `open_dialog` ongewijzigd).
- **`tools/test_shared_menu_skin_511.py`** — 10/10 groen.

## Eerlijkheid

- Visuele consistentie is token-niveau aangetoond; pixel-check is
  optionele GUI-verificatie (geen screenshot geclaimd).
- tk.Menu-sites = PLATFORM-LIMITED (native rendering).
- `ui/connected_window.py` introduceerde 2× raw `.grab_set(` in
  user-WIP → dialog-inventory drift, **deferred** (beschermde WIP).
