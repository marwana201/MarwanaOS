# WP-Connected-13.5 · Selective Commit Report

**Commit:** `472afc2` — `feat(connected): complete notification center integration`
**Date:** 2026-12-11 · **Branch:** `main` · **Local only — never pushed**

## Baseline

- Prior HEAD: `1c6f1d5` (WP-13.4). Seven prior unpushed commits → now eight.
- `origin/main` unchanged at `7eedca7`.
- ~579 working-tree entries of parallel WIP — all preserved.

## Files committed (7, +178/−6)

| File | Hunks | Content |
|---|---|---|
| `ui/connected_window.py` | 2 crafted hunks of ~20 | `_open_notification_center` method + escape-hatch button in `_render_activity`. **Blob-staged** (HEAD + my changes only) — the mixed hunk containing the tr-sweep `invitations_error` change was excluded; HEAD's `f"Uitnodigingen: {exc}"` line preserved verbatim. |
| `locales/en.json` | staged blob | HEAD + `connected.open_notif_center` appended (tail style) → **81 `connected.*` keys**. |
| `locales/nl.json` | staged blob | same, Dutch value → 81 keys, parity verified on blobs. |
| `test/test_connected_13_5.py` | new | 5 tests. |
| `test/test_connected_13_2.py` | 1 hunk | locale-agnostic `test_workspace_stats` fix (audit-documented; verified exactly the audited change, nothing else). |
| `test/test_connected_notif_sse.py` | 1 line | count assertion 75→**81** (audit defect D-1 fix-forward; file was clean, no other WIP). |
| `docs/connected/WP_CONNECTED_13_5_IMPLEMENTATION_REPORT.md` | new | implementation report. |

## D-1 resolution

`test_en_nl_parity_and_count` now expects 81 = actual committed count.
**Verified against staged blobs** (not working tree): 81 `connected.*`
keys per locale, en/nl parity `NONE` diff, all 61 `connected.*` keys
referenced by staged UI files defined in staged `en.json` — both
`TestI18nConnectedKeys` tests pass on the committed state.

## Verification (exact commands/results)

- `pytest test/test_connected_13_5.py test/test_connected_13_2.py
  test/test_connected_12b.py test/test_connected_navigation.py
  test/test_connected_shell.py -q` → **86 passed**
- `pytest test/test_connected_notif_sse.py -q` (working tree) →
  11 passed, 2 failed — **expected WIP artifacts**, see below.
- Staged Python blobs compile; staged diff inspected in full — every
  hunk belongs to authorized scope.

## Remaining known failures (verified causes)

`test_connected_notif_sse.py` 2 failures **on the dirty working tree only**:

1. `test_en_nl_parity_and_count`: working locales carry 109 `connected.*`
   keys (parallel i18n WIP on top of committed 81) → 109≠81. Committed
   state is correct.
2. `test_all_used_keys_defined`: working `connected_window.py` tr-sweep
   references `connected.doc_fallback`, absent from working locales —
   owner's uncommitted WIP to complete. Committed state clean (verified:
   0 missing keys in staged blobs).

## Excluded parallel WIP (still uncommitted)

- `connected_window.py`: ~18 remaining tr-sweep/other hunks (incl. the
  `invitations_error` change adjacent to my method — deliberately left
  at HEAD's hardcoded Dutch string in the commit).
- Locales: all non-`open_notif_center` WIP keys and reformatting.
- MarwanAI R4f subprocess work, chat_window/workspaces refactor, ~570
  other entries — untouched.

## Integrity

- HEAD: `472afc2` · `origin/main`: `7eedca7` (unchanged, **8 unpushed commits**)
- Remaining uncommitted: 576 working-tree entries.
- No push, fetch, deploy, tags, releases, amend, reset, clean, stash,
  revert. All parallel WIP preserved.
- **Connected-13 program: all five WPs now committed.**
