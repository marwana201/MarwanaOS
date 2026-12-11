"""WP-Connected-12B — activity actions, team-chat link, live unread,
message ownership. UI layer exercised through fake windows/services;
no real Tk widgets, no network."""

import sys
import time
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from ui import connected_window as cw  # noqa: E402


def _wait_for(pred, timeout=3.0):
    deadline = time.time() + timeout
    while time.time() < deadline:
        if pred():
            return True
        time.sleep(0.01)
    return False


class _FakeWindow:
    """Minimal stand-in: ``after`` runs callbacks synchronously."""

    def __init__(self):
        self.destroyed = False

    def after(self, _ms, fn=None, *args):
        if fn is not None:
            fn(*args)
        return None

    def winfo_exists(self):
        return not self.destroyed


class _FakeBtn:
    def __init__(self):
        self.text = ""
        self.configs = []

    def configure(self, **kw):
        self.configs.append(kw)
        if "text" in kw:
            self.text = kw["text"]


def _controller(**over):
    """A _Controller with __init__ bypassed — only the attributes the
    tested methods touch."""
    c = object.__new__(cw._Controller)
    c.window = _FakeWindow()
    c.app = None
    c._closed = False
    c.tab = "overview"
    c._convs = []
    c._conv_seq = 0
    c._nav_buttons = {"conversations": _FakeBtn(),
                      "activity": _FakeBtn(),
                      "overview": _FakeBtn(), "teams": _FakeBtn()}
    c._activity_inner = None
    c._activity_detail = None
    c._activity_items = []
    c._activity_selected_id = None
    c._stream_token = None
    c._notif_sub = None
    statuses = []
    c._set_status = lambda t: statuses.append(t)
    c._statuses = statuses
    for k, v in over.items():
        setattr(c, k, v)
    return c


class _Svc:
    """Callable facade fake: fn(*a, **kw) -> SimpleNamespace result."""

    def __init__(self, result=None, exc=None):
        self.result = result if result is not None else \
            SimpleNamespace(ok=True, data=None, message="", offline=False)
        self.exc = exc
        self.calls = []

    def __call__(self, *a, **kw):
        self.calls.append((a, kw))
        if self.exc:
            raise self.exc
        return self.result


# ------------------------------------------------------------- parsing --

class TestItemsList(unittest.TestCase):
    def test_dict_items_key(self):
        self.assertEqual(cw._items_list({"items": [1, 2]}), [1, 2])

    def test_named_keys(self):
        for key in ("conversations", "workspaces", "messages",
                    "notifications"):
            self.assertEqual(cw._items_list({key: ["x"]}), ["x"])

    def test_bare_list_and_garbage(self):
        self.assertEqual(cw._items_list([{"a": 1}]), [{"a": 1}])
        self.assertEqual(cw._items_list(None), [])
        self.assertEqual(cw._items_list({"other": [1]}), [])
        self.assertEqual(cw._items_list("nope"), [])


class TestConvTitle(unittest.TestCase):
    def test_explicit_title_wins(self):
        self.assertEqual(cw._conv_display_title(
            {"title": "Wiskunde", "other_user": {"username": "j"}}),
            "Wiskunde")

    def test_dm_falls_back_to_other_user(self):
        c = {"title": None,
             "other_user": {"display_name": "Mevr. Jansen",
                            "username": "jansen"}}
        self.assertEqual(cw._conv_display_title(c), "Mevr. Jansen")
        c["other_user"] = {"username": "jansen"}
        self.assertEqual(cw._conv_display_title(c), "jansen")

    def test_no_title_no_user_falls_back(self):
        out = cw._conv_display_title({})
        self.assertTrue(out)  # localized fallback, never empty/crash


# --------------------------------------------------------- ownership ----

class TestOwnership(unittest.TestCase):
    def test_sender_brief_id(self):
        m = {"sender": {"id": "u1", "username": "a"}}
        self.assertEqual(cw._message_sender_id(m), "u1")

    def test_sender_id_fallback(self):
        self.assertEqual(cw._message_sender_id({"sender_id": "u2"}), "u2")

    def test_malformed_sender(self):
        self.assertIsNone(cw._message_sender_id({}))
        self.assertIsNone(cw._message_sender_id({"sender": "x"}))
        self.assertIsNone(cw._message_sender_id(
            {"sender": {"username": "only-name"}}))

    def test_own_message_by_id_not_name(self):
        m = {"sender": {"id": "me", "display_name": "Other Name"}}
        self.assertTrue(cw._is_own_message(m, "me"))
        # display name must NOT confer ownership
        m2 = {"sender": {"id": "them", "display_name": "me"}}
        self.assertFalse(cw._is_own_message(m2, "me"))

    def test_no_identity_means_not_own(self):
        m = {"sender": {"id": "u1"}}
        self.assertFalse(cw._is_own_message(m, None))
        self.assertFalse(cw._is_own_message(m, ""))
        self.assertFalse(cw._is_own_message({}, "u1"))


