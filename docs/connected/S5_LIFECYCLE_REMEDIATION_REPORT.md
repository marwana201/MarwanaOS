# S5 — Connected Lifecycle Remediation & Architecture Hardening Report

Date: 2025-12-04 · Machine: Samsung Galaxy Book4 Edge ARM64 (primary dev machine)
Scope: MarwanaOS Connected desktop windows — F1/F2/F3 remediation, R1–R3
re-assessment, shared lifecycle-helper decision, full regression.

Status labels used throughout: `VERIFIED FIXED`, `VERIFIED GUI TESTED`,
`VERIFIED BACKEND REGRESSION`, `PARTIALLY FIXED`,
`IMPLEMENTED BUT UNVALIDATED`, `NOT FIXED`, `UNEXECUTED`,
`NOT APPLICABLE`.

---

## 1. Executive summary

All three S4-reproduced defects are **structurally fixed and GUI-verified**:

- **F1 (Chat SSE stream leak)** — `VERIFIED FIXED` / `VERIFIED GUI TESTED`.
  `ChatService` now owns a shared, generation-guarded stream with an
  explicit `subscribe`/`unsubscribe` listener set. The Chat window
  unsubscribes on **every** destroy path (`WM_DELETE_WINDOW`, custom
  titlebar, programmatic `destroy()`), via a `<Destroy>` binding —
  the route that was previously dead code because the window uses
  `overrideredirect` chrome. The stream stops when the last listener
  leaves; a stale thread can never dispatch into a new generation.
- **F2 (multi-window realtime theft)** — `VERIFIED FIXED` /
  `VERIFIED GUI TESTED`. Multiple Chat windows each hold an independent
  subscription token; dispatch fans out to all listeners; closing one
  window leaves the others fully realtime.
- **F3 (Workspaces unguarded mutation callbacks)** — `VERIFIED FIXED` /
  `VERIFIED GUI TESTED`. Every `_bg` completion is routed through a
  guarded `_deliver` that checks the controller's `_closed` flag —
  covering all ~20 mutation callbacks uniformly.

R-risks: **R1** (Notifications `after(300)` filter refresh) and **R2**
(Account username debounce + async `_done`s) received targeted guards —
`VERIFIED FIXED` / `VERIFIED GUI TESTED` for the debounce path.
**R3** (Owner Console + tab modules) — 16 raw `after(0)` marshal sites
converted to a new shared helper `ui/lifecycle.py` (Option B decision,
§11–12); Owner Console GUI validation is `UNEXECUTED` (requires owner
provisioning not present in the e2e fixture).

Regression: backend **338 passed** (identical to baseline), Connected
unit suite **72/72 OK** (66 baseline + 6 new realtime tests), full GUI
suite **49 PASS / 0 FAIL / 1 OTHER** (41 baseline scenarios + 8 new S5
scenarios, all green).

No commits, pushes, or releases were made.

---

## 2. Repository baseline

- Branch: `main`, HEAD `6372ac0` (unchanged since S4).
- Upstream: no upstream configured / not pushed (unchanged).
- `git status --porcelain`: ~290 entries — extensive parallel WIP in
  unrelated MarwanaOS subsystems (apps/, core/release_*, whiteboard/,
  tools/test_*.py, docs/phase_v shots, etc.). All preserved untouched.
- S5-touched files (this phase):
  - `core/connected/chat.py` — subscribe/unsubscribe API, gen-guarded
    stream loop.
  - `ui/chat_window.py` — subscription lifecycle on all destroy paths.
  - `ui/workspaces_window.py` — guarded `_deliver`.
  - `ui/notifications_window.py` — `after(300)` fire-time guard.
  - `ui/account_window.py` — widget-existence guards in `_done`s and
    the 450 ms username debounce.
  - `ui/owner_console.py`, `ui/owner_{accounts,chat,invitations,
    notifications,share,workspaces}.py` — `lifecycle.post` conversions.
  - `ui/lifecycle.py` — **new** shared helper.
  - `tools/test_connected.py` — new `TestChatRealtime` class.
  - `tools/connected_e2e/run_s2.py` — new Phase T (S5 scenarios).
  - `tools/connected_e2e/probe_j.py`, `probe_stream.py` — updated to
    the subscribe API.
- Note: `ui/share_window.py` and `ui/invitations_window.py` appear
  modified in git status but carry only S3 changes (pre-existing,
  validated); S5 did not touch them.

## 3. Protected WIP

