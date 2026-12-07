# WP-Connected-9A — Connected Client Integration & Commit Preparation

**Mode:** preparation/audit only — nothing staged, committed or pushed.

---

## 1. Executive verdict: **READY FOR COMMIT REVIEW**

The Connected client file set is fully identified, self-contained against
committed code, and all relevant tests pass. One flagged item: the
`core/app_registry.py` diff contains a 4-line **unrelated comment hunk**
(Release Manager note) that will ride along — harmless, but disclosed.

## 2. Repository baseline

- Branch `main` @ `54ef421`, in sync with `origin/main`.
- **500 porcelain entries** (modified + untracked WIP across the repo).
- Connected-relevant uncommitted set identified below; everything else
  excluded.

## 3. Dependency analysis (verified)

`ui/connected_window.py` (1014 lines, parses cleanly) imports:

- `core.connected.{chat, share, workspaces, notifications, invitations,
  directory, status, session, auth}` — all tracked; only
  `chat/client/http/status` modified (Connected-scoped diffs: share_ref
  cards, org/discoverable profile fields, SSE resilience, status codes)
  and `directory.py` new.
- `core.i18n.tr`, `core.logger`, `core.window_manager
  {clear_window_content, register_window}`, `ui.design {DANGER, MUTED,
  PANEL_ACTIVE, SUCCESS, TEXT, WARNING}` — **all exist in committed
  HEAD versions** (verified via `git show HEAD:`). The WIP modifications
  to `window_manager.py`/`design.py`/`config.py`/`locales` are
  **unrelated** (window/taskbar, theme tokens, config-path refactor,
  owner-console i18n) and are NOT required.

⇒ The commit set is self-contained; no hidden dependency on other WIP.

## 4. Proposed commit file list

### A. Required Connected client (6)
| File | Why |
|---|---|
| `ui/connected_window.py` | The unified Connected shell — the feature itself |
| `core/connected/directory.py` | Colleague discovery facade (WP-3) — imported by shell |
| `core/connected/chat.py` | share_ref document cards + chat service changes (WP-1) |
| `core/connected/client.py` | `organization`/`discoverable` profile fields, `directory_colleagues`, share_ref send (WP-1/3) |
| `core/connected/http.py` | Network error classification for offline UX (WP-4) |
| `core/connected/status.py` | Connection-status fix |

### B. Shared integration (1)
| File | Why |
|---|---|
| `core/app_registry.py` | Registers "Connected" app entry. **Contains one unrelated 4-line comment hunk** (Release Manager note) — disclosed; alternative is manual hunk staging which is not recommended. |

### C. Tests (7)
| File | Why |
|---|---|
| `test/test_connected_shell.py` | Shell orchestration tests (12) |
| `test/test_hosting_prep.py` | Backend hosting/storage tests (Connected WP-6) |
| `tools/test_connected.py` | +133 lines: ChatService/SSE tests (72 total pass) |
| `tools/connected_resilience.py` | Resilience test tool |
| `tools/connected_e2e/__init__.py` `harness.py` `probe_j.py` `probe_stream.py` `run_s2.py` | E2E harness — **exclude `artifacts/` (5.4 MB screenshots) and `__pycache__`** |

### D. Documentation (14)
`docs/connected/*.md` — all WP_CONNECTED_* reports + Connected audits
(14 files, all Connected-scoped). Optionally also the two
`docs/release/ROUND_50_WP_R50_3E/3F_*CONNECTED*` reports — recommend
including for completeness.

### E. Excluded WIP (reasons)
- `core/config.py` — unrelated config-path refactor; not a dependency.
- `locales/en.json`, `locales/nl.json` — owner-console i18n, 5000+ lines unrelated.
- `core/window_manager.py`, `ui/design.py` — unrelated WIP; committed versions satisfy imports.
- `test/test_wb_doc_ipc.py`, all whiteboard/release-manager/AI-Lab WIP.
- `tools/connected_e2e/artifacts/` — generated screenshots (consider a `.gitignore` entry separately).
- `tools/test_tutorial_i18n.py` — unrelated.

## 5. Security scan

- No credentials, tokens, URLs-with-secrets, or real connection strings
  in candidate files.
- Only hit: `run_s2.py:260` synthetic test-password default
  (`"S2TestPassword1!"`) in the E2E harness — acceptable test fixture,
  flagged for awareness.
- No machine-specific paths; `localhost` defaults remain only as
  documented fallbacks.

## 6. Test results

| Command | Result |
|---|---|
| `.venv/Scripts/python -m pytest test/test_connected_shell.py -q` | **12/12** |
| `.venv/Scripts/python tools/test_connected.py` | **72/72** (21s) |
| Backend focused (share/security/readiness/netprobe) | **64/64** |
| `ast.parse(ui/connected_window.py)` | OK, 1014 lines |

## 7. Exact staging commands (NOT executed)

```bash
git add ui/connected_window.py \
        core/connected/directory.py \
        core/connected/chat.py core/connected/client.py \
        core/connected/http.py core/connected/status.py \
        core/app_registry.py \
        test/test_connected_shell.py test/test_hosting_prep.py \
        tools/test_connected.py tools/connected_resilience.py \
        tools/connected_e2e/__init__.py tools/connected_e2e/harness.py \
        tools/connected_e2e/probe_j.py tools/connected_e2e/probe_stream.py \
        tools/connected_e2e/run_s2.py \
        docs/connected/*.md
git diff --cached --stat   # verify ~26 files, no surprises
```

Suggested message:
`feat(connected): unified teacher collaboration window — chats, teams, activity, colleague directory, share cards (WP-Connected-1/2/3/4)`

Expected stats: ~26 files, roughly +3,500/−60 (connected_window 1014 +
directory ~60 + diffs ~400 + tests/tools ~600 + docs ~2,500).
Remaining WIP after commit: ~475 entries.

## 8. Hosted config instructions (for pilot, not executed)

`config.json` (alongside existing keys — verify actual file first):
```json
"connected": { "base_url": "https://marwanaos-connected.onrender.com" }
```

## 9. Ten-step supervised smoke-test plan

| # | Step | Class |
|---|---|---|
| 1 | Client startup → Connected window opens | local/read-only |
| 2 | Backend health check reaches hosted `/api/v1/health` | local/read-only |
| 3 | Login with existing authorized test account | owner action |
| 4 | Registration (only if no test account) | **mutates prod — approval** |
| 5 | Client restart → session restored | local/read-only |
| 6 | Chat: open conversation, send/receive one message | **mutates prod — approval** |
| 7 | Colleague search + org filter | local/read-only |
| 8 | Workspace/team list visibility | local/read-only |
| 9 | Share upload + authorized download + unauthorized rejection | **mutates prod — approval** |
| 10 | Logout → token rejected | mutates session only — approval |

## 10. Remaining owner decisions

1. Approve the commit set (esp. the `app_registry.py` comment hunk).
2. Include `docs/release/ROUND_50_*CONNECTED*` reports? (recommended yes)
3. Add `tools/connected_e2e/artifacts/` to `.gitignore`? (recommended, separate tiny change)
4. Client commit message wording.

## 11. Recommended next action

Owner reviews §4 → authorize commit → then WP-Connected-9B: `config.json`
base_url + supervised smoke steps 1–10.

*Nothing staged/committed/pushed; all 500 WIP entries preserved.*
