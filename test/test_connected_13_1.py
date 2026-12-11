"""WP-Connected-13.1 — conversation depth: pagination, reply,
edit/delete ownership, reactions, typing/presence, group management.

UI layer exercised through fake hosts/services; no real Tk widgets,
no network. ConversationPane is constructed directly — its __init__
touches no Tk — and ``host._bg`` runs synchronously in tests.
"""

import json
import sys
import time
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from ui import connected_chat as cc  # noqa: E402
from ui import connected_window as cw  # noqa: E402
from ui.connected_common import (  # noqa: E402
    _member_permissions, _message_actions, _parse_member_refs,
    _reaction_is_mine)


def _wait_for(pred, timeout=3.0):
    deadline = time.time() + timeout
    while time.time() < deadline:
        if pred():
            return True
        time.sleep(0.01)
    return False


class _FakeWindow:
    """after() records but does NOT execute — prevents the typing
    label's self-rescheduling loop from recursing synchronously."""

    def __init__(self):
        self.destroyed = False
        self.scheduled = []

    def after(self, ms, fn=None, *args):
        if fn is not None:
            self.scheduled.append((ms, fn, args))
        return None

    def winfo_exists(self):
        return not self.destroyed


class _Svc:
    """Callable facade fake: fn(*a, **kw) -> result; records calls."""

    def __init__(self, result=None, exc=None):
        self.result = result if result is not None else \
            SimpleNamespace(ok=True, data=None, message="",
                            offline=False)
        self.exc = exc
        self.calls = []

    def __call__(self, *a, **kw):
        self.calls.append((a, kw))
        if self.exc:
            raise self.exc
        return self.result


def _host(**over):
    """Minimal host for ConversationPane: synchronous _bg."""
    statuses = []
    h = SimpleNamespace(
        _closed=False,
        window=_FakeWindow(),
        _convs=[],
        _active_conv=None,
        _statuses=statuses,
        _badge_calls=0,
    )
    h._set_status = lambda t: statuses.append(t)
    h._err = lambda res, fb: (getattr(res, "message", "") or fb) \
        if res is not None and not getattr(res, "ok", True) else ""
    h._my_id = lambda: "me"
    h._refresh_badges = lambda: setattr(
        h, "_badge_calls", h._badge_calls + 1)
    h._bg = lambda fn, done: done(fn())
    h._share_doc_dialog = lambda: None
    h._new_conversation_dialog = lambda: None
    h._search_colleagues = lambda: None
    h._start_with = lambda c: None
    h._open_conv = lambda cid: None
    h._select_tab = lambda t: None
    h._render_doc_card = lambda parent, ref: None
    h.content = None
    for k, v in over.items():
        setattr(h, k, v)
    return h


def _pane(host=None, **attrs):
    h = host or _host()
    p = cc.ConversationPane(h)
    for k, v in attrs.items():
        setattr(p, k, v)
    return p, h


def _msg(mid, seq, sender="them", content="hi", **kw):
    m = {"id": mid, "seq": seq, "content": content,
         "created_at": "2025-01-01T10:00:00Z",
         "sender": {"id": sender, "display_name": sender}}
    m.update(kw)
    return m


# ------------------------------------------------------- message store --

class TestMessageStore(unittest.TestCase):
    def test_ordered_ids_sorts_by_seq(self):
        p, _ = _pane()
        for m in (_msg("b", 5), _msg("a", 1), _msg("c", 3)):
            p._store_message(m)
        self.assertEqual(p._ordered_ids(), ["a", "c", "b"])

    def test_store_dedupes_by_id(self):
        p, _ = _pane()
        p._store_message(_msg("x", 1))
        p._store_message(_msg("x", 1, content="changed"))
        self.assertEqual(len(p.messages), 1)
        self.assertEqual(len(p.message_order), 1)

    def test_store_is_bounded(self):
        p, _ = _pane()
        for i in range(2005):
            p._store_message(_msg(f"m{i}", i))
        self.assertLessEqual(len(p.message_order), 2000)
        self.assertNotIn("m0", p.messages)

    def test_missing_id_ignored(self):
        p, _ = _pane()
        p._store_message({"seq": 1})
        self.assertEqual(p.messages, {})