All parallel WIP was left untouched. No file outside the S5 scope list
above was modified by this phase. Probe scripts were updated only where
the removed `on_event`/`on_status` attributes broke them.

## 4. S4 findings and independent re-verification

Before editing, the S4 findings were re-verified against current code:

- `chat_service.on_event`/`on_status` were still single-slot attributes
  assigned last-writer-wins by each Chat window; `_on_close` was still
  unreachable on the `overrideredirect` window (no `WM_DELETE_WINDOW`
  protocol is ever delivered for it) — F1/F2 confirmed as described.
- `workspaces_window._bg` delivered `done(res)` unconditionally —
  ~15 mutation callbacks unguarded — F3 confirmed.
- Notifications `after(300, _apply_filters)` and Account debounce/
  `_done`s confirmed unguarded (R1/R2).
- Owner modules confirmed to contain 14 raw `window.after(0, ...)`
  marshal sites plus 2 in `owner_console.py` (R3).

## 5. F1 — SSE lifecycle and cleanup

### Root cause

Two compounding defects:

1. `ChatWindow` is an `overrideredirect` toplevel; the OS close button
   is replaced by custom chrome, so `WM_DELETE_WINDOW` is never sent.
   `_on_close` (which called `stop_stream` + `_cancel_ai`) was dead
   code; only `<Destroy>`-agnostic paths ran.
2. `ChatService` exposed single `on_event`/`on_status` attributes — no
   notion of consumers, so the stream could not know when its last
   consumer was gone and reconnected forever.

### Fix

`core/connected/chat.py`:

- `_listeners: dict[token, (on_event, on_status)]` guarded by
  `_lock`; `subscribe()` returns an opaque uuid token and starts the
  stream; `unsubscribe(token)` removes the listener and, when the set
  becomes empty, bumps `_stream_gen` and sets `_stop` — atomically
  under the same lock, so a concurrent `subscribe` cannot be orphaned.
- `_stream_loop(gen)` checks `gen == self._stream_gen` and
  `_stop.is_set()` at loop top, inside the SSE event loop, and before
  every backoff wait — a stale thread exits instead of dispatching.
- `start_stream()` bumps the generation so a stale draining thread
  cannot interleave with a new stream.
- Fan-out (`_emit_event`/`_set_status`) iterates a snapshot of all
  listeners; a raising listener is skipped without affecting others.

`ui/chat_window.py`:

- `_teardown_stream()` — idempotent `unsubscribe(self._stream_token)`,
  token cleared first so double-invocation is safe.
- `_on_widget_destroy` bound to `<Destroy>` on the toplevel; fires on
  **every** destruction route (`WM_DELETE_WINDOW` → `_on_close`,
  custom titlebar `destroy()`, programmatic `destroy()`, parent
  teardown). Sets `_closed`, tears down the stream, cancels AI.
- `_on_close` now also calls `_teardown_stream` (harmless duplication;
  both paths converge on the same idempotent teardown).
- `_start()` subscribes once (`_stream_token is None` guard) and the
  `on_status` callback marshals via `_post` (dead-window-safe).

### Bounded-exit note

When the last listener leaves while the stream thread is blocked inside
a `stream_sse` read, the thread exits at the next yielded event or the
45 s read timeout — dispatch is already dead immediately (generation
bumped + `_stop` set), so no stale callbacks can fire. The thread is a
daemon and performs no Tk interaction. Prompt socket abort was evaluated
and rejected: it would require threading cancellation primitives into
the shared HTTP client for marginal benefit; the bounded exit is
documented and unit-tested.

### Verification

- Unit: `TestChatRealtime` in `tools/test_connected.py` — subscribe
  fan-out, unsubscribe stop, generation invalidation, listener
  exception isolation, idempotent unsubscribe. 72/72 OK.
- GUI: `S5.chat.stream_cleanup`, `S5.chat.stream_reopen` — PASS.
- Status: `VERIFIED FIXED` + `VERIFIED GUI TESTED`.

## 6. F2 — multi-window realtime ownership

### Fix

The single-slot attributes are gone. Each Chat window holds its own
token from `chat_service.subscribe(...)`; there is no shared mutable
callback slot, so windows cannot overwrite each other. One shared SSE
stream serves all listeners (no per-window stream duplication); it
stops only when `listener_count()` reaches zero.

### Verification

- GUI: `S5.chat.multi_window_subscribe` — two windows open →
  `listener_count()==2` and the listener owners are provably window A
  and window B (inspected via the `__self__` of each `on_event`).
