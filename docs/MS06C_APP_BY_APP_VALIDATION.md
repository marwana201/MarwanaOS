# MS-06c — App-by-App Validation (16 canonical stable apps)

Registry source: `core/app_registry.py`. Status source: `core/app_status.py`.
Nothing below is marked tested — every row requires packaged execution.

Legend: WV = WebView2 involved · SP = spawns subprocess · FS =
fullscreen_start · AUTH = requires_authentication.

| App | Module / entry | WV | SP | Notes for packaged test | Acceptance criterion | Status |
|---|---|---|---|---|---|---|
| Digital Whiteboard | `apps.whiteboard` → subprocess window | ✓ | ✓ | Spawns child process + loopback port read; verify Job Object containment, port cleanup | Opens, draws, saves; child dies with parent | NOT TESTED |
| Settings | `apps.settings` | – | – | Writes config under data dir; verify packaged file access | Opens; settings persist across restart | NOT TESTED |
| Calculator | `apps.calculator` | – | – | Pure UI; sanity check | Computes; no crashes | NOT TESTED |
| Terminal | `apps.terminal` | – | ✓ | `subprocess.run` shell calls — packaged full-trust must permit; CREATE_NO_WINDOW flag | Shell command executes; no console window artifacts | NOT TESTED |
| File Manager | `apps.file_manager` (FS) | – | – | Broad file-system access under package identity — KEY packaged risk | Browses user dirs outside package sandbox | NOT TESTED |
| System Monitor | `apps.system_monitor` | – | – | Process/CPU enumeration permissions | Shows live stats | NOT TESTED |
| Task Manager | `apps.task_manager` | – | – | Same enumeration surface as System Monitor | Lists/kills own processes at least | NOT TESTED |
| Display Guard | `apps.display_guard` (FS) | ✓ | – | WebView2 + fullscreen + power/privacy hooks | WebView2 renders; guard toggles work | NOT TESTED |
| Calendar | `apps.calendar` | – | – | Local data read/write | Month view + appointments persist | NOT TESTED |
| Classroom Timer | `apps.classroom_timer` | – | – | Presentation display mode | Timer runs; display output works | NOT TESTED |
| Teacher Workspace | `apps.teacher_workspace` | – | – | Hub launching other apps — verify lazy-load under package | Opens hub; children launch | NOT TESTED |
| Notes | `apps.notes` (FS) | – | – | Local note storage | CRUD + persistence | NOT TESTED |
| Teaching Library | `apps.teaching_library` | – | – | Material file access | Browse/import materials | NOT TESTED |
| Math Studio | `apps.math_studio` (FS) | – | – | `math_input_server` subprocess + possible WV | Worksheet/assessment flows | NOT TESTED |
| Lesson Planner | `apps.lesson_planner` | – | – | Local plan storage | Create/save/reopen plan | NOT TESTED |
| Math Toolbox | `apps.math_toolbox` | – | – | Tool calculations | Tools compute correctly | NOT TESTED |

## Cross-cutting packaged risks (apply to all)

- **File Manager / Teaching Library / Notes**: packaged apps get
  restricted file access unless `runFullTrust` + broadFileSystemAccess
  or user-picked files — must verify real behavior, not assume.
- **Subprocess apps** (Whiteboard, Terminal, Math Studio, GeoGebra-path):
  child processes must inherit package identity correctly; Job Object
  kill-on-close must not orphan or over-kill.
- **WebView2 apps**: user-data folder location under packaged identity;
  verify it lands in the expected writable location, not the read-only
  package dir.
- **Fullscreen apps** (FS flag): DPI/multi-monitor behavior under
  packaged runtime.

## Explicitly excluded (unchanged)

MarwanAI (beta), Connected, Chat, Workspaces, My Account,
Notifications, MarwanaOS Share (in-development), plus unregistered
surfaces (Release Manager inside Owner Console). Registry also contains
non-canonical entries (Owner Console, Invitations, AHK Center, Classroom
Mode, GeoGebra Studio, MarwanaCraft) — their Store inclusion is an
owner decision, NOT assumed by this matrix.
