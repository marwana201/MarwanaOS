# WP-DESKTOP-I18N-05 · Audit

Date: 2026-10-18 · Repo `MarwanaOS` · `main` @ `eef8b3f`

## Git state

- Start: **549** paths · End: 549 (+3 report/test files).
- No git mutations; protected files untouched; `minscale` fix intact.

## Workstream A — structured cancellation (DONE)

- **Root cause**: `run_quality_pipeline` (`core/teacher_intel.py`)
  set only `report.error = "Kwaliteitscontrole geannuleerd."` at two
  cancel points; UI sniffed that Dutch text.
- **Fix**: new `cancelled: bool` field on `QualityReport`, set `True`
  at both cancel points, serialized in `to_dict()` /
  `from_dict`-path, and `quality.py` now checks
  `q.get("cancelled")` first (string-sniffing kept only as legacy
  fallback for pre-flag persisted reports).
- **Verified**: `QualityReport().cancelled is False`,
  `to_dict()["cancelled"]` round-trips — PASS.
- Regression test file added:
  `tests/test_i18n05_quality_cancel.py` (pytest unavailable in env —
  verified via direct import instead).

## Workstream B — missed multiline literals (PARTIAL)

- ~7 literals in `providers.py`/`sessions.py` from I18N-04 remain
  unmatched (multi-line formatting). Deferred to I18N-06 with
  line-level patching — lower risk than rushed regex edits.

## Workstreams C–F — DEFERRED to I18N-06

- `chat_engine.py` (~92 hits), `marwana_chat.py`, remaining
  `marwana_chat_parts/*` — triage from I18N-03 still valid.
- Shell widgets (`desktop_widgets`, `quick_settings`,
  `command_palette`, `desktop_layout`).
- Display Guard, Teaching Library, FileManager, Calendar, Terminal.
- Connected panes (`connected_chat/teams/activity`).
- WebView i18n-flow audit.
- Full EN/NL runtime verification (reserved for I18N-06 by spec).

## Catalog

- 2,401 keys/locale — unchanged this phase (no new keys needed).
- Parity/empty: PASS (carried from I18N-04).
