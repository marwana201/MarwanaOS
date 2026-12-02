# ROUND 11.5 — COMPREHENSIVE RELEASE READINESS AUDIT

Date: 2026-12-01. Executor: Devin. **Investigation only** — no production
source modified, no RC11 built, `dist/` and `dist_phase5/RC10/`
untouched, no commits. Machine: Samsung Galaxy Book4 Edge
(X1P-42100, Snapdragon X Plus, Windows 11 ARM64).

Safety constraint honoured throughout: `MarwanaOS_SingleInstance`
was HELD for the whole audit — zero GUI automation, zero input
injection, zero process interaction. All findings are from static
source inspection plus the safe unit/regression tests already run
(2/2, 2/2, 7/7, 66/66 — all PASS).

---

## 1. Executive summary

The release pipeline and authentication architecture are in good
shape. The audit confirmed the Administrator Sign-In root cause and
fix, verified the Whiteboard watchdog and shutdown filter by code
inspection, and found **no Critical or High severity defects**.

Headline items:

- **Medium:** `tools/build_release.ps1 -DistPath` accepts paths that
  can escape the repo or silently produce mislocated output (the
  `dist_phase5RC10` incident class). Recommend path normalisation.
- **Medium:** `tools/build_arm64_release.py` builds only
  `MarwanaOS.spec` — an incomplete ARM64 release (no Updater /
  Whiteboard companions, no merge, no checksums). Dormant, but a
  footgun if ever used.
- **Low:** `main.py::report_callback_exception` filter is broader
  than its docstring claims (`startswith("focus")` also matches
  `focus_set`/`focus_force`), though still confined to dead-widget
  TclErrors.
- **Low:** Whiteboard watchdog can be defeated by PID reuse; the
  `OpenProcess` fallback treats access-denied like dead-parent.
- **Low:** `test_update_foundation.py` hardcodes `== "x64"` — fails
  under a native ARM64 Python (environment assumption, not app bug).
- **Info:** CI workflow does not emit `SHA256SUMS.txt` for the three
  executables (zip-level `.sha256` only) — divergence from the local
  script.

**RC11 remains BLOCKED** on the mutex for GUI verification; nothing
in this audit blocks it technically.

## 2. Scope and safety limitations

Covered: release pipeline (scripts, specs, CI, docs), auth
architecture (account + admin), admin sign-in flow, Whiteboard
lifecycle, shutdown/callback handling, test-suite quality, ARM64
compatibility, dependencies/packaging, security/privacy, doc
consistency. NOT covered: live GUI behaviour, backend runtime
behaviour under load, actual DPAPI round-trips on this machine
(previously verified packaged).

## 3. Release pipeline audit (Part A)

Evidence: `tools/build_release.ps1`, `MarwanaOS.spec`,
`MarwanaOS-Updater.spec`, `MarwanaOS-Whiteboard.spec`,
`.github/workflows/release.yml`.

Verified OK:

- All three specs build; script checks `$LASTEXITCODE` after each and
  `throw`s → nonzero exit on failure (items 1, 14).
- Updater exe copied next to main exe; Whiteboard exe + `_internal`
  robocopy-merged; robocopy exit `>7` throws (items 2, 3, 4).
- Required-file check covers all 3 exes + `_internal` anchors
  (`base_library.zip`, `customtkinter`, `locales`, `webview`,
  `whiteboard`) → missing assets = hard failure (item 5).
