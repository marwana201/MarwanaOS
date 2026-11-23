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
