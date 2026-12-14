# WP-Connected-13.4 · Selective Commit Report

**Commit:** `1c6f1d5` — `feat(connected): add conversation search and filters`
**Date:** 2026-12-11 · **Branch:** `main` · **Local only — never pushed**

## Baseline

- Prior HEAD: `07d4e10` (WP-13.3). Six prior unpushed commits → now seven.
- `origin/main` unchanged at `7eedca7`.
- ~558 working-tree entries of parallel WIP — all preserved.

## Files committed (6, +483/−8)

| File | Hunks | Content |
|---|---|---|
| `ui/connected_chat.py` | all 5 diff hunks | imports, `__init__` state, search row + filter chips in `build()`, filtered `render_list`, `_set_conv_filter`/`_clear_conv_search`. Diff verified 100% 13.4 — no mixed WIP. |
| `ui/connected_common.py` | 1 appended block | `CONV_FILTERS`, `_conv_unread`, `_conv_search_text`, `_conv_filter_match`, `_filter_conversations`. |
| `test/test_connected_13_4.py` | new | 22 tests. |
| `locales/en.json` | staged blob | HEAD + 5 keys (`connected.conv_filter_{all,direct,group,unread}`, `connected.conv_no_results`) — flat tail style matching HEAD. |
| `locales/nl.json` | staged blob | same, Dutch values. |
| `docs/connected/WP_CONNECTED_13_4_IMPLEMENTATION_REPORT.md` | new | implementation report. |

Staged locale state: 80 `connected.*` keys per language, en/nl parity
verified on the staged blobs; total keys 1140/1140.

## Verification

- Full staged diff inspected — every hunk is 13.4 scope.
- Staged Python blobs compile (`connected_chat`, `connected_common`,
  `test_connected_13_4`).
- Staged locale blobs valid JSON; LF endings preserved (initial CRLF
  staging attempt caught and rebuilt in binary mode — final diff is
  exactly +5 lines/file).
- Tests: **22/22** new · **124/124** focused regression
  (13.1+13.2+13.3+13.4+navigation).
- `ui/chat_window.py`, `ui/workspaces_window.py`, backend: zero diff.

## Known unrelated working-tree failures (NOT in this commit)

`test_connected_notif_sse.py::test_all_used_keys_defined` and
`test_en_nl_parity_and_count` fail against the dirty working tree due to
parallel WIP: working locales carry ~113 `connected.*` keys (vs 80
committed) and working `connected_window.py` references
`connected.doc_fallback`, which is not yet defined in working locales.
Their WIP fixes were deliberately not touched or staged.

## Excluded parallel WIP (still uncommitted)

- `test/test_connected_13_2.py` locale-agnostic `test_workspace_stats`
  fix (13.2-file change, outside 13.4 scope — remains uncommitted).
- All chat_window/workspaces_window refactor hunks, tr() i18n sweep,
  beta_gate, MarwanAI web R4f edits, ~1000 extra locale keys, etc.

## Integrity

- HEAD: `1c6f1d5` · `origin/main`: `7eedca7` (unchanged, 7 unpushed commits)
- Remaining uncommitted: 554 working-tree entries.
- No push, fetch, deploy, tags, releases, amend, reset, clean, stash,
  revert, or overwrite. All parallel WIP preserved.
