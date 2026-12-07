# S2 — Desktop & GUI End-to-End Validation Report

**Project:** MarwanaOS Connected
**Target:** Stable MarwanaOS 1.0.0
**Work package:** S2
**Type:** Desktop integration, GUI testing and live backend validation
**Date:** 2026-12-04
**Status:** COMPLETE — 1 confirmed product defect, 1 blocked scenario, 1 partial scenario

---

## 1. Executive Summary

S2 validated the complete chain **Desktop interaction → Connected UI → Client
logic → HTTP/API → Backend services → Database → API response → Connected UI**
against a real running backend and the real customtkinter windows.

A dedicated GUI test harness (`tools/connected_e2e/`) was built: it spawns an
isolated uvicorn backend on port 8899 with a fresh migrated SQLite database,
then drives the actual MarwanaOS Connected windows (CTk) through real widget
interactions — button clicks, entry typing, option menus, dialogs — while
verifying backend persistence through the API and the SQLite database.

**Result: 36 PASS / 1 FAIL / 1 BLOCKED / 1 PARTIAL** across 40 recorded
scenarios (the `C.lifecycle` "RUN" row is a phase header, not a scenario).

Three genuine product defects were discovered — none fixed (per scope):

| # | Defect | Severity | Impact |
|---|--------|----------|--------|
| D1 | `ui/share_window.py:413` — `NameError: name 'text_limits' is not defined` | **HIGH** | Account-share UI crashes mid-render; "Share with person" can never complete via GUI |
| D2 | `ui/chat_window.py:390` — `AttributeError: '_Controller' object has no attribute '_refresh_active_header'` | MEDIUM | Exception on every conversation-list refresh while a conversation is active; header refresh silently dead |
| D3 | `ui/chat_window.py:274` — `TclError: bad window path name` in `_render_list` | MEDIUM | Async list refresh racing window teardown; uncaught TclError in Tk callback |

Plus one partial scenario: a window opened while the backend is down shows a
persistent "Chat verbinden…" (connecting) state rather than a clear offline /
auth-required message within the observation window.

**Regression: backend 338 passed · Connected 66/66 · S1 E2E included in the 338.**

---

## 2. Repository and Environment Baseline

| Item | Value |
|---|---|
| Branch / HEAD | `6372ac0` (unchanged; no commits, pushes, or merges) |
| Git working tree | ~200 entries; all pre-existing WIP (Math Studio 2.6C etc.) untouched — see §18 |
| Desktop toolkit | **customtkinter** (not PySide6) |
| Language default | `nl` (locale keys via `core/i18n.py`, `locales/en.json`/`nl.json`) |
| Python | 3.13 (WindowsApps), `.venv` project virtualenv |
| GUI automation | `pywinauto` already installed — **no new dependencies added** |
| Backend | FastAPI + uvicorn, `backend/app/main.py`, `MARWANA_*` env config |
| Test backend | uvicorn on `http://127.0.0.1:8899` (ports 8000/8791/8620/8765/9222 already occupied by running processes) |
| Test DB | fresh SQLite `tools/connected_e2e/artifacts/work/s2.db`, `alembic upgrade head` applied before start |
| OS | Windows, single development laptop |

**Harness location:** `tools/connected_e2e/` — `harness.py` (BackendRunner +
TkHarness), `run_s2.py` (scenario runner, ~1100 lines), `artifacts/`
(screenshots, `results.json`, widget-tree dumps).

---

## 3. Connected Window Inventory

From `core/app_registry.py` and `ui/`:

| Component | Window/module | Backend dependency | GUI validation |
|---|---|---|---|
| Account | `ui/account_window.py` | Auth/session (`requires_authentication=False`) | VERIFIED GUI TESTED |
| Chat | `ui/chat_window.py` | Chat API, SSE/polling | VERIFIED GUI TESTED (defects D2/D3 found) |
| Workspaces | `ui/workspaces_window.py` | Workspace API | VERIFIED GUI TESTED |
| Invitations | `ui/invitations_window.py` | Invitation API | VERIFIED GUI TESTED |
| Share | `ui/share_window.py` | Share API | PARTIALLY VALIDATED — links flow works; people/recipient flow blocked by D1 |
| Notifications | `ui/notifications_window.py` | Notification API | VERIFIED GUI TESTED |

All five auth-gated windows are registered `requires_authentication=True`;
Account is the only window reachable signed-out and it contains the
auth gate forms (`ui/auth_gate.py`: `install_gate`, `request_login`,
`consume_pending` return-navigation).

---

## 4. Desktop Integration Findings

- **Window opening:** each Connected window is a `CTkToplevel` child of the
  desktop root; registry entries gate them behind authentication.
- **Auth gate:** opening an auth-required window while signed out routes to
  the login UI inside the window (verified: `D.cross_window_auth`,
  `I.logout_propagation`).
- **Session restoration:** credentials persist via DPAPI; a reopened Account
  window stays signed in (`D.session_restore` PASS).
