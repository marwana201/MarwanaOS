"""Unit and functional tests for the MarwanaOS Central Notification System."""

from datetime import datetime, timedelta
from pathlib import Path
import shutil
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from core.config import APP_DATA_DIR
from core.event_bus import event_bus
from core.event_catalog import SystemEvents
from core.notification_service import (
    Notification,
    NotificationCategory,
    NotificationPriority,
    NotificationService,
    notification_service,
)


class TestNotificationSystem(unittest.TestCase):
    def setUp(self):
        self.temp_dir = Path(tempfile.mkdtemp())
        self.orig_file = sys.modules["core.notification_service"].NOTIFICATIONS_FILE
        sys.modules["core.notification_service"].NOTIFICATIONS_FILE = self.temp_dir / "test_notifications.json"

        # Re-initialize the service with an empty list and ensure subscriptions are active
        notification_service.clear_history()
        notification_service._subscribe_event_bus()

        # Hermetic config: the developer's own marwanaos.json may set
        # min_priority="critical", which would suppress normal toasts.
        self._orig_load_config = sys.modules["core.notification_service"].load_config
        sys.modules["core.notification_service"].load_config = (
            lambda: {"notifications": {"enabled": True, "keep_history": True,
                                       "min_priority": "low", "max_history": 100}}
        )

    def tearDown(self):
        sys.modules["core.notification_service"].NOTIFICATIONS_FILE = self.orig_file
        sys.modules["core.notification_service"].load_config = self._orig_load_config
        notification_service.set_toast_listener(None)
        shutil.rmtree(self.temp_dir, ignore_errors=True)

    def test_notification_creation_and_attributes(self):
        notif = notification_service.notify(
            title="Update Ready",
            message="Version 2.3 is downloaded",
            source_app="Updater",
            priority=NotificationPriority.HIGH,
            category=NotificationCategory.UPDATE,
        )

        self.assertIsNotNone(notif.id)
        self.assertEqual(notif.title, "Update Ready")
        self.assertEqual(notif.message, "Version 2.3 is downloaded")
        self.assertEqual(notif.source_app, "Updater")
        self.assertEqual(notif.priority, "high")
        self.assertEqual(notif.category, "update")
        self.assertFalse(notif.read)

    def test_unique_ids(self):
        n1 = notification_service.notify("T1", "M1", "App1")
        n2 = notification_service.notify("T2", "M2", "App2")
        self.assertNotEqual(n1.id, n2.id)

    def test_mark_as_read(self):
        notif = notification_service.notify("Test", "Message", "App")
        self.assertFalse(notif.read)
        self.assertEqual(notification_service.get_unread_count(), 1)

        success = notification_service.mark_as_read(notif.id)
        self.assertTrue(success)
        self.assertEqual(notification_service.get_unread_count(), 0)

        # Verify through get_notifications
        fetched = notification_service.get_notifications()
        self.assertEqual(len(fetched), 1)
        self.assertTrue(fetched[0].read)

    def test_dismiss_and_clear(self):
        n1 = notification_service.notify("N1", "M1", "App")
        n2 = notification_service.notify("N2", "M2", "App")
        self.assertEqual(len(notification_service.get_notifications()), 2)

        # Dismiss single
        dismissed = notification_service.dismiss(n1.id)
        self.assertTrue(dismissed)
        self.assertEqual(len(notification_service.get_notifications()), 1)
        self.assertEqual(notification_service.get_notifications()[0].id, n2.id)

        # Clear remaining
        cleared_count = notification_service.clear_history()
        self.assertEqual(cleared_count, 1)
        self.assertEqual(len(notification_service.get_notifications()), 0)

    def test_persistence_atomic_storage(self):
        n1 = notification_service.notify("Persistent Title", "Body text", "StorageApp")
        
        # Verify file exists on disk
        target_file = sys.modules["core.notification_service"].NOTIFICATIONS_FILE
        self.assertTrue(target_file.exists())

        # Create new service instance reading from that same file
        new_service = NotificationService.__new__(NotificationService)
        new_service._initialized = False
        new_service.__init__()

        items = new_service.get_notifications()
        self.assertEqual(len(items), 1)
        self.assertEqual(items[0].id, n1.id)
        self.assertEqual(items[0].title, "Persistent Title")

    def test_event_bus_dispatch_and_no_loop(self):
        received_events = []
        event_bus.subscribe(SystemEvents.NOTIFICATION_CREATED, lambda ev: received_events.append(ev.data))

        # Dispatch via Event Bus
        event_bus.publish(
            SystemEvents.NOTIFICATION_DISPATCH,
            data={
                "title": "Dispatched Event",
                "message": "Payload info",
                "source_app": "WorkerApp",
                "priority": "normal",
            },
        )

        self.assertEqual(len(received_events), 1)
        notif_dict = received_events[0]["notification"]
        self.assertEqual(notif_dict["title"], "Dispatched Event")
        self.assertEqual(notif_dict["source_app"], "WorkerApp")

    def test_toast_listener_callback(self):
        dispatched_toasts = []
        notification_service.set_toast_listener(lambda notif: dispatched_toasts.append(notif))

        notif = notification_service.notify("Toast Title", "Toast Message", "Tester")
        self.assertEqual(len(dispatched_toasts), 1)
        self.assertEqual(dispatched_toasts[0].id, notif.id)

    def test_priority_and_category_fallbacks(self):
        notif = notification_service.notify("Fallback", "Test", priority="invalid_priority", category="invalid_cat")
        self.assertEqual(notif.priority, "normal")
        self.assertEqual(notif.category, "system")


if __name__ == "__main__":
    unittest.main()
