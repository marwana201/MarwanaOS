# WP-Connected-11B — Windows Notifications, Deep Links & Connected Navigation

**Status:** implemented (uncommitted) · **Date:** 2026-07-24 · **Branch:** `main` @ `7eedca7`

## 1. Preflight baseline

- HEAD `7eedca792f2161847b9948beeafe9a5a0acda63a` = `origin/main`, containing `9116ce3` (SSE) and `7eedca7` (locales).
- ~535 uncommitted WIP entries preserved; no staging, commits, pushes, tags, releases or deploys.
- Prior state: 9 notification categories, persisted inbox, read/unread/archive, per-user SSE stream (`/notifications/stream`), 60 s polling fallback — but **no OS-level notifications and no navigation from a notification to its subject**.

## 2. Architecture findings (Phase A)

| Option | Verdict |
|---|---|
| `winsdk` package | **Rejected** — fails to install/run on Python 3.13 ARM64 (verified during spike). |
| `winrt-Windows.UI.Notifications` 4!10.0.28000.2957 + `winrt-runtime` | **Chosen** — installed in `.venv`; a probe toast rendered successfully on Windows 11 ARM64. |
| `win10toast` / `toastify` | Rejected — unmaintained or no activation/payload support. |
| Background service / startup task | Rejected — unnecessary; MarwanaOS is a single interactive process and notifications only matter while it runs. |

**Windows limitations (verified, not assumed):**
- Toast **display** works unpackaged via `ToastNotificationManager.create_toast_notifier(AUMID)` with a registered-looking AUMID string.
- Toast **click → deep link does NOT work** unpackaged: COM activation requires an installed package identity / `AppUserModelID` shortcut registration. This is a packaging limitation, documented rather than faked.
- When the app is fully closed, no notifications can appear (no background service — by design).

**Fallback:** the in-app Notification Center (activity panel) remains authoritative; deep links work there regardless of packaging.

## 3. Deep-link contract (Phase B)

New module `core/connected/navigation.py`:

- `Destination(kind, id)` — typed, frozen; `KINDS = {conversation, workspace, document, notification, colleague}`.
- `parse_destination(kind, id)` — strict validation: kind whitelist + id charset `[A-Za-z0-9_-]{1,64}`; rejects `None`, paths, injection strings.
- `destination_from_metadata(dict)` — maps backend `metadata_json` hints (`kind:"chat"`+`conversation_id` → conversation; `kind:"share"`+`document_id` → document; bare `workspace_id` → workspace). Unknown/malformed → `None`.
- `find_connected_window()` / `activate_connected(app, dest)` — reuse the existing Connected Toplevel if alive (lift + focus + `_navigate_to`), else open a new one with `pending_nav`.

**Security guarantees:**
- Metadata is a *hint only* — `_Controller._navigate_to` re-fetches every destination through authenticated facades (`workspace_service.get`, conversation open path, `_open_shared_doc`), so Share/workspace/conversation authorization is re-checked on click. Revoked access → `connected.nav_unavailable` status, current state preserved.
- No tokens, URLs or commands in payloads; ids are opaque validated strings; no arbitrary URL/command execution path exists.

## 4. Backend changes

- `schemas/notifications.py`: `NotificationOut` gained `metadata: dict | None`.
- `api/v1/notifications.py`: `_out()` returns `notification.metadata_json`.
- `services/share_service.py`: `notify_share_granted`/`notify_share_revoked` now attach `extra_metadata={"kind":"share","document_id": doc.id}` (chat already sent `kind:"chat"`+`conversation_id`; workspace invites already sent `workspace_id`/`workspace_slug`).

Metadata is user-scoped inbox data (each user sees only their own notifications), so exposure is limited to fields the backend itself wrote.

## 5. Client implementation (Phase D)

