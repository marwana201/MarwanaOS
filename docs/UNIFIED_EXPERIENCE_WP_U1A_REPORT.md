# WP-U-1a — Generic App Activation Contract — Implementation Report

**Date:** 2026-12-12 · **Status:** implemented in working tree,
**uncommitted** (commit requires separate authorization).
Scope held: navigation infrastructure only — no launcher UI, no
panes, no module integration, no design-system changes.

## 1. Files changed

| File | Change |
|---|---|
| `core/app_navigation.py` | **NEW** — the contract: `activate_app`, `AppRoute`, `register_route`, reuse/auth/launch pipeline |
| `core/app_registry.py` | Additive only (WIP preserved): `_lazy._call(app, **nav_kwargs)`; `launch(definition, **nav_kwargs)`; `_app_id` tagging of launched windows |
| `core/connected/navigation.py` | `activate_connected` → thin wrapper over `activate_app`; `Destination`, `find_connected_window`, metadata mapping untouched |
| `test/test_app_navigation.py` | **NEW** — 19 tests covering all WP §5 areas |

## 2. Final API & adapter structure

```python
activate_app(app, app_id, *, kind=None, target_id=None,
             destination=None) -> window | None
```

- `app_id` — App Registry name (shape-validated; resolved via
  `registry.by_name(include_hidden=True)`).
- `kind`/`target_id` — shape-validated hints (`^[a-z][a-z0-9_]{0,31}$`,
  `^[A-Za-z0-9_\-]{1,200}$`); malformed hints degrade to untargeted
  activation, never to a wrong window.
- `destination` — passthrough for pre-validated objects (Connected's
  `Destination`); preserves caller object identity.

`AppRoute(app_id, window_key, multi_instance, launch_kwargs,
navigate)` + `register_route()` is the per-module adapter hook.
Built-in routes: **Connected** (full adapter), **Chat / Workspaces /
Notifications** (reuse+focus; in-window navigation deferred to their
module WPs). All other registry apps get the default route: reuse by
`_app_id` tag + untargeted launch.

## 3. Window reuse & multi-instance

- `_app_id` is stamped on every window returned by
  `AppRegistry.launch` — universal tagging including start-menu and
  palette launches.
- Reuse scan: `_app_id` match first, then route `window_key`
  (`register_window` title) fallback for windows opened outside the
  registry. Dead windows are skipped.
- Reuse = `lift()` + `focus_force()`; routed apps then get
  `route.navigate(window, kind, target_id, destination)`.
- `multi_instance=True` routes always open a new window. Instance-keyed
  reuse (kind+id → specific window) is explicitly deferred — documented
  limitation for Whiteboard/Math Studio/MarwanAI WPs.

## 4. Authorization & pending navigation

- Hints never authorize: Connected targets are re-validated through
  `parse_destination` (kind allowlist + id regex) and re-authorized on
  arrival by `_navigate_to` → authenticated services. Invalid targets
  surface as status, never bypass.
- **Pending nav through auth:** targeted deep link into a
  `requires_authentication` app while signed out →
  `auth_gate.request_login(return_app=None, on_success=replay)` — the
  canonical My Account surface opens; on success the *full*
  `activate_app` call replays (now authenticated). `return_app=None`
  prevents a target-less relaunch duplicate. Untargeted activation is
  unchanged (the app's own gate handles it).
- Intercept requires a real registry (login surface needs the shell);
  registry-less fallback skips it — headless/test path unchanged.

## 5. Connected compatibility

- `activate_connected(app, dest)` → `activate_app(app, "Connected",
  destination=dest)`; `dest` object passed through untouched.
- Existing callers (`chat_window`, `workspaces_window`,
  `notifications_window`) need no changes — same signature, same
  return contract.
- `open_connected_window(app, navigate_to=…)` path preserved via
  `launch_kwargs`; notification payloads/`Destination` schema
  unchanged. No second navigation system introduced.

## 6. Test results

`pytest test/test_app_navigation.py` — **19/19 PASS**
(activation, reuse+focus, dead-window skip, multi-instance, Connected
adapter incl. invalid-target rejection, auth pending + resume replay,
untargeted-gate preservation, malformed-hint degradation, registry-less
fallback).

Regression run (working tree):
`test_app_navigation + test_connected_navigation + 12b/13.1–13.5 +
shell + notif_sse + test_app_registry + test_connected +
test_backend_host + test_math_content_model`
→ **336 passed, 2 failed** — both are the known WIP-attributable
`notif_sse` i18n failures (109 working locale keys vs committed 81;
`connected.doc_fallback` undefined in working locales). **No new
regressions.**

## 7. Regressions & limitations

- Working-tree `notif_sse` ×2 — pre-existing WIP artifacts, unchanged.
- Chat/Workspaces/Notifications adapters are reuse+focus only —
  in-window deep links arrive with their module WPs.
- Multi-instance instance-keyed reuse deferred (always-new-window).
- Registry-less fallback supports only Connected (headless/tests).
- `activate_app` must be called on the Tk thread (same as all
  `open_*` entry points).

## 8. Git status

- HEAD `73a594d`, `origin/main` `7eedca7` — **14 unpushed commits**,
  remote untouched; **no commit made** (awaits authorization).
- Changed: `core/app_navigation.py` (new), `core/app_registry.py` (M,
  additive hunks inside existing WIP), `core/connected/navigation.py`
  (M), `test/test_app_navigation.py` (new).
- ~590 WIP entries preserved incl. MarwanAI ANIMATION_03 edits;
  `backend/` share WIP untouched. No push/fetch/deploy/config changes.