- OneDrive read-only attributes cleared via `attrib -R` before
  `build\` and `$DistDir` cleanup; stale package dirs removed first
  (item 6).
- `build\` workdir removed with retries — transient AV/OneDrive locks
  tolerated, never deletes outside `build\` (item 7).
- Manifest (`SHA256SUMS.txt`) written AFTER all merges, globbing
  `*.exe` in the final dir — includes every shipped exe (items 11, 12).
- CI builds all three specs and mirrors the Whiteboard merge +
  updater/docs copy (item 2 for CI).
- Paths with spaces: all `Join-Path`/quoted `attrib` usages are
  space-safe (item 9 — repo path itself contains spaces and works).

Findings:

| # | Severity | Finding | Evidence | Confirmed? | Blocks RC11? | Action |
|---|---|---|---|---|---|---|
| A1 | Medium | `-DistPath` is not validated. Relative paths with `..` or an absolute path are concatenated via `Join-Path $DistRoot $DistPath`, which can write outside the repo or produce a nonsense path; the bash backslash-eating incident (`dist_phase5RC10`) is the same class — shell quoting is caller-dependent. | `build_release.ps1:19` | Confirmed (RC10 incident) | No | Resolve+validate `$DistPath` (reject `..`, document forward slashes); optionally require it stay under repo root unless absolute. |
| A2 | Low | `SHA256SUMS.txt` globs **all** `*.exe` in `$MainDir` — a stale/stray exe dropped into the folder would be hashed and shipped silently. | `build_release.ps1:106` | Confirmed by inspection | No | Hash an explicit exe list instead of a glob. |
| A3 | Low | `_internal` robocopy merge has no version check — if the Whiteboard bundle ever carried an older shared binary it would silently overwrite the main one (same-venv builds make this theoretical today). | `build_release.ps1:79-81` | Suspected | No | Optional `/XO` or post-merge diff spot-check in a future hardening pass. |
| A4 | Info | `MarwanaOS-diag.spec` exists but is not built by the script or CI — harmless, but could confuse a manual build. | repo root | Confirmed | No | Leave; document as diagnostic-only if needed. |
| A5 | Info | CI produces no exe-level `SHA256SUMS.txt` (zip `.sha256` only) — divergence from local script output. | `release.yml:125-132` | Confirmed | No | Align CI or document the difference. |
| A6 | Info | `-DistPath` default is `dist` — correct for releases, but nothing prevents an accidental verification build landing in `dist`. Documented behaviour; callers must opt into scratch dirs. | `build_release.ps1:13` | Confirmed | No | None — by design. |

## 4. Authentication architecture audit (Part B)

Component map:

```
main.py::start_desktop → account_auth.kickoff_restore()  (once, bg thread)
AccountAuthService (core/connected/auth.py) — singleton facade
  ├─ AccountClient (client.py) → HttpClient (http.py, stdlib urllib)
  ├─ SessionManager (session.py) → CredentialStore
  │    └─ DpapiFileStore → CryptProtectData per-user blob
  │       (%LOCALAPPDATA%\MarwanaOS\connected_session.bin)
  ├─ listeners: ui/account_window._cb, ui/auth_gate, ui/desktop._on_auth
  └─ AdminAuthService (admin_auth.py) — SEPARATE singleton,
       AdminSessionManager → admin_session.bin (different file)
