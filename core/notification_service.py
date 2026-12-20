"""Central Notification Service for MarwanaOS.
Unified notification dispatch, history tracking, and persistence.
Integrates with the central Event Bus, Atomic Storage, and UI notification layers.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from datetime import datetime, timedelta
import enum
from pathlib import Path
import threading
import time
from typing import Any, Callable
import uuid

from core.config import APP_DATA_DIR, load_config
from core.event_bus import Event, event_bus
from core.event_catalog import SystemEvents
from core.logger import get_logger
from core.storage import atomic_write, read_json

logger = get_logger("NotificationService")

NOTIFICATIONS_FILE = APP_DATA_DIR / "notifications.json"


class NotificationPriority(enum.Enum):
    LOW = "low"
    NORMAL = "normal"
    HIGH = "high"
    CRITICAL = "critical"


class NotificationCategory(enum.Enum):
    SYSTEM = "system"
    APPLICATION = "application"
    UPDATE = "update"
    CALENDAR = "calendar"
    NOTE = "note"
    BACKUP = "backup"
    SECURITY = "security"


_PRIORITY_ORDER = {
    NotificationPriority.LOW: 0,
    NotificationPriority.NORMAL: 1,
    NotificationPriority.HIGH: 2,
    NotificationPriority.CRITICAL: 3,
}


def _calendar_event_today() -> bool:
    """True when the calendar has at least one event dated today."""
    try:
        from core.data_store import read_json
        today = datetime.now().date().isoformat()
        events = read_json("calendar.json", []) or []
        return any(isinstance(e, dict) and e.get("date") == today for e in events)
    except Exception:
        return False


def _quiet_hours_active(config: dict, priority: str) -> bool:
    """Return True when quiet hours suppress toast+sound for this priority."""
    quiet = config.get("quiet_hours", {}) or {}
    if not quiet.get("enabled", False):
        return False
    # High and critical alerts always break through quiet hours.
    if priority in (
        NotificationPriority.HIGH.value,
        NotificationPriority.CRITICAL.value,
    ):
        return False
    now_dt = datetime.now()
    if quiet.get("weekdays_only", True) and now_dt.weekday() >= 5:
        return False
    # Schedule-linked mode: silent on days that have calendar events.
    if quiet.get("follow_schedule", False):
        return _calendar_event_today()
    try:
        start = datetime.strptime(str(quiet.get("start", "08:00")), "%H:%M").time()
        end = datetime.strptime(str(quiet.get("end", "15:15")), "%H:%M").time()
    except ValueError:
        return False
    now = now_dt.time()
    if start <= end:
        return start <= now <= end
    # Overnight window, e.g. 22:00 → 07:00.
    return now >= start or now <= end


def _meets_min_priority(config: dict, priority: str) -> bool:
    """True when the notification priority is at or above the configured floor."""
    order = {"low": 0, "normal": 1, "high": 2, "critical": 3}
    floor = order.get(str(config.get("min_priority", "low")).lower(), 0)
    return order.get(str(priority).lower(), 1) >= floor


def _lesson_floor(config: dict) -> str:
    """Minimum toast priority while a lesson context applies.

    Classroom-aware floor (Increment 3.6) — read-only consumption of
    the public ``core.lesson_context`` facade; never imports private
    LessonController internals and never duplicates lesson state.

    Mapping (deterministic, safe-fallback):
      active    → "high"    ordinary low/normal toasts suppressed,
                            high+critical preserved
      preparing → "normal"  only low-priority toasts suppressed
      paused    → "low"     lesson paused → existing preferences rule
      ending    → "low"     lesson wrapping up → normal behavior
      idle / unknown / unavailable → "low"  (never assume a lesson)

    Disabled entirely when ``notifications.classroom_quiet`` is False
    (default True). Any failure reading context → "low".
    """
    if not config.get("classroom_quiet", True):
        return "low"
    try:
        from core import lesson_context as lc
        snap = lc.snapshot()
    except Exception:
        return "low"
    if snap is None:
        return "low"
    mode = getattr(snap, "mode", "") or ""
    if mode == "active":
        return "high"
    if mode == "preparing":
        return "normal"
    return "low"


@dataclass
class Notification:
    id: str
    title: str
    message: str
    source_app: str
    timestamp: str = field(default_factory=lambda: datetime.now().isoformat())
    priority: str = NotificationPriority.NORMAL.value
    category: str = NotificationCategory.SYSTEM.value
    read: bool = False
    action_event: str | None = None
    action_data: dict[str, Any] | None = None
    persistent: bool = True

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> Notification:
        return cls(
            id=str(data.get("id", uuid.uuid4().hex[:12])),
            title=str(data.get("title", "")),
            message=str(data.get("message", "")),
            source_app=str(data.get("source_app", "System")),
            timestamp=str(data.get("timestamp", datetime.now().isoformat())),
            priority=str(data.get("priority", NotificationPriority.NORMAL.value)),
            category=str(data.get("category", NotificationCategory.SYSTEM.value)),
            read=bool(data.get("read", False)),
            action_event=data.get("action_event"),
            action_data=data.get("action_data"),
            persistent=bool(data.get("persistent", True)),
        )


class NotificationService:
    """Singleton service for managing notifications, history, and dispatching."""

    _instance: NotificationService | None = None
    _lock = threading.RLock()

    def __new__(cls) -> NotificationService:
        with cls._lock:
            if cls._instance is None:
                cls._instance = super().__new__(cls)
                cls._instance._initialized = False
            return cls._instance

    def __init__(self) -> None:
        if getattr(self, "_initialized", False):
            return
        self._initialized = True
        self._lock = threading.RLock()
        self._notifications: list[Notification] = []
        self._toast_listener: Callable[[Notification], None] | None = None
        self._load_history()
        self._subscribe_event_bus()

    def set_toast_listener(self, listener: Callable[[Notification], None] | None) -> None:
        """Register the desktop toast controller listener."""
        with self._lock:
            self._toast_listener = listener

    def _subscribe_event_bus(self) -> None:
        """Listen to incoming dispatch requests and system lifecycle events."""
        # Subscribe to direct notification dispatch
        event_bus.subscribe(
            SystemEvents.NOTIFICATION_DISPATCH,
            self._on_dispatch_event,
            on_gui_thread=False,
        )
        # Integration with system backup
        event_bus.subscribe(
            SystemEvents.BACKUP_COMPLETED,
            self._on_backup_completed,
            on_gui_thread=False,
        )

    def _on_dispatch_event(self, event: Event) -> None:
        """Handle incoming dispatch event without causing event loops."""
        data = event.data or {}
        title = data.get("title")
        message = data.get("message")
        if not title or not message:
            return

        self.notify(
            title=title,
            message=message,
            source_app=data.get("source_app") or event.publisher or "System",
            priority=data.get("priority", NotificationPriority.NORMAL.value),
            category=data.get("category", NotificationCategory.APPLICATION.value),
            action_event=data.get("action_event"),
            action_data=data.get("action_data"),
            persistent=data.get("persistent", True),
        )

    def _on_backup_completed(self, event: Event) -> None:
        """Create a notification when a system backup is completed."""
        data = event.data or {}
        backup_id = data.get("backup_id", "Snapshot")
        file_count = data.get("file_count", 0)
        self.notify(
            title="System Backup Completed",
            message=f"Created backup '{backup_id}' ({file_count} files).",
            source_app="Backup",
            priority=NotificationPriority.LOW.value,
            category=NotificationCategory.BACKUP.value,
            persistent=True,
        )

    def notify(
        self,
        title: str,
        message: str,
        source_app: str = "System",
        priority: str | NotificationPriority = NotificationPriority.NORMAL,
        category: str | NotificationCategory = NotificationCategory.SYSTEM,
        action_event: str | None = None,
        action_data: dict[str, Any] | None = None,
        persistent: bool = True,
    ) -> Notification:
        """Dispatch a new notification, persist it, and inform toast and event bus."""
        p_val = priority.value if isinstance(priority, NotificationPriority) else str(priority)
        c_val = category.value if isinstance(category, NotificationCategory) else str(category)

        # Validate priority and category
        if p_val not in [p.value for p in NotificationPriority]:
            p_val = NotificationPriority.NORMAL.value
        if c_val not in [c.value for c in NotificationCategory]:
            c_val = NotificationCategory.SYSTEM.value

        config = load_config().get("notifications", {})
        if not config.get("enabled", True):
            logger.debug("Notifications globally disabled in settings. Skipping.")

        # Check app-specific filters
        app_filters = config.get("app_filters", {})
        if app_filters.get(source_app, True) is False:
            logger.debug("Notifications for app '%s' disabled by filter.", source_app)

        notif_id = uuid.uuid4().hex[:12]
        notif = Notification(
            id=notif_id,
            title=str(title).strip(),
            message=str(message).strip(),
            source_app=str(source_app).strip(),
            timestamp=datetime.now().isoformat(),
            priority=p_val,
            category=c_val,
            read=False,
            action_event=action_event,
            action_data=action_data,
            persistent=persistent,
        )

        with self._lock:
            if persistent and config.get("keep_history", True):
                self._notifications.insert(0, notif)
                max_history = config.get("max_history", 100)
                if len(self._notifications) > max_history:
                    self._notifications = self._notifications[:max_history]
                self._save_history()

            listener = self._toast_listener

        # Trigger toast UI callback if registered (quiet hours mute low/normal toasts)
        # Presentation/Focus mode raises the floor: toasts below the
        # mode's minimum priority are suppressed (history + events
        # still fire — nothing is deleted, preferences untouched).
        # Increment 3.6: the classroom lesson floor combines with the
        # desktop-mode floor — the most restrictive wins, so Focus/
        # Presentation behavior is never weakened by a lesson state.
        mode_floor = "low"
        try:
            from core.presentation_mode import get_controller as _pm
            mode_floor = _pm().notification_floor()
        except Exception:
            pass
        _prio_order = {"low": 0, "normal": 1, "high": 2, "critical": 3}
        lesson_floor = _lesson_floor(config)
        effective_floor = mode_floor
        if _prio_order.get(lesson_floor, 0) > _prio_order.get(mode_floor, 0):
            effective_floor = lesson_floor
        _floor_ok = (_prio_order.get(p_val, 1)
                     >= _prio_order.get(effective_floor, 0))
        # app_filters (settings UI): a disabled app suppresses the
        # toast only — history/events still record, same contract
        # as floors and quiet hours (suppression != deletion).
        _app_ok = app_filters.get(source_app, True) is not False
        if (listener is not None and config.get("enabled", True)
                and _meets_min_priority(config, p_val)
                and _floor_ok
                and _app_ok
                and not _quiet_hours_active(config, p_val)):
            try:
                listener(notif)
            except Exception as err:
                logger.error("Error invoking toast listener: %s", err, exc_info=True)

        # Publish notification created event (different from dispatch to prevent loop)
        event_bus.publish(
            SystemEvents.NOTIFICATION_CREATED,
            data={"notification": notif.to_dict()},
            publisher="NotificationService",
        )

        logger.info("Notification dispatched [%s]: '%s' by %s", notif.id, notif.title, notif.source_app)
        return notif

    def dismiss(self, notification_id: str) -> bool:
        """Remove a notification by its ID from history."""
        with self._lock:
            initial_count = len(self._notifications)
            self._notifications = [n for n in self._notifications if n.id != notification_id]
            removed = len(self._notifications) < initial_count
            if removed:
                self._save_history()

        if removed:
            event_bus.publish(
                SystemEvents.NOTIFICATION_DISMISSED,
                data={"id": notification_id},
                publisher="NotificationService",
            )
        return removed

    def dismiss_all(self) -> int:
        """Clear all notifications and notify subscribers."""
        with self._lock:
            count = len(self._notifications)
            self._notifications.clear()
            self._save_history()

        if count > 0:
            event_bus.publish(
                SystemEvents.NOTIFICATION_CLEARED,
                data={"cleared_count": count},
                publisher="NotificationService",
            )
        return count

    def clear_history(self) -> int:
        """Alias for dismiss_all()."""
        return self.dismiss_all()

    def mark_as_read(self, notification_id: str) -> bool:
        """Mark a specific notification as read."""
        updated = False
        with self._lock:
            for notif in self._notifications:
                if notif.id == notification_id:
                    if not notif.read:
                        notif.read = True
                        updated = True
                    break
            if updated:
                self._save_history()

        if updated:
            event_bus.publish(
                SystemEvents.NOTIFICATION_READ,
                data={"id": notification_id},
                publisher="NotificationService",
            )
        return updated

    def mark_all_as_read(self) -> int:
        """Mark all existing notifications as read."""
        count = 0
        with self._lock:
            for notif in self._notifications:
                if not notif.read:
                    notif.read = True
                    count += 1
            if count > 0:
                self._save_history()

        if count > 0:
            event_bus.publish(
                SystemEvents.NOTIFICATION_READ,
                data={"all": True, "count": count},
                publisher="NotificationService",
            )
        return count

    def get_notifications(
        self,
        unread_only: bool = False,
        category: str | None = None,
        source_app: str | None = None,
    ) -> list[Notification]:
        """Return a copy of the notification list, optionally filtered."""
        with self._lock:
            results = list(self._notifications)

        if unread_only:
            results = [n for n in results if not n.read]
        if category:
            results = [n for n in results if n.category == category]
        if source_app:
            results = [n for n in results if n.source_app == source_app]

        return results

    def get_unread_count(self) -> int:
        """Return the count of unread notifications."""
        with self._lock:
            return sum(1 for n in self._notifications if not n.read)

    def _save_history(self) -> None:
        """Atomically persist notifications to local JSON storage."""
        from core.data_lock import data_lock
        with data_lock():
            data = [n.to_dict() for n in self._notifications if n.persistent]
            import json
            payload = json.dumps(data, indent=2)
            atomic_write(NOTIFICATIONS_FILE, payload)

    def _load_history(self) -> None:
        """Load history from storage and prune expired items based on retention policy."""
        from core.data_lock import data_lock
        with data_lock():
            raw = read_json(NOTIFICATIONS_FILE, default=[])
        if not isinstance(raw, list):
            raw = []

        config = load_config().get("notifications", {})
        retention_days = config.get("retention_days", 7)
        cutoff = datetime.now() - timedelta(days=retention_days)

        loaded: list[Notification] = []
        for item in raw:
            if not isinstance(item, dict):
                continue
            try:
                notif = Notification.from_dict(item)
                ts = datetime.fromisoformat(notif.timestamp)
                if ts >= cutoff:
                    loaded.append(notif)
            except Exception:
                continue

        with self._lock:
            self._notifications = loaded


# Global singleton access
notification_service = NotificationService()
