# WP-Connected-13.2 · Selective Local Commit Report

## Commit

- **Hash:** `eef8b3f` — `feat(connected): add workspace home experience to teams`
- **Branch:** `main` — local only, **not pushed**
- **Parent:** `06bb93e` (WP-Connected-13.1)
- **origin/main:** `7eedca7` — unchanged; now **5 unpushed local commits**

## Files committed (7)

| File | Change |
|---|---|
| `ui/connected_teams.py` | new — `TeamsPane` workspace home (+844) |
| `ui/connected_window.py` | Teams tab delegated to pane; deep links, `_open_team`, `_refresh_workspaces`, `_ws_done` repaint (crafted hunks) |
| `test/test_connected_13_2.py` | new focused suite, 24 tests (+377) |
| `test/test_connected_notif_sse.py` | key count 67→74; usage scan extended to `connected_teams.py` |
| `locales/en.json` | +7 `connected.team_*` keys (74 total) |
| `locales/nl.json` | +7 `connected.team_*` keys — parity verified |
| `docs/connected/WP_CONNECTED_13_2_IMPLEMENTATION_REPORT.md` | implementation report |

## Selective-staging detail

### `ui/connected_window.py` — crafted per-hunk patch
Working-tree diff had 17 hunks. **8 staged, 9 excluded:**

- **Staged (13.2):** `TeamsPane` import, `_teams_pane` init/cleanup, workspace deep-link → `select_workspace`, `_ws_done` pane repaint + `_refresh_workspaces`, Overview card → `_open_team`, Teams section replacement (`_teams_surface`/`_render_teams`/`_open_team`; `_open_ws_chat` preserved as context), `_open_team` helper.
- **Excluded (parallel WIP):** `beta_gate` gate, all `tr()` i18n-sweep hunks (header labels, quick actions, doc cards, share/org/colleague dialogs) — remain uncommitted.

### `locales/en.json` / `nl.json` — blob-level crafted staging
Staged blobs = HEAD content + exactly the 7 `connected.team_*` key-lines (comma-boundary corrected at the `connected.create_group` anchor; JSON re-validated; en/nl parity = 74 keys each). All ~1000 unrelated WIP locale keys (`marwanai_f.*`, `math_studio.*`, `tutorial.*`, etc.) remain uncommitted.

### Wholesale-staged (verified pure 13.2)
`test_connected_notif_sse.py` (4-line diff inspected), new files.

## Verification before commit

- Staged `connected_window.py` + `connected_teams.py` compile (`ast.parse` on staged blob).
- Staged locale JSON valid; connected.* parity en == nl == 74.
- `git show HEAD` scanned: **zero** `beta_gate`/`marwanai`/`math_studio`/`whiteboard` content.
- `ui/workspaces_window.py` confirmed **not staged** — its 15-line destroy-safety WIP diff remains uncommitted (pre-existing parallel work, not 13.2).
- **Tests:** `pytest test/ -k connected` — **136 passed**; `tools/test_connected.py` — **72/72 OK**.

## Excluded / preserved WIP

- `beta_gate`, `tr()` i18n sweep, `ui/toast.py`, toast tests, open_dialog migration — uncommitted.
- All non-connected locale WIP — uncommitted.
- `ui/workspaces_window.py` destroy-safety change — uncommitted (parallel WIP).
- Math Studio, Whiteboard, MarwanAI and all other parallel work untouched.
- **541 porcelain entries** remain after commit.

## Boundary confirmation

No push, fetch, deploy, tag, release, amend, reset, stash, clean or revert performed. `origin/main` remains `7eedca7`.
