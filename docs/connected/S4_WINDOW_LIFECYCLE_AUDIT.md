# S4 — Connected Window Lifecycle Audit

**Project:** MarwanaOS Connected
**Target:** Stable MarwanaOS 1.0.0
**Work package:** S4 (read-only forensic audit)
**Date:** 2026-12-04
**Machine:** Samsung Galaxy Book4 Edge ARM64 (primary dev/test laptop)

**Scope discipline:** This document is the *only* file added by S4. No product
code, tests, WIP, or configuration was modified. No commits, pushes, or S5 work.

---

## 1. Executive summary

A full lifecycle audit of every Connected desktop window was performed using
static call-chain analysis plus **three runtime reproductions** against the
isolated S2/S3 test backend (fresh SQLite, port 8899).

**Three defects were reproduced at runtime:**

| # | Finding | Window | Severity | Confidence |
|---|---|---|---|---|
| F1 | SSE stream + AI-cancel never run on close — `WM_DELETE_WINDOW` is unreachable on `overrideredirect` windows; the real close path (`close_managed_window → destroy()`) only triggers `<Destroy>` → `_closed`. Stream thread reconnects indefinitely; `on_event`/`on_status` stay bound to the dead controller. | Chat | MEDIUM | HIGH (reproduced) |
| F2 | No multi-instance guard + shared `chat_service.on_event/on_status` is last-writer-wins → with two Chat windows open, only the newest receives realtime events; the older one degrades to the 30 s REST poll. | Chat | MEDIUM | HIGH (reproduced) |
| F3 | ~15 mutation `done` callbacks in Workspaces lack the `_closed` guard that the read paths have → `TclError: bad window path name` reproduced when a worker completes after window destroy. Same defect class as S3-C, in a different window. | Workspaces | MEDIUM | HIGH (reproduced) |

**Potential (static-only) risks** of the same race class exist in
Notifications (one unguarded `after(300)`), Account (several unguarded `_done`s
+ a 450 ms debounce timer), and the Owner Console tab modules (raw
`after(0, …)` with almost no `winfo_exists` guards). None were reproduced;
all are narrow timing windows producing Tk `bgerror` noise rather than data
corruption.

**Verified safe:** Invitations and Share (S3 `_deliver`/`_closed` pattern
covers every async path), Notifications' main load/poll paths,
`auth_gate`/`account_auth` listener cleanup, `window_manager` registry
cleanup, toast lifecycle, and the S3 reference pattern itself.

**Bottom line:** no CRITICAL or HIGH defects. The lifecycle architecture is
broadly sound; the residual risk is *pattern drift* — three different
guard styles coexist and the newest window (Workspaces mutations) missed
the guard entirely.

---

## 2. Audit goal & scope

Determine whether lifecycle risks comparable to the S2/S3 defects exist in
the other Connected windows, and whether shared infrastructure can produce
or amplify them. Methods: static inspection, call-chain analysis, callback/
subscription registration review, existing tests (S1–S3 artifacts), and
reproducible read-only runtime observation via a purpose-built probe
(`%TEMP%\s4_lifecycle_probe.py`, outside the repo — no test files added).

Out of scope: fixes, refactors, new tests, S5 recommendations beyond advice.

---

## 3. Repository baseline

- Branch `main`, HEAD `6372ac0` (unchanged since S3).
- `git status --porcelain`: **290 entries at audit start → 305 at report
  time.** The growth is the user's own parallel WIP (tutorials system in
  `apps/settings.py`, release-events R4 in `core/release_events.py`,
  `whiteboard/` math work, `tools/wb_workload.py`, etc.) — *not* audit output.
- Tracked modifications relevant to Connected at audit time:
  `ui/chat_window.py`, `ui/share_window.py` (S3, committed-to-worktree),
  `ui/workspaces_window.py` (+7), `ui/invitations_window.py` (+15) —
  the latter two diffs are **pre-existing uncommitted WIP** that already
  contained the `<Destroy>`/`_closed` guards (see §4). `ui/chat_display.py`
  is new untracked WIP.
- No Connected file was modified by S4.

---

## 4. Protected WIP

All parallel WIP (Math Studio, tutorials, release management, whiteboard,
desktop widgets, ~300 porcelain entries) was left untouched. The audit only
*read* files and ran the isolated test backend. The probe script lives in
`%TEMP%`, outside the repository.

---

## 5. Connected window inventory

