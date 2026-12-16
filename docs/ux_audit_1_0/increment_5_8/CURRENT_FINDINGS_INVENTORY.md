# Current Findings Inventory (rebuilt 5.8)

Verified against code + fresh test runs this increment.

## RESOLVED (evidence-backed)

| ID | Finding | Evidence |
|---|---|---|
| F-01 | Reduced-motion unificatie | Increment 1.0 impl + tests |
| F-02 | ~63% apps motion bypass | Increment 1.0 |
| F-04 | Tween-engines gedupliceerd | Increment 1.0 |
| F-05 | Hardcoded hex ~85 | Increment 2.0 tokens |
| F-06 | ACCENT_SOFT hardcoded | Increment 2.0 |
| F-07 | Dialog contract | 5.1 contract + 5.4/5.5 migrations; grab inventory = 5 classified files |
| F-08 | Empty/loading/error states | Increment 2.0 contract |
| F-09 | model_catalog ongeregistreerd | FALSE POSITIVE (4.0) |
| F-10 | Whiteboard ~613MB | ACCEPTED-LIMITATION |
| F-11 | Presentation-focus mode | Increment 3.3 |
| F-12 | Touch targets | NOT-APPLICABLE (desktop) |
| F-14 | Start Menu entrance | Increment 1.0 |
| tutorial.guide.* | missing locale keys | **NEW: RESOLVED — 7/7 keys nl+en (verified 5.8)** |

## OPEN

| ID | Finding | Class |
|---|---|---|
| F-03 | Startup perf | MEASURED warm (11.46s current, 14.16s stale); cold + native-ARM64 open; boot-anim = product decision |
| F-13 | Screen-reader | PLATFORM-LIMITED (no UIA for CTk); app-level naming layer done (5.3) |
| F-15 | "Classroom Mode" expectation gap | OPEN — product/UX decision |
| F-16 | fullscreen_start heavy on prep-apps | OPEN — engineering, independent |
| F-17 | FAINT contrast ~4:1 | OPEN — needs visual verify + token tweak |
| F-18 | No "minimal motion" intermediate | OPEN — small config+engine work |
| F-19 | Spacing/radii magic numbers | OPEN — mechanical, large surface |
| F-20 | Per-app menus no shared skin | OPEN — consistency work |
| F-21 | pywebview vs glass chrome | OPEN — whiteboard WIP-adjacent |
| F-22 | recent_apps save_config per launch | OPEN — small perf fix |
| HW-03 | 8 classroom manual tests | MANUAL-ACCEPTANCE PENDING-USER |
| Post-WIP backlog | 4 dialogs + ~20 icon-buttons in marwana_chat_parts/math_studio | WIP-BLOCKED |
| test_config_persistence | quarantine case | pre-existing failure |