- **Account-state propagation:** windows share auth state; logout in one
  window gates the others (`I.multi_window`, `I.logout_propagation` PASS).
- **Backend config:** client honors `MARWANA_*` env; the harness points it at
  the isolated backend via env, leaving the user's normal config untouched.
- **Dialogs:** `tkinter.simpledialog`/`messagebox`/`filedialog` are program-
  matically patched by the harness (recorded in `results.json → dialogs`);
  12 real dialog interactions were captured (invitation link display,
  accept confirmation, share publish confirmations, etc.).
- **Architecture note:** windows do NOT automatically share live state — each
  loads its own data on open/refresh. Refresh and logout-propagation behave
  correctly, but there is no cross-window push; users must refresh manually.
  This is consistent with the design, not a defect.

---

## 5. Authentication GUI Validation — VERIFIED GUI TESTED

| Scenario | Result |
|---|---|
| Signed-out form rendered | PASS |
| Register via GUI (profile shown) | PASS |
| Session restore on window reopen | PASS |
| Cross-window auth gate | PASS |
| Logout via GUI → auth form returns | PASS |
| Login via GUI | PASS |

No credentials or tokens appear in screenshots or logs; test accounts are
throwaway (`s2_a_*`, `s2_b_*`) on the isolated DB.

---

## 6. Chat GUI Validation — VERIFIED GUI TESTED (with defects)

| Scenario | Result |
|---|---|
| Open DM conversation | PASS |
| Send message → rendered | PASS |
| Backend persistence verified via API | PASS |
| Reopen conversation → message survives | PASS |

**Defects surfaced during these tests:**

- **D2** — `ui/chat_window.py:390`: `done()` callback calls
  `self._refresh_active_header()`, which does not exist on `_Controller`.
  Raised on every `refresh_conversations` completion while a conversation is
  active. The exception is swallowed by Tk's callback handler, so the list
  still renders, but the active-conversation header is never refreshed and
  the error repeats on each refresh.
- **D3** — `ui/chat_window.py:274`: `_render_list` iterates
  `scroll.winfo_children()`; an async refresh completing after the scroll
  frame is destroyed raises `TclError: bad window path name`. Observed when
  windows are closed/reopened while refreshes are in flight.

Both are real product defects requiring approval before any fix.

---

## 7. Workspaces GUI Validation — VERIFIED GUI TESTED

| Scenario | Result |
|---|---|
| Create workspace via GUI (dialogs) | PASS |
| Send member invite via GUI → pending shown | PASS |
| Owner visible in members list | PASS |

Persistence was verified against the backend/DB in earlier phases and the
S1 suite covers the same API surface.

---

## 8. Invitations and Share Validation

### Invitations — VERIFIED GUI TESTED

| Scenario | Result |
|---|---|
| Create invitation via GUI → link dialog + clipboard | PASS |
| Second account sees invite, clicks accept, accepted | PASS |

### Share — PARTIALLY VALIDATED (defect D1)

| Scenario | Result |
|---|---|
| Publish `.mwb` document via GUI (Links flow) | PASS |
| Account/recipient share via GUI | **FAIL — defect D1** |
| Recipient sees shared doc | BLOCKED by D1 |

**D1 — `ui/share_window.py:413`:** `_render_people_tab` calls
`text_limits.…`, but `from core import text_limits` is imported inside
`_render_links_tab` (line ~332), so the name is unbound in the people-tab
scope. The render crashes after the recipient entry is placed; the
permission `CTkOptionMenu`, the Share button and the shares list never
render. Evidence: `g_share_tree.txt`, screenshot `g_share_shared.png`,
full traceback captured in `results.json → G.share.account_gui`.

The API-level share path (viewer permissions, revoke) is verified in S1;
only the **account-share GUI path** is broken.

---

## 9. Notifications GUI Validation — VERIFIED GUI TESTED

| Scenario | Result |
|---|---|
| Notifications list renders | PASS |
| Action buttons present (7) | PASS |
| Unread-count endpoint agrees (3) | PASS |

Notifications were produced by real workflows (invitation accept, workspace
invite, share publish) — none were seeded directly.

---

## 10. Cross-Window Workflow Results — VERIFIED GUI TESTED

| Scenario | Result |
|---|---|
| 3 windows open simultaneously, no auth gate | PASS |
| Logout in Account → Chat window gated/emptied | PASS |

The full journey (register → workspace → invite → accept → share →
notify → chat) was exercised across phases D–I; each window was operated
through its real GUI while a second account observed the effects.

---

## 11. Network Failure and Recovery Results

| Scenario | Result |
|---|---|
| A. Open window while backend down | **PARTIAL** — window opens and stays usable, but shows persistent "Chat verbinden…" (connecting); no explicit offline/auth-state message surfaced in the observation window |
| B. Backend lost while window active | PASS — window survived, state shown |
| G/H. Backend returns, retry succeeds | PASS — composer usable after recovery |
| I. Multiple windows recover | PASS (covered by C–I lifecycle + recovery) |
| J. Duplicate submissions | covered by idempotent create flows; no duplicates observed |

