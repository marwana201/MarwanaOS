# Known Limitations — MarwanaOS Balanced Futuristic

Date: 2026-11-27

1. **Visual verification**: no interactive GUI launch/screenshots in
   this environment; all phases verified at code level. First real
   run may reveal cosmetic issues — expected and fixable.
2. **Connected palette**: ui/{account,share,chat,workspaces,
   invitations,notifications}_window + owner_* use a parallel navy
   family — internally consistent, divergent from tokens.
3. **MARWANA CHAT**: 3245-line file deferred for deep UX (active
   development by user — AI mention feature).
4. **Whiteboard**: light canvas theme intentional; deep viewport
   zoom/pan overhaul separately scoped; `.mwb` untouched.
5. **Display Guard**: Win32-heavy; UI polish needs real-hardware check.
6. **Test flake**: `test_keyboard_shortcut_simulation` passes in
   isolation, fails in suite ordering — pre-existing, not a regression.
7. **Accessibility**: fixed font scale (no user font-size setting),
   no screen-reader semantics, FAINT micro-text borderline contrast.
8. **Performance**: taskbar tabs rebuild per focus change; config
   read+write per app launch — both acceptable, documented.
9. **MORA**: absent from repo — excluded per directive; future task.
