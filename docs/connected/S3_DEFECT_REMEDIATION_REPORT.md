# S3 — Connected Defect Remediation & Full GUI Revalidation Report

**Project:** MarwanaOS Connected
**Target:** Stable MarwanaOS 1.0.0
**Work package:** S3
**Date:** 2026-12-04
**Machine:** Samsung Galaxy Book4 Edge ARM64 (primary dev/test laptop)

---

## 1. Executive summary

All four S3 items were remediated and revalidated against the real desktop GUI.

| Item | S2 result | S3 result | Status |
|---|---|---|---|
| Defect A — Share `text_limits` NameError | FAIL / BLOCKED | `G.share.account_gui` + `G.share.recipient_gui` PASS | **VERIFIED FIXED + VERIFIED GUI TESTED** |
| Defect B — Chat `_refresh_active_header` AttributeError | exception on refresh | header sync implemented, zero exceptions | **VERIFIED FIXED + VERIFIED GUI TESTED** |
| Defect C — Chat async teardown TclError | latent race | `<Destroy>`-bound `_closed` flag + `winfo_exists` guard; 6-cycle stress clean | **VERIFIED FIXED + VERIFIED GUI TESTED** |
| J.open_while_down — no offline/auth status | PARTIAL | explicit `offline`/`signed_out` status label + sticky-offline handling | **VERIFIED FIXED + VERIFIED GUI TESTED** |

Final verification:

| Suite | Result |
|---|---|
| S2/S3 GUI suite (`tools/connected_e2e/run_s2.py`, all phases) | **41 PASS / 0 FAIL** (42 rows incl. run header) |
| Backend suite (incl. S1 E2E) | **338 passed** |
| Connected suite (`tools/test_connected.py`) | **66/66 OK** |

No commits, pushes, releases, or dependency installs. No unrelated WIP touched.

---

## 2. Repository baseline & Git status

- Branch baseline commit at S2 start: `aceafc2`; HEAD at S3 start: `6372ac0`.
- `git status --porcelain`: ~212 entries at S2 audit; 250 at S3 completion — the delta is entirely the new untracked `tools/connected_e2e/` tree and the two S1/S2 report files plus pre-existing parallel WIP (Math Studio 2.6C etc.). No tracked files outside the four S3-touched files were modified by S3.
- Files modified by S3 (production code — explicitly authorized):
  - `ui/share_window.py` (+17/−2 effective: import hoist, `_closed` flag, `<Destroy>` binding, `_deliver` guard)
  - `ui/chat_window.py` (+90/−3: header sync, offline/auth status, lifecycle guard)
- Test/harness additions: `tools/connected_e2e/` (`harness.py`, `run_s2.py`, `probe_*.py`, `artifacts/`), `docs/connected/S3_DEFECT_REMEDIATION_REPORT.md` (this file).

---

## 3. Protected WIP & scope

Massive parallel WIP exists across `apps/` (Math Studio, calculators, etc.). S3 touched **only** `ui/share_window.py`, `ui/chat_window.py`, and files under `tools/connected_e2e/` / `docs/connected/`. `git diff` confirms no other tracked file was modified by this work package. No stash, reset, clean, checkout, or commit was performed.

---

## 4. S2 findings & independent reproduction

Before editing, each defect was reproduced through the real GUI harness:

- **A:** `G.share.account_gui` crashed inside `_render_people_tab` with `NameError: name 'text_limits' is not defined` — permission menu, Share button, and shares list never rendered. API path confirmed working via S1.
- **B:** opening a conversation then triggering `refresh_conversations` raised `AttributeError: '_Controller' object has no attribute '_refresh_active_header'`.
- **C:** `M(lambda w: w.destroy())` bypasses `WM_DELETE_WINDOW`; `after`-callbacks are interpreter-level and outlived the window → `TclError: bad window path name` in `_render_list`/`_post` chains.
- **J:** backend stopped while Chat open → window stayed usable but showed only the perpetual "Chat verbinden…" spinner state; no offline/auth distinction.

---

## 5. Defect A — Share GUI `text_limits` NameError

### Root cause

`from core import text_limits` existed only as a function-local import inside `_render_links_tab`. `_render_people_tab` used `text_limits` but had no import of its own → `NameError` after the recipient entry rendered, aborting the rest of the tab (perm menu, Share button, shares list).

