"""Regression tests: toast notifications must never build widgets on a
destroyed or shutting-down root.

Round 12/13 found a packaged-build ``TclError: can't invoke "bind"
command: application has been destroyed`` when a broadcast landed while
the app was closing: ``show_toast`` checked ``winfo_exists()`` at call
time, queued ``_do_show`` via ``after(0)``, and the deferred callback
then built a ``CTkToplevel`` on the already-destroyed root. The fix is
a liveness + ``_shutting_down`` guard inside ``_do_show`` — not broad
exception suppression.

Tests drive the real Tk ``mainloop`` via ``after()`` chains (worker/
callback Tk calls only succeed while the main thread is inside the Tcl
event loop). An isolated ``MARWANAOS_DATA_DIR`` keeps notification
history out of the real profile.
"""

from __future__ import annotations

import os
import sys
import tempfile
import unittest
from pathlib import Path

os.environ.setdefault(
    "MARWANAOS_DATA_DIR",
    tempfile.mkdtemp(prefix="toast_test_profile_"))

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import customtkinter as ctk  # noqa: E402

from ctk_testutil import new_ctk_root  # noqa: E402
from core.notification_service import (  # noqa: E402
    NotificationPriority, notification_service)
from ui.toast import ToastManager  # noqa: E402


def _notif(title="Test", priority=NotificationPriority.NORMAL.value):
    return notification_service.notify(
        title=title, message="body", source_app="TestApp",
        priority=priority, persistent=False)


class TestToastShutdownSafety(unittest.TestCase):
    def setUp(self):
        self.root = new_ctk_root()
        self.root.deiconify()
        self.errors = []
        self._orig_report = self.root.report_callback_exception
        self.root.report_callback_exception = \
            lambda *a: self.errors.append(a)
        self.mgr = ToastManager(self.root)
        self._prev_listener = notification_service._toast_listener

    def tearDown(self):
        notification_service.set_toast_listener(self._prev_listener)
        try:
            for card in list(self.mgr._active_toasts):
                try:
                    card.dismiss()
                except Exception:
                    pass
        except Exception:
            pass
        try:
            self.root.destroy()
        except Exception:
            pass
        self.root.report_callback_exception = self._orig_report

    def _run(self, schedule, settle_ms=900, watchdog_ms=15000):
        """Run mainloop; ``schedule()`` queues after() steps."""
        self.root.after(watchdog_ms, self.root.quit)
        self.root.after(50, schedule)
        self.root.mainloop()

    # ------------------------------------------------------------ tests
    def test_normal_notification_shows_toast(self):
        box = {}
        def step():
            _notif("hello")
            self.root.after(settle_ms := 900, lambda: (
                box.update(cards=len(self.mgr._active_toasts)),
                self.root.quit()))
        self._run(step)
        self.assertEqual(box.get("cards"), 1,
                         f"expected 1 toast, got {box.get('cards')}; "
                         f"errors={self.errors}")
        self.assertEqual(self.errors, [])

    def test_broadcast_during_shutdown_flag_is_suppressed(self):
        """``_shutting_down`` set (app closing but root still alive):
        the deferred _do_show must not build a toast."""
        box = {}
        def step():
            self.root._shutting_down = True
            _notif("shutdown broadcast")
            self.root.after(900, lambda: (
                box.update(cards=len(self.mgr._active_toasts)),
                self.root.quit()))
        self._run(step)
        self.assertEqual(box.get("cards"), 0,
                         f"toast built during shutdown: {box}")
        self.assertEqual(self.errors, [])

    def test_broadcast_after_root_destroy_no_tclerror(self):
        """The exact Round-12/13 race: destroy is queued BEFORE the
        toast's deferred _do_show, so the callback runs on a dead root.
        Without the guard this raises TclError via the callback
        reporter; with it, _do_show returns early."""
        box = {}
        def step():
            # queue destroy FIRST, then the toast's after(0) callback —
            # destroy runs first, _do_show second (production order).
            self.root.after(0, self.root.destroy)
            _notif("dying broadcast")
        # Let op deze machine: ``destroy .`` binnen ``mainloop()`` laat
        # de Tcl-eventloop niet ALWAYS exiteren als er een tweede
        # interpreter (de session-keeper) leeft — de test zou dan
        # oneindig hang-en. Een begrensde update()-pomp dispatcht
        # dezelfde after-events in dezelfde volgorde.
        self.root.after(50, step)
        import time
        deadline = time.time() + 5
        while time.time() < deadline:
            try:
                self.root.update()
            except Exception:
                break
            time.sleep(0.01)
        self.assertEqual(self.errors, [],
                         f"callback exceptions on dead root: "
                         f"{self.errors}")

    def test_multiple_toasts_and_dismiss(self):
        box = {}
        def step():
            for i in range(3):
                _notif(f"multi {i}")
            self.root.after(900, lambda: (
                box.update(cards=len(self.mgr._active_toasts)),
                self.mgr._active_toasts[-1].dismiss(),
                self.root.after(300, lambda: (
                    box.update(after=len(self.mgr._active_toasts)),
                    self.root.quit()))))
        self._run(step)
        self.assertEqual(box.get("cards"), 3, f"cards={box}")
        self.assertEqual(box.get("after"), 2, f"after dismiss={box}")
        self.assertEqual(self.errors, [])

    def test_listener_unregister_stops_toasts(self):
        box = {}
        def step():
            self.mgr._active_toasts.clear()
            notification_service.set_toast_listener(None)
            _notif("unregistered")
            self.root.after(900, lambda: (
                box.update(cards=len(self.mgr._active_toasts)),
                self.root.quit()))
        self._run(step)
        self.assertEqual(box.get("cards"), 0, f"cards={box}")
        self.assertEqual(self.errors, [])

    def test_repeated_show_dismiss_cycles(self):
        box = {}
        def step():
            _notif("cycle 1")
            self.root.after(700, lambda: (
                [c.dismiss() for c in list(self.mgr._active_toasts)],
                _notif("cycle 2"),
                self.root.after(700, lambda: (
                    box.update(cards=len(self.mgr._active_toasts)),
                    self.root.quit()))))
        self._run(step)
        self.assertEqual(box.get("cards"), 1, f"cards={box}")
        self.assertEqual(self.errors, [])


if __name__ == "__main__":
    unittest.main()
