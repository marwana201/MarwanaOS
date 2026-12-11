"""WP-Connected-11B — navigation contract, deep links, toast policy.

All backend/UI interaction mocked; no network, no real toasts.
"""

import unittest
from unittest import mock

from core.connected import navigation as nav
from core.connected import toast
from core.connected.errors import OfflineError
from core.connected.notifications import NotificationService


# ---------------------------------------------------------------- fakes

class _FakeWindow:
    def __init__(self, controller=None):
        self._connected_controller = controller
        self._alive = True
        self.lifted = False
        self.focused = False

    def winfo_exists(self):
        return self._alive

    def lift(self):
        self.lifted = True

    def focus_force(self):
        self.focused = True


class _FakeController:
    def __init__(self):
        self.navigated = []

    def _navigate_to(self, dest):
        self.navigated.append(dest)


class _Session:
    is_authenticated = True
    access_token = "fake"
    refresh_token = "fake-refresh"

    def access_valid(self, skew=30.0):
        return True


class _Sessions:
    def get(self):
        return _Session()

    def clear(self):
        pass


class _Auth:
    def restore_session(self):
        from core.connected.notifications import NotificationResult
        return NotificationResult(True, "ok", "")

    def _accept_tokens(self, tokens):
        pass


class _FakeClient:
    def __init__(self, detail=None):
        self._detail = detail or {}
        self.detail_calls = []

    def notification_detail(self, token, nid):
        self.detail_calls.append(nid)
        return self._detail


def _svc(detail=None):
    return NotificationService(client=_FakeClient(detail),
                               auth=_Auth(), sessions=_Sessions())


# ------------------------------------------------------- Destination ----

class TestDestinationValidation(unittest.TestCase):
    def test_valid_kinds(self):
        for kind in nav.KINDS:
            d = nav.parse_destination(kind, "abc-123_X")
            self.assertIsNotNone(d)
            self.assertEqual(d.kind, kind)

    def test_unknown_kind_rejected(self):
        self.assertIsNone(nav.parse_destination("admin", "x"))
        self.assertIsNone(nav.parse_destination("", "x"))

    def test_invalid_ids_rejected(self):
        for bad in ["", "a b", "../etc", "x" * 65, "id;drop", "a/b",
                    None, 12345.6]:
            self.assertIsNone(nav.parse_destination("conversation", bad),
                              bad)

    def test_destination_raises_on_bad_kind(self):
        with self.assertRaises(ValueError):
            nav.Destination("bogus", "x")


class TestMetadataMapping(unittest.TestCase):
    def test_chat_maps_to_conversation(self):
        d = nav.destination_from_metadata(
            {"kind": "chat", "conversation_id": "c1"})
        self.assertEqual((d.kind, d.id), ("conversation", "c1"))

    def test_share_maps_to_document(self):
        d = nav.destination_from_metadata(
            {"kind": "share", "document_id": "d9"})
        self.assertEqual((d.kind, d.id), ("document", "d9"))

    def test_bare_workspace_id(self):
        d = nav.destination_from_metadata({"workspace_id": "w1"})
        self.assertEqual((d.kind, d.id), ("workspace", "w1"))

    def test_unknown_and_malformed_return_none(self):
        self.assertIsNone(nav.destination_from_metadata(None))
        self.assertIsNone(nav.destination_from_metadata("x"))
        self.assertIsNone(nav.destination_from_metadata({}))
        self.assertIsNone(nav.destination_from_metadata(
            {"kind": "chat", "conversation_id": "bad id!"}))
        self.assertIsNone(nav.destination_from_metadata(
            {"kind": "unknown", "conversation_id": "c1"}))
        self.assertIsNone(nav.destination_from_metadata(
            {"internal": "secret", "foo": "bar"}))


# ------------------------------------------------------ window lookup ---