| Window | File / class | Open route | Close routes | Async model | Lifecycle state | Reopen | Tests |
|---|---|---|---|---|---|---|---|
| My Account | `ui/account_window.py` `_AccountController` | `open_account_window` (singleton `_active_window`, focus-or-create) | chrome × → `close_managed_window→destroy`; `<Destroy>` resets singleton | `_post`+threads per action; auth listener | listener cleanup on `<Destroy>`; **no `_closed`** | dedup → focus existing | S2 D-phase, 66 connected tests |
| Chat | `ui/chat_window.py` `_Controller` | `open_chat_window` (no dedup) | chrome × → destroy; `WM_DELETE_WINDOW`→`_on_close` (**unreachable**, see F1) | `_bg`+`_post`; shared SSE stream; 30 s `_poll`; AI worker | `_closed`+`<Destroy>` (S3) | new instance each launch | S2 E/I/J/K, S3 stress |
| Workspaces | `ui/workspaces_window.py` `_Controller` | `open_workspaces_window` (no dedup) | chrome × → destroy; `WM_DELETE_WINDOW`→`_on_close` (same unreachability; harmless — only sets `_closed`) | `_bg`+`after(0,done)`; **no polling** | `_closed`+`<Destroy>` (WIP) | new instance | S2 F-phase |
| Invitations | `ui/invitations_window.py` `_Controller` | `open_invitations_window` (no dedup) | chrome × → destroy | `_bg`→`_deliver` guard | `_closed`+`<Destroy>` (WIP) | new instance | S2 G-phase, S3 stress |
| MarwanaOS Share | `ui/share_window.py` `_Controller` | `open_share_window` (no dedup) | chrome × → destroy | `_bg`→`_deliver` guard (S3) | `_closed`+`<Destroy>` (S3) | new instance | S2/S3 G-phase |
| Notifications | `ui/notifications_window.py` `_Controller` | `open_notifications_window` (no dedup) | chrome × → destroy | `_post`+threads; 60 s `_poll_once` self-terminating | **no `_closed`**; `winfo_exists()` guards | new instance | S2 H-phase |
| Owner Console | `ui/owner_console.py` `OwnerConsoleController` + tab modules `owner_{accounts,chat,invitations,notifications,share,workspaces}.py` | `open_owner_console` (admin-gated) | chrome × → destroy | raw `window.after(0,…)`; 30 s `_dashboard_tick` (guarded) | **no `_closed`** | new instance | covered indirectly |
| Auth gate overlay | `ui/auth_gate.py` `install_gate`/`watch_auth` | per-window | n/a (child of host window) | `account_auth` listener → `after(0)` | listener removed on host `<Destroy>` | n/a | S2 D/I |
| Notification center panel | `ui/notification_center.py` | desktop drawer (app-lifetime object) | `close()`→`destroy` | `event_bus` subs (never removed, guarded) | `_is_open` flag | reopen rebuilds | S2 H/K |
| Toasts | `ui/toast.py` `ToastCard`/manager | transient | auto-dismiss/`_finish_destroy` | `after` progress timers | `_is_destroyed` flag | n/a | `tools/test_toast_shutdown.py` |

Not applicable / not Connected windows: `collab.py` SSE service is **not
imported by any `ui/` or `apps/` module** (dead code path — INFO).

---

## 6. Lifecycle architecture

Three distinct guard styles coexist:

1. **`_closed` flag + `<Destroy>` binding + guarded deliver** — Chat, Share
   (S3), Workspaces & Invitations (pre-existing WIP). Callbacks check the
   flag before touching widgets; `<Destroy>` catches *every* destroy path
   including programmatic `destroy()`.
2. **`winfo_exists()` guards inside each callback** — Notifications,
   Account (partial), Owner Console dashboard tick.
3. **No guard at all** — Owner tab modules' raw `after(0, done)` callbacks;
   scattered unguarded timers (`after(300)`, `after(450)`, `after(1200)`).

Shared infrastructure:

- `core/window_manager.py`: `register_window` binds `<Destroy>` →
  `_discard_window` (registry cleanup ✓), installs `overrideredirect`
  chrome whose × button calls `close_managed_window → window.destroy()`.
  `WM_DELETE_WINDOW` is therefore **never invoked** for managed windows —
  any app relying on its protocol override for cleanup has dead cleanup.
- `core/connected/chat.py`: module-level `chat_service` singleton owns one
  SSE thread and single `on_event`/`on_status` slots.
- `core/connected/auth.py`: `account_auth` listener list; every consumer
  removes its listener on `<Destroy>` ✓.