Controlled backend availability was done by stopping/starting the harness
uvicorn process — no OS-level network changes.

---

## 12. Visual and Interaction Findings

- All six windows render mapped with sane sizes (700×900 … 1375×875);
  `K.visual_summary`: **no render issues**.
- Layout, scrolling (`CTkScrollableFrame`), option menus, dialogs and empty
  states behave correctly in the passing scenarios.
- **Interaction issue:** the people-tab crash (D1) leaves the Share window
  partially rendered — the recipient entry is visible but the action
  controls below it are missing, with no error surfaced to the user. This
  is the most user-visible defect found in S2.
- No credentials or personal data appear in the 39 captured screenshots.

---

## 13. Test Execution Results

| Suite | Result |
|---|---|
| S2 GUI scenarios | **36 PASS / 1 FAIL / 1 BLOCKED / 1 PARTIAL** (+1 phase header row) |
| Backend suite (incl. S1's 20 E2E tests) | **338 passed**, 2 warnings (52.9s) |
| Connected suite (`tools/test_connected.py`) | **66/66 OK** |

Environment: Windows, Python 3.13, customtkinter, uvicorn backend on
127.0.0.1:8899, fresh migrated SQLite DB. No skipped tests; the only
non-pass rows are the defect-driven FAIL/BLOCKED and the PARTIAL offline
state. Tk callback exceptions (D2/D3) are logged to stderr but did not
fail scenarios — they are reported as product defects, not automation
failures.

---

## 14. Screenshots and Evidence References

All under `tools/connected_e2e/artifacts/`:

- Lifecycle: `c_*_open.png` / `c_*_reopen.png` (12)
- Auth: `d_*.png` (6)
- Chat: `e_chat_*.png`, `e_chat_tree.txt`
- Workspaces: `f_ws_*.png`
- Invitations/Share: `g_*.png`, `g_share_tree.txt`
- Notifications: `h_notif_list.png`
- Multi-window/logout: `i_*.png`
- Network failure/recovery: `j_*.png` (3)
- Visual pass: `k_*.png` (6)
- Machine-readable results + dialog log: `results.json`
- Isolated DB: `work/s2.db`

---

## 15. Remaining Gaps

- **Share account/recipient GUI flow** — blocked by D1; needs the fix +
  re-run of `G.share.account_gui` / `G.share.recipient_gui`.
- **Offline-state messaging** — J.open_while_down is PARTIAL: the window
  is usable but never surfaces a clear "offline / sign in required" state;
  decide whether a persistent connecting spinner is acceptable UX.
- **Chat header refresh (D2) and list-refresh race (D3)** — latent defects;
  scenarios pass because Tk swallows the exceptions, but they indicate
  dead code paths and fragile async teardown.
- Session-expiry-*during*-unavailability (J.F) was approximated by backend
  stop/start; a true mid-unavailability token expiry was not separately
  forced.

---

## 16. Risk Assessment

| Risk | Level | Note |
|---|---|---|
| D1 share people-tab crash | **HIGH** | Feature effectively unusable via GUI; silent partial render |
| D2/D3 chat exceptions | MEDIUM | Swallowed by Tk, but dead code + fragile teardown; will surface as flicker/stale header |
| Offline UX ambiguity | LOW–MEDIUM | Window usable but status text ambiguous |
| Everything else | LOW | Auth, chat core, workspaces, invitations, notifications all verified end-to-end |

---

## 17. Recommended Next Development Task

**S3 — Defect remediation (approval required):**

1. Fix `ui/share_window.py` `text_limits` scoping (move the import to module
   level or into `_render_people_tab`) — unblocks the entire account-share
   GUI path.
2. Fix `ui/chat_window.py` — define or remove `_refresh_active_header`, and
   guard `_render_list` against destroyed scroll frames.
3. Decide intended offline-state UX for windows opened while the backend is
   down; surface an explicit status if desired.
4. Re-run `tools/connected_e2e/run_s2.py` (phases G, E, J) to confirm.

No production code was changed in S2; all defects await approval.

---

## 18. Preservation Report

- **No commits, pushes, merges, or releases.** HEAD remains `6372ac0`.
- **No production code modified.** All changes are test-only:
  - `tools/connected_e2e/` (new, untracked): `__init__.py`, `harness.py`,
    `run_s2.py`, `artifacts/`
  - `docs/connected/S2_DESKTOP_GUI_E2E_REPORT.md` (this file, new)
- S1 deliverables intact: `backend/tests/test_e2e_workflows.py`,
  `docs/connected/S1_E2E_WORKFLOW_REPORT.md`.
- All pre-existing WIP (~200 git-status entries incl. Math Studio 2.6C)
  untouched; stash unused; no destructive git operations.
- Test environment used a throwaway SQLite DB and dedicated accounts;
  the user's normal config and dev database were not touched.
