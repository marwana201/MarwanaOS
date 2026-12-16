# Increment 5.2 — Application Behavior Review

## Per-surface Escape semantics (preserved)

| Surface | Escape meaning | Status |
|---|---|---|
| Start Menu | close menu (entry or anywhere in popup) | FIXED — was dead when focus left search entry |
| Quick Settings | close drawer | FIXED |
| Notification Center | close drawer | FIXED |
| Window Overview | close + arrow/Enter window switching | FIXED (4 bindings) |
| Clock/Agenda panel | toggle closed | FIXED |
| Recommendation panel | close taskbar card | FIXED |
| Command Palette | close (query entry focused) | already worked |
| Settings shortcut capture | cancel capture | already worked (`<Key>` path) |
| MARWANA Chat | stop generation / close transcript search | already worked (protected WIP) |
| Classroom Timer screen | close fullscreen timer | already worked (toplevel bind) |
| Math Studio canvas screen | close overlay | already worked (protected WIP) |
| Boot screen | skip intro | already worked (root bind, add="+") |
| Terminal | explicitly does NOT close | intentional, documented |

## Conflict analysis

- No fixed site had a competing Escape meaning — all were
  pure dismiss handlers.
- Start Menu keeps its entry-level Escape (same action) —
  toplevel bind is additive, no double-fire risk since both
  call `self.close()` (idempotent via panel-exists checks in
  each class — verified: close() guards on `self._win`/
  `panel` state).
- Window Overview `<Return>` on toplevel: popup contains only
  card buttons, no text inputs — Return can't conflict with
  typing. `<Up>/<Down>` harmless on buttons.
- No `bind_all` introduced — all binds stay scoped to their
  own popup toplevel (verified by `test_escape_does_not_close_sibling`).

## Embedded editors / WebView

- Whiteboard/Math Studio canvases handle keys in JS/webview —
  outside Tk bindtags, untouched.
- CTkTextbox/CTkEntry inner bindings preserved (CTk bind()
  proxies with `add=True` only — internal callbacks intact).
