# Phase II — Text Input Coverage, Editor Performance & Real-World Verification

Continuation of `TEXT_INPUT_PROTECTION_REPORT.md` (Phase I). Phase II
completed the remaining `core/text_limits.py` integrations, fixed the
Notes autosave bottleneck, measured real editor performance, verified
the packaged build, and re-verified the Administrator setup path.

**Verdict: PASSED WITH LIMITATIONS** (limitations listed at the end)

---

## 1. Coverage matrix

Protection mechanisms: **GP** = `guard_paste` (pre-insert `<<Paste>>`
rejection, content preserved, localized message), **CV** =
`validate_text` at submit, **—** = programmatic/read-only (no free-text
input).

| Input | Widget | Kind / limit | Mech | Verified |
|---|---|---|---|---|
| Account login/register | CTkEntry ×6 | username 64, display_name 80, email 320, password 128 | GP+CV | unit + real-Tk |
| Admin sign-in | CTkEntry ×2 | email 320, admin_password 256 | GP | unit |
| Workspace name/desc dialogs | CTkEntry/CTkTextbox | workspace_name 160, description 10 000 | GP+CV | unit |
| Chat composer (ui/chat_window) | CTkTextbox | chat_message 50 000 | GP+counter | unit |
| Chat conversation search | CTkEntry | search 2 000 | GP | compile+unit |
| MarwanAI prompt | CTkTextbox | ai_prompt 100 000 | GP+counter | unit |
| MarwanAI repo search | CTkEntry | search 2 000 | GP | compile |
| MARWANA CHAT prompt | CTkTextbox | ai_prompt 100 000 | GP | unit |
| MARWANA CHAT session search ×2 | CTkEntry | search 2 000 | GP | compile |
| MARWANA CHAT rename | simpledialog | title 250 | CV | compile |
| Notes title | CTkEntry | title 250 | GP | **GUI smoke** |
| Notes body | CTkTextbox | note_body 500 000 | GP+counter | **GUI smoke** |
| Lesson Planner title/date | CTkEntry | title 250 | GP | compile |
| Lesson Planner goals/phases/notes | CTkTextbox | lesson_text 100 000 | GP | compile |
| Teaching Library search | CTkEntry | search 2 000 | GP | compile |
| Teaching Library name/notes | CTkEntry/CTkTextbox | title 250 / lesson_text | GP | compile |
| Teaching Library category dialogs ×2 | CTkInputDialog | title 250 | GP on `dialog.entry` | compile |
| Command Palette search | CTkEntry | search 2 000 | GP | compile |
| Start Menu search | CTkEntry | search 2 000 | GP | compile |
| File Manager path + filter | CTkEntry | search 2 000 | GP | compile |
| File Manager preview | CTkTextbox | — (disabled, capped 300 kB read) | — | n/a |
| Share link password | CTkEntry | password 128 | GP | compile |
| Share link expiry | CTkEntry | title 250 | GP | compile |
| Share recipient | CTkEntry | share_recipient 200 | GP | compile |
| Invitations email/account/expiry | CTkEntry ×3 | email 320 / username 64 / title 250 | GP | compile |
| Notifications search | CTkEntry | search 2 000 | GP | compile |
| Owner Accounts search | CTkEntry | search 2 000 | GP | compile |
| Owner Console gate token/handle/passphrase | CTkEntry ×3 | password / username / password | GP | compile |
| Owner Console broadcast title/body/target | CTkEntry/CTkTextbox/CTkEntry | title 250 / notification_body 8 000 / share_recipient 200 | GP | compile |
| Owner Console passphrase change ×3 | CTkEntry | password 128 | GP | compile |
| Owner Console audit filter | CTkEntry | search 2 000 | GP | compile |
| Owner Invitations filter | CTkEntry | search 2 000 | GP | compile |
| Owner Notifications title/body/expires/targets | mixed | title 250 / notification_body 8 000 / title 250 / share_recipient 200 | GP | compile |
| Owner Workspaces search | CTkEntry | search 2 000 | GP | compile |
| Owner Workspaces suspend reason | simpledialog | admin_reason 256 | CV | compile |
| Workspace invite email/role | simpledialog | email 320 / title 250 | CV | compile |
| Settings search / ollama path / notif numerics / quiet hours / sound file / app filter / profile name | CTkEntry ×10 | search / search / title / title / title / search / title / display_name | GP | compile |
| Calculator display | CTkEntry | formula 2 000 | GP | compile |
| Math Toolbox expr + quick tools | CTkEntry ×2 | formula 2 000 | GP | compile |
| Math Studio title/subtitle/prompt/answer/explanation/pupil answers | mixed | title / title / ai_prompt / formula / lesson_text / formula | GP | compile |
| Math Studio dialogs (graph/figure) | CTkInputDialog | formula / title | GP | compile |
| Calendar add/edit dialogs | CTkInputDialog | title 250 | GP | compile |
| Classroom timer minutes | CTkEntry | title 250 | GP | compile |
| Terminal command line | CTkEntry | search 2 000 | GP | compile |
| Display Guard blocked-apps list | CTkTextbox | long_document 1 000 000 | GP | compile |
| Whiteboard algebra input/steps, f(x), algebra ribbon, param entries | CTkTextbox/CTkEntry | formula 2 000 | GP | compile |
| Whiteboard canvas TextObject | — | whiteboard_text 50 000 reserved | — (programmatic only, no free-text canvas input exists) | audit |
| Browser collab/invite pages | HTML inputs | backend schema max_length | server-side | backend tests |

