# MS-06c — Windows Integration Test Plan

All `NOT TESTED` for packaged runtime unless noted. ARM64-native on the
dev host where possible; x64-emulation results labelled, never counted
as native x64.

| # | Area | Test | Method | Native/emulated | Status |
|---|---|---|---|---|---|
| W1 | Loopback IPC | HTTP server in app; client GETs inside package | reuse tier2 probe D1 pattern inside packaged process | ARM64 native | NOT TESTED |
| W2 | Child processes | Whiteboard/Terminal/Math Studio spawn children | launch app, enumerate process tree, kill parent → children die (Job Object) | ARM64 native | NOT TESTED |
| W3 | Job Objects | verify kill-on-close assignment inside package | probe C1 pattern in packaged context | ARM64 native | NOT TESTED |
| W4 | WebView2 | Display Guard, Whiteboard, Math Studio render | open each WV app; check WebView2 user-data folder location is writable | ARM64 native | NOT TESTED |
| W5 | StartupTask | manifest declares `Enabled=false` | verify no autostart; separately test enabled=true ONLY if owner approves | ARM64 native | NOT TESTED (deferred) |
| W6 | File/dir rights | File Manager browse `%USERPROFILE%\Documents`, Desktop; app write to `%LOCALAPPDATA%\MarwanaOS` | manual + scripted checks | ARM64 native | NOT TESTED |
| W7 | Logging | app logs land in writable location under package identity | trigger actions; inspect log paths | ARM64 native | NOT TESTED |
| W8 | DPI | 100%/150%/200% scaling; window placement | Settings > Display changes; relaunch | ARM64 native | NOT TESTED |
| W9 | Multi-monitor | move app across monitors; fullscreen transitions | manual scenario | ARM64 native | NOT TESTED |
| W10 | Win11 Home | daily machine is Home — but installs forbidden there | run in VM/Sandbox with Home edition if available | ARM64 native | NOT TESTED |
| W11 | Win11 Pro | Pro-only features (Hyper-V, Sandbox) not on Home | second PC or Pro VM — OWNER DECISION | x64/ARM64 | NOT TESTED |
| W12 | ARM64 native | all of the above on Snapdragon X Plus | dev host in isolated env | ARM64 native | NOT TESTED |
| W13 | x64 native | same matrix on x64 Windows | requires x64 machine — BLOCKED (owner) | x64 native | BLOCKED |
| W14 | x64 emulated | run x64 build under Prism on ARM64 | label EMULATED; never counts as x64 validation | emulated | NOT TESTED |

## Environment constraints (carried)

- Windows Sandbox requires Pro/Enterprise — daily machine is **Home**:
  Sandbox likely unavailable (verify; see environment options doc).
- Hyper-V/WSL2-based isolation also Pro-gated on consumer Windows.
- Therefore the realistic isolated path on Home is a **VM on the same
  ARM64 host** (if virtualization available) or a **second device** —
  both need owner authorization/hardware.
