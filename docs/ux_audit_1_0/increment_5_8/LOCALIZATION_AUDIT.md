# Localization Audit

## tutorial.guide.* — RESOLVED (new finding this increment)

5.3 flagged missing keys; current state verified:

- Used keys in `ui/tutorials/guide_panel.py`: 7 unique
  (`title, next, pause, resume, exit, finish,
  target_unavailable`).
- `locales/nl.json`: all 7 present.
- `locales/en.json`: all 7 present.
- Parity confirmed programmatically this increment.

## Broader parity check

Dialog migrations (5.4) reused existing `T()` keys — no new
hardcoded strings introduced (test-enforced via
`test_dialog_consistency_54.py` key checks). a11y labels (5.3)
added 9 keys with parity test.

## Remaining

No other verified missing-key gaps found in this audit's
spot-checks. A full key-parity sweep (every `T("...")` call
site vs both locale files) was NOT run exhaustively —
recommended as a cheap independent increment if desired
(static test, ~1 file).