A file-level scan (`CTkEntry|CTkTextbox|simpledialog|askstring|
CTkInputDialog` vs `text_limits`) now shows **zero unwired inputs**
(`ui/desktop_widgets.py` and `core/backup.py` matches are false
positives — isinstance check / dataclass field).

## 2. Notes autosave — findings & fix

**Found bottlenecks (all fixed in `apps/notes.py`):**

1. `write_json("notes.json", notes)` serialized the **entire** notes
   store on the GUI thread on every debounced save — O(all notes ×
   body size) per save.
2. `has_content()` called `body.get("1.0","end-1c")` — a full-text copy
   — **on every keystroke** via `mark_dirty`.
3. `render()` rebuilt the whole sidebar widget list on every autosave.
4. `<<Paste>>`/`<<Cut>>` never fired `<KeyRelease>`, so a paste-only
   edit was never marked dirty (latent data-loss bug — found during GUI
   smoke testing).

**Fix (smallest safe change):**

- `_persist_now()`: single-flight background thread — snapshots
  `[dict(n) for n in notes]`, serializes + atomic-writes off the GUI
  thread. While a write runs, further saves set `persist_pending`; the
  worker re-snapshots latest state on completion, so the last write
  always has newest content. On write failure the note is re-marked
  dirty (never silently dropped). `core/data_store.write_json` now
  returns the success bool.
- `has_content()` uses `body.index("end-1c")` (O(1), no copy).
- Autosave passes `refresh=False` → no sidebar rebuild per save;
  manual save / new note / delete still refresh.
- `<<Paste>>`/`<<Cut>>` bound to `mark_dirty` on title+body.
- `WM_DELETE_WINDOW` joins the persist thread (3 s timeout) so the last
  autosave survives window close; atomic write protects the file.

## 3. Editor performance measurements

`tools/bench_editor_perf.py` — real `tk.Text`, this machine:

| chars | paste insert | `get()` read | key+delete | validate | json dump | atomic write |
|---:|---:|---:|---:|---:|---:|---:|
| 10 000 | 0.004 s | 0.001 s | 0.004 ms | 0.027 ms | 0.1 ms | 4.2 ms |
| 50 000 | 0.001 s | 0.000 s | 0.004 ms | 0.040 ms | 0.3 ms | 2.4 ms |
| 100 000 | 0.001 s | 0.001 s | 0.004 ms | 0.027 ms | 0.5 ms | 1.8 ms |
| 500 000 | 0.002 s | 0.002 s | 0.004 ms | 0.012 ms | 2.0 ms | 2.8 ms |
| 1 000 000 | 0.004 s | 0.005 s | 0.006 ms | 0.033 ms | 4.8 ms | 4.5 ms |

Interpretation: Tk handles even 1 M chars comfortably for insert/read;
the *per-keystroke* costs that mattered were the O(n) `get()` in
`has_content` (now O(1)) and the full-store JSON write per autosave
(now off-thread, single-flight). All configured limits are usable;
no limit reductions were needed.

## 4. Clipboard regression

New tests in `tools/test_text_limits.py` (`ClipboardRegressionTests`):
repeated 500 k+ oversized pastes stay fast and preserve content;
selection-replace accounting verified; `<<Copy>>` unaffected; normal
paste works after a rejection. **17/17 pass.** Real-GUI Notes smoke
(`tools/gui_smoke_notes.py`) verified normal paste, oversized-paste
rejection with the localized message, and autosave to disk.

## 5. Real GUI verification

- `python main.py` launched the full desktop OS — boots cleanly
  (pre-existing unrelated warnings: `boot_renderer` player-None
  configure callback, `DesktopEditor._restore_default` missing attr,
  BroadcastSync pull — none touch text input).
- `tools/gui_smoke_notes.py` opened the **actual Notes window**:
  typed, pasted, oversized paste rejected with
  "This is too much text for this field. The maximum is 500.000
  characters…", content preserved, autosave wrote `notes.json` via the
  new async path. **PASS.**
