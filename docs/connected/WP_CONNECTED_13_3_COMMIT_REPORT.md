# WP-Connected-13.3 · Selective Commit Report

**Commit:** `07d4e10` — `feat(connected): add standalone app deep links`
**Date:** 2026-04-13 · **Branch:** `main` · **Local only — never pushed**

## Baseline

- Prior HEAD: `eef8b3f` (WP-Connected-13.2). Five prior unpushed commits now six.
- `origin/main` unchanged at `7eedca7`.
- Working tree carried ~540 WIP entries of parallel work (MarwanAI web R4e,
  chat_window dialogs/menu_skin refactor, beta_gate, tr() i18n sweep,
  workspaces destroy-safety, locale additions, etc.). All preserved.

## Files committed (7, +384/−3)

| File | Hunks | Content |
|---|---|---|
| `ui/chat_window.py` | H13, H14 of 17 | conv-header "Open in Connected" button + `_open_in_connected()` handler. H1–H12, H15–H17 excluded (dialog/menu_skin refactor, beta_gate, status labels, offline, send-pending WIP). |
| `ui/workspaces_window.py` | H3, H4 | detail `_head()` "Open in Connected" button + handler. H1–H2 excluded (pre-existing destroy-safety WIP). |
| `locales/en.json` | staged blob | HEAD + `connected.open_in` only (75 `connected.*` keys). |
| `locales/nl.json` | staged blob | HEAD + `connected.open_in` only — parity verified. |
| `test/test_connected_13_3.py` | new | 13 focused tests. |
| `test/test_connected_notif_sse.py` | 1 hunk | expected `connected.*` count 74→75. |
| `docs/connected/WP_CONNECTED_13_3_IMPLEMENTATION_REPORT.md` | new | implementation report. |

## Verification

- Staged diff inspected in full — every hunk is 13.3 scope; zero beta_gate /
  MarwanAI / MathStudio / Whiteboard content.
- Staged Python blobs compile.
- Staged locale blobs: valid JSON, 75 `connected.*` keys each, en/nl parity.
- Staged `connected_window.py` contains zero `doc_fallback` references;
  staged locales have no keys beyond HEAD+`open_in` — commit is self-consistent.
- Tests: `test_connected_13_3.py` 13/13, `test_connected_13_2.py` 24/24 (after
  locale-agnostic fix below), `test_connected_navigation.py` + focused set
  56/56; connected/chat/workspaces selection 145 passed.

## Excluded parallel WIP (still uncommitted)

- `chat_window.py`: 15 hunks of unrelated refactor/WIP.
- `workspaces_window.py`: 2 destroy-safety hunks.
- `connected_window.py`: tr() i18n sweep + beta_gate hunks, incl. unstaged
  `tr("connected.doc_fallback")` usage at line ~622 whose key does not yet
  exist in working locales (parallel-WIP inconsistency, left untouched).
- `apps/marwana_ai.py` deletion, ~1000 extra locale keys, all other WIP files.

## Known working-tree test noise (NOT caused by this commit)

Running pytest against the dirty working tree shows 2 failures in
`test_connected_notif_sse.py` (`test_all_used_keys_defined`,
`test_en_nl_parity_and_count`): working locales contain 103 `connected.*`
keys and working `connected_window.py` references a not-yet-defined
`connected.doc_fallback`. Both are artifacts of uncommitted parallel WIP —
the staged/committed state is consistent (75 keys, no dangling reference).

## Incidental fix left UNCOMMITTED

`test/test_connected_13_2.py::test_workspace_stats` asserted hardcoded
English stat labels and failed once the active locale became Dutch
(`DEFAULT_LANGUAGE="nl"`). Fixed to derive expected labels via `tr()` —
locale-agnostic. This is a 13.2-file change, outside 13.3 commit scope, so it
remains an uncommitted working-tree modification pending owner direction.

## Integrity

- HEAD: `07d4e10` · `origin/main`: `7eedca7` (unchanged, 6 unpushed commits)
- No push, fetch, deploy, tags, releases, amend, reset, clean, stash, revert.
- All parallel WIP preserved.
