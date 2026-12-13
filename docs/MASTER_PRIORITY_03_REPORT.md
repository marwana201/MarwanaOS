# WP-MASTER-PRIORITY-03 — Release Hygiene & Unified Sign-off Report

**Date:** 2026-12-12 · Audit/fix WP — two safe standalone fixes
committed locally; no push/fetch/deploy; all parallel WIP preserved.

---

## 1. Clean-checkout test dependency — RESOLVED

**Investigation:** `test_golden_v1_fixture_migration_preserves_all`
(`tools/test_math_content_model.py:399`, committed since baseline
`aceafc2`) reads `tools/fixtures/math_studio_v1_golden.json`. The
fixture is referenced **only** by this test — it is not B6-MS9 feature
code; it is the committed test's missing dependency (synthetic V1
document + bank item, explicitly "GEEN echte gebruikersdata", 31 lines).
Earlier classification as "runtime artifact" was overly cautious.

**Fix:** committed the fixture unchanged — zero test modification, no
assertion weakening, no skip. Clean checkout now self-contained.

**Commit:** `73a594d test(math-studio): add v1 golden migration fixture`

## 2. Backend interpreter selection — RESOLVED

**Root cause (confirmed WP-02):** `_spawn()` used
`sys.executable -m uvicorn`; under WindowsApps system Python the child
dies with "No module named uvicorn" → `unavailable` → offline message.

**Fix in `core/connected/backend_host.py`:**
- `_interpreter_candidates()`: project `.venv` (`Scripts/python.exe` on
  nt / `bin/python` POSIX) first, `sys.executable` fallback, deduped.
- `_has_uvicorn()`: probes each candidate with
  `<python> -c "import uvicorn"` (10s timeout, hidden window).
- `_resolve_interpreter()`: returns first candidate with uvicorn +
  list of checked interpreters.
- `_spawn()` raises `RuntimeError` listing checked interpreters when
  none qualifies → `ensure_ready` reports `unavailable` with the clear
  cause instead of spawning a doomed process. No global installs, no
  config changes, fallback preserved (`sys.executable` still works
  when it has deps).

**Commit:** `95c936c fix(connected): select interpreter with backend deps
for local spawn` (+ 5 new unit tests in `tools/test_backend_host.py`)

## 3. Regression results

| Suite | Working tree | Committed state (worktree @ `73a594d`) |
|---|---|---|
| `test_backend_host.py` + `test_math_content_model.py` | **53/53 PASS** | **53/53 PASS** |
| Full relevant set (6 animation + connected tools/tests + backend_host + content model, 18 files) | 343 pass, **2 fail** — the two known `notif_sse` WIP artifacts (109 working locale keys vs committed 81; `connected.doc_fallback` undefined in working locales) — unchanged, WIP-attributable | **345/345 PASS** — clean checkout fully green, incl. previously failing golden test |

The 2 working-tree failures are identical to the documented WIP
attribution; committed state is clean.

## 4. Files & commits

- `95c936c` — `core/connected/backend_host.py`, `tools/test_backend_host.py`
- `73a594d` — `tools/fixtures/math_studio_v1_golden.json`

Both diffs inspected before staging; no other files touched.
`backend/` share-service WIP, MarwanAI migration WIP, website tree:
untouched.

## 5. WIP preservation

~581 working-tree entries preserved; only the two fix commits added.
No staging of unrelated files; no reset/stash/amend/push/fetch.

## 6. Unified Experience WP-0 — architecture delivered

`docs/UNIFIED_EXPERIENCE_WP0_ARCHITECTURE.md` — decidable document:
7 decisions (D1–D7), exists-vs-new-build list explicit, migration
order WP-U-0 → WP-U-1 (`activate_app` contract + module inventory) →
WP-DS-01 (design tokens) → per-module WPs (Whiteboard → Math Studio →
MarwanAI → pane-able candidates → Settings), binding preservation
guarantees, stop conditions. **Awaiting owner approval — no
implementation started.**

## 7. Git status

- `MarwanaOS` repo: branch `main`, HEAD `73a594d`,
  `origin/main` `7eedca7` — **14 unpushed commits**, remote untouched.
- `marwanaos-website`: `preview/next-01` @ `bf46203`, origin @
  `55b8cfb`, 11 modified files (WP-10 WIP) — untouched.
- **Nothing published externally.**

## Status confirmations (WP §3)

- MarwanAI R4H remains **GO WITH LIMITATIONS** pending owner product
  acceptance; migration WIP (`apps/marwanai_web/` untracked,
  `marwana_ai.py` deleted, `marwana_chat_parts/`) preserved.
- Website live; WP-10 SEO batch and parallel tree untouched.
- Provider settings / local config unchanged.
