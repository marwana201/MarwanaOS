# Dependency Classification

| Item | Class | Can proceed without HW-03? |
|---|---|---|
| HW-03 classroom acceptance | MANUAL-ACCEPTANCE | n/a — user action |
| F-03 cold-start / native-ARM64 | HARDWARE-DEPENDENT | No (needs reboot / ARM64 Python install decision) |
| F-03 boot-animation duration | ACCEPTED-PRODUCT-DECISION | Yes, but it's YOUR call not engineering |
| F-13 screen-reader | PLATFORM-LIMITED | No further app-level value |
| Post-WIP dialogs (3+3) | WIP-BLOCKED | No — wait for M6-6/B6-MS9 |
| Post-WIP icon-buttons (~20) | WIP-BLOCKED | No — same gate |
| F-15 Classroom-Mode expectation | ACCEPTED-PRODUCT-DECISION | Needs product direction |
| F-16 fullscreen_start heavy | INDEPENDENT | **YES** |
| F-17 FAINT contrast | INDEPENDENT (+ minor GUI verify) | **YES** |
| F-18 minimal-motion tier | INDEPENDENT | **YES** |
| F-19 spacing/radii tokens | INDEPENDENT | **YES** (large, low urgency) |
| F-20 shared menu skin | INDEPENDENT | **YES** |
| F-21 pywebview chrome | WIP-BLOCKED-ish | Mostly whiteboard WIP |
| F-22 recent_apps save_config | INDEPENDENT | **YES** (tiny) |
| Locale full parity sweep | INDEPENDENT | **YES** (static test) |
| test_config_persistence quarantine | INDEPENDENT (pre-existing fail) | **YES** — investigate |
| F-07 GUI verification of migrated dialogs | MANUAL-ACCEPTANCE (minor) | Can fold into HW-03 session |

**Independent engineering CAN proceed** — HW-03 is a parallel
track, not a global dependency.