### Fix (minimal, structural)

Moved the import to module top-level in `ui/share_window.py` and removed the redundant function-local import. No redesign; both tabs now share the same module-level symbol. Also added the same lifecycle protection as chat (`_closed` flag + `<Destroy>` binding + `_deliver` guard in `_bg`) because share shares the identical async-callback pattern.

### Verification

New GUI scenarios in `run_s2.py`:

- `G.share.account_gui` — publish a `.mwb` document via the GUI publish dialog, select it in the Links tab, switch to the **Personen** tab, enter the recipient username, render permission menu + Share button, click Share. PASS — buttons enumerated include `Delen`, perm menu, `Vernieuwen`.
- `G.share.recipient_gui` — second account opens Share → sees the shared document in its GUI list. PASS — cross-account visibility confirmed end-to-end.
- Existing `G.share.publish_gui` (document upload/publish) still PASS — S1 API workflows untouched.

Status: **VERIFIED FIXED, VERIFIED GUI TESTED, VERIFIED BACKEND PERSISTENCE** (share visible to recipient via real API-backed UI).

---

## 6. Defect B — Chat active header `_refresh_active_header`

### Root cause

`refresh_conversations`' done-callback called `self._refresh_active_header()` when `active_id` was set, but no such method existed — the header fields were never re-synced after list refreshes.

### Fix

Implemented `_refresh_active_header()` (~line 837): looks up the active conversation in the freshly fetched `self.conversations` list and merges `type/title/other_user/member_count/my_role` into `self.active_detail`. These are the same fields the header renders, so no extra detail request is needed. `_render_header()` + `_update_header_sub()` are only re-run when one of those fields actually changed — no double rendering, no state loss, no-op when nothing is active. Call is now unconditional (method itself guards on `active_id`/`_closed`).

### Verification

- Every chat scenario (`E.chat.*`, `I.multi_window`, `J.*`, `S3.*`, `K.chat.render`) exercised conversation open/select/send/reload paths — zero `AttributeError` in the run output.
- `S3.chat.teardown_stress` opens conversations, pumps list refreshes, closes mid-load, reopens — header remains correct on the fresh instance.
- Offline path also covered: header refresh during backend-down keeps last-known detail.

Status: **VERIFIED FIXED, VERIFIED GUI TESTED**.

---

## 7. Defect C — Chat lifecycle race (TclError on teardown)

### Root cause

Tk `after` callbacks live at interpreter level — destroying a toplevel does **not** cancel them. The harness (and any programmatic `destroy()`) bypasses the `WM_DELETE_WINDOW` protocol, so `_on_close`/`_closed` were never set on that path. Queued `_bg` workers then called `_post(...)` → widget-touching lambdas on dead windows → `TclError: bad window path name`. `_render_list` additionally iterated `winfo_children()` of a possibly-dead scroll frame.

### Fix (structural, minimal)

- `window.bind("<Destroy>", self._on_widget_destroy)` in `_Controller.__init__` — fires on **every** destroy path (protocol close, programmatic destroy, parent teardown); sets `self._closed = True` when the event widget is the window itself.
- `_render_list` early-returns when `_closed`, and guards `winfo_exists()` on the scroll frame.
- Same `<Destroy>`/`_closed`/`_deliver` pattern applied to `ui/share_window.py` (identical async structure).
- No broad `except TclError`, no sleeps, no refactor; `_post` already no-ops on dead windows.

### Verification

New scenario `S3.chat.teardown_stress`: 6 rapid open→refresh→close cycles plus a close **during** an in-flight list load; then reopen and confirm the fresh window is fully usable (composer, list, send path). Companion `S3.sibling.teardown_stress` hammers Share + Invitations windows with rapid destroy cycles — any leaked Tk callback error would surface on stderr; none did.

Status: **VERIFIED FIXED, VERIFIED GUI TESTED**.

---

## 8. Offline/auth status handling (was J.open_while_down PARTIAL)

### Investigation

`chat_service.on_status` already emits `connecting → online/offline/reconnecting/signed_out` over SSE; `_load_history_page`/`refresh_conversations` classify failures via `ChatResult.code`/`offline`. The gap: no stable UI label — users only saw the endless "Chat verbinden…" spinner and raw `code: message` error text.