# ---------------------------------------------------------- pagination --

class TestPagination(unittest.TestCase):
    def _svc_msgs(self, data):
        return _Svc(SimpleNamespace(ok=True, data=data))

    def test_first_page_uses_defaults_and_stores(self):
        msgs = self._svc_msgs({"items": [
            _msg("m1", 1), _msg("m2", 2)],
            "has_more": True, "next_cursor": "1"})
        conv = _Svc(SimpleNamespace(
            ok=True, data={"conversation": {"id": "c1",
                                             "type": "direct"}}))
        p, h = _pane()
        with mock.patch.object(cc, "chat_service",
                               SimpleNamespace(conversation=conv,
                                                messages=msgs,
                                                mark_read=_Svc(),
                                                presence=_Svc())):
            p.open_conversation("c1")
        a, kw = msgs.calls[0]
        self.assertEqual(a[0], "c1")
        self.assertIsNone(kw.get("before"))
        self.assertEqual(kw.get("limit"), cc.PAGE_SIZE)
        self.assertEqual(p.next_cursor, "1")
        self.assertTrue(p.has_more)
        self.assertEqual(set(p.messages), {"m1", "m2"})
        self.assertEqual(p.active_detail["id"], "c1")
        self.assertEqual(h._active_conv["id"], "c1")

    def test_load_earlier_passes_before_seq(self):
        msgs = self._svc_msgs({"items": [_msg("old", 0)],
                               "has_more": False,
                               "next_cursor": None})
        p, _ = _pane(next_cursor="5", has_more=True, conv_id="c1")
        with mock.patch.object(cc, "chat_service",
                               SimpleNamespace(messages=msgs)):
            p._load_history_page()
        _, kw = msgs.calls[0]
        self.assertEqual(kw["before"], 5)
        self.assertFalse(p.has_more)
        self.assertIsNone(p.next_cursor)

    def test_stale_history_response_dropped(self):
        captured = []
        h = _host()
        h._bg = lambda fn, done: captured.append((fn, done))
        p, _ = _pane(host=h, conv_id="c1")
        msgs = self._svc_msgs({"items": [_msg("m", 9)],
                               "has_more": False})
        with mock.patch.object(cc, "chat_service",
                               SimpleNamespace(messages=msgs)):
            p._load_history_page()
        self.assertEqual(len(captured), 1)
        p._load_seq += 1  # a newer load supersedes
        captured[0][1](SimpleNamespace(ok=True, data={
            "items": [_msg("stale", 1)], "has_more": False}))
        self.assertNotIn("stale", p.messages)

    def test_wrong_conversation_response_dropped(self):
        captured = []
        h = _host()
        h._bg = lambda fn, done: captured.append((fn, done))
        p, _ = _pane(host=h, conv_id="c1")
        msgs = self._svc_msgs({"items": [], "has_more": False})
        with mock.patch.object(cc, "chat_service",
                               SimpleNamespace(messages=msgs)):
            p._load_history_page()
        p.conv_id = "c2"
        captured[0][1](SimpleNamespace(ok=True, data={
            "items": [_msg("x", 1)], "has_more": False}))
        self.assertNotIn("x", p.messages)


# ------------------------------------------------------------- actions --

class TestMessageActions(unittest.TestCase):
    def test_action_matrix(self):
        own = _msg("a", 1, sender="me")
        other = _msg("b", 2, sender="them")
        deleted = _msg("c", 3, sender="me", deleted=True)
        system = _msg("d", 4, sender="me", type="system")
        share = _msg("e", 5, sender="me",
                     share_ref={"doc_id": "doc1"})
        self.assertEqual(_message_actions(own, "me"),
                         {"reply": True, "react": True,
                          "edit": True, "delete": True})
        self.assertEqual(_message_actions(other, "me"),
                         {"reply": True, "react": True,
                          "edit": False, "delete": False})
        self.assertFalse(_message_actions(deleted, "me")["edit"])
        self.assertFalse(_message_actions(system, "me")["reply"])
        # share_ref messages keep reply/react but not edit/delete
        acts = _message_actions(share, "me")
        self.assertTrue(acts["reply"])
        self.assertFalse(acts["edit"])

    def test_no_identity_means_readonly(self):
        acts = _message_actions(_msg("a", 1, sender="me"), None)
        self.assertFalse(acts["edit"])


