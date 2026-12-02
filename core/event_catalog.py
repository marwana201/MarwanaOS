"""Standardized Event Catalog for MarwanaOS.
Defines canonical event names, topics, and documentation for inter-app communication.
"""

from __future__ import annotations


class SystemEvents:
    """System lifecycle, notification and settings events."""
    APP_STARTED = "app.started"
    APP_STOPPED = "app.stopped"
    APP_FOCUSED = "app.focused"
    APP_ERROR = "app.error"

    SETTINGS_CHANGED = "system.settings.changed"
    NOTIFICATION_DISPATCH = "system.notification.dispatch"
    NOTIFICATION_CREATED = "system.notification.created"
    NOTIFICATION_DISMISSED = "system.notification.dismissed"
    NOTIFICATION_READ = "system.notification.read"
    NOTIFICATION_CLEARED = "system.notification.cleared"
    NOTIFICATION_CENTER_OPENED = "system.notification.center.opened"
    NOTIFICATION_CENTER_CLOSED = "system.notification.center.closed"
    BROADCAST_RECEIVED = "system.broadcast.received"
    BROADCAST_PUBLISHED = "system.broadcast.published"
    UPDATE_CHECK_STARTED = "system.update.check.started"
    UPDATE_CHECK_COMPLETED = "system.update.check.completed"
    UPDATE_AVAILABLE = "system.update.available"
    UPDATE_DOWNLOAD_STARTED = "system.update.download.started"
    UPDATE_DOWNLOAD_COMPLETED = "system.update.download.completed"
    UPDATE_VERIFICATION_FAILED = "system.update.verification.failed"
    BACKUP_COMPLETED = "system.backup.completed"


class WindowEvents:
    """Window management and layout events."""
    CREATED = "window.created"
    FOCUSED = "window.focused"
    SNAPPED = "window.snapped"
    MAXIMIZED = "window.maximized"
    RESTORED = "window.restored"
    MINIMIZED = "window.minimized"
    CLOSED = "window.closed"


class DocumentEvents:
    """Universal document lifecycle events across productivity tools."""
    CREATED = "document.created"
    OPENED = "document.opened"
    SAVED = "document.saved"
    DELETED = "document.deleted"
    EXPORTED = "document.exported"


class NoteEvents:
    """Note-specific workspace events."""
    CREATED = "note.created"
    UPDATED = "note.updated"
    DELETED = "note.deleted"


class CalendarEvents:
    """Calendar appointment events."""
    EVENT_CREATED = "calendar.event.created"
    EVENT_UPDATED = "calendar.event.updated"
    EVENT_DELETED = "calendar.event.deleted"


class WhiteboardEvents:
    """Digital Whiteboard mathematical drawing events."""
    PAGE_ADDED = "whiteboard.page.added"
    PAGE_CHANGED = "whiteboard.page.changed"
    SAVED = "whiteboard.saved"
    EXPORTED = "whiteboard.exported"


class DisplayEvents:
    """Display Guard engine events (Fase 1.2A).

    All events describe *observed* state — none imply that a display
    setting was or will be changed. Payloads are hints; consumers
    should re-run detection for authoritative state.
    """
    CONNECTED = "display.connected"
    DISCONNECTED = "display.disconnected"
    TOPOLOGY_CHANGED = "display.topology.changed"
    PRIMARY_CHANGED = "display.primary.changed"
    DETECTION_FAILED = "display.detection.failed"
    DETECTION_RECOVERED = "display.detection.recovered"
    SNAPSHOT_SAVED = "display.snapshot.saved"


class LessonEvents:
    """Lesson Controller events (Fase 2.1).

    Published only AFTER a successful state commit. Payloads are
    compact hints; consumers re-read ``controller.snapshot()`` for
    authoritative state. None of these events imply that windows were
    moved, displays changed or apps started — the core is headless.
    """
    STARTED = "lesson.started"
    PAUSED = "lesson.paused"
    RESUMED = "lesson.resumed"
    ENDING = "lesson.ending"
    ENDED = "lesson.ended"
    MODE_CHANGED = "lesson.mode.changed"
    ENVIRONMENT_CHANGED = "lesson.environment.changed"
    DISPLAY_CONTEXT_CHANGED = "lesson.display_context.changed"
    RECOMMENDATION_CREATED = "lesson.recommendation.created"
    RECOMMENDATION_EXPIRED = "lesson.recommendation.expired"
    RECOMMENDATION_DISMISSED = "lesson.recommendation.dismissed"
    RECOMMENDATION_ACCEPTED = "lesson.recommendation.accepted"
    MATH_CONTEXT_CHANGED = "lesson.math_context.changed"
    COMBINED_CONTEXT_CHANGED = "lesson.combined_context.changed"
