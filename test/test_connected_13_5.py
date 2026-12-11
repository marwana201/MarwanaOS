"""WP-Connected-13.5 — notification-center escape hatch.

The Activity tab is a triage surface; archive-all/preferences stay in
the standalone Notifications window. ``_open_notification_center`` is
exercised with ``__init__`` bypassed and the window factory patched —
no real Tk widgets, no network.
"""

import json
import sys
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from ui import connected_window as cw  # noqa: E402


class _FakeWindow:
    master = object()

    def winfo_exists(self):
        return True


def _controller(**over):
    c = object.__new__(cw._Controller)
    c.window = _FakeWindow()
    c.app = None
    c._closed = False
    statuses = []
    c._set_status = lambda t: statuses.append(t)
    c._statuses = statuses
    for k, v in over.items():
        setattr(c, k, v)
    return c


class TestOpenNotificationCenter(unittest.TestCase):
    def test_opens_window_with_app(self):
        app = object()
        c = _controller(app=app)
        with mock.patch(
                "ui.notifications_window.open_notifications_window"
                ) as opener:
            c._open_notification_center()
        opener.assert_called_once_with(app)

    def test_falls_back_to_window_master(self):
        c = _controller(app=None)
        with mock.patch(
                "ui.notifications_window.open_notifications_window"
                ) as opener:
            c._open_notification_center()
        opener.assert_called_once_with(c.window.master)

    def test_failure_sets_status(self):
        c = _controller(app=object())
        with mock.patch(
                "ui.notifications_window.open_notifications_window",
                side_effect=RuntimeError("boom")):
            c._open_notification_center()
        self.assertTrue(c._statuses)

    def test_no_second_inbox_boundary(self):
        """The escape hatch must delegate to the standalone window —
        Connected must not grow its own archive/preferences surface."""
        src = (ROOT / "ui" / "connected_window.py").read_text("utf-8")
        self.assertIn("open_notifications_window", src)
        self.assertIn("connected.open_notif_center", src)


class TestI18n(unittest.TestCase):
    def test_key_present_both_locales(self):
        for lang in ("en", "nl"):
            d = json.loads(
                (ROOT / "locales" / f"{lang}.json").read_text("utf-8"))
            self.assertTrue(d.get("connected.open_notif_center"),
                            f"{lang}: connected.open_notif_center")


if __name__ == "__main__":
    unittest.main()
