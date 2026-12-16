# Open Issues na 5.11

## F-20 eindrestand

- Shared contract: ✅ `ui/menu_skin.py`
- Skinbare afwijking: ✅ 1/1 gemigreerd
- Native tk.Menu's: ⛔ platform-limited (OS-rendered)
- Toekomstige custom menu's: contract + test handhaven

## Nieuwe bevinding (user-WIP)

- `ui/connected_window.py:684,893` — raw `.grab_set(`.
  De 5.4/5.5 dialog-tests flaggen dit correct als inventory-
  drift. Actief user-WIP → **defer**; migrate naar
  `ui.dialogs.open_dialog` zodra de file stabiel is.

## Ongewijzigd open

- HW-03 classroom acceptatie (PENDING-USER)
- F-03 cold-start + interactie-readiness
- Boot-animatie-duur, fullscreen_start-flags (productcalls)
- Post-WIP dialog/icon migraties (WIP-BLOCKED)
