# Desktop 3.0.1 — Visual Verification

Date: 2026-11-27 · NO SCREENSHOTS — GUI unavailable.

## First-run checklist (priority order)
1. Boot → console must NOT print "Desktop widgets unavailable".
   Six widgets visible: clock, agenda, favorites, notifications,
   recents, system.
2. Right-click empty desktop → context menu (Bureaublad aanpassen…).
3. Right-click on a widget → same menu (normal mode).
4. Right-click taskbar → nothing (isolation).
5. Right-click inside an app window → app behavior unchanged.
6. Start Menu → right-click app → "Pin to taskbar" → pin appears
   left of window tabs; right-click pin → "losmaken" removes it.
7. Restart → pins + widget layout persist.
8. Ctrl+Space → "bureaublad" → edit mode opens; add/move/resize/
   configure/remove/Klaar/Annuleren all work.
9. F11 fullscreen → right-click still works.

## If right-click still fails
Suspect a higher overlay (toast/notification panel) intercepting
Button-3 — it would need the same explicit-bind treatment.