class TestSend(unittest.TestCase):
    def _composer(self, text="hello"):
        class _Box:
            def get(self, *a):
                return text

            def delete(self, *a):
                pass
        return _Box()

    def test_send_passes_reply_id_and_appends_echo(self):
        sent = _msg("new", 9, sender="me", content="hello")
        send = _Svc(SimpleNamespace(ok=True,
                                    data={"message": sent}))
        mark = _Svc()
        p, h = _pane(conv_id="c1", reply_to={"id": "r1"})
        p.msg_input = self._composer()
        with mock.patch.object(cc, "chat_service",
                               SimpleNamespace(send=send,
                                                mark_read=mark)):
            p._send_current()
        a, kw = send.calls[0]
        self.assertEqual(a[0], "c1")
        self.assertEqual(a[1], "hello")
        self.assertEqual(kw.get("reply_to_id"), "r1")
        self.assertTrue(kw.get("client_key"))
        self.assertIn("new", p.messages)
        self.assertIsNone(p.reply_to)
        self.assertTrue(mark.calls)  # mark_read fired

    def test_failed_send_reuses_client_key(self):
        results = [SimpleNamespace(ok=False, message="timeout",
                                   data=None),
                   SimpleNamespace(ok=True,
                                   data={"message": _msg("n", 1)})]
        calls = []

        def send(*a, **kw):
            calls.append(kw.get("client_key"))
            return results.pop(0)

        p, h = _pane(conv_id="c1")
        p.msg_input = self._composer("same text")
        with mock.patch.object(cc, "chat_service",
                               SimpleNamespace(send=send,
                                                mark_read=_Svc())):
            p._send_current()
            p._send_current()  # identical retry -> same key
        self.assertEqual(len(calls), 2)
        self.assertEqual(calls[0], calls[1])

    def test_different_text_gets_new_key(self):
        keys = []

        def send(*a, **kw):
            keys.append(kw.get("client_key"))
            return SimpleNamespace(ok=True,
                                   data={"message": _msg("n", 1)})

        box = self._composer("first")
        p, h = _pane(conv_id="c1")
        p.msg_input = box
        with mock.patch.object(cc, "chat_service",
                               SimpleNamespace(send=send,
                                                mark_read=_Svc())):
            p._send_current()
            box.get = lambda *a: "second"
            p._send_current()
        self.assertNotEqual(keys[0], keys[1])


class TestEditDeleteReact(unittest.TestCase):
    def test_edit_calls_service_and_reloads(self):
        edit = _Svc(SimpleNamespace(ok=True, data={}))
        msgs = _Svc(SimpleNamespace(ok=True, data={
            "items": [_msg("m1", 1, sender="me")],
            "has_more": False}))
        conv = _Svc(SimpleNamespace(ok=True, data={
            "conversation": {"id": "c1", "type": "group"}}))
        p, _ = _pane(conv_id="c1")
        with mock.patch.object(cc, "chat_service",
                               SimpleNamespace(edit=edit, messages=msgs,
                                                conversation=conv,
                                                members=_Svc(),
                                                mark_read=_Svc())), \
                mock.patch("tkinter.simpledialog.askstring",
                           return_value="new text"):
            p._edit_message(_msg("m1", 1, sender="me"))
        self.assertEqual(edit.calls[0][0][:3], ("c1", "m1", "new text"))

    def test_delete_requires_confirmation(self):
        dele = _Svc(SimpleNamespace(ok=True, data={}))
        p, _ = _pane(conv_id="c1")
        with mock.patch.object(cc, "chat_service",
                               SimpleNamespace(delete=dele)), \
                mock.patch("tkinter.messagebox.askyesno",
                           return_value=False):
            p._delete_message(_msg("m1", 1, sender="me"))
        self.assertEqual(dele.calls, [])
        with mock.patch.object(cc, "chat_service",
                               SimpleNamespace(delete=dele)), \
                mock.patch("tkinter.messagebox.askyesno",
                           return_value=True), \
                mock.patch.object(p, "reload_active") as ra:
            p._delete_message(_msg("m1", 1, sender="me"))
        self.assertEqual(dele.calls[0][0][:2], ("c1", "m1"))
        ra.assert_called_once()

    def test_reaction_toggle_remove_flag(self):
        react = _Svc(SimpleNamespace(ok=True, data={}))
        p, _ = _pane(conv_id="c1")
        with mock.patch.object(cc, "chat_service",
                               SimpleNamespace(react=react)), \
                mock.patch.object(p, "reload_active"):
            p._toggle_reaction("m1", "👍", already_mine=True)
            p._toggle_reaction("m2", "❤️", already_mine=False)
        self.assertEqual(react.calls[0][1].get("remove"), True)
        self.assertEqual(react.calls[1][1].get("remove"), False)

    def test_reaction_is_mine(self):
        r = {"emoji": "👍", "count": 2,
             "users": [{"user_id": "me"}, {"user_id": "x"}]}
        self.assertTrue(_reaction_is_mine(r, "me"))
        self.assertFalse(_reaction_is_mine(r, "other"))
        self.assertFalse(_reaction_is_mine(r, None))
        self.assertFalse(_reaction_is_mine({"users": "bad"}, "me"))


