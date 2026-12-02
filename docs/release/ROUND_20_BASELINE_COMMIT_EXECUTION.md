# Round 20 — Baseline Commit Execution Report

**Date:** 2026-12-02 · **Authorization:** commit 1 only (per Round 19 plan)

---

## Result: BASELINE COMMIT SUCCESSFUL (after Round 20.1 correction)

Round 20 initially stopped on a staging deviation (18 excluded dev-probe
files caught by the `tools/**/*.py` glob). Round 20.1 authorized Option A:
unstage exactly those 18 files, re-audit, commit. Executed below.

## Round 20.1 — staging correction & commit

### Unstage
`git restore --staged` on the exact 18 paths from the Round-20 audit
(`tools/ambient_*` ×4, `aurora_capture`, `tb81/812×2/813/82` probes,
`taskbar_8_0_proto`, `g26_supervisor`, `soak_fase3` ×2,
`math_vision_battery/*.py` ×4). Working tree untouched — files remain
untracked.

### Re-audit (all checks passed)

| Check | Result |
|---|---|
| Staged total | **1031** (858 A + 30 D + 71 M + 72 R) ✅ |
| 18 excluded files | unstaged, still present untracked ✅ |
| Other unstaged-by-accident | none — only intended paths touched ✅ |
| 102 deletions | 30 pure D + 71 experiments→whiteboard renames + 1 `core/whiteboard/algebra_engine.py`→`core/algebra_engine.py` rename ✅ |
| Secrets/env/keys/pem | none (`.env.example` placeholders only) ✅ |
| `diff --cached --check` | cosmetic whitespace only ✅ |
| §11 exclusion list | fully satisfied ✅ |

### Commit

- **Hash:** `aceafc21184daff7e1fa8abe7583dc553a369737` (`aceafc2`)
- **Message:** `chore(release): establish MarwanaOS product baseline`
  (with Devin trailer)
- **Stat:** 1031 files changed, +149,550 / −12,991
- **Post-commit status:** only 162 untracked files remain (excluded
  scratch/probes/artifacts + `nul` files) — zero modified/deleted ✅
- **RC12 integrity:** all three exe SHA-256 re-verified identical ✅
- **No push, no tag, no build, no signing, no publication** ✅

---

## Original Round 20 report (deviation that triggered the stop)

A staged-file audit deviation was found **before** commit. Per the
Round-20 stop rules, nothing was committed and the deviation was not
auto-corrected. The index currently holds the staged set described
below; it can be adjusted on your decision.

## 1. Preflight — all passed

| Check | Result |
|---|---|
| Branch | `main` ✅ |
| HEAD | `e6c491a` ✅ (unchanged) |
| Status vs Round 19 | 71 M / 102 D / 1092 untracked — identical ✅ |
| `dist/`, RC10–12, `%LOCALAPPDATA%` | untouched ✅ |

## 2. Staging executed (Round 19 §10 pathspecs)

Commands run: `git add -u` · `git add apps ui core whiteboard tests docs` ·
`git add backend -- :(exclude)…` · `git add MarwanaOS-Whiteboard.spec
MarwanaOS-diag.spec` · `git add ':(glob)tools/**/*.py'
':(glob)tools/**/*.ps1' ':(exclude,glob)tools/_*'`

## 3. Staged audit — deviation found

**1049 files staged** (+152,141/−12,991 per `--stat`):

- ✅ 71 M, 30 pure D + 73 R (prototype→`whiteboard/` renames) — the 102
  deletions all accounted for
- ✅ 1 rename `core/whiteboard/algebra_engine.py` → `core/algebra_engine.py`
  (legit: the algebra solver lives at `core/` top-level, content-similar)
- ✅ No `tools/_*`, no backend logs/db/data, no `.env` (only documented
  `.env.example`), no secrets/keys/pem
- ✅ `diff --cached --check`: only cosmetic whitespace warnings
- ❌ **18 files staged that Round 19 §6/§11 classified EXCLUDE** —
  dev-probe/benchmark scripts that are `.py` and slipped through the
  `tools/**/*.py` glob (Round 19 §10's own command had this same flaw;
  §11's exclusion list is the correct intent):

```
tools/ambient_alpha_probe.py      tools/ambient_alpha_probe2.py
tools/ambient_preview_24.py       tools/ambient_review_capture.py
tools/aurora_capture.py           tools/g26_supervisor.py
tools/soak_fase3.py               tools/soak_fase3_attach.py
tools/taskbar_8_0_proto.py        tools/tb81_blur_test.py
tools/tb812_blur_probe.py         tools/tb812_blur_probe2.py
tools/tb813_tint_capture.py       tools/tb82_tint_capture.py
tools/math_vision_battery/{bench5,gen_cases,rescore,run_battery}.py
```

## 4. Decision needed

**Option A (recommended):** unstage the 18 files
(`git restore --staged <paths>`), re-run audit → commit 1 proceeds with
1,031 files — matches Round 19 §11 exclusion intent exactly.

**Option B:** keep them — they're legitimate dev tooling; including them
in the baseline is defensible (they're code, not data), but contradicts
the approved exclusion list.

**Option C:** stop entirely, leave index staged, revisit later.

## 5. Post-commit verification — N/A (no commit)

- Commit hash: none
- Push/tag/build/signing/publication: **none performed**
- Working tree: fully preserved; only the git index was modified

## 6. Statuses

| Gate | Status |
|---|---|
| Preflight | ✅ pass |
| Staging | ⚠️ executed with 18-file deviation |
| Staged audit | ❌ deviation → stop rule triggered |
| Commit 1 | ⛔ not executed |
| Everything else | untouched |

**Awaiting your decision on Option A/B/C.**
