# Authentication UX — Verification & Stabilization Report

Follow-up to `AUTHENTICATION_UX.md`. Scope: verify the real sign-in
experience, fix confirmed defects, re-run regressions.

## Applications inspected

| App | Requires auth | Mechanism | Verified |
|---|---|---|---|
| Chat | yes | `install_gate` overlay | GUI smoke + unit |
| Workspaces | yes | `install_gate` overlay | code path + unit |
| MarwanaOS Share | yes | inline `login_card` | code path + unit |
| Notifications | yes | inline sign-in card | code path + unit |
| Invitations | yes | inline `login_card` | code path + unit |
| My Account | no (is the login surface) | singleton window | GUI smoke |
| Notes, Calculator, Whiteboard, MarwanAI, MARWANA CHAT, all local apps | no | none — correctly ungated | registry audit |

Owner Console uses the separate `admin_auth` identity — intentionally
unchanged.

## Defects found and fixed

1. **Logout did not re-gate Chat/Workspaces** (high). `install_gate`
   removed its auth listener when the overlay was dismissed after
   sign-in, so signing out while the window stayed open left the app
   usable-looking with failing API calls. Reworked `install_gate`
   into a persistent, idempotent per-window watcher: the gate
   re-appears on every signed-out transition and `on_authed` fires on
   every sign-in. Chat now installs the gate unconditionally in
   `_start` so a signed-in session that later expires is covered too.
2. **`<Destroy>` binding bug — listener/singleton killed by child
   destroys** (high). Tk `<Destroy>` propagates through bindtags, so
   bindings on a toplevel fire when *any descendant* is destroyed.
   This silently removed auth listeners in `install_gate` and
   `watch_auth` (e.g. after `share_window._render()` rebuilt its UI)
   and reset `_active_window` in `account_window` on every re-render,
   breaking the login-window singleton. All three bindings now guard
   on `event.widget is window`, matching the existing
   `core/app_contract.py` pattern.
3. **`return_app` was dead code** (medium). Gate buttons called
   `open_login` directly; `set_pending` was never invoked, so closing
   the originating app before login lost the return destination.
   Gate buttons and inline cards now call `request_login` with
   `return_app` plus an `alive` callback.
4. **Duplicate-window risk on return** (medium). `consume_pending`
   now skips the registry relaunch when the originating window is
   still alive (it refreshes itself via the listener); it relaunches
   only when the window was closed. `alive` errors are treated as
   dead → relaunch.
5. **`watch_auth` callback exceptions** could escape to the Tk error
   handler — now wrapped.

## Verification performed

- **GUI smoke (real Tk/CustomTkinter, hidden window)**: gate appears
  signed-out → sign-in dismisses + fires `on_authed` → child destroy
  does not kill listener → sign-out re-shows gate → re-login dismisses
  again → repeated `install_gate` calls stay idempotent (one listener).
  Account-window singleton survives child destroys and resets on real
  close. All 9 assertions passed.
- **Unit tests**: `tools/test_auth_gate.py` 16/16 (added 3 `alive`
  cases), `tools/test_connected.py` + `tools/test_chat_ai.py` green —
  77 desktop tests total.
- **Backend**: full suite **311/311 pass** (incl. `test_auth_ux.py`,
  `test_collaboration.py`, `test_chat.py`).
- **Browser `next` sanitization** reviewed: `safeNext` rejects
  non-`/`, `//`, `\`, `:` after percent-decoding — no open redirect;
  tokens never appear in URLs.

## Not verified

- Full interactive GUI click-through (real login against a live
  backend, window focus behavior) — verified at widget/event level
  only, not manually.
- Browser pages were code/test-verified, not clicked through in a
  real browser.

## Remaining limitations

- `_pending` stores a single return target; if two gated apps are
  waiting and the user clicks Inloggen in both, only the last target
  is remembered (both open windows still self-refresh).
- `localStorage["mws_token"]` is shared across same-origin pages —
  readable by any same-origin script (unchanged trust model).
- Phase I collaboration UI remains pending: `collab.html` still does
  not exist (`main.py` route references it), desktop collab UI not
  built. Backend + desktop sync engine are complete and tested.
