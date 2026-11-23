# MARWANAOS — FEATURE GAP ANALYSIS
**Scope:** Modern OS Standards vs. MarwanaOS Implementation  
**Methodology:** Comparative Gap Assessment across Core, System, UX, Ecosystem & Personal  

---

## 1. Feature Matrix & Gap Severity

| Category | Capability | Status in MarwanaOS | Gap Severity | Priority |
|---|---|---|---|---|
| **A. Core Desktop** | Window Tiling & Snapping | Missing (freeform floating only) | High | **High** |
| | Virtual Desktops / Workspaces | Missing | Medium | Medium |
| | Robust File Manager (Tabs, Drag-and-Drop) | Partial (Basic tree/list only) | High | **High** |
| | True Virtual Terminal (PTY / ConPTY) | Partial (Process stdout pipe only) | Medium | Medium |
| | Desktop Personalization (Widgets, Grid config) | Partial (Fixed grid, static wallpaper) | Low | Low |
| **B. System Management** | Notification Center & Toast Daemon | Missing | Critical | **Critical** |
| | System Control Center (Wi-Fi, Volume, Power) | Missing | High | **High** |
| | Central Event Bus / System Service Bus | Missing | Critical | **Critical** |
| | Automated Backup & Restore System | Missing | High | **High** |
| | Atomic File Writes & Data Crash Recovery | Missing (direct `json.dump`) | High | **High** |
| | Silent Background Updater Engine | Partial (Release check only) | Medium | Medium |
| | Central Diagnostic Logging Service | Missing (`print` statements only) | Medium | Medium |
| **C. User Experience** | Global System Search (Files + Apps + Notes) | Partial (Command palette searches apps only) | High | **High** |
| | First-Time Setup & Onboarding Wizard | Missing | Medium | Medium |
| | Comprehensive Keyboard Shortcut Engine | Partial (Hardcoded hotkeys only) | Medium | Medium |
| | High-Contrast & Accessibility Modes | Partial (Dark/Light appearance only) | Low | Low |
| **D. Application Ecosystem** | Central App Service Architecture | Missing (Apps instantiate independently) | Critical | **Critical** |
| | Unified File Type Associations (MIME open) | Missing (Windows default handler only) | High | **High** |
| | App Lifecycle / State Preservation | Missing (Closing window loses transient state) | Medium | Medium |
| | App Settings Integration into Global Settings | Missing (Fragmented per-app dialogs) | Medium | Medium |
| **E. Personal Productivity** | MORA (Intelligent Assistant & Automation) | Missing | High | **High** |
| | Teacher Workspace (Unified Dashboard) | Partial (Scattered as 4 separate apps) | High | **High** |
| | MarwanaOS Share (P2P / Local LAN Sync) | Missing | Medium | Medium |
| | Integrated Calendar (iCal sync, recurring items) | Partial (Local month grid only) | Medium | Medium |
| | Math Studio ↔ Whiteboard Deep Integration | Missing (Independent apps, manual export/import) | High | **High** |

---

## 2. In-Depth Analysis of Critical & High Gaps

### Gap 1: Central Event Bus & Notification Center (Priority: CRITICAL)
- **Problem:** Currently, when an application finishes an operation (e.g. Math Studio generates an exam, Whiteboard exports a PDF, or an update check succeeds), there is no unified mechanism to inform the user. Apps either pop up blocking modal `messagebox` dialogs or fail silently.
- **Impact:** Fragmented user experience, GUI blocking, and lack of system awareness.
- **Target Solution:** A lightweight in-memory Publish/Subscribe Event Bus (`core/event_bus.py`) powering a non-intrusive Toast Notification daemon and a persistent Notification Center tray panel in the taskbar.

### Gap 2: Unified App Service Layer & Window Snapping (Priority: HIGH)
- **Problem:** The window manager currently only places windows at default offsets or maximizes them. Users cannot snap windows side-by-side (e.g. Whiteboard on the left, Notes/Math Studio on the right).
- **Impact:** Multitasking in educational/research settings requires tedious manual window resizing.
- **Target Solution:** Edge snapping (Left/Right half, 2x2 grid) via keyboard shortcuts (`Win+Left`, `Win+Right`) and mouse drag-to-edge detection.

### Gap 3: Data Safety, Atomic Writes & Crash Recovery (Priority: HIGH)
- **Problem:** Files across `notes.py`, `whiteboard.py`, `calendar.py`, and `config.py` are written via standard direct file opening (`open(p, 'w')`). A crash, power loss, or OS restart mid-write will corrupt the JSON files.
- **Impact:** Risk of catastrophic student/teacher data loss.
- **Target Solution:** `core/storage.py` offering atomic writes (write to `.tmp` file, flush to disk, atomic rename/replace) and automated daily rolling snapshot backups in `%APPDATA%/MarwanaOS/backups/`.

### Gap 4: Consolidated Teacher Workspace & App Interoperability (Priority: HIGH)
- **Problem:** An educator currently has to open `Lesson Planner`, `Classroom Timer`, `Classroom Mode`, `Digital Whiteboard`, and `Teaching Library` as five independent, unlinked windows.
- **Impact:** Cluttered taskbar and lack of cohesive workflow.
- **Target Solution:** A unified **Teacher Workspace Hub** that embeds these modular tools into a synchronized, tabbed/split console.

### Gap 5: Global Universal Search (Priority: HIGH)
- **Problem:** The Command Palette (`Ctrl+Space`) and Start Menu only query the `AppRegistry`. A user cannot search for a whiteboard file, a lesson plan, a specific note, or a setting.
- **Impact:** Inefficient navigation compared to modern desktop OS standards.
- **Target Solution:** Extend `core/search.py` with multi-provider indexing across `AppRegistry`, `Notes`, `Whiteboard`, `LessonPlanner`, and `FileManager`.