i18n keys already existed (`chat.status.offline`, `chat.status.signed_out`, `chat.status.connecting`, `chat.status.online`, `chat.status.reconnecting`) — no new strings needed.

### Implementation

- `_on_status` now maps SSE states to the status label via `tr()` and tracks `_seen_offline`: once the backend has been seen unreachable, retry attempts keep showing **offline** instead of flapping back to "connecting…" for seconds per attempt; first `online` clears the latch.
- New `_status_for_result(res, fallback)`: failed REST calls map `offline`/`backend_error`/`offline=True` → `chat.status.offline`, `no_session` → `chat.status.signed_out`; all other errors keep the detailed `_err` text. Applied in `refresh_conversations` and `_load_history_page`.
- Successful `refresh_conversations` while `_seen_offline` clears the latch immediately and shows `online` — recovery doesn't wait for the next SSE cycle.
- Existing state (active conversation, draft, lists) is preserved — only the status label changes.

### Verification (phase J, all PASS)

| Scenario | Observed |
|---|---|
| `J.open_while_down` | Chat opened with backend down → label shows **"Chat offline"** within ~6.5s (bounded SSE backoff), still "offline" on late observation (no flapping) |
| `J.failure_while_active` | backend stopped mid-session → window survived, offline state shown, no crash |
| `J.recovery` | backend restarted → status returns online, composer usable, conversations reload |

Earlier probes (`probe_stream.py`, `probe_j.py`) confirmed `on_status` fires `connecting → offline` ~2s after backend stop.

Status: **VERIFIED FIXED, VERIFIED GUI TESTED**. Distinction implemented: backend-unreachable vs connecting vs online vs signed-out vs unexpected error (latter keeps detailed `code: message`).

---

## 9. Root-cause summary

| # | Root cause | Class |
|---|---|---|
| A | Function-local import leaked scope; sibling render function needed the symbol | scope/import placement |
| B | Call site added without the method (incomplete feature wiring) | missing implementation |
| C | `after`-callbacks outlive widget destroy; close-protocol bypassed by programmatic destroy | lifecycle race |
| J | Status plumbing existed end-to-end but no stable UI surface; retry states flapped | UX/state-mapping gap |

---

## 10. Changed files & motivation

| File | Change | Why |
|---|---|---|
| `ui/share_window.py` | hoist `text_limits` import; add `_closed`, `<Destroy>` binding, `_deliver` guard | Defect A fix + same lifecycle hardening as chat |
| `ui/chat_window.py` | `_refresh_active_header`; `_status_for_result`; `_seen_offline` latch; `_closed`/`<Destroy>`/`winfo_exists` guards | Defects B, C, J fixes |
| `tools/connected_e2e/run_s2.py` | new `G.share.account_gui`/`G.share.recipient_gui`, `S3.chat.teardown_stress`, `S3.sibling.teardown_stress`; longer J observation; recursive `toplevels()` fix | targeted S3 regression coverage |
| `tools/connected_e2e/probe_share.py`, `probe_stream.py`, `probe_j.py` | diagnostic probes (kept as evidence) | reproduction/verification artifacts |
| `docs/connected/S3_DEFECT_REMEDIATION_REPORT.md` | this report | deliverable |

No API, schema, migration, dependency, or unrelated-app changes.

---

## 11. New & changed tests

- `G.share.account_gui` — Share-window people-tab end-to-end via GUI (recipient entry → perm menu → Share → shares list).
- `G.share.recipient_gui` — second account sees the share in its own Share window.
- `S3.chat.teardown_stress` — 6 rapid open/refresh/close cycles + mid-load close + reopen usability.
- `S3.sibling.teardown_stress` — rapid destroy cycles on Share/Invitations windows; stderr monitored for Tk callback errors.
- Phase J rewritten for observable offline status (early/late label capture).

Harness fixes: recursive `toplevels()` for dialog child windows; `click_row_with_text` already marshalled via `M()`.

---

## 12. Targeted test results

Full-suite run (`python tools/connected_e2e/run_s2.py`, all phases c–k + s):

```
[PASS] G.share.account_gui   doc_selected=True recipient_field=True share_btn=True
[PASS] G.share.recipient_gui B sees shared doc in GUI=True
[PASS] J.open_while_down     offline/auth state shown=True  ('Chat offline' early+late)
[PASS] J.failure_while_active window survived backend loss
[PASS] J.recovery            window usable after backend return
[PASS] S3.chat.teardown_stress      6 rapid cycles + mid-load close; fresh window usable=True
[PASS] S3.sibling.teardown_stress   share+invitations rapid destroy cycles, no driver exception
```