- `ui/auth_gate.py`: pending-return single-slot state; gate listeners
  removed on `<Destroy>` ✓.

---

## 7. S3 reference pattern assessment

The S3 pattern (`_closed` + `<Destroy>` + `_deliver`/`winfo_exists` +
`_post` no-op on dead window) is **structurally correct**: `<Destroy>` is
the only signal that fires on *all* close paths (protocol, chrome ×,
programmatic destroy, parent teardown), and guarding at delivery time —
not at schedule time — covers the "scheduled while alive, fired after
death" race that `winfo_exists`-at-post alone misses.

It is *not* universally required: windows with no async work need nothing;
windows whose every callback already guards `winfo_exists()` (Notifications
main paths) are adequately covered. The pattern is a good candidate for a
shared helper (§24, S5-D) but copying it blindly is unnecessary.

---

## 8. Chat assessment — **REPRODUCED DEFECTS F1, F2**

### F1 — stream/cancel leak on close (MEDIUM / HIGH)

`_on_close` (`_cancel_ai` + `chat_service.stop_stream`) is bound only to
`WM_DELETE_WINDOW`. Managed windows are `overrideredirect`; the chrome ×,
taskbar close, and `close_managed_window` all call `window.destroy()`
directly → `_on_close` **never runs on any real close path**.
`<Destroy>` sets `_closed` (S3) so UI callbacks safely no-op, but:

- the daemon SSE thread keeps its reconnect loop alive indefinitely
  (bounded ~15 s backoff) with `on_event`/`on_status` bound to the dead
  controller;
- an in-flight AI request is never cancelled (`_ai_done` discards the
  result via `_closed`, so no corruption — wasted work only);
- after logout the stream also keeps retrying with dead credentials.

**Runtime proof (probe P1):** stream thread `is_alive()=True` while open
*and* 4 s after `destroy()`; `on_event.__self__` still the dead controller.
Reopen recovers because `start_stream` is idempotent and `_start`
re-registers callbacks — so the leak is invisible until resource use is
measured. No crash, no stale-UI writes.

### F2 — multi-instance realtime loss (MEDIUM / HIGH)

`open_chat_window` has no dedup; `chat_service.on_event/on_status` are
single slots. **Probe P2:** with two Chat windows open, `on_event.__self__
is` the *second* window's controller — the first window receives no SSE
events at all (its 30 s `_poll` REST refresh masks this partially; its
status label also freezes). Double polling results. Reproduced
 deterministically.

### Otherwise verified

`_poll` reschedules only while `not _closed` ✓; `_on_event`/`_handle_event`/
`_ai_done`/`_ai_failed`/history paths all guard `_closed` ✓; `_post`
swallows scheduling on dead windows ✓; `<Destroy>` covers programmatic
destroy ✓ (S3 stress suite green).

---

## 9. Share assessment — VERIFIED SAFE

Post-S3: `_closed` + `<Destroy>` + `_deliver` guard wraps *every* `_bg`
callback; no timers, no subscriptions beyond `watch_auth` (self-cleaning).
S3 GUI suite exercised open/refresh/close/reopen + rapid destroy cycles —
zero exceptions. No residual risk identified.

---

## 10. Workspaces assessment — **REPRODUCED DEFECT F3**

Read paths are guarded (`_list_done`, `select().done`, `finish` all check
`_closed`), and `_bg`'s `after(0)` raises on an already-dead window. **But
~15 mutation callbacks do not check `_closed`:** create, invite,
invite_revoke, member_role, member_remove, leave, project_create/archive/
restore, resource_link/unlink, update, transfer, archive, restore, delete,
chat_link — their `done` handlers call `self.select(...)`, `self._err(res)`
(`messagebox.showerror` on a dead parent) or `messagebox.showinfo` directly.

**Runtime proof (probe P3):** patched `workspace_service.member_remove` to
sleep 2.5 s, invoked `_remove_member`, destroyed the window mid-flight →
`report_callback_exception` captured
`TclError: bad window path name "…!ctkscrollableframe"` — the identical
signature of S3 defect C, in a window S3 did not touch.

Impact: Tk `bgerror` noise; a `messagebox` may attempt to parent to a dead
window. No data corruption (the server-side mutation already committed —
correct). Severity MEDIUM because it is reproduced and systematic across
all mutation paths, though the trigger window is small.

---

## 11. Invitations assessment — VERIFIED SAFE (static)

