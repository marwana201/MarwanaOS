# WP-Connected-11A — Localization Hardening & Real-time Notifications

**Date:** 2026-12-11 · **Mode:** implementation, uncommitted.
**Baseline:** HEAD `9f3afe2`, ~533 porcelain entries (all preserved).

---

## 1. Preflight

- WP-Connected-10 audit re-read; findings S3/S4 + notification matrix
  addressed here.
- `locales/{en,nl}.json` are **tracked + modified** (WIP contains
  thousands of unrelated owner-console/math-studio/auto-update keys).
- Canonical i18n: `core/i18n.py` → `PROJECT_ROOT/locales/{lang}.json`
  at runtime; `MarwanaOS.spec` bundles `('locales','locales')` →
  packaged builds include whatever is committed.

## 2. Part A — Localization portability

**Root cause:** the 26 `connected.*` keys are correct and parity-clean
in the working tree, but live inside locale files dominated by unrelated
uncommitted WIP → they cannot ride a normal file-level commit.

**Verification performed:**
- en: 26 keys, nl: 26 keys, **zero parity diff, zero empty values**.
- All 25 `tr("connected.*")` call sites in `connected_window.py`
  resolve to defined non-empty strings.
- Fallback chain confirmed: missing key → humanized key text (no crash,
  but untranslated) — exactly the clean-build symptom from WP-10.

**Required change (commit-time, NOT done):** a scoped commit adding
**only the 26 `+`-lines per locale file** via crafted patch (same
technique as the `app_registry.py` hunk in WP-9A). The keys are *not* a
single contiguous block — they interleave with `auto_update.*` /
`math_studio.*` WIP lines (en.json ~1854–1880), so naive line-range
staging would drag in unrelated keys. Proposed commit file list:

```
locales/en.json   (only +"connected.*" lines, 26 additions)
locales/nl.json   (only +"connected.*" lines, 26 additions)
test/test_connected_notif_sse.py::TestI18nConnectedKeys (regression guard)
```

No locale source files were modified by this WP — they were already
correct; portability is a **commit-boundary** problem, now documented
and guarded by test.

## 3. Part B — Notification SSE integration

**Backend contract (verified):** `GET /api/v1/notifications/stream` —
bearer auth via `get_current_auth`; emits `data: {"type":"notification",
"notification_id":...}` pings only (never content); `: heartbeat`
comments every ~25 s; per-user in-process pub/sub
(`services/notification_events.py`); inbox remains source of truth →
reconnects cannot duplicate or lose data. Limitation documented
backend-side: single-process registry (fine on Render's single worker).

**Client implementation** (`core/connected/notifications.py`):
- `subscribe(on_event, on_status)` / `unsubscribe(token)` /
  `listener_count()` — mirrors `ChatService` exactly (uuid tokens,
  multi-consumer fan-out, gen-invalidation, stop-when-empty).
- `_stream_loop`: token-or-refresh → `stream_sse("/notifications/stream",
  timeout=45, include_heartbeat=True)`; `AuthError` → one refresh retry;
  `OfflineError`/timeout/EOF → exponential backoff 1 s→30 s; statuses
  `connecting|online-via-heartbeat|reconnecting|offline|signed_out`.
- `_heartbeat` events mark `_sse_connected=True` (proof of live idle
  connection); `notification` pings dispatch to listeners; heartbeats
  never reach UI.
- `realtime_active()` exposes liveness for the polling gate.
- Tokens never logged; all dispatch on daemon thread `notif-sse`.

**`http.stream_sse` change:** new opt-in `include_heartbeat=False`
param yields `{"type":"_heartbeat"}` on `: heartbeat` comments.
Default preserves chat/collab contract — **backward compatible**.

**UI wiring:**
- `ui/notifications_window.py`: subscribes on open, unsubscribes on
  `<Destroy>`; SSE event → forced badge refresh + inbox reload
  (filters preserved via `_apply_filters`).
- `ui/connected_window.py`: subscribes alongside chat stream;
  `_on_notif_event` refetches inbox into the activity panel;
  unsubscribed in `_cleanup()`.

## 4. Part C — Polling fallback

- `notifications_window._poll_once(force=False)`: when
  `realtime_active()` is true, the periodic tick **skips the network
  call** and only reschedules — no duplicate polling while SSE healthy.
- SSE event → `_poll_once(force=True)` + `_apply_filters()` → immediate
  badge + list refresh.
- SSE failure → `realtime_active()` false → normal 60 s polling resumes
  automatically; when SSE reconnects (heartbeat) polling suppresses
  again. No aggressive loops: backoff caps at 30 s; signed-out idles at
  15 s.
- Render cold start: `OfflineError` → `offline` status → backoff retry;
  recovers when service wakes.

## 5. Security & session lifecycle

- SSE uses the same persisted session + `_token_or_refresh`; mid-stream
  `AuthError` triggers single refresh via existing `account_auth`.
- Revoked/expired session → `signed_out` status, 15 s idle retry, no
  token exposure (none logged anywhere).
- User isolation is server-side (`subscribe(user_id)`); client only
  ever sees its own pings.
- Stream threads are daemon, gen-guarded, and stop when the last
  subscriber leaves — verified by tests.

## 6. Test results

| Suite | Result |
|---|---|
| `test/test_connected_notif_sse.py` (new) | **13/13** |
| `test/test_connected_shell.py` | 12/12 |
| `tools/test_connected.py` | 72/72 |
| AST parse all touched files | OK |

New tests cover: subscribe/unsubscribe lifecycle, multi-listener fan-out,
heartbeat-vs-event dispatch, post-unsubscribe silence, gen invalidation,
offline status, AuthError→refresh, EOF reconnect, `realtime_active`
gating, `poll_unread` without stream, i18n parity/count/usage.

## 7. Remaining limitations

- Backend SSE is per-process; a multi-worker deployment would need a
  shared broker (documented backend-side, single worker on Render).
- `notifications_window` subscribes even when signed out → stream thread
  idles at 15 s retry until auth (same pattern cost as chat; acceptable).
- Windows toast notifications & deep-links: explicitly out of scope.
- Activity panel in connected_window refreshes on ping; badge count in
  that window is chat-driven (`_refresh_badges`) — unchanged.
- i18n portability still requires the scoped locale commit (§2).

## 8. Changed-file inventory

| File | Change |
|---|---|
| `core/connected/http.py` | `include_heartbeat` opt-in param (+~10 lines) |
| `core/connected/notifications.py` | SSE subscribe/stream/fallback machinery (+~145 lines) |
| `ui/notifications_window.py` | subscribe/unsubscribe, SSE-event refresh, poll suppression (+~45) |
| `ui/connected_window.py` | notif subscription, `_on_notif_event`, cleanup, `_activity_inner` (+~35) |
| `test/test_connected_notif_sse.py` | NEW — 13 tests |

No locale files, no unrelated WIP touched.

## 9. Commit-readiness

- **Code changes:** ready for owner-approved commit (5 files above).
- **i18n keys:** ready as a *separate* narrowly-scoped commit via crafted
  patch (26 `+` lines × 2 files) — do NOT stage whole locale files.
- Suggested message: `feat(connected): realtime notification SSE + polling fallback`

*No commits/pushes/tags/releases/deploys; no production data or sessions
modified; all unrelated WIP preserved.*