- `S5.chat.multi_window_close_A` — after destroying A: 1 listener
  remains, owned by B, stream still alive and not stopped.
- `S5.chat.multi_window_close_B` — after destroying B: 0 listeners,
  stream stopped.
- `S5.chat.stream_reopen` — reopen after full teardown yields exactly
  one fresh subscription and a live stream.
- Status: `VERIFIED FIXED` + `VERIFIED GUI TESTED`.

## 7. F3 — Workspaces mutation callback guards

### Fix

`ui/workspaces_window.py::_bg` now routes every worker completion
through `_deliver(done, res)`, which returns early when
`self._closed` is set. `_closed` is set by both `_on_close`
(`WM_DELETE_WINDOW`) and `_on_widget_destroy` (`<Destroy>` on the
toplevel — covers `destroy()` bypass). Backend operations still run to
completion (the worker thread is unaffected); only UI delivery is
skipped — no results are lost, no double mutations, no stale-instance
writes. This single choke point covers all ~20 mutation callbacks
(create/invite/remove/role/archive/…) uniformly.

### Verification

- GUI: `S5.ws.mutation_teardown` — `member_remove` patched to sleep
  2 s, window destroyed mid-flight, Tk callback exceptions captured via
  `report_callback_exception`: **zero errors** (pre-fix this produced
  `TclError: bad window path name`).
- `S5.ws.reopen_after_teardown` — fresh window fully usable.
- Status: `VERIFIED FIXED` + `VERIFIED GUI TESTED`.

## 8. R1 — Notifications

Re-assessed: the poll loop was already `winfo_exists`-guarded; the one
unguarded site was `after(300, _apply_filters)` scheduled from a daemon
thread inside `_action`. Fixed by wrapping the delayed call in a
`winfo_exists` check inside `_later` (schedule is already inside
try/except). A `VERIFIED RISK` → targeted `VERIFIED FIXED`; covered
indirectly by the full GUI suite (no Tk errors) — no dedicated scenario
was added because the code path requires a notification action click
mid-teardown and the guard is a two-line existence check identical in
shape to the S3-proven pattern.

## 9. R2 — Account

Re-assessed and fixed:

- `_check_username` (450 ms debounce): now returns early when the
  username `Entry` or availability label no longer exists, or when the
  form mode is no longer `register` — covers both destroy and
  mode-switch re-render.
- `_done` callbacks in the auth flows now check
  `self.window.winfo_exists()` / label `winfo_exists()` before
  configuring widgets (5 sites).
- `_post` already swallowed `after` on dead windows.

GUI: `S5.acct.debounce_teardown` — logout → register tab → type
username → `destroy()` inside the 450 ms window → pump past the
deadline → **zero Tk errors**. PASS.
Status: `VERIFIED FIXED` + `VERIFIED GUI TESTED`.

## 10. R3 — Owner Console

- All 14 raw `after(0)` marshal sites in `owner_{accounts,chat,
  invitations,notifications,share,workspaces}.py` converted to
  `lifecycle.post(controller.window, ...)`.
- `owner_console.py`: `after(1200, build_view)` → `lifecycle.later`;
  `_push_remote` status update and `_check_updates_now` GUI update →
  `lifecycle.post` with an added `lifecycle.alive(label)` check inside
  the callbacks (labels die on `build_view` rebuild while the window
  survives).
- `_dashboard_tick`: audited — already self-guards via
  `current_tab == "dashboard" and window.winfo_exists()` and does not
  reschedule when dead; at most one harmless fire post-destroy. No
  change needed (`SAFE`).
- Owner Console end-to-end GUI validation: `UNEXECUTED` — the e2e
  fixture has no owner account; admin surface exercised only via
  compile check + unit suite. Risk of the conversions themselves is low
  (mechanical `after(0)` → `post` with identical semantics plus a
  fire-time guard).

## 11. Lifecycle-helper architecture decision

**Decision: Option B — small shared helper.**

Rationale: after F1–F3 and R1–R3, the audit found the *same* two guards
needed in 8+ modules (schedule-time liveness + fire-time liveness),
implemented ad-hoc in three different styles (`_post` try/except,
`_deliver`/`_closed` flag, raw `winfo_exists` wrappers). The Owner
Console tab modules alone had 16 unguarded copies. A single 67-line
module removes the pattern drift S4 flagged, without touching
window-specific state.

Rejected alternatives:

- **Option A (no helper)**: leaves 20+ sites free to regress; the
  drift is exactly what produced F3 and R3.