Identical architecture to Share: `_closed` + `<Destroy>` + `_deliver`
wraps every `_bg` result; no timers; `watch_auth` self-cleans. Exercised
by S2 G-phase and S3 `sibling.teardown_stress` (rapid destroy cycles, clean
stderr). No residual risk identified.

---

## 12. Notifications assessment — POTENTIAL RISK (static)

Good coverage: every `_done`/`_poll_once` guards `winfo_exists()`; the 60 s
poll reschedules only inside the guarded `_done` → self-terminates on
destroy; prefs-dialog callbacks guard `dlg.winfo_exists()`.

Residual (narrow):

- `notifications_window.py:427` — `_action`'s worker calls
  `self.window.after(300, self._apply_filters)` with **no existence check**;
  if the window dies within 300 ms of an archive/mark action,
  `_apply_filters → _load` touches `status_lbl`/`list_frame` → TclError
  bgerror. (The `after` call itself also runs off the Tk thread — same
  convention as `_post`, so not an independent defect.)
- `_render` via `watch_auth` is exception-wrapped by the gate ✓.

Severity LOW–MEDIUM, confidence MEDIUM (static; not reproduced — the 300 ms
window plus an in-flight action makes it rarer than F3).

---

## 13. Account / auth assessment — POTENTIAL RISK (static) + VERIFIED SAFE parts

Verified: singleton dedup with `<Destroy>` reset; auth listener removed on
`<Destroy>`; `avail_lbl`/`submit_btn` `_done`s guard `winfo_exists()`;
`install_gate`/`watch_auth` infrastructure cleans up correctly.

Residual (narrow): `_done` callbacks at lines ~556, ~605, ~648, ~676, ~686
(profile save, email-change request/confirm, sign-out, profile refresh)
touch `msg_lbl`/`mail_lbl`/`self._render()` **unguarded**; `_check_username`
scheduled via `after(450)` has no existence check before touching entries.
Same bgerror class as F3/NOTIF-1. Severity LOW (account window is
singleton and actions are user-paced; trigger requires destroy within the
callback flight time).

`auth_gate._pending` is a single slot — a second `request_login` overwrites
the first return target. INFO only: last-request-wins is reasonable UX.

---

## 14. Other windows & dialogs

- **Owner Console** (`owner_console.py` + `owner_*.py` tab modules): the
  console is a single toplevel hosting tabs; tab modules post raw
  `controller.window.after(0, _done, …)` with essentially **no**
  `winfo_exists` guards (0–4 occurrences per file vs dozens of callbacks).
  `_dashboard_tick` (30 s) *is* guarded and self-terminates; `_cancel_
  dashboard_refresh` exists and is called on view rebuild. Dialog
  `dlg.destroy()` paths are synchronous and safe. Same bgerror class as
  F3, on an admin-only surface. POTENTIAL RISK, MEDIUM confidence.
- **Notification center panel**: app-lifetime object; `event_bus`
  subscriptions are never removed but `_on_event_refresh` guards
  `_is_open` + `winfo_exists()`; `close()` nulls panel/win before destroy.
  VERIFIED SAFE (static).
- **Toast**: `_is_destroyed` flag + `winfo_exists` checks on every timer
  path; covered by `tools/test_toast_shutdown.py`. VERIFIED SAFE.
- **`collab.py`**: unreferenced by any window — NOT APPLICABLE (INFO:
  latent duplicate of the chat stream pattern if ever wired up).

---

## 15. Async callback audit (summary)

| Window | Callbacks guarded? | Evidence |
|---|---|---|
| Chat | Yes (`_closed` everywhere relevant) | static + S3 stress |
| Share | Yes (`_deliver`) | static + S3 GUI |
| Invitations | Yes (`_deliver`) | static + S3 stress |
| Workspaces read | Yes (`_closed`) | static |
| Workspaces mutations | **No — F3 reproduced** | probe P3 |
| Notifications | Mostly (`winfo_exists`); one `after(300)` gap | static |
| Account | Partial (label-level guards only) | static |
| Owner console/tabs | Mostly **no** | static |
| Toast / notif-center | Yes | static + tests |

All worker→GUI returns use `window.after(0, …)`; scheduling on a dead
window raises and is caught everywhere checked. The residual risk is
*queued-before-death* events, which only an existence/`_closed` check
inside the callback covers.

---

## 16. Timer & polling audit

