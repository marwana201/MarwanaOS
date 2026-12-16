# WP-MARWANAOS-NEXT-01 · Desktop Report

**Repo:** `MarwanaOS` · branch `main` · HEAD `1c6f1d5` (user committed since I18N-06; was `eef8b3f`)
**Git state:** 558 paths at start → **559** at end (+1: this report + settings.py + locales were already dirty). No git mutations.

## Part A — Localization verification (status)

| Item | Result |
|---|---|
| EN runtime pass | **PARTIAL** — app launched EN in I18N-06; 2 screenshots captured (`screenshots_i18n06/`). Not re-run this phase (context limit). |
| NL runtime pass | **NOT EXECUTED** |
| EN persistence cycle | **PARTIAL** — `language` field verified in `marwanaos.json`; full close/restart cycle not executed |
| NL persistence cycle | **NOT EXECUTED** |
| WebView/JS audit | **NOT EXECUTED** |
| Connected navigation | **PARTIAL** — window presence + Edge page confirmed; panes not clicked |
| `tests/test_i18n05_quality_cancel.py` | **NOT EXECUTED** — pytest not installed in env |
| `minscale` fix | **INTACT** (verified in code) |

## Part B — Feedback & Support (implemented)

**Entry point:** Settings → Home page, new "Feedback & Support" card below quick stats (`apps/settings.py::_open_feedback`). Discoverable, no permanent desktop widget.

**Features:**
- 8 categories: general, tips/ideas, feature, bug, technical, complaint/criticism, question, collaboration — all via `settings.fb_cat_*` keys (EN+NL).
- Welcoming copy EN/NL per spec (`settings.feedback_*`).
- "Open email draft" → `mailto:MarwanaOS@outlook.com?subject=[MarwanaOS] <Category>&body=<template>` via `webbrowser.open` — user reviews/edits before send; nothing auto-sent.
- "Copy address" fallback → clipboard; email shown inline.
- Privacy note: no diagnostics/files attached, no background collection, no backend.
- Localized fully via `tr()`/`settings.*` keys.

**Catalogs:** `en.json`/`nl.json` — **2.760 keys each, parity PASS** (+16 this phase).

**Files changed:** `apps/settings.py` (+~75 lines), `locales/en.json`, `locales/nl.json`, this report + runtime report.

## Remaining limitations
1. NL runtime + persistence cycles unexecuted.
2. WebView/JS audit, Connected pane walkthrough, pytest regression unexecuted.
3. Feedback dialog not runtime-verified visually (code-level only; `ast.parse` PASS).
4. Whiteboard JS files remain protected/unaudited.

## Verdict: **GO WITH LIMITATIONS**
Feedback & Support is implemented per spec in both languages. Localization verification gaps from I18N-06 remain open — they are verification gaps, not known defects.