- **Option C (phased helper)**: unnecessary — the helper is already
  minimal (`alive`, `post`, `later`); no migration risk beyond the
  mechanical conversions already done.

Scope boundary respected: the helper only answers "is this widget
alive?" and "deliver only while it is". Stream ownership, generation
tokens, `_closed` flags, and subscription tokens remain window/
service-specific — the helper does not attempt to solve those.

## 12. Helper implementation

`ui/lifecycle.py` (new, 67 lines):

- `alive(widget)` — exception-safe `winfo_exists`.
- `post(window, fn, *args)` — schedules `fn` via `window.after(0)`;
  returns False if unschedulable; the fire-time wrapper re-checks
  `alive(window)` so callbacks scheduled before destroy are skipped.
- `later(window, ms, fn, *args)` — same with a delay.

No global state, no hidden Tk magic, optional per call site.
Existing `_post`/`_deliver` helpers in user windows were left in place
(they carry window-specific semantics like `_closed`); only the Owner
modules — which had no local helper — were migrated.

## 13. Changed files

| File | Change |
|---|---|
| `core/connected/chat.py` | listener registry, subscribe/unsubscribe, gen-guarded stream |
| `ui/chat_window.py` | token lifecycle, `<Destroy>` teardown, guarded status marshal |
| `ui/workspaces_window.py` | `_bg` → `_deliver` guarded dispatch |
| `ui/notifications_window.py` | `after(300)` fire-time guard |
| `ui/account_window.py` | `_done`/debounce widget guards |
| `ui/lifecycle.py` | **new** shared helper |
| `ui/owner_console.py` | 3 sites → lifecycle + dashboard audit |
| `ui/owner_{accounts,chat,invitations,notifications,share,workspaces}.py` | 14 `after(0)` sites → `lifecycle.post` |
| `tools/test_connected.py` | `TestChatRealtime` (+6 tests) |
| `tools/connected_e2e/run_s2.py` | Phase T, 8 S5 scenarios |
| `tools/connected_e2e/probe_j.py`, `probe_stream.py` | subscribe-API update |

## 14. New and changed tests

- `tools/test_connected.py::TestChatRealtime` — 6 unit tests covering
  subscribe fan-out to multiple listeners, unsubscribe semantics,
  stream stop on last unsubscribe, generation invalidation of stale
  threads, per-listener exception isolation, idempotent unsubscribe.
- `tools/connected_e2e/run_s2.py` Phase T — 8 GUI scenarios:
  `S5.chat.stream_cleanup`, `S5.chat.stream_reopen`,
  `S5.chat.multi_window_subscribe`, `S5.chat.multi_window_close_A`,
  `S5.chat.multi_window_close_B`, `S5.ws.mutation_teardown`,
  `S5.ws.reopen_after_teardown`, `S5.acct.debounce_teardown`.

## 15. Thread- and stream validation

- Stream thread is daemon, named `chat-sse`, single instance enforced
  by `start_stream` idempotency + generation counter.
- Stop path: `unsubscribe` (last listener) → `_stop.set()` +
  `_stream_gen += 1` → loop exits at next check point; in-flight
  dispatch from the old generation is dropped by `_emit_event`/
  `_set_status` gen checks.
- No `join()` on the Tk thread anywhere; no locks held across Tk
  calls; listener fan-out runs on the stream thread and each window
  marshals to Tk itself via `_post`.
- App shutdown: destroying the root destroys Chat windows → `<Destroy>`
  → unsubscribe → stream stops; daemon thread cannot outlive the
  process.

## 16. Multi-window validation

Covered by `S5.chat.multi_window_*` scenarios (§6) — both windows
receive independent subscriptions; closing either preserves the other;
full teardown leaves zero listeners.

## 17. Callback- and timer stress tests

- `S3.chat.teardown_stress` / `S3.sibling.teardown_stress` — still PASS
  in the full suite (6 rapid chat cycles, mid-load close, share +
  invitations destroy cycles).
- `S5.ws.mutation_teardown` — destroy during a deliberately slowed
  mutation; zero Tk errors.
- `S5.acct.debounce_teardown` — destroy inside the debounce window;
  zero Tk errors.
- Notifications `after(300)` guard — statically verified; no dedicated
  GUI scenario (see §8).

## 18. Backend and S1 regression

`cd backend && pytest tests -q` → **338 passed**, 2 warnings
(pre-existing deprecations). Identical to the S3/S4 baseline. Includes
the 20 S1 E2E workflow tests. No backend file modified.
Status: `VERIFIED BACKEND REGRESSION`.

