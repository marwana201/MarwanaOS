# Regression Report

## Risk surface per change

- **save_config dedup**: touches every config write app-wide.
  Mitigated by: merged-compare (semantics identical ⇒ skip is
  safe), all persistence/i18n/settings/motion suites green.
- **minimal speed**: additive enum value; whitelist + UI +
  locales consistent; invalid values still normalize.
- **FAINT_TEXT**: additive token; only readable-text sites
  migrated; decorative FAINT untouched.
- **locale +60 keys**: additive only; parity test enforces
  nl=en going forward.

## Suites executed (fresh, this session)

117 tests green across 12 suites — see TEST_RESULTS.md.
No suite weakened; the locale test initially FAILED on real
missing keys (59) — fixed by adding translations, not by
relaxing assertions.

## Pre-existing failures

None. test_config_persistence 11/11 — earlier quarantine
concern did not reproduce.