# -------------------------------------------------------- live unread ---

class TestLiveUnread(unittest.TestCase):
    def _run(self, ctrl):
        convs = _Svc(SimpleNamespace(
            ok=True, data={"items": [
                {"id": "c1", "unread": 2, "title": "A"},
                {"id": "c2", "unread": 0, "title": "B"},
                {"id": "c3", "unread": 1, "title": "C"},
            ]}))
        unread = _Svc(SimpleNamespace(ok=True, data=3))
        with mock.patch.object(cw, "chat_service",
                               SimpleNamespace(conversations=convs)), \
             mock.patch.object(cw, "notification_center",
                               SimpleNamespace(unread_count=unread)):
            ctrl._refresh_badges()
            _wait_for(lambda: convs.calls and unread.calls)
            # _bg work runs on a thread; wait for UI-side done too
            _wait_for(lambda: ctrl._nav_buttons[
                "conversations"].configs)
        return convs, unread

    def test_conversations_fetch_updates_convs_and_badge(self):
        ctrl = _controller()
        convs, unread = self._run(ctrl)
        _wait_for(lambda: len(ctrl._convs) == 3)
        self.assertEqual(len(ctrl._convs), 3)
        badge = ctrl._nav_buttons["conversations"]
        _wait_for(lambda: "•3" in badge.text)
        self.assertIn("•3", badge.text)
        act = ctrl._nav_buttons["activity"]
        _wait_for(lambda: "•3" in act.text or act.configs)

    def test_stale_response_dropped(self):
        ctrl = _controller()
        captured = []
        ctrl._bg = lambda fn, done: captured.append((fn, done))
        convs = _Svc(SimpleNamespace(ok=True, data={"items": [
            {"id": "c1", "unread": 5}]}))
        unread = _Svc(SimpleNamespace(ok=True, data=0))
        with mock.patch.object(cw, "chat_service",
                               SimpleNamespace(conversations=convs)), \
             mock.patch.object(cw, "notification_center",
                               SimpleNamespace(unread_count=unread)):
            ctrl._refresh_badges()
        self.assertEqual(len(captured), 2)
        conv_done = captured[0][1]
        seq_at_call = ctrl._conv_seq
        # A newer refresh supersedes this response.
        ctrl._conv_seq += 1
        conv_done(SimpleNamespace(ok=True, data={"items": [
            {"id": "cX", "unread": 9}]}))
        self.assertEqual(ctrl._convs, [])
        # And the live seq still accepts its own response.
        ctrl2 = _controller()
        ctrl2._bg = lambda fn, done: captured.append((fn, done))
        ctrl2._refresh_badges()
        ctrl2_done = captured[-2][1]
        ctrl2_done(SimpleNamespace(ok=True, data={"items": [
            {"id": "c9", "unread": 4}]}))
        self.assertEqual(ctrl2._convs[0]["id"], "c9")
        self.assertEqual(seq_at_call, 1)

    def test_chat_event_triggers_refresh(self):
        ctrl = _controller()
        with mock.patch.object(ctrl, "_refresh_badges") as rb:
            ctrl._on_chat_event({"conversation_id": "c1"})
            rb.assert_called_once()


# --------------------------------------------------------- team chat ----

class TestTeamChat(unittest.TestCase):
    def _ctrl(self):
        seen_tabs, seen_conv, seen_status = [], [], []
        c = _controller()
        c._select_tab = lambda t: seen_tabs.append(t)
        c._open_conv = lambda cid: seen_conv.append(cid)
        c._set_status = lambda t: seen_status.append(t)
        return c, seen_tabs, seen_conv, seen_status

    def test_opens_linked_conversation(self):
        c, tabs, conv, status = self._ctrl()
        link = _Svc(SimpleNamespace(
            ok=True, data={"conversation_id": "conv-42",
                           "title": "Team"}))
        with mock.patch.object(cw, "workspace_service",
                               SimpleNamespace(chat_link=link)):
            c._open_ws_chat({"id": "w1", "name": "Wiskunde A"})
            self.assertTrue(_wait_for(lambda: conv == ["conv-42"]))
        self.assertEqual(conv, ["conv-42"])
        self.assertEqual(tabs, ["conversations"])
        self.assertEqual(status, [])

    def test_missing_conversation_id_is_honest(self):
        c, tabs, conv, status = self._ctrl()
        link = _Svc(SimpleNamespace(ok=True, data={}))
        with mock.patch.object(cw, "workspace_service",
                               SimpleNamespace(chat_link=link)):
            c._open_ws_chat({"id": "w1", "name": "T"})
            _wait_for(lambda: status)
        self.assertEqual(conv, [])
        self.assertTrue(status)

    def test_failed_link_reports_error(self):
        c, tabs, conv, status = self._ctrl()
        link = _Svc(SimpleNamespace(ok=False, message="denied",
                                    data=None))
        with mock.patch.object(cw, "workspace_service",
                               SimpleNamespace(chat_link=link)):
            c._open_ws_chat({"id": "w1", "name": "T"})
            _wait_for(lambda: status)
        self.assertEqual(conv, [])
        self.assertTrue(status)

    def test_no_workspace_id_no_call(self):
        c, tabs, conv, status = self._ctrl()
        link = _Svc()
        with mock.patch.object(cw, "workspace_service",
                               SimpleNamespace(chat_link=link)):
            c._open_ws_chat({"name": "no id"})
        self.assertEqual(link.calls, [])
        self.assertTrue(status)


