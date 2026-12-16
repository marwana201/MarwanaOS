# WP-I18N-COMMIT-01 — Controlled Localization Restoration & Closure Commits — REPORT

**Date:** 2026-12-13 · **Status:** complete — two local commits made,
no push. All other WIP preserved.

## 1. Commits

| # | Hash | Message | Content |
|---|---|---|---|
| 1 | `a8112f2` | `fix(i18n): restore Dutch and English locale catalogs` | `locales/en.json` + `locales/nl.json` at restoration state: HEAD 1164 → **2777 keys each**, +5648/−2422 lines vs `73a594d` |
| 2 | `6679d38` | `fix(i18n): complete localization key coverage` | locales +103 keys/lang & NL value fix; `tools/connected_e2e/run_s2.py`; `test/test_connected_notif_sse.py`; `backend/app/static/shareapp/wb/app/src/i18n-nl.js` (new, 245 lines); `docs/I18N_CLOSURE_PROPOSAL.md`; `docs/I18N_CLOSURE_FINAL_REPORT.md` — 775+/8− |

Pre-commit chain: `73a594d` → `a8112f2` → `6679d38` (local `main`,
`origin/main` still `7eedca7`; 16 unpushed commits total now).

## 2. Separation proof

- **Restoration content** was reconstructed byte-exactly: pre-closure
  backups (`%TEMP%\{en,nl}_backup.json`, taken immediately before the
  closure apply script ran) contain exactly the parallel workstream's
  2777-key state. Commit 1 = those bytes verbatim.
- **Closure delta** = backups → working files: exactly +103 keys per
  language + the single `connected.no_conversations_yet` NL fix
  (verified by diff: en +103 lines only; nl +103 +1 modified line).
- Staged diffs inspected before each commit; explicit pathspecs only,
  no `git add .`/`-A`.

## 3. Scope decisions & exclusions

- **`ui/connected_window.py`** — contains Track-B WIP (75+/61−) plus
  my one-line `connected.doc_fallback`→`document_fallback` fix at
  L634. Not splittable without hunk surgery; **left uncommitted** —
  the fix rides with the Connected workstream's future commit.
- **`core/i18n.py`** (+131/−10 rewrite: `normalize_language`,
  `_missing_keys`, `get_catalog`, `reload_translations`) and the
  untracked i18n machinery cluster (`core/webview_i18n.py`,
  `backend/app/static/i18n.js`, `whiteboard/app/src/i18n{,-nl}.js`,
  `tools/test_i18n_foundation.py`, `tools/test_tutorial_i18n.py`,
  `tests/test_i18n05_quality_cancel.py`, `whiteboard/app/test/
  share-i18n*`) — belong to the i18n-foundation/webview workstream,
  not the catalog restoration. **Left uncommitted** for that
  workstream's own commit WP.
- **`backend/app/static/shareapp/`** — the committed
  `wb/app/src/i18n-nl.js` is a new file inside an otherwise fully
  untracked shareapp tree (Connected-share WIP). Included per WP
  scope (fallback sync); it is self-contained generated mirror data.
  Its ~32 sibling files remain untracked WIP.
- **Docs** (`MASTER_ROADMAP_STATUS.md`, `UNIFIED_EXPERIENCE_READINESS.md`,
  `MASTER_COMMIT_READINESS_AUDIT.md`, all WP reports) — cumulative
  multi-workstream content; provenance not cleanly attributable →
  left uncommitted.

## 4. Post-commit verification

| Check | Result |
|---|---|
| `test/` full directory | **336/336 PASS** (was 8 expected failures at intermediate commit-1 state — all closure-dependent, green after commit 2) |
| tools suite (i18n_foundation, desktop4_i18n, tutorial_i18n, connected, marwanai_web ×4, settings_core) | **205/205 PASS** |
| `tools/js_harness.py` V8 animation tests | **4/4 PASS** |
| Locale keys | **2880 EN / 2880 NL — exact parity** |
| Empty values / duplicate keys / placeholder mismatches | 0 / 0 / 0 |
| Code-referenced key audit (prefix-aware `tr()`/`T()` scan) | **0 missing** |
| Working tree vs closure snapshots | byte-identical |
| Unrelated WIP | preserved — status still lists all Modified/Deleted/untracked entries; apparent count rose 681→707 only because committing one file inside untracked `shareapp/` makes git list its remaining ~32 files individually instead of collapsing the dir |

## 5. Remaining uncommitted WIP (unchanged, by design)

All non-i18n workstreams: Unified Experience U-1a→U-5E, Connected
UI-dedup + Connected-13 remnants, MarwanAI Reimagined (incl.
ANIMATION_01–05 + IPC guard), AI Math Animations WIP,
`core/i18n.py` + i18n machinery cluster, Teaching Library WIP,
website (separate repo), ~500 other modified/untracked files.

## 6. Risks / notes

- Commit 1 is an **intermediate state**: at `a8112f2` alone, 8
  locale-contract tests fail (missing closure keys) — resolved by
  `6679d38`. If the owner ever rebases/cherry-picks, keep them together.
- The ~30 drafted (non-verbatim-recovered) NL/EN values remain flagged
  for native review in `I18N_CLOSURE_PROPOSAL.md` §2.
- Nested `settings` dict inside catalogs = dead legacy data, kept
  per WP instruction.
- `dist*/_internal` locale copies regenerate at next build.

**Stopped — no push performed. Awaiting explicit owner authorization.**