class TestWindowReuse(unittest.TestCase):
    def test_find_connected_window_by_controller(self):
        from core import window_manager
        ctrl = _FakeController()
        win = _FakeWindow(ctrl)
        window_manager.OPEN_WINDOWS[win] = {"title": "CONNECTED"}
        try:
            self.assertIs(nav.find_connected_window(), win)
        finally:
            window_manager.OPEN_WINDOWS.pop(win, None)

    def test_activate_reuses_and_navigates(self):
        from core import window_manager
        ctrl = _FakeController()
        win = _FakeWindow(ctrl)
        window_manager.OPEN_WINDOWS[win] = {"title": "CONNECTED"}
        try:
            dest = nav.Destination("conversation", "c9")
            out = nav.activate_connected(object(), dest)
            self.assertIs(out, win)
            self.assertTrue(win.lifted and win.focused)
            self.assertEqual(ctrl.navigated, [dest])
        finally:
            window_manager.OPEN_WINDOWS.pop(win, None)

    def test_activate_opens_new_when_none(self):
        with mock.patch(
                "ui.connected_window.open_connected_window",
                return_value="newwin") as opener:
            dest = nav.Destination("workspace", "w2")
            out = nav.activate_connected(object(), dest)
            self.assertEqual(out, "newwin")
            opener.assert_called_once()
            self.assertIs(opener.call_args.kwargs["navigate_to"], dest)


# ------------------------------------------------------------- toast ---

class TestToastPolicy(unittest.TestCase):
    def setUp(self):
        self.svc = _svc()

    def _fire(self, detail, nid="n1"):
        self.svc._client._detail = detail
        with mock.patch.object(toast, "show",
                               return_value=True) as show:
            self.svc._maybe_toast(
                {"type": "notification", "notification_id": nid}, 0)
            return show

    def test_message_category_toasts(self):
        show = self._fire({"title": "T", "body": "B",
                           "category": "message", "priority": "normal",
                           "read": False})
        show.assert_called_once_with("T", "B")

    def test_general_category_silent(self):
        show = self._fire({"title": "T", "body": "B",
                           "category": "general", "priority": "normal",
                           "read": False})
        show.assert_not_called()

    def test_high_priority_any_category(self):
        show = self._fire({"title": "T", "body": "B",
                           "category": "general", "priority": "high",
                           "read": False})
        show.assert_called_once()

    def test_read_notification_skipped(self):
        show = self._fire({"title": "T", "body": "B",
                           "category": "message", "priority": "normal",
                           "read": True})
        show.assert_not_called()

    def test_duplicate_deduped(self):
        detail = {"title": "T", "body": "B", "category": "message",
                  "priority": "normal", "read": False}
        self._fire(detail, "dup1")
        show2 = self._fire(detail, "dup1")
        show2.assert_not_called()

    def test_malformed_detail_safe(self):
        show = self._fire({"unexpected": "shape"})
        show.assert_not_called()

    def test_no_token_or_content_in_toast_args(self):
        show = self._fire({"title": "Hi", "body": "There",
                           "category": "security", "priority": "normal",
                           "read": False, "access_token": "SECRET"})
        args = show.call_args[0]
        self.assertNotIn("SECRET", " ".join(map(str, args)))


class TestToastModule(unittest.TestCase):
    def test_show_returns_false_when_unavailable(self):
        with mock.patch.object(toast, "_load", return_value=False):
            self.assertFalse(toast.show("t", "b"))

    def test_escape_xml(self):
        out = toast._escape('<b>"x"&')
        self.assertNotIn("<", out)
        self.assertIn("&amp;", out)
        self.assertIn("&lt;", out)


class _IdleClient:
    """Client whose SSE stream ends immediately — no network, no crash."""

    class _Http:
        @staticmethod
        def stream_sse(*a, **k):
            return iter(())

    http = _Http()

    def refresh(self, refresh_token):  # pragma: no cover - unused
        raise AssertionError("no refresh expected")


class TestServiceRegression(unittest.TestCase):
    """11A SSE behavior must be unaffected by toast wiring."""

    def test_subscribe_still_works(self):
        svc = NotificationService(client=_IdleClient(), auth=_Auth(),
                                  sessions=_Sessions())
        tok = svc.subscribe(lambda e: None)
        self.assertEqual(svc.listener_count(), 1)
        svc.unsubscribe(tok)
        self.assertEqual(svc.listener_count(), 0)


if __name__ == "__main__":
    unittest.main()