# ------------------------------------------------------- typing/presence

class TestTypingPresence(unittest.TestCase):
    def test_typing_event_sets_indicator_no_refresh(self):
        p, _ = _pane(conv_id="c1")
        refresh = p.handle_event({
            "type": "typing", "conversation_id": "c1",
            "user_id": "u9"})
        self.assertFalse(refresh)
        self.assertIn("u9", p.typing_users)
        self.assertGreater(p.typing_users["u9"], time.time())

    def test_typing_other_conversation_ignored(self):
        p, _ = _pane(conv_id="c1")
        p.handle_event({"type": "typing",
                        "conversation_id": "cX", "user_id": "u9"})
        self.assertEqual(p.typing_users, {})

    def test_typing_prune_expired(self):
        now = time.time()
        users = {"old": now - 1, "new": now + 5}
        self.assertEqual(list(cc._typing_prune(users, now)), ["new"])

    def test_typing_send_throttled(self):
        typing = _Svc()
        p, _ = _pane(conv_id="c1")
        p._typing_last_sent = time.time()
        with mock.patch.object(cc, "chat_service",
                               SimpleNamespace(typing=typing)):
            p._on_typing_key()
        self.assertEqual(typing.calls, [])
        p._typing_last_sent = 0
        with mock.patch.object(cc, "chat_service",
                               SimpleNamespace(typing=typing)):
            p._on_typing_key()
        self.assertEqual(typing.calls[0][0], ("c1",))

    def test_presence_event_no_refresh(self):
        p, _ = _pane(conv_id="c1")
        self.assertFalse(p.handle_event(
            {"type": "presence", "conversation_id": "c1"}))

    def test_presence_loaded_for_direct(self):
        presence = _Svc(SimpleNamespace(ok=True, data={
            "presence": {"u1": {"online": True}}}))
        conv = _Svc(SimpleNamespace(ok=True, data={
            "conversation": {"id": "c1", "type": "direct"}}))
        msgs = _Svc(SimpleNamespace(ok=True, data={
            "items": [], "has_more": False}))
        p, _ = _pane()
        with mock.patch.object(cc, "chat_service",
                               SimpleNamespace(conversation=conv,
                                                messages=msgs,
                                                presence=presence,
                                                mark_read=_Svc())):
            p.open_conversation("c1")
        self.assertTrue(presence.calls)
        self.assertEqual(p.presence["u1"]["online"], True)


# ------------------------------------------------------------- SSE ------

