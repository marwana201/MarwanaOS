# Desktop 3.x — Final Visual Verification

Date: 2026-11-27 · **NO SCREENSHOTS — GUI not launchable in this
environment.** All verification is code-level; no pixel claims made.

## Manual checklist (first real run — priority order)

### Right-click repair (Milestone A — verify FIRST)
1. Right-click empty wallpaper → context menu appears with
   "Bureaublad aanpassen" visible.
2. Right-click between widgets → same menu.
3. Right-click on a widget (normal mode) → same menu.
4. Right-click on widget in edit mode → widget menu
   (Notatie/verwijderen/info).
5. Right-click near taskbar → no desktop menu over taskbar.
6. Right-click, then right-click again → single menu, no duplicates.
7. Click outside → menu dismisses; repeat works.
8. After opening/closing an app window → right-click still works.
9. F11 fullscreen → right-click still works; F11 restore → works.

### Palette routes (Milestone B)
10. Ctrl+Space → type "bureaublad" → "Bureaublad aanpassen" appears
    under Acties → Enter opens edit mode.
11. "widget toevoegen" → edit mode + library panel opens.
12. "herstel" → default layout restored.

### Edit mode
13. Drag widget by ⠿ header → moves, clamps at edges, persists.
14. SE-resize on resizable widget → min size respected.
15. Annuleren → reverts; Klaar → persists across restart.

## If right-click still fails

Check: does the menu appear behind windows (tk_popup z-order)? Does
`event.widget` chain reach a Toplevel? Capture which surface receives
the event — the fix binds layer+widgets explicitly, so a remaining
failure would mean an even higher surface (e.g., toast/notification
panel) intercepts; that panel would need the same treatment.
