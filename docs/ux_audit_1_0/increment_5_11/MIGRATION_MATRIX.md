# Migration Matrix

| Menu | Techniek | Migratie | Reden |
|---|---|---|---|
| chat_window._conv_menu | CTk-dialog menu | ✅ menu_item() | Was enige echte afwijking (ACCENT-fill) |
| desktop taskbar/pin/power/ctx | tk.Menu | ⛔ native | OS-rendered, niet skinbaar |
| desktop_widgets widget-ctx | tk.Menu | ⛔ native | idem |
| marwana_chat ctx ×2 | tk.Menu | ⛔ + WIP | native + M6-6 protected |
| math_studio menus ×2 | tk.Menu | ⛔ + WIP | native + B6 protected |
| start_menu panels/chips | CTk card-UI | ➖ consistent | Al op tokens; geen menu-items |
| quick_settings | CTk panel | ➖ consistent | Volume-row is control, geen menu |
| notification_center actions | CTk outline pills | ➖ consistent | Bewuste bulk-action stijl |

**Coverage:** 1/1 skinbare afwijking gemigreerd; 8 native
sites gedocumenteerd als platform-limited.
