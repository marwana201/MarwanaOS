# Increment 5.9 — README

Small-Wins Consistency Pack — **IMPLEMENTED** (4/4 items).

| Item | Result |
|---|---|
| F-22 config batching | `save_config` skip-if-unchanged guard — redundant atomic writes eliminated; per-launch recents write retained by design (content genuinely changes) |
| F-18 minimal motion | new `motion.speed="minimal"` tier (60ms) — intermediate between full motion and disabled; settings UI + nl/en labels |
| Locale parity | `test_consistency_pack_59.py` — caught **59 genuinely missing keys** (settings panels/profiles/tutorials/backups + ws.new.*) → all translated nl+en |
| F-17 contrast | FAINT failed WCAG 4.5:1 everywhere (2.7–4.0) → new `FAINT_TEXT` token (≥4.5 all surfaces); applied to readable text in design.py + settings.py (10 sites); display_guard deferred (user WIP) |

Tests: new suite **17/17** + regression **all green**
(config_persistence 11/11 — HW-02 quarantine case now passes;
motion 13/13; i18n 4+9; all 5.x suites 56/56).

Files changed: core/config.py, ui/motion.py, ui/design.py,
apps/settings.py, locales/{nl,en}.json,
tools/test_consistency_pack_59.py. Zero protected-WIP touch.
