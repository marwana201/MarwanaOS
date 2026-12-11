"""WP-Connected-13.3 — symmetric deep links: standalone Chat and
Workspaces -> Connected.

Entry-point methods are exercised on ``object.__new__`` controllers
with mocked ``activate_connected``/``parse_destination`` — no Tk, no
network. Window reuse itself is covered by test_connected_navigation.
"""

import sys
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from core.connected import navigation as nav  # noqa: E402
from ui import chat_window as cw_chat  # noqa: E402
from ui import workspaces_window as cw_ws  # noqa: E402


def _chat_ctrl(**over):
    c = object.__new__(cw_chat._Controller)
    c.window = SimpleNamespace(master=object(), after=lambda *a: None)
    c.app = None
    c.active_id = "conv-123"
    statuses = []
    c._set_status = lambda t: statuses.append(t)
    c._statuses = statuses
    for k, v in over.items():
        setattr(c, k, v)
    return c


def _ws_ctrl(**over):
    c = object.__new__(cw_ws._Controller)
    c.window = SimpleNamespace(master=object())
    c.app = None
    c.current = {"id": "ws-456", "name": "Wiskunde A"}
    labels = []
    c.status_lbl = SimpleNamespace(
        configure=lambda **kw: labels.append(kw.get("text")))
    c._labels = labels
    for k, v in over.items():
        setattr(c, k, v)
    return c


# ------------------------------------------------------------- chat ----

class TestChatEntryPoint(unittest.TestCase):
    def test_conversation_destination_activated(self):
        c = _chat_ctrl()
        with mock.patch.object(nav, "activate_connected") as act:
            c._open_in_connected()
        act.assert_called_once()
        app, dest = act.call_args[0]
        self.assertEqual(dest.kind, "conversation")
        self.assertEqual(dest.id, "conv-123")

    def test_no_active_conversation_no_call(self):
        c = _chat_ctrl(active_id=None)
        with mock.patch.object(nav, "activate_connected") as act:
            c._open_in_connected()
        act.assert_not_called()

    def test_invalid_id_rejected_before_activation(self):
        c = _chat_ctrl(active_id="bad id!!")
        with mock.patch.object(nav, "activate_connected") as act:
            c._open_in_connected()
        act.assert_not_called()
        self.assertTrue(c._statuses)

    def test_app_falls_back_to_window_master(self):
        master = object()
        c = _chat_ctrl(app=None)
        c.window = SimpleNamespace(master=master)
        with mock.patch.object(nav, "activate_connected") as act:
            c._open_in_connected()
        self.assertIs(act.call_args[0][0], master)


# ------------------------------------------------------------ workspaces

class TestWorkspaceEntryPoint(unittest.TestCase):
    def test_workspace_destination_activated(self):
        c = _ws_ctrl()
        with mock.patch.object(nav, "activate_connected") as act:
            c._open_in_connected()
        act.assert_called_once()
        app, dest = act.call_args[0]
        self.assertEqual(dest.kind, "workspace")
        self.assertEqual(dest.id, "ws-456")

    def test_no_selection_no_call(self):
        c = _ws_ctrl(current=None)
        with mock.patch.object(nav, "activate_connected") as act:
            c._open_in_connected()
        act.assert_not_called()

    def test_invalid_workspace_id_rejected(self):
        c = _ws_ctrl(current={"id": "bad id!!"})
        with mock.patch.object(nav, "activate_connected") as act:
            c._open_in_connected()
        act.assert_not_called()
        self.assertTrue(c._labels)


# ------------------------------------------- reuse / pending navigation

class _FakeWindow:
    def __init__(self, controller=None):
        self._connected_controller = controller
        self._alive = True
        self.lifted = False

    def winfo_exists(self):
        return self._alive

    def lift(self):
        self.lifted = True

    def focus_force(self):
        pass


class TestReuseAndPendingNav(unittest.TestCase):
    """End-to-end of the contract the entry points rely on."""

    def test_existing_window_reused_no_duplicate(self):
        from core import window_manager
        ctrl = SimpleNamespace(navigated=[])
        ctrl._navigate_to = ctrl.navigated.append
        win = _FakeWindow(ctrl)
        window_manager.OPEN_WINDOWS[win] = {"title": "CONNECTED"}
        try:
            dest = nav.Destination("conversation", "conv-123")
            out = nav.activate_connected(object(), dest)
            self.assertIs(out, win)
            self.assertTrue(win.lifted)
            self.assertEqual(ctrl.navigated, [dest])
        finally:
            window_manager.OPEN_WINDOWS.pop(win, None)

    def test_new_window_gets_pending_nav(self):
        with mock.patch(
                "ui.connected_window.open_connected_window",
                return_value="newwin") as opener:
            dest = nav.Destination("workspace", "ws-456")
            out = nav.activate_connected(object(), dest)
            self.assertEqual(out, "newwin")
            opener.assert_called_once()
            self.assertIs(opener.call_args.kwargs["navigate_to"], dest)

    def test_repeated_activation_reuses_same_window(self):
        from core import window_manager
        ctrl = SimpleNamespace(navigated=[])
        ctrl._navigate_to = ctrl.navigated.append
        win = _FakeWindow(ctrl)
        window_manager.OPEN_WINDOWS[win] = {"title": "CONNECTED"}
        try:
            for cid in ("c1", "c2", "c3"):
                nav.activate_connected(
                    object(), nav.Destination("conversation", cid))
            self.assertEqual(len(ctrl.navigated), 3)
            self.assertEqual([d.id for d in ctrl.navigated],
                             ["c1", "c2", "c3"])
        finally:
            window_manager.OPEN_WINDOWS.pop(win, None)

    def test_destroyed_window_not_reused(self):
        from core import window_manager
        win = _FakeWindow(None)
        win._alive = False
        window_manager.OPEN_WINDOWS[win] = {"title": "CONNECTED"}
        try:
            self.assertIsNone(nav.find_connected_window())
        finally:
            window_manager.OPEN_WINDOWS.pop(win, None)


if __name__ == "__main__":
    unittest.main()
