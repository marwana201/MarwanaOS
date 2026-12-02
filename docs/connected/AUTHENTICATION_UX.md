# Authentication UX — Centralized Sign-In (MarwanaOS)

Status: implemented. Scope: every Connected application and browser
page that requires a MarwanaOS account.

## Canonical login destination

- **Desktop:** the **My Account** app (`ui/account_window.py`,
  `open_account_window`). It is the single sign-in/register surface;
  it is a singleton window — repeated "Inloggen" clicks focus the
  existing window instead of stacking duplicates.
- **Browser:** `GET /login` → `backend/app/static/login.html`. One
  static page shared by all connected browser experiences; it calls
  the normal `POST /api/v1/auth/login` endpoint. No second auth
  system was created — same API, same token format.

## Shared authentication mechanism

Desktop services (`core/connected/{chat,workspaces,share,
notifications,invitations,profile,collab}.py`) already share one
session via `core/connected/session.py` (`session_manager`) and one
facade via `core/connected/auth.py` (`account_auth`). This change adds
a listener mechanism to `AccountAuthService`:

- `add_listener(fn)` / `remove_listener(fn)`; `fn(signed_in: bool)`
- `_notify()` fires on login, register, logout, session drop and token
  refresh — but `ui.auth_gate.watch_auth` filters to *transitions* only,
  so token refreshes never rebuild open windows.

## App Registry integration

`AppDefinition` gained `requires_authentication: bool = False`
(`core/app_registry.py`). Marked apps:

| App | requires_authentication |
|-----|------------------------|
| Chat | yes |
| Workspaces | yes |
| MarwanaOS Share | yes |
| Notifications | yes |
| Invitations | yes |
| My Account | no (it IS the login surface) |
| Owner Console | separate admin auth (`admin_auth`), unchanged |
| All local apps (Notes, Calculator, …) | no |

`ui/auth_gate.py` reads the flag via `app_requires_auth()`.

## Desktop behavior

- `ui/auth_gate.install_gate(window, app, message_key, return_app,
  on_authed)` — used by **Chat** and **Workspaces**. When signed out it
  covers the window with a consistent panel (icon, "Inloggen vereist",
  explanation, **Inloggen** button). Clicking opens My Account; a
  successful sign-in anywhere dismisses the overlay and re-runs the
  app's entry point automatically — no restart needed.
- `ui/auth_gate.login_card(...)` — inline card used inside the
  signed-out views of **Share**, **Notifications** and **Invitations**,
  which already render their own layouts.
- `watch_auth` keeps open windows in sync on login *and* logout
  transitions.
- All backend calls remain on worker threads; the UI never blocks.

## Return navigation

- In-place: gated windows retry themselves after sign-in (the user
  never leaves the app).
- Registry-level: `set_pending`/`consume_pending` +
  `validate_return_app` support relaunching a registered app by name.
  Validation resolves the name through `AppRegistry.by_name` — only
  real registered apps are accepted; URLs, paths, `//host`, unknown
  names and non-strings are rejected. No credentials or tokens appear
  in URLs or pending state.
- `My Account` calls `consume_pending` after a successful
  login/register.

## Browser behavior

- `/login` is the single sign-in page. `?next=` accepts only internal
  absolute paths (`/…`, rejects `//`, `\`, `:` and everything else;
  default `/w`).
- The token is stored in `localStorage["mws_token"]` (shared across
  connected pages) with a `sessionStorage` mirror for backward
  compatibility. On load, `/login` validates an existing token via
  `/api/v1/auth/me`; a 401/403 clears it (no redirect loops).
- `/w` (Workspaces) now redirects unauthenticated visitors to
  `/login?next=/w`, reads the shared token, and redirects back on
  401/403. Its old inline form remains as a fallback but stores to the
  shared key.
- `/s/{token}` (Share viewer) and `/i/{token}` (Invitations) are
  public token-authenticated flows — they intentionally have no login
  gate; the invitation page contains the registration flow for
  invitees.
- Backend authorization is unchanged and remains mandatory; the UI
  gate is cosmetic only.

## MarwanAI

`MarwanAI` and `MARWANA CHAT` are local applications (Ollama/local
models) and do **not** require a MarwanaOS account — no gate was
added. AI-provider configuration is separate from account sign-in;
their existing availability/error states are unchanged.

## Security

- Return destinations validated against the App Registry / internal
  path rules — open redirects impossible.
- Tokens never placed in URLs; stored only in web storage (browser)
  or the DPAPI credential store (desktop).
- Expired sessions: desktop services already refresh or surface
  signed-out states; browser pages clear dead tokens and return to
  `/login`.
- Logout path: My Account → Sign out notifies listeners; gated windows
  flip back to their sign-in state.

## Known limitations

- `install_gate` overlays assume the window isn't fully re-rendered
  underneath (true for Chat/Workspaces today).
- Browser session sharing uses `localStorage` — tokens are readable by
  any script on the origin (same trust model as before; HTTPS assumed
  in deployment).
- Owner Console keeps its separate administrator authentication by
  design.

## Tests

- `tools/test_auth_gate.py` — 13 tests: return validation (incl.
  external-URL rejection), pending consume, registry flag, auth
  listeners. All pass.
- `backend/tests/test_auth_ux.py` — 3 tests: `/login` served, safe-`
  next` logic present, workspaces redirect + shared token. All pass.
- `tools/test_connected.py` regression — 66 tests pass.
