# Increment 5.4 — Manual Verification

**No GUI verification claimed.** Suggested user pass on the
Book4 Edge (~10 min):

## Owner Accounts / Console (needs owner session)

1. Accounts → suspend a test account → reason dialog: Escape
   cancels without calling backend; Cancel identical.
2. Delete flow → reason → typed-DELETE dialog: Escape cancels
   at either step; account NOT deleted.
3. Edit profile → change a field → Escape → reopen: values
   unchanged (discard = Cancel semantics).
4. Admin setup guide → Escape closes.
5. Broadcast preview → Escape cancels; publish/draft still work.

## General dialogs

6. Calendar → edit task → Escape cancels; day-click events
   dialog Escape closes.
7. Chat (Connected) → new conversation → Escape cancels;
   right-click conversation → menu Escape closes; search
   results Escape closes.
8. Notifications → prefs Escape closes.
9. Teacher Workspace → "?" shortcuts Escape closes.
10. Model catalog → Escape closes; MarwanaAI README/Releases
    Escape closes; desktop widget-info Escape closes.

## Regression spot-checks

11. Modal dialogs still block background interaction.
12. Closing parent window leaves no orphaned dialogs.
13. Classroom manual acceptance (HW-03) unaffected — no
    classroom component touched.