```

Lifecycle verified by inspection:

1. Startup: `kickoff_restore()` once-guarded, daemon thread,
   `_ensure_backend()` bounded wait, never blocks desktop.
2. Credentials: only via DPAPI store; `MARWANAOS_DATA_DIR` isolates
   test profiles from real blobs.
3. Access-token validation: `access_valid()` 30 s skew.
4. Refresh: `_try_refresh` → rotation accepted via `_accept_tokens`
   → `set_tokens` persists new pair atomically (tmp+`os.replace`).
   Refresh-token hash stored server-side; reuse detection exists
   backend-side (`token_reuse` → 401).
5. Profile: `client.me()` best-effort at login/restore; failures
   non-fatal.
6. Greeting: desktop re-bakes wallpaper on auth-state transition;
   listener never removed but desktop is app-lifetime (Info).
7. Expired session: refresh path; offline → local state untouched.
8. Revoked session: refresh `AuthError` → `_sessions.clear()` +
   `_notify()` → UI flips to auth (verified live in R9/R10).
9. Logout: server logout + logout-all, local clear regardless of
   network outcome.
10. Switching: sign-out + sign-in; `self.profile` cache dropped on
    every auth-state transition (`account_window.py:129-132`).

Findings:

| # | Severity | Finding | Evidence | Confirmed? | Blocks RC11? | Action |
|---|---|---|---|---|---|---|
| B1 | Low | `_restoring` flag is written outside `_lock` in `_restore_worker` and read without lock in `is_restoring()` — benign on CPython but technically a data race. | `auth.py:142-153` | Confirmed | No | Optional: move under `_lock`. |
| B2 | Info | If the first restore attempt fails offline, there is no automatic retry until next app start or an explicit `restore_session()` call — acceptable, documented behaviour. | `auth.py:126-153` | Confirmed | No | None. |
| B3 | Info | `desktop._on_auth` listener is never removed (no Destroy binding) — safe because the desktop outlives all windows; noted for completeness. | `desktop.py:838-844` | Confirmed | No | None. |
| B4 | Info | No duplicate auth state: `SessionManager` and `account_auth._sessions` are the same singleton; admin uses a fully separate manager + separate blob file. | `auth.py:41`, `credentials.py:160-174` | Confirmed | No | None. |
| B5 | Info | No token/password logging found in `http.py`/`client.py`/`admin_client.py` — errors carry HTTP codes and server messages only. | `http.py:150-172` | Confirmed | No | None. |

## 5. Administrator Sign-In deep audit (Part C)

The known defect and fix:

- **Root cause (confirmed):** `ui/owner_accounts.py` `_render_admin_login`
  passed `show=False` for the email entry; Tkinter forwards Python
  `False` to Tcl as `"0"`, so `Entry(show="0")` masked every keystroke
  as `0`. Proven at Tk level (`tk.Entry(show=False).cget('show')=='0'`).
- **Fix present:** line 157 now passes `None` → plain unmasked entry.
  Password field still `password_entry(mask="•")` → masked.
- **No other bool→`show` sites:** full-repo grep — only two `show=`
  variable sites exist (`account_window.py:224` with `"•"`/`None`
  callers; `owner_accounts.py:173` now `None`/`"•"`).
- `guard_paste` binds only `<<Paste>>` — unrelated to keystroke
  display; confirmed not involved.

Backend/provisioning verified:

- `provision_admin.py`: CLI-only creation (no registration endpoint),
  refuses when an admin exists unless `--add`, `getpass` prompt when
  `--password` omitted, password policy enforced, `hash_password`
  (backend `security.passwords`) — cannot overwrite an existing admin
  (email uniqueness checked; `--add` is explicit operator intent).
- No default admin credential anywhere; docs
  (`ADMINISTRATOR_ACCOUNT_SETUP.md`) match implementation.
- Server-side authz: every `/admin/*` endpoint depends on
  `get_current_admin` — bearer token with `type=admin_access`,
  suspended/expired/revoked session → 401 + audit event. Admin and
  account token types are cryptographically separated; UI visibility
  is NOT the authorization boundary.
- Login hardening: dummy-hash verify for unknown emails (timing
  equalisation), rate limits on login/refresh, audit events for
  success/failure/denials.
- Admin session lifecycle: separate `admin_session.bin` DPAPI blob,
  lazy `restore_session()` via `_token_or_refresh()` on first API
  call, session-expired API errors clear the session and re-render
  the sign-in form (`owner_accounts.py:514-524`). AdminAuthService has
  no listener mechanism — re-render is explicit; acceptable because
  every admin API call self-heals via refresh.

GUI test checklist for when the mutex frees (prepared, not executed):

1. Launch dev or RC build; open Owner Console → Accounts tab.
2. Email field: type `admin@example.com` char-by-char — expect real
   glyphs, never `0`. Backspace mid-string, Delete at end, Ctrl+A +
   retype, Ctrl+V paste, Tab → password field, Shift+Tab back; re-check
   email text after focus leaves.
3. Password field: type — bullets only; eye toggle reveal/hide;
   Tab order email→password→submit.
4. Invalid login (`wrong@example.com` / bad password) → generic
   error, no enumeration hint; rate-limit behaviour if repeated.
5. Valid login ONLY if a provisioned test admin exists (ask user
   first — do NOT create one autonomously).
6. Logout → sign-in form returns; `admin_session.bin` removed.

## 6. Whiteboard lifecycle audit (Part D)

Evidence: `apps/whiteboard.py`, `apps/whiteboard_window.py`,
`MarwanaOS-Whiteboard.spec`, `main.py:71-72`, `build_release.ps1`,
`release.yml`.

Verified OK:

- Parent detection: child captures `os.getppid()` once; watchdog
  thread polls every 2 s; `psutil.pid_exists` primary, `OpenProcess`
  (`PROCESS_QUERY_LIMITED_INFORMATION`, handle closed each iteration)
  fallback on `ImportError`; `os._exit(0)` on dead parent.
- Normal operation while parent alive: watchdog only exits — never
  touches the window/server; `webview.start()` owns the main thread.
- Packaging: exe built by dedicated spec, copied next to
  `MarwanaOS.exe`, `_internal` merged; required-file check includes
  `_internal\whiteboard`; CI mirrors the merge. Warmup spawned once
  at boot (`main.py:71`), hidden window, `/__wb_show` reveals.
- Fallback: missing exe/port → in-process server + system browser;
  inserts still work via the same queue.
- No unrelated process termination anywhere — the watchdog only
  exits *itself*.

Findings:

| # | Severity | Finding | Evidence | Confirmed? | Blocks RC11? | Action |
|---|---|---|---|---|---|---|
| D1 | Low | PID reuse: `pid_exists(ppid)` cannot distinguish the real parent from an unrelated process that recycled the PID — a rare orphan-survival edge. | `whiteboard_window.py:144-150` | Confirmed by inspection | No | Optional: compare process create-time/name via psutil. |
| D2 | Low | `OpenProcess` fallback treats ANY failure (incl. access-denied) as dead parent → premature exit. On same-user parent this is unlikely. | `whiteboard_window.py:154-157` | Suspected | No | Optional: check `GetLastError()==ERROR_INVALID_PARAMETER` vs access-denied. |
| D3 | Info | `_proc` Popen handle is never `wait()`ed after child death — handle reclaimed on respawn/GC; cosmetic. | `whiteboard.py:102-131` | Confirmed | No | None. |
| D4 | Info | Watchdog loop is intentionally unbounded while parent lives — by design; daemon thread dies with process anyway. | `whiteboard_window.py:145` | Confirmed | No | None. |

## 7. Shutdown / callback lifecycle audit (Part E)

Evidence: `main.py:614-651`, `ui/account_window.py:27-33,118-145,391-393`.

- Deferred focus-restore origin: CustomTkinter schedules
  `after(1–10 ms, widget.focus)` after withdraw/deiconify cycles;
  the captured widget may be destroyed first → TclError
  `invalid command name`. Framework race, third-party code.
- Filter analysis (`report_callback_exception`): suppresses ONLY
  `TclError` + `invalid command name`/`bad window path name` AND a
  traceback passing through a `tkinter/__init__.py` frame whose
  `co_name.startswith("focus")`.
- **Discrepancy (Low):** `startswith("focus")` also matches
  `focus_set`, `focus_force`, `focus_displayof`, `focus_lastfor` —
  the docstring claims only `Misc.focus` is matched. The filter is
  therefore slightly broader than documented: a dead-widget TclError
  raised inside `focus_set`/`focus_force` would also be suppressed.
  Still confined to the benign dead-widget class; genuine focus bugs
  in app code (non-TclError, or errors outside tkinter frames)
  remain visible. Recommend correcting the docstring or tightening
  to `co_name == "focus"` in a future pass — NOT required for RC11.
- Prevention vs filtering: the underlying CTk race is NOT fixed —
  the error is filtered at the reporter. Packaged logs show zero
  occurrences; cannot prove prevention. Reported honestly.
- `_done` guard (`account_window.py:392`): `winfo_exists()` check is
  correctly placed before `_busy(False)`/`configure`; it only skips
  UI updates on dead widgets — errors in normal operation unaffected;
  regression test proves it reproduces the exact R9 TclError when
  removed. No broad suppression introduced.
- `_post()` no-ops on destroyed windows; auth-state listeners are
  removed on `<Destroy>` of the owning window only
  (`getattr(e,"widget") is window` guard prevents child-destroy
  detach) — verified in `account_window.py:139-143`,
  `auth_gate.py:225-229`.

## 8. Test suite quality audit (Part F)

Inventory: **82** `tools/test_*.py` files (auto-discovered by
`run_tests.py`, 180 s per-test timeout) + GUI harnesses
(`packaged_smoke.py`, `account_gui_verify.py`,
`password_gui_verify.py`, `gui_smoke_*.py`).

Coverage matrix (selected, representative):

| Test file | Type | Real components? | Packaged exe? | Timing-sensitive? | Known weakness |
|---|---|---|---|---|---|
| `test_admin_login_email.py` | unit (real render, fake controller) | yes — real `_render_admin_login` | no | mild (update pump) | covers `show` contract, not pixel glyphs |
| `test_account_window_close.py` | unit-integration (real mainloop) | yes — real window + auth service | no | yes (after-chains) | worker Tk-call constraint documented |
| `test_connected.py` (66) | unit | yes (services, in-memory stores) | no | no | — |
| `test_password_field.py` (7) | unit | yes — real widget | no | mild | mouse path via `_invoke()` (event_generate can't deliver mouse on this Tk build) |
| `packaged_smoke.py` | packaged E2E | yes | yes (`--exe`) | yes (windows, pixels) | `--exe` default still `dist_phase4` (stale footgun); pixel-diff oracles can flake |
| `account_gui_verify.py` | packaged E2E + real backend | yes | yes (`MARWANAOS_EXE`) | yes (rate limits, aurora diffs) | revoked-session oracle flaked once in R10 (harness, not app) |
| `password_gui_verify.py` | packaged E2E | yes | yes | yes | owner-console gate needs passphrase; admin-login/change-password behind owner auth → NOT TESTED interactively |
| `gui_smoke_*.py` (3) | dev-GUI | yes | no | yes | older harnesses, superseded by packaged_smoke for release evidence |
| `test_update_foundation.py` | unit | yes | no | no | hardcodes `== "x64"` → fails under native ARM64 Python (env assumption) |
| DPAPI persistence | covered indirectly | `test_connected`/account GUI verify real `connected_session.bin` blob lifecycle | mixed | no | — |
| Process lifecycle | `packaged_smoke` lifecycle + WB watchdog | yes | yes | yes | — |

Missing coverage (identified, NOT implemented — per phase rules):

- Native-ARM64 build path (`build_arm64_release.py` is single-spec
  and unexercised).
- Admin sign-in interactive GUI (pending mutex).
- Admin-login/change-password eye toggles behind owner auth.
- Multi-monitor / DPI-edge Display Guard scenarios beyond the two
  scripted ones.
- Update-install path end-to-end (manifest→download→swap) — only
  unit-covered.

## 9. ARM64 compatibility audit (Part G)

Machine: Snapdragon X Plus, Windows 11 ARM64. Verified facts:

- `.venv` Python is **x64** (`python.exe` PE `0x8664`,
  `platform.machine()="ARM64"` reports host). All PyInstaller output
  is x64 (`0x8664` verified on all three RC10 exes AND on
  `_internal\python313.dll`). The bundle runs under Prism x64
  emulation — functional, not native.
- `binary_architecture()` reads the PE header of `sys.executable`
  → frozen exe reports `x64` → updater selects the `x64` asset —
  self-consistent. `platform.machine()` would wrongly say ARM64 under
  emulation; the PE-header approach is the correct one and is used.
- `tools/build_arm64_release.py` exists for a FUTURE native ARM64
  build: refuses to run under x64 Python (checks
  `sysconfig.get_platform()`), outputs to `dist-marwana-chat-arm64`.
  **Gap:** it builds only `MarwanaOS.spec` — no Updater, no
  Whiteboard, no merge, no checksums → incomplete release if used
  as-is (Medium, dormant).
- Native ARM64 Python exists on the machine (WindowsApps store
  build) but is unused by the build.
- DPAPI/ctypes/process APIs used are architecture-neutral
  (`crypt32`, `kernel32` OpenProcess, psutil) — no x64-only calls.
- PyInstaller 6.22.3 on native ARM64 Windows: support exists in
  recent 6.x but is less battle-tested; the arm64 path is
  unexercised — treat any future ARM64 release as requiring its own
  verification round.

## 10. Dependency and packaging audit (Part H)

`requirements.txt`: customtkinter, cryptography, Pillow, psutil,
pygame, av, pyinstaller, pywebview — all runtime-relevant.

- `av` used lazily in `ui/boot_video.py`; bundled via spec
  hiddenimports + `av.libs` DLL collection — present in `_internal`.
- `webview`/`bottle`/`pythonnet`/`clr_loader` only in the Whiteboard
  spec — correctly absent from the main bundle's imports.
- `numpy` absent from `.venv` → correctly absent from bundle (only
  `tools/*_probe.py` reference it) — explains the RC9→RC10 size delta.
- `pywin32` present in `_internal` as a pywebview/pythonnet transitive
  dep — inert for the main app (app uses ctypes DPAPI directly).
- No missing runtime deps found; no duplicate-binary conflicts
  observed in `_internal` comparisons across builds.
- Locales, `assets/`, `whiteboard/` web assets, `version.json`,
  LICENSE/INSTALL/RELEASE_NOTES all shipped and required-checked.

## 11. Security and privacy audit (Part I)

- DPAPI: `CryptProtectData`/`CryptUnprotectData` per-user scope,
  `CRYPTPROTECT_UI_FORBIDDEN`, `LOCAL_MACHINE` flag explicitly NOT
  used; atomic tmp+`os.replace` writes; corrupt blob → clean session,
  never crash.
- Tokens: access+refresh only inside the DPAPI blob; separate
  `admin_session.bin`; `MARWANAOS_DATA_DIR` isolates test profiles.
- API key (Gemini): same DPAPI store (`gemini_api_key.bin`), masked
  hint shows last-4 only, `key_status` never reveals material.
- Passwords: backend `hash_password` (argon2/bcrypt-class per
  `security.passwords`), dummy-hash timing equalisation, policy
  enforcement, no reset endpoint (documented).
- Admin vs Owner separation: distinct credential blobs, distinct
  token types, server-enforced — UI visibility irrelevant to
  authorization.
- Logging: no token/password/API-key emission found in connected
  clients or verified harness output; stderr logs clean of secrets.
- Temp files: smoke/verify profiles under `%TEMP%` with isolated
  `MARWANAOS_DATA_DIR`; DPAPI blobs inside them are per-user
  encrypted anyway.
- Release artifacts: no private keys in repo/dist (Ed25519 signing
  is offline-only per `release_pipeline.md` — consistent).

## 12. Documentation consistency audit (Part J)

Checked: `INSTALL.md`, `docs/release_pipeline.md`,
`docs/connected/*` (incl. `ADMINISTRATOR_ACCOUNT_SETUP.md`,
`PHASE_V_CLOSURE_REPORT.md`), `release.yml` comments.

Discrepancies found:

| # | Severity | Discrepancy | Location | Action |
|---|---|---|---|---|
| J1 | Low | `release_pipeline.md` step list says CI builds "MarwanaOS.spec + MarwanaOS-Updater.spec" — CI now also builds Whiteboard (line 66-69 of workflow). | `docs/release_pipeline.md:56` | Update to three specs. |
| J2 | Low | `packaged_smoke.py --exe` default points to `dist_phase4` — stale; always pass `--exe` explicitly (already noted in R9 report). | `tools/packaged_smoke.py:1246` | Update default or add a guard warning. |
| J3 | Info | `-DistPath` backslash/quoting pitfall undocumented — caused the `dist_phase5RC10` misplacement. | `docs/release_pipeline.md:84-86` | Document: prefer forward slashes / quote the argument. |
| J4 | Info | Admin provisioning docs match implementation (`--add`, getpass, no default creds). | `ADMINISTRATOR_ACCOUNT_SETUP.md` | None. |
| J5 | Info | Closure report Rounds 9/10/11 preserved as separate evidence rounds — consistent. | `PHASE_V_CLOSURE_REPORT.md` | None. |

No claims found that contradict test evidence; "verified" statements
in docs align with the recorded PASS results.

## 13. RC11 pre-flight checklist (Part K)

### Before GUI access (safe now)

- [x] Static audits A–J (this report)
- [x] Unit/regression: `test_admin_login_email` 2/2,
      `test_account_window_close` 2/2, `test_password_field` 7/7,
      `test_connected` 66/66 — all PASS
- [ ] Optional: `python tools/run_tests.py` full sweep (long; last
      known unrelated WIP failures documented)
- [ ] Confirm `ui/owner_accounts.py` fix still `None` (line 157)

### After user closes MarwanaOS (mutex FREE)

- [ ] Verify mutex via `WinDLL(use_last_error=True)` — expect err 0
- [ ] Admin Sign-In GUI checklist (§5 above): real glyphs, never `0`;
      Backspace/Delete/Ctrl+A/Ctrl+V/Tab; password masked; invalid +
      (optional, with permission) valid login; logout clears blob
- [ ] If admin GUI passes → build RC11:
      `powershell -ExecutionPolicy Bypass -File tools\build_release.ps1 -DistPath "dist_phase5/RC11"`
      (forward slashes; verify it lands INSIDE dist_phase5)
- [ ] Verify 3 exes + `SHA256SUMS.txt` hashes post-merge; RC10 and
      `dist/` untouched

### After RC11 build

- [ ] `test_admin_login_email.py`, `test_account_window_close.py`,
      `test_connected.py`, `test_password_field.py`
- [ ] `packaged_smoke.py --scenario all --exe dist_phase5/RC11/MarwanaOS/MarwanaOS.exe`
- [ ] `MARWANAOS_EXE=…RC11… account_gui_verify.py`
- [ ] `MARWANAOS_EXE=…RC11… password_gui_verify.py`
- [ ] Whiteboard lifecycle: launch + parent-close → no orphans
- [ ] stderr/log grep: zero TclError/Traceback
- [ ] Account persistence across real restart; logout wipes blob
- [ ] Update `PHASE_V_CLOSURE_REPORT.md` Round 11 + final verdict

## 14. Prioritized findings

| Priority | Finding | Severity | Blocks RC11? |
|---|---|---|---|
| 1 | `-DistPath` unvalidated → mislocated builds (RC10 incident class) | Medium | No — workaround documented (forward slashes) |
| 2 | `build_arm64_release.py` incomplete (main spec only) | Medium | No — dormant; do not use for RC11 |
| 3 | Shutdown filter broader than docstring (`focus*` prefix) | Low | No |
| 4 | Whiteboard watchdog PID-reuse / OpenProcess-denied edges | Low | No |
| 5 | `test_update_foundation` x64 hardcode | Low | No — env assumption |
| 6 | Stale `packaged_smoke --exe` default (dist_phase4) | Low | No — pass `--exe` |
| 7 | CI lacks exe-level SHA256SUMS.txt | Info | No |
| 8 | Doc: CI spec list outdated (2→3 specs) | Info | No |

**Bottom line:** no Critical/High findings. RC11 is technically
unblocked; the only gate is the mutex-held GUI verification.