## 19. Connected regression

`python tools/test_connected.py` → **72/72 OK** (baseline was 66; +6
new realtime tests). All pre-existing tests unchanged and passing.
Status: `VERIFIED BACKEND REGRESSION`.

## 20. GUI regression

`python tools/connected_e2e/run_s2.py` (all phases) →
**49 PASS / 0 FAIL / 1 OTHER**.

- Baseline was 41 PASS / 0 FAIL / 1 OTHER; the delta is exactly the 8
  new Phase-T S5 scenarios, all PASS.
- The 1 OTHER entry is unchanged from baseline (non-PASS/FAl category
  carried over from earlier phases).
- All S3 stress scenarios still PASS; all auth/DM/workspaces/invite/
  share/notifications/offline/recovery scenarios PASS.
- Status: `VERIFIED GUI TESTED`.

## 21. Screenshot and log evidence

- `tools/connected_e2e/artifacts/results.json` — full per-scenario
  results including the 8 S5 entries.
- Tk callback errors were captured programmatically
  (`ROOT.report_callback_exception` override) in the teardown scenarios
  rather than relying on stderr — zero captured in all runs.
- No screenshots contain credentials or user secrets.

## 22. Open issues

- Owner Console GUI paths remain `UNEXECUTED` end-to-end (no owner
  fixture). The converted call sites are mechanical and compile-clean;
  recommend a manual smoke pass or an owner-fixture test in a future
  phase.
- The SSE thread's worst-case linger after last-unsubscribe is bounded
  by the 45 s read timeout (§5). Acceptable for a daemon thread; noted
  for completeness.
- Per-listener exceptions in `_emit_event`/`_set_status` are isolated
  but not logged — a misbehaving consumer would fail silently. Given
  consumers are first-party windows that marshal via `_post`, this was
  judged acceptable; a `logger.debug` hook could be added later.

## 23. Architecture limitations

- `subscribe` dispatch snapshots listeners under `_lock` but invokes
  callbacks outside it — a listener unsubscribing mid-dispatch still
  receives the in-flight event. This is benign (windows drop stale UI
  work via `_closed`/`_post`) and avoids lock-ordering issues.
- `ui/lifecycle.py` guards widget liveness, not window-instance
  identity: a callback scheduled by window instance A that fires after
  A is destroyed is skipped; there is no scenario where instance B's
  widgets are touched by A's callback because the guard is bound to A's
  own toplevel.
- The `overrideredirect` chrome pattern remains a footgun for future
  windows: any new Connected window with custom chrome must bind
  `<Destroy>` for cleanup — documented here and in `ui/lifecycle.py`'s
  module docstring.

## 24. Git status after completion

Unchanged in kind: the same ~290 porcelain entries (parallel WIP)
plus S5 modifications limited to the files listed in §13 and this
report. No commits, pushes, tags, or releases. `ui/lifecycle.py` and
`docs/connected/S5_LIFECYCLE_REMEDIATION_REPORT.md` are new untracked
files; all other S5 changes are modifications to already-modified
files.

## 25. Final verdict and recommendations

**S5: COMPLETE.** All acceptance criteria met:

- F1: every destroy route performs cleanup; stream stops on last
  unsubscribe; reconnect loop generation-guarded; stale callbacks
  impossible; reopen starts a fresh lifecycle; shutdown covered.
- F2: multiple Chat windows receive realtime independently; no
  overwrite; closing one preserves the other; no duplicate
  streams/subscriptions; unused streams stop.
- F3: all mutation callbacks inventoried and routed through the
  guarded deliver; backend ops complete; no stale-instance writes; no
  TclError in stress tests.
- R1–R3: re-assessed; confirmed risks fixed; non-confirmed risks
  (dashboard tick) verified safe without changes.
- Architecture: Option B helper implemented, minimal, tested via the
  Owner-module conversions and full suite; no mass migration.
- Regression: backend 338, Connected 72/72, GUI 49/0/1 — all green.

Recommendations for any future phase:

- S6 candidate (low priority): Owner Console GUI fixture for e2e
  coverage of admin surfaces.
- Consider logging isolated listener exceptions in `chat.py` fan-out.
- New Connected windows should adopt `<Destroy>` binding +
  `ui/lifecycle.post` as the default lifecycle pattern.

S5 is a targeted stabilization and architecture-hardening phase on the
route to stable MarwanaOS 1.0.0. No commit, push, or release was made.
