# MARWANAOS — ARCHITECTURE BLUEPRINT
**Version:** 3.0 Architecture Specification  
**Design Paradigm:** Scientific Minimalism & Service-Oriented Modularity  

---

## 1. High-Level Architectural Diagram

```
+-----------------------------------------------------------------------------------+
|                           MARWANAOS SHELL & DESKTOP                               |
|   +-----------------------+  +-----------------------+  +---------------------+   |
|   |    Taskbar & Tray     |  |   Start Menu (3.0)    |  |   Command Palette   |   |
|   +-----------------------+  +-----------------------+  +---------------------+   |
|   |   Window Manager (Snapping, Focus Lifecycle, Single-Instance Management)     |   |
|   +---------------------------------------------------------------------------+   |
|   |                 Notification Center & Toast Overlay Daemon                |   |
+---+---------------------------------------------------------------------------+---+
                                         |
+----------------------------------------v------------------------------------------+
|                     LAYER 3: PERSONAL PRODUCTIVITY SUITE                          |
|  +---------------------+  +---------------------+  +--------------------------+   |
|  |  Teacher Workspace  |  | Digital Whiteboard  |  |    Math Studio & Tools   |   |
|  |  (Planner/Timer/Lib)|  |    (Geometry/Notes) |  |   (Verifier/Assessments) |   |
|  +---------------------+  +---------------------+  +--------------------------+   |
|  |   MORA Assistant    |  |  Notes & Calendar   |  |     MarwanaOS Share      |   |
|  | (Local Math Agents) |  |   (Workspace Data)  |  |   (Local P2P Exchange)   |   |
|  +---------------------+  +---------------------+  +--------------------------+   |
+----------------------------------------+------------------------------------------+
                                         |
+----------------------------------------v------------------------------------------+
|                       SHARED SERVICE BUS (CENTRAL KERNEL)                         |
|  +---------------------+  +---------------------+  +--------------------------+   |
|  |   Event Bus (PubSub)|  | Notification Service|  |   Atomic Storage Engine  |   |
|  | [core.event_bus:ACT]|  |                     |  |   [core.storage: ACTIVE] |   |
|  +---------------------+  +---------------------+  +--------------------------+   |
|  | Global Search Index |  | Config & Theme Engine| |   Logging Service        |   |
|  |                     |  | [core.config: ATOMIC]| |   [core.logger: ACTIVE]  |   |
|  +---------------------+  +---------------------+  +--------------------------+   |
|  | Backup & Snapshot   |  | App Lifecycle Mgr   |  |   App Contract Bridge    |   |
|  | [core.backup:ACTIVE]|  |                     |  |  [core.app_contract:ACT]|   |
|  +---------------------+  +---------------------+  +--------------------------+   |
+----------------------------------------+------------------------------------------+
                                         |
+----------------------------------------v------------------------------------------+
|                       LAYER 1: SYSTEM FOUNDATION & OS API                         |
|   +----------------------+  +---------------------+  +------------------------+   |
|   | Windows Per-Mon DPI  |  | Hardware & Process  |  |  Local AI Runtime &    |   |
|   |  (ctypes / Win32)    |  |   Diagnostics (psutil)|  |  SymPy Math Engine   |   |
|   +----------------------+  +---------------------+  +------------------------+   |
+-----------------------------------------------------------------------------------+
```

---

## 2. Core Service Specifications

### A. Central Event Bus (`core/event_bus.py`)
A lightweight, thread-safe in-memory publish/subscribe broker. Enables loose coupling between applications and core services without direct dependencies.

```python
class EventBus:
    def subscribe(self, event_type: str, handler: Callable[[Event], None]) -> Subscription: ...
    def publish(self, event: Event) -> None: ...
    def publish_async(self, event: Event) -> None: ...
```
*Standard Event Types:*
- `SYS_APP_LAUNCHED`, `SYS_APP_CLOSED`
- `SYS_NOTIFICATION_DISPATCH`
- `SYS_CONFIG_CHANGED`
- `DOC_SAVED`, `DOC_EXPORTED`
- `WORKSPACE_CHANGED`

### B. Notification Service & Notification Center (`core/notification_service.py`, `ui/toast.py`, `ui/notification_center.py`)
Centralized dispatch for user alerts, application events, and system states.
- **Notification Service (`core/notification_service.py`):**
  - Manages notification lifecycle (`notify`, `dismiss`, `dismiss_all`, `mark_as_read`, `get_notifications`).
  - Thread-safe dispatch with atomic persistence in `%LOCALAPPDATA%/MarwanaOS/notifications.json`.
  - Configurable retention pruning (7 days default) and max history capping.
  - Event Bus publication (`system.notification.created`, `read`, `dismissed`, `cleared`).
