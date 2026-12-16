# Increment 5.4 — Dialog Inventory (final sweep)

Revalidated counts: 68 `CTkToplevel(` call sites / 42 files
(5.1). After subtracting app-shell windows (~30 `open_*_window`
/ main-window toplevels) and transient-by-design surfaces
(toast, tutorials, popups), the **dialog surface is ~25 sites**.

## Classification & disposition

### MIGRATED to open_dialog (14)

| File | Dialog | Modality | Escape |
|---|---|---|---|
| ui/owner_accounts.py | admin setup guide | modeless info | close |
| ui/owner_accounts.py | `_confirm_dialog_action` | modal | cancel |
| ui/owner_accounts.py | `_reason_dialog` (suspend/delete) | modal | cancel (discards input = same as Cancel btn) |
| ui/owner_accounts.py | `_edit_profile_dialog` | modal | cancel (same discard semantics as Cancel btn) |
| ui/owner_accounts.py | `_delete_confirm` (typed DELETE) | modal | cancel — never deletes |
| ui/owner_console.py | `_confirm_dialog` (5.1) | modal | cancel |
| ui/owner_console.py | `_preview_dialog` (broadcast publish) | modal | cancel — never publishes |
| ui/chat_window.py | `_new_conversation_dialog` | modal | cancel |
| ui/chat_window.py | `_conv_menu` | modeless menu | close |
| ui/chat_window.py | search-results viewer | modeless info | close |
| apps/calendar.py | `edit_task` | modal | cancel |
| apps/calendar.py | day-events picker | modeless | close |
| ui/notifications_window.py | `_open_prefs` | modeless prefs | close |
| apps/teacher_workspace.py | `_show_shortcuts` | modeless info | close |
| apps/model_catalog.py | model catalog | modeless picker | close |
| apps/marwana_ai.py | README viewer | modeless info | close |
| apps/marwana_ai.py | Releases viewer | modeless info | close |
| ui/desktop_widgets.py | `_show_info` | modeless info | close |

### INTENTIONAL / NOT MIGRATED

| Site | Reason |
|---|---|
| ui/command_palette.py | class-based modal palette; `self.grab_set()` required for global key capture — contract refactor out of scope, behavior correct |
| ui/glass.py popup_window surfaces | already correct (5.2 Escape fixes); window chrome, not dialogs |
| apps/classroom_timer.py screen | fullscreen presentation surface, Escape already bound on toplevel — correct |
| apps/display_guard.py:1090 | protected WIP (Display Guard) |
| ui/toast.py, ui/tutorials/* | transient by design, self-dismissing |
| ~30 app-shell CTkToplevels | main windows managed by window_manager — NOT dialogs |
| apps/marwana_chat_parts/{lesson_flow,providers}.py | protected M6-6 WIP |
| apps/math_studio.py:2640 | protected B6-MS9 WIP |

## Raw grab_set remaining (verified by test)

Only: `ui/dialogs.py` (contract), `ui/command_palette.py`
(intentional), `lesson_flow.py`, `providers.py`,
`math_studio.py` (all protected WIP).