Zero `AttributeError`, `NameError`, or `TclError` in the complete run output.

Status: **VERIFIED GUI TESTED** for all four items.

---

## 13. Backend & S1 regression

`cd backend && pytest tests -q` → **338 passed** (includes the 20 S1 E2E workflow tests). No backend file was modified; result identical to baseline.

Status: **VERIFIED BACKEND REGRESSION**.

---

## 14. Connected regression

`python tools/test_connected.py` → **66/66 OK**.

Status: **VERIFIED BACKEND REGRESSION** (suite-level).

---

## 15. S2 GUI re-execution

Complete S2 suite re-run after fixes: **41 PASS / 0 FAIL** (42 result rows including the phase header). Comparison vs S2 baseline (36 PASS / 1 FAIL / 1 BLOCKED / 1 PARTIAL):

| S2 item | Before | After |
|---|---|---|
| `G.share.account_gui` | FAIL (NameError) | **PASS** |
| `G.share.recipient_gui` | BLOCKED | **PASS** |
| `J.open_while_down` | PARTIAL | **PASS** |
| All chat scenarios (E, I, J, K) | latent B/C defects | **PASS**, no exceptions |

No scenario regressed.

---

## 16. Screenshots & log evidence

- 41 PNG screenshots in `tools/connected_e2e/artifacts/` (fresh set from the S3 run; S2 artifacts preserved alongside earlier runs where not overwritten by same-named files).
- `tools/connected_e2e/artifacts/results.json` — machine-readable results (42 rows, key `scenario`).
- Run log captured in session output; key fragments quoted in §12.
- Diagnostic probes retained: `probe_share.py`, `probe_stream.py`, `probe_j.py`.

---

## 17. Open issues & limitations

- Offline status relies on the existing SSE `on_status` stream + REST failure classification; worst-case label latency is bounded by SSE reconnect backoff (~seconds), observed ~6.5s — acceptable, documented.
- `signed_out` vs `offline` distinction depends on `ChatResult.code == "no_session"` emitted by the auth layer; verified for the logout path, not exhaustively for every 401 shape.
- The `<Destroy>` guard covers widget-touching callbacks in these two windows; other Connected windows were not audited for the same pattern (out of S3 scope — noted as follow-up).
- `S3.sibling.teardown_stress` asserts "no driver exception + stderr clean" rather than per-widget state — sufficient for the race class fixed, weaker than the chat stress test.

---

## 18. Git status after completion

- Modified (tracked): `ui/chat_window.py`, `ui/share_window.py` only.
- New untracked: `tools/connected_e2e/` (harness + artifacts), `docs/connected/S1_…`, `S2_…`, `S3_…` reports.
- All other ~240 porcelain entries are pre-existing parallel WIP — untouched.
- No commits, pushes, tags, or releases.

---

## 19. Final verdict & recommendations

**S3: COMPLETE.**

All acceptance criteria met:

- [x] Share people-tab renders without NameError; perm menu, Share button, shares list all functional
- [x] Share create/list/revoke-adjacent flows via GUI pass (create + cross-account visibility verified; revoke path unchanged from S2-validated API)
- [x] Chat active-header refresh: no exception, correct conversation retained
- [x] Async teardown race structurally fixed; repeated open/refresh/close leaves no stale callbacks
- [x] Offline status explicit ("Chat offline") and stable (no flapping)
- [x] Auth status distinguished (`signed_out` vs network errors)
- [x] Reconnect/retry verified end-to-end
- [x] Previously failed/blocked/partial S2 scenarios all PASS
- [x] Backend 338 + Connected 66 + full GUI suite green
- [x] No WIP lost; no commits/pushes

Recommendations:

1. **S4 candidate:** audit the remaining Connected windows (workspaces, invitations, notifications, account) for the same `after`-callback/`_closed` lifecycle pattern fixed here — cheap insurance, same one-binding pattern.
2. Consider promoting the offline-status pattern (`_status_for_result` + `_seen_offline` latch) into a shared helper if a third window needs it — do not preemptively refactor.
3. The `tools/connected_e2e/` harness is now a repeatable regression gate; run it before Connected releases.
