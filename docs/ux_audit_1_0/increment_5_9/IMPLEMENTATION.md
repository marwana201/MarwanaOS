# Implementation

## Files changed

| File | Change |
|---|---|
| `core/config.py` | save_config skip-if-unchanged; speed whitelist +"minimal" |
| `ui/motion.py` | SPEEDS +"minimal"=60; docstring |
| `ui/design.py` | FAINT_TEXT token + comment; 2 usages migrated |
| `apps/settings.py` | speed segmented +minimal; 10 FAINT→FAINT_TEXT; import |
| `locales/nl.json` | +60 keys (59 new + use_profile) |
| `locales/en.json` | +60 keys |
| `tools/test_consistency_pack_59.py` | NEW — 17 tests |

## Not changed (deliberate)

- `apps/display_guard.py` — user-modified WIP; 3 FAINT text
  sites deferred.
- `apps/marwana_chat*`, `apps/math_studio.py`,
  `marwana_chat_parts/`, `lesson/*`, whiteboard — protected.
- No schema/API changes; save_config signature identical;
  motion.enabled authority untouched; default speed unchanged.
