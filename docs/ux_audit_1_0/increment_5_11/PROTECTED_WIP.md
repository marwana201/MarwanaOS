# Protected WIP — status na 5.11

| Gebied | Status |
|---|---|
| `apps/marwana_chat.py` + `marwana_chat_parts/` (M6-6) | onaangeroerd; tk.Menu's native |
| `apps/math_studio.py` (B6-MS9/MS15-17) | onaangeroerd |
| `whiteboard/**` (G0-D7/WP-Connected-4) | onaangeroerd |
| `ui/connected_window.py` (Connected-app WIP) | onaangeroerd — **grab_set drift gedocumenteerd, niet gefixt** |
| `apps/settings.py`, `apps/calendar.py`, `core/*` user-WIP | onaangeroerd |
| `ui/start_menu.py`, `ui/quick_settings.py`, `ui/notification_center.py` | inspected, consistent → niet gemigreerd (geen WIP-conflict) |

## Gewijzigd door 5.11

- `ui/menu_skin.py` (nieuw — geen conflict)
- `ui/chat_window.py` (2 regels + 1 import —Connected/online-chat,
  niet M6-6; dirty-state was al aanwezig, hunk is klein)
- `tools/test_shared_menu_skin_511.py` (nieuw)
- `docs/ux_audit_1_0/increment_5_11/*` + register
