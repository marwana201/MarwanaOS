# MARWANAOS — STRATEGIC DEVELOPMENT ROADMAP
**Lifecycle:** Strategic Execution Plan (Phases 1 through 6)  
**Governance:** Non-Breaking Incremental Evolution  

---

## Roadmap Overview

```
Phase 1: Foundation & Event Bus (Core Stability)
   |
Phase 2: Window Snapping & Notification Center (Desktop UX)
   |
Phase 3: Universal Search & Data Reliability (Crash Recovery & Storage)
   |
Phase 4: Teacher Workspace Hub (Educational Consolidation)
   |
Phase 5: MORA Intelligence & App Interoperability (AI & Automation)
   |
Phase 6: MarwanaOS Share & Collaborative Workflows (P2P Ecosystem)
```

---

## Detailed Phase Breakdown

### Phase 1: Foundation & Central Services (COMPLETED)
**Primary Focus:** Build the missing communication and storage reliability infrastructure without modifying existing visual layouts.
- **Milestone 1.1 — Central Logging Service (`core/logger.py`):** [COMPLETED] Rotating file handler (`%LOCALAPPDATA%/MarwanaOS/logs/`), structured timestamping, exception logging, and stream mirroring.
- **Milestone 1.2 — Atomic Storage Engine (`core/storage.py`):** [COMPLETED] Transactional writes via `os.replace`, sync flushing, safe JSON modifiers, integrated into `core/config.py` and `core/data_store.py`.
- **Milestone 1.3 — Backup & Snapshot Foundation (`core/backup.py`):** [COMPLETED] SHA-256 integrity checks, zip archive bundling, catalog manifest, retention pruning, and safe extraction.
- **Milestone 1.4 — Central Event Bus & Catalog (`core/event_bus.py`, `core/event_catalog.py`):** [COMPLETED] Thread-safe Pub/Sub message broker, Tkinter main-thread dispatching, wildcard support, recursion guard, and AppContract lifecycle bridge. Integrated into `Notes` and `Calendar`.
- **Dependencies:** None (Pure Layer 1 enhancements).
- **Risk Assessment:** Low. Zero breaking changes to existing apps. Verified by 20 unit and integration tests.

### Phase 2: Window Snapping, Notification Center & Owner Console (Desktop Experience)
**Primary Focus:** Bring window management, notifications, owner administration, and automated updates up to modern OS standards.
- **Milestone 2.1 — Window Management Engine (`core/window_manager.py`):** [COMPLETED] 50% split-screen snapping (Left, Right), 4 quadrant snapping (TL, TR, BL, BR), DPI-aware work area detection (scaling conversion & 60px taskbar reservation), maximize and restore to previous geometry, Alt+Arrow and Alt+Shift+Arrow shortcuts, full Event Bus publication (`window.created`, `window.focused`, `window.snapped`, `window.maximized`, `window.restored`, `window.minimized`, `window.closed`).
- **Milestone 2.2 — Central Notification Service & Toast System (`core/notification_service.py`, `ui/toast.py`):** [COMPLETED] Centralized notification dispatcher, priority-based auto-dismissal, floating non-focus-stealing cards in top-right work area, DPI-scaling aware, event-driven architecture, and settings controls.
- **Milestone 2.3 — Notification Center & Desktop Integration (`ui/notification_center.py`, `ui/desktop.py`):** [COMPLETED] Slide-out right drawer repaired (place method geometry fix), date-grouped notification history, unread badge counter on taskbar, Mark All Read / Clear All controls, global `Ctrl+N` hotkey, and integrated real-world sources (Notes save, Calendar event, Backup completed).
- **Milestone 2.4 — Secure Owner Console & Broadcast System (`core/owner_auth.py`, `core/broadcast_service.py`, `ui/owner_console.py`):** [COMPLETED] Hardware-grade single-owner provisioning, memory-hard `scrypt` hashing, session tokens, rate-limiting lockout, tamper audit log, signed broadcast distribution with client deduplication, and full administrative desktop UI.
- **Milestone 2.5 — Background Auto-Update & Settings Integration (`core/auto_update.py`, `apps/settings.py`):** [COMPLETED] Non-blocking background update checks on boot, GitHub release provider with SHA-256 manifest verification, desktop toast notifications on update availability, and asynchronous manual checking in Settings.
- **Dependencies:** Phase 1 (Event Bus & Atomic Storage).
- **Risk Assessment:** Low. Zero breaking changes to existing apps, bootloader, or UI layouts. Covered by 38 automated unit and integration tests.

### Phase 3: Universal Search & File Manager 2.0 (Productivity)
**Primary Focus:** Unify navigation across the entire file and knowledge base.
- **Milestone 3.1:** Extend `CommandPalette` (`Ctrl+Space`) and Start Menu with a multi-provider index (`core/search_engine.py` searching Apps, Whiteboards, Notes, Math Files).
- **Milestone 3.2:** Upgrade `apps/file_manager.py` with tabbed browsing, quick preview pane, and MarwanaOS MIME file associations.
- **Dependencies:** Phase 1 (Atomic Storage).
- **Risk Assessment:** Low.

### Phase 4: Teacher Workspace Hub (Educational Suite Consolidation)
**Primary Focus:** Combine fragmented educational tools into one cohesive workstation.
- **Milestone 4.1:** Consolidate `Lesson Planner`, `Classroom Timer`, `Classroom Mode`, and `Teaching Library` into a unified **Teacher Workspace Hub** (`apps/teacher_workspace.py`).
- **Milestone 4.2:** Two-way integration between `Math Studio` and `Digital Whiteboard V2` (drag-and-drop formulas, auto-generated geometric figures).
- **Dependencies:** Phase 1 & 2.
- **Risk Assessment:** Medium. Requires maintaining backward compatibility for standalone app launches.

### Phase 5: MORA Intelligence & Automations (Personal Experience)
**Primary Focus:** Realize the MORA assistant vision.
- **Milestone 5.1:** Implement MORA background assistant using `core/ai_runtime.py`.
- **Milestone 5.2:** Smart math assessment grading assistant and automated lesson plan scaffolding.
- **Milestone 5.3:** Context-aware mathematical suggestions directly inside Notes and Whiteboard.
- **Dependencies:** Phase 1, 2, and 4.
- **Risk Assessment:** Medium. Must maintain offline capability and strict privacy standards.

### Phase 6: MarwanaOS Share & Collaborative Workflows (Future Horizon)
**Primary Focus:** P2P collaboration and network document sharing.
- **Milestone 6.1:** Zero-configuration local network discovery (mDNS / Zeroconf) for MarwanaOS devices on the same Wi-Fi.
- **Milestone 6.2:** Instant classroom document broadcast (teacher to student boards).
- **Milestone 6.3:** End-to-end encrypted file transfer protocol.
- **Dependencies:** Phase 1 through 5.
- **Risk Assessment:** High. Network protocols, firewall traversals, and cryptographic security.