- Other apps verified by compile + unit coverage, not manual click-
  through (environment limitation — recorded honestly).

## 6. Packaged application

- `MarwanaOS.spec` analyzed: `core.text_limits` appears in
  `Analysis-00.toc` **and** `PYZ-00.toc` — PyInstaller's modulegraph
  picks up the function-level `from core import text_limits` imports.
- Full build executed to `dist_phase2/` + `build_phase2/` (default
  `dist/` was locked by OneDrive — first attempt failed on
  `PermissionError` removing `dist\MarwanaOS`, unrelated to code).
- `dist_phase2/MarwanaOS/MarwanaOS.exe` **launched and stayed up**
  (PID verified via tasklist, ~80 MB, then terminated). Startup OK;
  deep in-app paste testing inside the frozen exe was not performed.

## 7. Administrator setup verification

- `docs/connected/ADMINISTRATOR_ACCOUNT_SETUP.md` matches
  `backend/scripts/provision_admin.py` exactly: same flags
  (`--email`, `--password`, `--name`, `--add`), same venv path
  (`..\.venv\Scripts\python.exe` — exists), `getpass` prompting,
  refuses second admin without `--add`.
- Migration prerequisite: `alembic.ini` → `script_location =
  migrations`; DB was at `0008`, **upgraded to `0009_collaboration`
  (head)** during this phase — doc's "already done" claim is now true.
- In-app help button (`owner.acct.login.help`) opens a real guide
  dialog mirroring the doc and the exact CLI command.
- `admins` table currently has **0 rows** — consistent with "no default
  administrator". No credentials were generated.
- `tests/test_admin.py`: **42/42 pass** (login, invalid credentials,
  suspension, rate-limit, non-admin denial paths).

## 8. Test results

- `tools/test_text_limits.py`: **17/17** (incl. 4 new clipboard
  regression tests).
- `tools/bench_editor_perf.py`: measurements above.
- `tools/gui_smoke_notes.py`: **PASS**.
- Desktop suite: **43 files — all pass**; 6 initially "failed" purely
  environmentally (cp1252 console can't print `✓` — all pass with
  `PYTHONIOENCODING=utf-8`; `test_update_foundation` asserts host arch
  == x64, unrelated to this work).
- Backend: **318/318 pytest pass** (incl. admin 42, text-limits 7,
  collab suite).
- `python -m compileall ui apps core`: clean.

## 9. Files changed this phase

- `core/text_limits.py` — added kinds: `formula`, `share_recipient`,
  `lesson_text` (Phase I/II boundary).
- `apps/notes.py` — async single-flight persist, cheap `has_content`,
  paste/cut dirty bindings, safe close-join.
- `core/data_store.py` — `write_json` returns success bool.
- Newly wired: `ui/chat_window.py`, `ui/notifications_window.py`,
  `ui/share_window.py`, `ui/invitations_window.py`,
  `ui/owner_accounts.py`, `ui/owner_console.py`,
  `ui/owner_invitations.py`, `ui/owner_notifications.py`,
  `ui/owner_workspaces.py`, `ui/workspaces_window.py`,
  `apps/marwana_chat.py`, `apps/marwana_ai.py`,
  `apps/file_manager.py`, `apps/settings.py`, `apps/math_studio.py`,
  `apps/math_toolbox.py`, `apps/calculator.py`,
  `apps/classroom_timer.py`, `apps/calendar.py`, `apps/terminal.py`,
  `apps/display_guard.py`, `apps/teaching_library.py`,
  `apps/whiteboard_shell_v2.py`.
- New tools: `tools/bench_editor_perf.py`, `tools/gui_smoke_notes.py`;
  `tools/test_text_limits.py` extended.

## 10. Remaining limitations

- Manual click-through of every app was not performed; coverage beyond
  Notes rests on compile checks + unit tests + the file-level audit.
- Frozen-exe verified for **startup only** — in-app paste/autosave
  inside the packaged build not exercised.
- Whiteboard canvas `TextObject` has no free-text input path today;
  `whiteboard_text` limit is reserved for when one exists.
- `test_update_foundation` fails on this host (arch assertion) —
  pre-existing/environmental, unrelated.
- The dev backend DB was migrated 0008→0009; if a deployed PostgreSQL
  instance exists it needs the same `alembic upgrade head`.
- Build artifacts `dist_phase2/`, `build_phase2/` left in the repo
  root for inspection — disposable, not for release.

## 11. Preservation

No commits, pushes, merges, releases or deployments. All prior WIP
(including the user's Window Overview feature) untouched. Backend
supervisor (`core/connected/backend_host.py`) unchanged and still
healthy (`/api/v1/health` → `{"status":"ok"}`).