| Timer | Window | Self-terminates on destroy? |
|---|---|---|
| `_poll` 30 s | Chat | Yes (`_closed` check at entry) |
| `_poll_once` 60 s | Notifications | Yes (`winfo_exists` before reschedule) |
| `_dashboard_tick` 30 s | Owner console | Yes (`winfo_exists`) |
| `after(450)` username check | Account | **No guard** — POTENTIAL |
| `after(300)` post-action refresh | Notifications | **No guard** — POTENTIAL |
| `after(1200)` view rebuild | Owner console (pw change) | **No guard** — POTENTIAL |
| toast progress/dismiss | Toast | Yes (`_is_destroyed`) |

No duplicate-timer accumulation found on reopen (each window instance
schedules its own; dead instances' timers die with their guards).

---

## 17. Subscription & event audit

- `account_auth` listeners: every consumer (`watch_auth`,
  `install_gate`, account `_bind_auth_state`) removes on `<Destroy>` —
  verified in `auth_gate.py:225-229,345-350`, `account_window.py:160-166`.
  No leak across reopen.
- `event_bus`: only `notification_center` subscribes (4 events,
  app-lifetime object, guarded handler). Connected windows do not subscribe.
- `chat_service.on_event/on_status`: single-slot, **not** ref-counted —
  root cause of F2; stale bindings are inert (`_closed`/`_post` guards)
  but occupy the slot until the next Chat open.
- `auth_gate._pending`: single-slot, last-wins — INFO.

---

## 18. Cross-window risks

1. **Shared-service callback ownership (F2)** — architectural: any future
   second consumer of `chat_service` inherits the same last-writer-wins
   semantics. Local to chat today.
2. **Close-path bypass (F1)** — architectural: *any* window that puts
   cleanup in `WM_DELETE_WINDOW` instead of `<Destroy>` has dead cleanup,
   because `overrideredirect` chrome never emits it. Workspaces' `_on_close`
   is harmless (only sets `_closed`, duplicated by `<Destroy>`), but the
   pattern is a trap for future windows.
3. **Guard-style drift** — three coexist; F3 proves the weakest-covered
   window (Workspaces mutations) shipped the defect. Not an infrastructure
   bug — a consistency/coverage gap.
4. Account-state propagation across windows is healthy: `account_auth`
   transitions reach every open window exactly once; logout re-gates all
   (S2 `I.logout_propagation` PASS).

---

## 19. Risk matrix

| ID | Window / location | Category | Severity | Confidence | Evidence | User impact | Next step |
|---|---|---|---|---|---|---|---|
| F1 | `ui/chat_window.py:117,127-134` + `core/window_manager.py:349,896-949` | close-path bypass → resource leak | MEDIUM | HIGH | probe P1 runtime | SSE reconnect loop + uncancelled AI run after every Chat close; invisible until resource audit | S5-B |
| F2 | `ui/chat_window.py:83-91,154-157` + `core/connected/chat.py:306` | shared callback ownership, no dedup | MEDIUM | HIGH | probe P2 runtime | 2nd Chat window steals realtime from 1st (30 s poll masks); double polling | S5-B |
| F3 | `ui/workspaces_window.py` ~15 mutation `done`s (e.g. 698-708, 713-741, 677-678) | async callback after destroy | MEDIUM | HIGH | probe P3 runtime TclError | bgerror noise; possible dead-parent messagebox; no corruption | S5-B |
| R1 | `ui/notifications_window.py:427` | unguarded `after(300)` | LOW–MED | MEDIUM | static | rare TclError bgerror | S5-B |
| R2 | `ui/account_window.py:556,605,648,676,686,344` | unguarded `_done`/debounce | LOW | MEDIUM | static | rare TclError bgerror | S5-B/C |
| R3 | `ui/owner_*.py` (~30 callbacks) + `owner_console.py:1461` | unguarded `after(0)`/`after(1200)` | LOW–MED | MEDIUM | static | same on admin surface | S5-B/C |
| I1 | `core/connected/collab.py` | unused SSE service | INFO | HIGH | grep: no importers | none today; latent if wired | note only |
| I2 | `auth_gate._pending` single-slot | shared state | INFO | HIGH | static | last login request wins | none |

No CRITICAL or HIGH findings.

---

## 20. Test coverage & evidence

- **Runtime reproductions (this audit):** `%TEMP%\s4_lifecycle_probe.py`
  against isolated backend (port 8899, fresh SQLite):
  - P1: stream `is_alive()` True after destroy → F1.
  - P2: `on_event.__self__.window is winB` → F2.
  - P3: `report_callback_exception` captured
    `TclError: bad window path name "…!ctkscrollableframe"` → F3.
- **Existing evidence:** S2 suite (41 GUI scenarios), S3 stress phases,
  `tools/test_connected.py` (66), backend 338 — all green post-S3.
- **Not executed:** notification/account/owner race reproductions (narrow
  windows; static evidence deemed sufficient for POTENTIAL labels);
  no new tests added per scope.

---

## 21. Confirmed defects

| ID | Status label | Summary |
|---|---|---|
| F1 | **REPRODUCED DEFECT** | Chat SSE stream + AI cancel unreachable on real close path |
| F2 | **REPRODUCED DEFECT** | Second Chat window steals shared SSE callbacks |
| F3 | **REPRODUCED DEFECT** | Workspaces mutation callbacks unguarded → TclError on destroy mid-flight |

---

## 22. Potential risks (not reproduced)

R1 Notifications `after(300)`; R2 Account `_done`/debounce gaps; R3 Owner
console/tab callbacks — all the same bgerror class, all narrow timing
windows, all POTENTIAL RISK / MEDIUM confidence.

---

## 23. Not investigated / insufficient evidence

- Exact frequency of F3-class races in real usage (depends on backend
  latency; localhost made the window artificially easy to hit in P3 only
  because the service call was deliberately slowed — in production the
  window is milliseconds).
- Whether `messagebox.showerror` on a dead parent can produce a *visible*
  orphan dialog rather than a TclError — not reproduced.
- Owner console under real admin authentication (provisioning state
  unknown on this machine) — audited statically only.
- `ui/chat_display.py` (new untracked WIP) — appeared during the audit;
  not part of the Connected window set and excluded from scope.

---

## 24. Recommendations (advice only — no S5 started)

**S5-A (Critical/High remediation):** none — no CRITICAL/HIGH findings.

**S5-B (Medium lifecycle fixes), priority order:**

1. **F1** — move Chat's stream/cancel cleanup from `WM_DELETE_WINDOW`
   into the `<Destroy>` path (or a shared close hook), e.g. set
   `_closed` *and* call `stop_stream`/`_cancel_ai` from
   `_on_widget_destroy` when the toplevel dies. Also consider stopping
   the stream on sign-out.
2. **F3** — add the `_closed` early-return (or route through a guarded
   deliver) to Workspaces' mutation `done` callbacks; cheapest fix is a
   single guard inside `_bg`'s posted wrapper, matching Share's
   `_deliver`.
3. **F2** — either dedup Chat windows (focus existing, like Account) or
   make `chat_service` fan out to multiple subscribers / reference-count
   stream ownership.
4. R1–R3 — add `winfo_exists()`/`_closed` guards to the enumerated
   callbacks/timers (mechanical, low risk).

**S5-C (test coverage):** extend `S3.*.teardown_stress`-style scenarios
to Workspaces (mutation in flight + destroy), Notifications (action +
destroy within 300 ms), Account (profile save + destroy), and Owner
console tabs. The probe methodology used here is directly reusable.

**S5-D (shared lifecycle architecture):** justified *moderately* — three
guard idioms and one reproduced drift-defect argue for a small shared
helper (e.g. `ui/_lifecycle.py`: `bind_destroy(window, fn)` +
`post_guarded(window, fn, *a)`), adopted window-by-window rather than a
big-bang refactor. Not urgent.

Safe to defer: R1–R3 (bgerror noise only), I1/I2 (informational).

---

## 25. Final verdict

**Audit complete.** The Connected lifecycle architecture is fundamentally
sound — auth listeners, registry cleanup, toast, and the S3 pattern are
all correct. Three real defects were reproduced (F1 stream leak, F2
multi-window realtime loss, F3 workspaces mutation race), all MEDIUM,
all with clear minimal fixes. No CRITICAL/HIGH issues; no data-integrity
or security findings. Recommend a focused **S5-B remediation** of F1–F3
plus the cheap R1–R3 guards, with S5-C stress coverage — or, if release
pressure is low, folding these into the next Connected hardening pass.

A clean-ish audit is the honest result: the codebase is close, but the
close-path bypass (F1) is an architectural trap worth fixing before any
new window copies the `WM_DELETE_WINDOW` pattern.

---

## 26. Git status after completion

- Added by S4: `docs/connected/S4_WINDOW_LIFECYCLE_AUDIT.md` only.
- Probe script: `%TEMP%\s4_lifecycle_probe.py` (outside repo).
- All other porcelain entries (~305) are pre-existing/user WIP —
  untouched. No commits, pushes, tags, or releases.
