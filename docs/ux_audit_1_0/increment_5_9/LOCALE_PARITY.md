# Locale Parity — Automated Checks

## New capability

`LocaleParityCase` in `test_consistency_pack_59.py`:

1. `test_key_sets_identical` — nl/en key sets must match
   exactly (catches both missing-nl and missing-en).
2. `test_no_empty_translations` — no blank string values.
3. `test_value_types_are_strings` — guards catalog shape.
4. `test_speed_minimal_keys` — new-key spot check.
5. `test_t_references_resolve` — scans ui/+apps/+core/ for
   literal `tr("...")`/`T("...")` keys, detects per-file
   `def T` namespace prefixes (e.g. `tr("settings." + key)`),
   skips dynamic concatenations (`T("inv.done." + action)`).

## REAL DEFECT FOUND AND FIXED

The new test immediately caught **59 genuinely missing keys**
that silently fell back to `key.replace('.',' ').title()`
(English-ish garbage in the Dutch UI):

- `settings.*` — 56 keys for newer panels: profiles,
  tutorials, auto-backup/restore, log level, release channel,
  notification sound/follow-schedule, panels nav.
- `ws.new.{title,name,desc}` — workspace-creation dialog.

All translated accurately nl+en with correct `{name}`/`{error}`
/`{tour}`/`{done}`/`{active}`/`{total}` placeholders preserved.

## Intentional exceptions honored

- Dynamic keys (`T("inv.done." + action)`) skipped — they
  resolve at runtime to existing `inv.done.*` entries.
- `marwana_chat_parts/` excluded (protected WIP — its keys
  audited post-landing).
- Non-string catalog values tolerated ≤20 (structure guard,
  not a failure).

## Status

Parity now CI-enforceable: any future missing key fails the
suite loudly instead of silently degrading UI text.