class TestEvents(unittest.TestCase):
    def test_message_created_active_appends_and_marks_read(self):
        mark = _Svc()
        p, _ = _pane(conv_id="c1")
        evt_msg = _msg("live", 7, sender="them", content="yo")
        with mock.patch.object(cc, "chat_service",
                               SimpleNamespace(mark_read=mark)):
            refresh = p.handle_event({
                "type": "message.created", "conversation_id": "c1",
                "message": evt_msg})
        self.assertTrue(refresh)
        self.assertIn("live", p.messages)
        self.assertTrue(mark.calls)

    def test_message_created_other_conv_no_append(self):
        p, _ = _pane(conv_id="c1")
        refresh = p.handle_event({
            "type": "message.created", "conversation_id": "cX",
            "message": _msg("live", 7)})
        self.assertTrue(refresh)   # badges must refresh
        self.assertNotIn("live", p.messages)

    def test_duplicate_sse_message_not_stored_twice(self):
        p, _ = _pane(conv_id="c1")
        evt = {"type": "message.created", "conversation_id": "c1",
               "message": _msg("dup", 7)}
        with mock.patch.object(cc, "chat_service",
                               SimpleNamespace(mark_read=_Svc())):
            p.handle_event(evt)
            p.handle_event(evt)
        self.assertEqual(p.message_order.count("dup"), 1)

    def test_edited_triggers_reload(self):
        msgs = _Svc(SimpleNamespace(ok=True, data={
            "items": [_msg("m1", 1)], "has_more": False}))
        p, _ = _pane(conv_id="c1")
        with mock.patch.object(cc, "chat_service",
                               SimpleNamespace(messages=msgs,
                                                mark_read=_Svc())):
            p.handle_event({"type": "message.edited",
                            "conversation_id": "c1"})
        self.assertTrue(msgs.calls)

    def test_member_updated_reopens_conversation(self):
        conv = _Svc(SimpleNamespace(ok=True, data={
            "conversation": {"id": "c1", "type": "group"}}))
        msgs = _Svc(SimpleNamespace(ok=True, data={
            "items": [], "has_more": False}))
        p, _ = _pane(conv_id="c1")
        with mock.patch.object(cc, "chat_service",
                               SimpleNamespace(conversation=conv,
                                                messages=msgs,
                                                mark_read=_Svc(),
                                                members=_Svc())):
            p.handle_event({"type": "member.updated",
                            "conversation_id": "c1"})
        self.assertTrue(conv.calls)


# -------------------------------------------------------- group/admin ---

class TestMemberPermissions(unittest.TestCase):
    def test_owner_can_everything(self):
        perms = _member_permissions(
            "owner", {"user_id": "u2", "role": "admin"}, "me")
        self.assertEqual(perms, {"remove": True, "promote": False,
                                 "demote": True})

    def test_admin_cannot_touch_admin_or_owner(self):
        admin_target = {"user_id": "u2", "role": "admin"}
        member_target = {"user_id": "u3", "role": "member"}
        self.assertFalse(
            _member_permissions("admin", admin_target, "me")["remove"])
        self.assertTrue(
            _member_permissions("admin", member_target, "me")["remove"])
        self.assertFalse(
            _member_permissions("admin", member_target, "me")["promote"])

    def test_member_role_cannot_moderate(self):
        perms = _member_permissions(
            "member", {"user_id": "u2", "role": "member"}, "me")
        self.assertFalse(any(perms.values()))

    def test_self_and_owner_untouchable(self):
        self.assertFalse(_member_permissions(
            "owner", {"user_id": "me", "role": "member"},
            "me")["remove"])
        self.assertFalse(_member_permissions(
            "admin", {"user_id": "boss", "role": "owner"},
            "me")["remove"])

    def test_parse_member_refs(self):
        self.assertEqual(_parse_member_refs("a, b ;c,, "),
                         ["a", "b", "c"])
        self.assertEqual(_parse_member_refs(""), [])