- **Toast Notifications (`ui/toast.py`):**
  - Transient, non-modal floating cards appearing in the top-right work area without stealing keyboard/app focus.
  - Stacks up to 4 simultaneous cards with priority-based display durations (Low: 3s, Normal: 4s, High: 6s, Critical: 10s).
  - Clean manual dismiss, click-to-read, and DPI-scaling coordinate positioning.
- **Notification Center (`ui/notification_center.py`):**
  - Slide-out drawer on the right side of the desktop (`Ctrl+N` or taskbar bell button).
  - Displays notifications grouped chronologically (Today, Yesterday, date).
  - Quick action controls: "Mark all read" and "Clear all".
  - Dynamic taskbar notification badge with real-time unread counter.

### C. Atomic Storage Engine (`core/storage.py`)
Guarantees transactional file operations across all MarwanaOS documents (`.mwb`, `.mnotes`, `.json`).
- Writes to temporary file (`.tmp`).
- Forces OS disk sync (`os.flush`, `os.fsync`).
- Atomically replaces target file using `os.replace`.
- Automatic daily rolling snapshots kept in `%APPDATA%/MarwanaOS/backups/`.

### D. Window Management Engine (`core/window_manager.py`)
Enhances floating application windows into a coordinated multi-window desktop workspace:
- **Snap Layouts:**
  - 50% split screen (Left, Right) occupying full available vertical work area.
  - 4 Quadrants (Top-Left, Top-Right, Bottom-Left, Bottom-Right) for dense multitasking.
- **DPI & Work Area Awareness:**
  - Converts physical monitor dimensions to CustomTkinter/Tk logical coordinates using `window._get_window_scaling()`.
  - Dynamically reserves bottom taskbar clearance (60 logical pixels).
- **Geometry State Tracking:**
  - Tracks previous geometry before snapping or maximizing; restores perfectly to floating dimensions.
- **Keyboard Productivity Shortcuts:**
  - `Alt + Left`: Snap window 50% Left
  - `Alt + Right`: Snap window 50% Right
  - `Alt + Up`: Maximize window (or toggle restore)
  - `Alt + Down`: Restore from snap/maximize, or minimize if already floating
  - `Alt + Shift + Left`: Snap Top-Left quadrant
  - `Alt + Shift + Right`: Snap Top-Right quadrant
  - `Alt + Shift + Down`: Snap Bottom-Left quadrant
  - `Alt + Shift + Up`: Snap Bottom-Right quadrant
- **Event Bus Integration:**
  - Emits real-time lifecycle and layout events: `window.created`, `window.focused`, `window.snapped`, `window.maximized`, `window.restored`, `window.minimized`, `window.closed`.

### E. Secure Owner Console & Broadcast System (`core/owner_auth.py`, `core/broadcast_service.py`, `ui/owner_console.py`)
Hardware-grade administration module strictly restricted to the official owner:
- **Zero Hardcoded Secrets**: No credentials in source code. Initial provisioning creates a single server/local owner profile using `hashlib.scrypt` (N=16384, r=8, p=1) and 32-byte salts.
- **Rate-Limited Challenge-Response**: Protects against brute force with progressive back-off and 5-minute lockout.
- **Session Tokens**: Issues temporary random URL-safe tokens (48 bytes) with explicit expiration and revocation.
- **Tamper-Evident Audit Log**: Records all authorization attempts, lockouts, and administrative actions in `%LOCALAPPDATA%/MarwanaOS/security/owner_audit.json`.
- **Signed Broadcast Engine**: Allows the owner to author, categorize, and sign system-wide broadcasts. Clients poll and verify SHA-256 signatures before displaying in Notification Center.

### F. Automated Update & Release System (`core/auto_update.py`, `updater/`)
Background and on-demand software distribution:
- **Non-blocking Startup Check**: Checks remote releases 3 seconds after boot in a background daemon thread.
- **Integrity Validation**: Verifies SHA-256 file digests and channel alignment before notifying users.
- **User Consent**: Strictly requires explicit user confirmation before initiating any download or patch.

---

## 3. Application Integration Protocols

1. **Document URI Scheme:** Uniform handling for MarwanaOS files:
   - `marwana://whiteboard/<doc_id>`
   - `marwana://notes/<note_id>`
   - `marwana://math/<assessment_id>`
2. **Global Drag-and-Drop Protocol:**
   - Dragging a math expression from `Math Studio` directly onto the `Whiteboard` canvas.
   - Dropping a lesson plan file into `Classroom Mode` instantly configures the session timer and whiteboard pages.
3. **MORA (Intelligent Automation):**
   - Background assistant operating on local AI runtime and rule engines.
   - Summarizes notes, validates mathematical solutions, and prepares classroom schedules autonomously.
