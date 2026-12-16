# Increment 5.3 — Localization Review

## Added keys (nl + en, verified by test)

| Key | nl | en |
|---|---|---|
| a11y.close | Sluiten | Close |
| a11y.close_tip | Paneel sluiten | Close panel |
| a11y.prev_step | Vorige stap | Previous step |
| a11y.shortcuts | Sneltoetsen | Keyboard shortcuts |
| a11y.favorite | Favoriet | Favorite |
| a11y.favorite_tip | Favoriet aan/uit | Toggle favorite |
| a11y.remove_item | Verwijderen | Remove |
| a11y.remove_widget | Widget verwijderen | Remove widget |
| a11y.dismiss_notification | Melding sluiten | Dismiss notification |

## Conventions followed

- All user-facing strings via `tr()` — same mechanism as the
  rest of the codebase (`core.i18n.tr`, JSON catalogs,
  key-fallback to en then title-cased key).
- Terminology consistent with existing UI ("Sluiten" used in
  owner.acct.guide.close; "Melding" matches notification copy).
- No duplicate keys; `test_all_keys_exist_both_languages`
  enforces parity.
- Files that used hardcoded Dutch literals elsewhere still do
  — new strings go through tr() regardless (superset behavior:
  nl users see Dutch, en users see English — an improvement,
  not a regression).

## Pre-existing gap noted (not fixed)

`ui/tutorials/guide_panel.py` already calls
`tr("tutorial.guide.next")`/`pause` but those keys are ABSENT
from both locale files → they render the fallback
"Tutorial Guide Next". Out of 5.3 scope; logged in
OPEN_FINDINGS.md.
