# Phase 4 — Application-by-Application Audit

Date: 2026-11-27 · Scope: all 27 registered apps (AppRegistry source of
truth). Depth: full read for 15 small/medium apps; structural + targeted
inspection for the 6 large apps (deferred deep work → P5/P6/P8).

## Small/medium apps — fully inspected

| App | Lines | Verdict | Findings & changes |
|---|---|---|---|
| Calculator | ~110 | Improved | History was persisted but never displayed → added `history_lbl` showing last 3 results; added `display.focus_set()` on open. Buttons already tokenized post-migration. |
| Math Toolbox | ~103 | Improved | Added `<Return>` binding on expression entry (previously mouse-only). Quick tools, safe-eval, error states already solid. |
| Notes | ~240 | Improved | Added save-state indicator in header (`Opslaan…`/`Niet opgeslagen`/`Opgeslagen`) wired into autosave/save/dirty lifecycle. Autosave, favorites, search, Ctrl+S, close-save all verified intact. |
| Calendar | ~200 | Improved | Added "Vandaag" nav button (jump back to current month). Day-click → manage dialog with edit/delete/add, month nav, today highlight — all preserved. |
| Classroom Timer | 172 | No change needed | Presets, alarm (visual+beep), stopwatch, presentation mode — already classroom-ready. One literal `#1B2836` kept (progress track, near-token). |
| Task Manager | 85 | No change needed | Auto-refresh 5s, memory-sorted top-60, PID+MB columns, refresh button. CPU% intentionally absent (per-process cpu_percent too costly). |
| System Monitor | 120 | No change needed | Live CPU/RAM/disk gauges with threshold colors (≥90 DANGER, ≥70 WARNING), uptime, top-30 processes, 1s refresh. `GAUGE_COLORS["ram"]="#7AA2FF"` kept as chart color. |
| File Manager | 369 | No change needed | Quick locations+drives sidebar, back/forward/up/refresh, path entry, filter, 400-row cap, image+text preview pane, status bar, history nav. Already strong. |
| Terminal | 172 | No change needed | cmd.exe runner, history Up/Down, busy-lock, 30s timeout, thread+queue offload, tag-colored output, focus restore. Security boundary preserved. |
| Lesson Planner | ~175 | Improved | **Data-quality fix**: textbox placeholder hints were saved as real content → `_field_text()` now treats exact hint text as empty on save AND export. Existing saved data untouched. empty_state, save/dup/export/delete verified. |
| Teaching Library | 210 | No change needed | Search+category+favorites filters, edit dialog, add material/category, empty_state, confirm dialogs — complete. |
| Teacher Workspace | 261 | No change needed | Preset layouts w/ snap positions, today's-lesson + latest-doc deep links, shortcuts reference dialog, tool cards. Hub pattern is the model for consistency. |
| Classroom Mode | 84 | No change needed | One-click lesson preset opening+snapping 4 tools; individual tool buttons; status feedback. |
| AHK Center | 112 | No change needed | Hidden stub app (`hidden=True`) — status card only, documented as placeholder. |
| Calculator-adjacent | — | — | — |

## Large apps — structural inspection (deep UX in later phases)

| App | Lines | Phase | Notes |
|---|---|---|---|
| Math Studio | 453 | P5 | `MathStudio` class + document store; token-migrated. |
| Display Guard | 1263 | P5/P4-tail | Win32 monitor/window enumeration (ctypes), privacy guards; token-migrated. |
| Whiteboard v2 | 2654 | P5 | `ModernWhiteboardApp`; canvas/shape colors (`#0E7490`, `#E5E7EB`, `#D7F1F6`, `#F3F4F6`) are legitimate document/canvas palette — preserved. `.mwb` compat critical. |
| MarwanAI | 385 | P6 | `MarwanaAI`/`MarwanaAIChat` classes, Ollama integration; token-migrated. |
| MARWANA CHAT | 3245 | P6 | Largest app; message-bubble colors (`#D99A9A` etc.) are chat-semantic — preserved. Streaming/thread-safety already hardened. |
| Settings | 1721 | P8 | Largest settings surface; 12 tokens migrated incl. `#7C3AED` contexts. Full reorg is Phase 8 scope. |
| Owner Console | 1681 | P8-adjacent | i18n'd console (dashboard/broadcast/updates/security/audit/accounts); token-migrated. |

## Connected windows (Phase 7 scope, inspected via migration)

`account_window` (560), `share_window` (637), `chat_window` (1266),
`workspaces_window` (857), `invitations_window` (472),
`notifications_window` (511) — all token-migrated; **user added
`ui/auth_gate.py` + `requires_authentication` registry flag +
login.html during this phase** — gate overlays verified present in
chat/invitations/notifications diffs; compatible with token work.

## Remaining hardcoded colors — classification

- **Canvas/document colors** (whiteboard): `#0E7490`, `#E5E7EB`,
  `#D7F1F6`, `#F3F4F6`, `#7C3AED` (pen/highlight palette) — legitimate,
  preserved.
- **Chat semantic colors** (marwana_chat): `#D99A9A` and family —
  message-status bubbles, preserved.
- **One-off hover shades**: `#28536F`, `#235066`, `#4A242E`, `#5A2B36`,
  `#7AA2FF`, `#1B2836` — no dedicated tokens; kept literal (documented
  candidates for future HOVER_* tokens).
- **Status families in big files** (`#16A34A`, `#DC2626`, `#FDE047`,
  `#2563EB`, tailwind-ish `#374151`/`#6B7280`/`#9CA3AF`/`#D1D5DB`/
  `#4B5563`/`#1F2937` in whiteboard): per-app review deferred to P5/P6 —
  several should map to SUCCESS/DANGER/WARNING tokens then.

## Critical finding resolved

Lesson Planner placeholder-text bug (hints persisted as content) — fixed
with `_field_text()`; backward compatible (old lessons keep their data,
new saves store clean content).