- `core/connected/toast.py` — lazy winrt wrapper; `available()`, `show(title, body)`; XML-escaped, length-capped, never raises; returns `False` → in-app surface remains.
- `core/connected/notifications.py` — `_maybe_toast()`: on each SSE `notification` event, fetches detail via the **existing authenticated `_call` path** (token never in payload), dedupes by `notification_id`, skips read/archived items, toasts only `message`/`security`/`account` categories or `high` priority — `general`/`update`/`maintenance`/`system`/`announcement` stay silent in-app. Failure of the detail fetch or toast silently no-ops.
- `ui/connected_window.py` — `open_connected_window(app, navigate_to=None)`; `_Controller._navigate_to(dest)` dispatcher (conversation → conversations tab + `_open_conv`; workspace → teams tab + `workspace_service.get` re-fetch; document → `_open_shared_doc`; notification → activity tab; colleague → overview); `_on_notif_event` refreshes activity panel (11A behavior kept); `pending_nav` consumed once after UI build.
- `ui/notifications_window.py` — "Open" action on selected notification: `destination_from_metadata(item["metadata"])` → `activate_connected(app, dest)`; no destination → button hidden/disabled.
- `locales/{en,nl}.json` — added `connected.nav_unavailable` (27 `connected.*` keys each, parity verified by test).

## 6. Notification policy (Phase C)

| Category | OS toast | In-app center |
|---|---|---|
| message, security, account | yes | yes |
| any category @ priority=high | yes | yes |
| system, announcement, update, maintenance, general | no | yes |

SSE stays primary transport; 60 s polling fallback unchanged (skips network while SSE healthy). Dedup via `_toasted` id list prevents repeat toasts on reconnect/replay.

## 7. Test results

| Suite | Result |
|---|---|
| `backend/tests/test_notifications.py` (+1 metadata allowlist test) | **37/37** |
| backend share+workspaces+chat regression | **120/120** (with notifications file) |
| `test/test_connected_navigation.py` (new, 21 tests) | **21/21** |
| `test/test_connected_notif_sse.py` | **13/13** (key-count assertion updated 26→27 for the new nav key — count maintenance, not weakening) |
| `test/test_connected_shell.py` | **12/12** |
| `tools/test_connected.py` | **72/72** |

New coverage: destination validation (bad kind/id/injection/None), metadata→destination mapping, window reuse + new-window pending_nav, toast policy (category/priority/read/dedupe/malformed/no-secret-in-args), XML escaping, unavailable-toast degradation, subscribe regression. During testing one pre-existing timing flake in `test_multiple_listeners_all_receive` appeared once under load and passed on rerun; a stray `mock.Mock` client in my own regression test was replaced with an idle fake to remove the thread crash.

## 8. ARM64 / Windows 11 verification status

- **Verified live:** winrt toast stack imports and `show()` returns `True` on this machine (probe toast rendered during Phase A spike); all Python logic unit-tested.
- **NOT VERIFIED:** toast click activation/deep-link (impossible unpackaged — documented limitation); behavior when Connected window is closed but process alive (toasts still fire — service is process-level, window-independent — but not exercised end-to-end live); notification arrival while app minimized (same code path, assumed working).
- **NOT VERIFIED live:** end-to-end SSE→toast→in-app-open with the real backend (requires a second account to generate a real notification; single-account production untouched per scope).

## 9. Known limitations

1. Toast clicks do not navigate (unpackaged COM limitation) — use the in-app Open action.
2. No toasts when MarwanaOS is not running.
3. `colleague`/`notification` destinations resolve to tab-level navigation only (no profile/detail view exists yet).
4. `document` deep link opens the shared-doc flow with only `doc_id`; documents referenced inside a specific conversation open via conversation destination instead.
5. `metadata` is now exposed in `NotificationOut` — only backend-written hint fields exist today; any future sensitive metadata must be added to an allowlist before storing.

## 10. Changed-file inventory (all uncommitted)

- `backend/schemas/notifications.py`, `backend/api/v1/notifications.py`, `backend/services/share_service.py`, `backend/tests/test_notifications.py`
- `core/connected/navigation.py` (new), `core/connected/toast.py` (new), `core/connected/notifications.py`
- `ui/connected_window.py`, `ui/notifications_window.py`
- `locales/en.json`, `locales/nl.json` (`connected.nav_unavailable` only)
- `test/test_connected_navigation.py` (new), `test/test_connected_notif_sse.py` (count bump)
- this report

## 11. Commit-readiness

Backend + client + tests + locales form one coherent feature; locales again contain unrelated WIP, so a scoped commit would need the same crafted-patch technique as `7eedca7`. **Awaiting owner approval — nothing committed.**
