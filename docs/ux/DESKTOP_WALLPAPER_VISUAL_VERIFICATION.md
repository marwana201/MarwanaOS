# Wallpaper Visual Verification — Desktop 3.0.2

Date: 2026-11-27 · NO SCREENSHOTS — GUI unavailable.

## Manual checklist
1. Boot → wallpaper image visible full-bleed (no flat color slab).
2. Greeting text visible top-left (baked into wallpaper).
3. Six widgets float above wallpaper, glass frames intact.
4. Taskbar at bottom, pins + window tabs + clock + 🔔 + ⌂ all work.
5. Right-click empty desktop → context menu; on widget → menu.
6. "Bureaublad aanpassen" → toolbar top, library panel right,
   drag/resize/remove/Klaar/Annuleren all work.
7. Wallpaper change via Settings → reload_wallpaper still works,
   widgets stay put.
8. F11 fullscreen ↔ windowed → wallpaper rescales correctly.
9. Restart → widget layout + taskbar pins persist.
10. No "Desktop widgets unavailable" console error.

## If wallpaper still missing
Next suspect: wallpaper_label stacking vs. a *later* place() child
that is opaque — audit `winfo_children()` order of desktop.frame.