# ---------------------------------------------------------- activity ----

class TestActivity(unittest.TestCase):
    ITEM = {"id": "n1", "title": "Msg", "body": "hi",
            "category": "message", "read": False,
            "metadata": {"kind": "chat", "conversation_id": "c7"}}

    def _ctrl(self):
        return _controller()

    def test_open_navigates_to_destination(self):
        c = self._ctrl()
        nav_calls = []
        c._navigate_to = lambda d: nav_calls.append(d)
        mark = _Svc(SimpleNamespace(ok=True, data={}))
        with mock.patch.object(cw, "notification_center",
                               SimpleNamespace(mark_read=mark,
                                               unread_count=_Svc())):
            c._activity_open(dict(self.ITEM))
            self.assertTrue(_wait_for(lambda: nav_calls))
            self.assertTrue(_wait_for(lambda: mark.calls))
        d = nav_calls[0]
        self.assertEqual((d.kind, d.id), ("conversation", "c7"))

    def test_open_without_destination_is_honest(self):
        c = self._ctrl()
        nav_calls = []
        c._navigate_to = lambda d: nav_calls.append(d)
        item = {"id": "n2", "title": "t", "read": True, "metadata": {}}
        with mock.patch.object(cw, "notification_center",
                               SimpleNamespace(mark_read=_Svc(),
                                               unread_count=_Svc())):
            c._activity_open(item)
        self.assertEqual(nav_calls, [])
        self.assertTrue(c._statuses)

    def test_action_refreshes_inbox_and_badge(self):
        c = self._ctrl()
        inbox = _Svc(SimpleNamespace(ok=True, data={"items": []}))
        unread = _Svc(SimpleNamespace(ok=True, data=0))
        nc = SimpleNamespace(inbox=inbox, unread_count=unread,
                             mark_read=_Svc(), mark_unread=_Svc(),
                             archive=_Svc())
        with mock.patch.object(cw, "notification_center", nc):
            c._activity_cmd(nc.archive, "n1")
            self.assertTrue(_wait_for(lambda: inbox.calls))
            self.assertTrue(_wait_for(lambda: unread.calls))
        self.assertEqual(inbox.calls[0][1], {})

    def test_action_failure_surfaces_status(self):
        c = self._ctrl()
        bad = _Svc(SimpleNamespace(ok=False, message="nope",
                                   offline=False))
        with mock.patch.object(cw, "notification_center",
                               SimpleNamespace(archive=bad)):
            c._activity_cmd(bad, "n1")
            self.assertTrue(_wait_for(lambda: c._statuses))

    def test_unread_detection_variants(self):
        self.assertTrue(cw._Controller._notif_unread({}))
        self.assertTrue(cw._Controller._notif_unread({"read": False}))
        self.assertFalse(cw._Controller._notif_unread({"read": True}))
        self.assertFalse(cw._Controller._notif_unread(
            {"read_at": "2025-01-01T00:00:00Z"}))
        self.assertFalse(cw._Controller._notif_unread({"is_read": True}))


# ---------------------------------------------------------- cleanup -----

class TestCleanup(unittest.TestCase):
    def test_cleanup_unsubscribes_both_streams(self):
        c = _controller(_stream_token="t1", _notif_sub="t2")
        chat_unsub = _Svc()
        notif_unsub = _Svc()
        with mock.patch.object(cw, "chat_service",
                               SimpleNamespace(unsubscribe=chat_unsub)), \
             mock.patch.object(cw, "notification_center",
                               SimpleNamespace(unsubscribe=notif_unsub)):
            c._cleanup()
        self.assertTrue(_wait_for(lambda: chat_unsub.calls
                                  and notif_unsub.calls))
        self.assertTrue(c._closed)
        self.assertIsNone(c._stream_token)
        self.assertIsNone(c._notif_sub)


if __name__ == "__main__":
    unittest.main()