class TestGroupOps(unittest.TestCase):
    def test_add_member_calls_service_and_reloads(self):
        add = _Svc(SimpleNamespace(ok=True, data={}))
        conv = _Svc(SimpleNamespace(ok=True, data={
            "conversation": {"id": "c1", "type": "group"}}))
        msgs = _Svc(SimpleNamespace(ok=True, data={
            "items": [], "has_more": False}))
        p, _ = _pane(conv_id="c1")
        with mock.patch.object(cc, "chat_service",
                               SimpleNamespace(member_add=add,
                                                conversation=conv,
                                                messages=msgs,
                                                members=_Svc(),
                                                mark_read=_Svc())), \
                mock.patch("tkinter.simpledialog.askstring",
                           return_value="newbie"):
            p._add_member_dialog()
        self.assertEqual(add.calls[0][0], ("c1", "newbie"))

    def test_leave_clears_active_conversation(self):
        leave = _Svc(SimpleNamespace(ok=True, data={}))
        p, h = _pane(conv_id="c1")
        p.messages["m"] = _msg("m", 1)
        p.message_order.append("m")
        with mock.patch.object(cc, "chat_service",
                               SimpleNamespace(leave=leave)), \
                mock.patch("tkinter.messagebox.askyesno",
                           return_value=True):
            p._leave_group("c1")
        self.assertIsNone(p.conv_id)
        self.assertIsNone(h._active_conv)
        self.assertEqual(p.messages, {})

    def test_leave_declined_does_nothing(self):
        leave = _Svc()
        p, _ = _pane(conv_id="c1")
        with mock.patch.object(cc, "chat_service",
                               SimpleNamespace(leave=leave)), \
                mock.patch("tkinter.messagebox.askyesno",
                           return_value=False):
            p._leave_group("c1")
        self.assertEqual(leave.calls, [])
        self.assertEqual(p.conv_id, "c1")


# ------------------------------------------------- shell integration ---

class TestShellDelegation(unittest.TestCase):
    def _ctrl(self):
        c = object.__new__(cw._Controller)
        c._closed = False
        c._chat_pane = None
        return c

    def test_chat_event_typing_skips_badge_refresh(self):
        c = self._ctrl()
        c._chat_pane = SimpleNamespace(
            handle_event=lambda e: False)
        with mock.patch.object(c, "_refresh_badges") as rb:
            c._on_chat_event({"type": "typing"})
        rb.assert_not_called()

    def test_chat_event_message_refreshes_badges(self):
        c = self._ctrl()
        c._chat_pane = SimpleNamespace(
            handle_event=lambda e: True)
        with mock.patch.object(c, "_refresh_badges") as rb:
            c._on_chat_event({"type": "message.created"})
        rb.assert_called_once()

    def test_chat_event_without_pane_still_refreshes(self):
        c = self._ctrl()
        with mock.patch.object(c, "_refresh_badges") as rb:
            c._on_chat_event({"type": "message.created"})
        rb.assert_called_once()

    def test_open_conv_selects_tab_and_delegates(self):
        c = self._ctrl()
        c.tab = "overview"
        seen = []
        c._select_tab = lambda t: (setattr(c, "tab", t),
                                   seen.append(t))
        pane = SimpleNamespace(
            open_conversation=lambda cid: seen.append(cid))
        c._chat_pane = pane
        c._open_conv("c9")
        self.assertEqual(seen, ["conversations", "c9"])


# ------------------------------------------------------------- i18n -----

class TestLocaleParity(unittest.TestCase):
    def test_connected_keys_en_nl_parity(self):
        en = json.loads((ROOT / "locales" / "en.json")
                        .read_text(encoding="utf-8"))
        nl = json.loads((ROOT / "locales" / "nl.json")
                        .read_text(encoding="utf-8"))
        ce = {k for k in en if k.startswith("connected.")}
        cn = {k for k in nl if k.startswith("connected.")}
        self.assertEqual(ce, cn)
        # every key the 13.1 UI references must exist in both
        needed = {"connected.chat_load_earlier",
                  "connected.chat_reply_to", "connected.act_reply",
                  "connected.act_edit", "connected.act_delete",
                  "connected.chat_edit_title", "connected.chat_typing",
                  "connected.chat_online", "connected.chat_members_count",
                  "connected.chat_info_title", "connected.member_add",
                  "connected.group_rename", "connected.leave_chat",
                  "connected.create_group", "connected.new_group_name"}
        self.assertTrue(needed <= ce)
        self.assertTrue(needed <= cn)


if __name__ == "__main__":
    unittest.main()
