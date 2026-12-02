# Desktop 3.0 Visual Verification — MANUAL CHECKLIST

Status: NOT PERFORMED (headless environment). Run on real desktop.

## Startup/boot
- [ ] MarwanaOS starts; Signature Boot plays; no renderer traceback
- [ ] ESC skip works; fullscreen correct
- [ ] Desktop appears; wallpaper visible behind widgets
- [ ] No "Desktop widgets unavailable" message

## Widgets
- [ ] Clock/agenda/favorites/notifications/system render on wallpaper
- [ ] Right-click empty desktop → menu incl. "Bureaublad aanpassen"
- [ ] Editor opens; library lists widgets; add/move/resize/remove work
- [ ] Done saves; Cancel restores; layout persists after restart
- [ ] Rapid right-click on widget → single menu (no stacking)

## Events/taskbar
- [ ] Right-click in app windows does NOT open desktop menu
- [ ] Right-click on taskbar does NOT open desktop menu
- [ ] Pins visible; pin/unpin works; window buttons focus/min/restore
- [ ] Window Overview opens, lists windows, actions work

## Stability
- [ ] Resize desktop → widgets reflow, wallpaper rescales once
- [ ] Open/close edit mode repeatedly → no duplicate menus/timers
- [ ] No Tkinter exceptions in console during normal use
