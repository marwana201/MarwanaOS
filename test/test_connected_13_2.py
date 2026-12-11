"""WP-Connected-13.2 — Teams as workspace home.

UI layer exercised through fake hosts/services; no real Tk widgets,
no network. TeamsPane.__init__ touches no Tk and ``host._bg`` runs
synchronously in tests. Widget-building methods are not invoked —
the suite covers selection/data flow, role gating, service calls and
navigation delegation.
"""

import sys
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from ui import connected_teams as ct  # noqa: E402


def _res(ok=True, data=None, message="", code=""):
    return SimpleNamespace(ok=ok, data=data, message=message,
                           code=code, offline=False)


class _Svc:
    """Callable facade fake: fn(*a, **kw) -> result; records calls."""

    def __init__(self, result=None):
        self.result = result if result is not None else _res()
        self.calls = []

    def __call__(self, *a, **kw):
        self.calls.append((a, kw))
        return self.result


def _ws_service(**over):
    """workspace_service fake keyed by method name."""
    base = {name: _Svc() for name in (
        "list", "get", "members", "invitations", "projects",
        "resources", "activity", "create", "update", "leave",
        "invite", "invite_revoke", "project_create", "resource_link",
        "chat_link")}
    for k, v in over.items():
        base[k] = v if callable(v) else _Svc(v)
    return SimpleNamespace(**base)


def _host(**over):
    statuses = []
    h = SimpleNamespace(
        _closed=False,
        window=SimpleNamespace(after=lambda *a, **k: None,
                               winfo_exists=lambda: True),
        content=None,
        _workspaces=[],
        _docs=[],
        _statuses=statuses,
        _opened_docs=[],
        _opened_ws_chats=[],
        _selected_tabs=[],
        _refreshed=0,
    )
    h._set_status = lambda t: statuses.append(t)
    h._err = lambda res, fb: (getattr(res, "message", "") or fb) \
        if res is not None and not getattr(res, "ok", True) else ""
    h._bg = lambda fn, done: done(fn())
    h._open_shared_doc = lambda ref: h._opened_docs.append(ref)
    h._open_ws_chat = lambda ws: h._opened_ws_chats.append(ws)
    h._select_tab = lambda t: h._selected_tabs.append(t)
    h._refresh_workspaces = lambda: setattr(
        h, "_refreshed", h._refreshed + 1)
    for k, v in over.items():
        setattr(h, k, v)
    return h


def _pane(host=None, svc=None, **attrs):
    h = host or _host()
    fake = svc or _ws_service()
    p = ct.TeamsPane(h)
    for k, v in attrs.items():
        setattr(p, k, v)
    return p, h, fake


def _workspace(wid="w1", role="member", **kw):
    w = {"id": wid, "name": "Wiskunde A", "slug": "wiskunde-a",
         "status": "active", "role": role,
         "description": "Lesjaar 2025-2026",
         "member_count": 3, "project_count": 1,
         "owner": {"display_name": "Mevr. Jansen",
                   "username": "jansen"}}
    w.update(kw)
    return w


# ----------------------------------------------------------- helpers ---

class TestHelpers(unittest.TestCase):
    def test_can_manage_roles(self):
        self.assertTrue(ct._can_manage("owner"))
        self.assertTrue(ct._can_manage("admin"))
        self.assertFalse(ct._can_manage("member"))
        self.assertFalse(ct._can_manage("viewer"))
        self.assertFalse(ct._can_manage(None))

    def test_filter_workspaces_name_and_slug(self):
        ws = [_workspace("a", name="Wiskunde A", slug="wis-a"),
              _workspace("b", name="Natuurkunde", slug="nat-b")]
        self.assertEqual(len(ct._filter_workspaces(ws, "")), 2)
        self.assertEqual([w["id"] for w in
                          ct._filter_workspaces(ws, "wisk")], ["a"])
        self.assertEqual([w["id"] for w in
                          ct._filter_workspaces(ws, "nat-b")], ["b"])
        self.assertEqual(ct._filter_workspaces(ws, "zzz"), [])

    def test_activity_text(self):
        a = {"action": "member_joined", "created_at": "2025-01-01T10:00:00Z",
             "actor": {"display_name": "Piet", "username": "piet"}}
        txt = ct._activity_text(a)
        self.assertIn("Piet", txt)
        self.assertIn("member_joined", txt)
        self.assertIn("10:00", txt)

    def test_member_label(self):
        m = {"user": {"display_name": "Piet", "username": "piet"},
             "role": "admin", "joined_at": "2025-01-02T00:00:00Z"}
        self.assertIn("Piet (@piet)", ct._member_label(m))
        self.assertIn("admin", ct._member_label(m))

    def test_invitation_label(self):
        inv = {"recipient_email": "x@y.z", "role": "member",
               "expires_at": "2025-02-01T00:00:00Z"}
        self.assertIn("x@y.z", ct._invitation_label(inv))
        self.assertIn("member", ct._invitation_label(inv))

    def test_resource_openable_only_documents(self):
        self.assertTrue(ct._resource_openable(
            {"resource_type": "document", "resource_id": "d1"}))
        self.assertFalse(ct._resource_openable(
            {"resource_type": "document", "resource_id": ""}))
        self.assertFalse(ct._resource_openable(
            {"resource_type": "link", "resource_id": "d1"}))
        self.assertFalse(ct._resource_openable({}))

    def test_workspace_stats(self):
        # Locale-agnostic: stat labels come from tr(), so derive the
        # expected keys the same way instead of hardcoding English.
        from core.i18n import tr
        stats = dict(ct._workspace_stats(_workspace()))
        self.assertEqual(stats[tr("ws.stat.members")], 3)
        self.assertEqual(stats[tr("ws.stat.projects")], 1)
        self.assertEqual(stats[tr("ws.stat.owner")], "Mevr. Jansen")


# --------------------------------------------------------- selection ---

class TestSelection(unittest.TestCase):
    def test_select_workspace_loads_detail_and_extras(self):
        ws = _workspace()
        detail = _Svc(_res(data={"id": "w1", "name": "Wiskunde A",
                                  "role": "member"}))
        members = _Svc(_res(data={"items": [{"id": "m1"}]}))
        projects = _Svc(_res(data={"items": [{"id": "p1"}]}))
        resources = _Svc(_res(data={"items": [{"id": "r1"}]}))
        activity = _Svc(_res(data={"items": [{"id": 1}]}))
        svc = _ws_service(get=detail, members=members, projects=projects,
                          resources=resources, activity=activity)
        h = _host(_workspaces=[ws])
        with mock.patch.object(ct, "workspace_service", svc):
            p, h, _ = _pane(h, svc)
            p.select_workspace("w1")
        self.assertEqual(p.current["id"], "w1")
        self.assertEqual(p.members, [{"id": "m1"}])
        self.assertEqual(p.projects, [{"id": "p1"}])
        self.assertEqual(p.resources, [{"id": "r1"}])
        self.assertEqual(p.activity, [{"id": 1}])
        self.assertEqual(detail.calls, [(("w1",), {})])

    def test_select_unknown_workspace_fetches_first(self):
        fetched = _Svc(_res(data={"id": "w9", "name": "Remote",
                                   "role": "viewer"}))
        svc = _ws_service(get=fetched)
        h = _host(_workspaces=[])
        with mock.patch.object(ct, "workspace_service", svc):
            p, h, _ = _pane(h, svc)
            p.select_workspace("w9")
        self.assertEqual(p.current["id"], "w9")
        self.assertEqual(fetched.calls[0][0], ("w9",))

    def test_failed_get_surfaces_error_no_selection(self):
        get = _Svc(_res(ok=False, message="denied", code="forbidden"))
        svc = _ws_service(get=get)
        h = _host(_workspaces=[])
        with mock.patch.object(ct, "workspace_service", svc):
            p, h, _ = _pane(h, svc)
            p._ws_fetched(get(), "w9")
        self.assertIsNone(p.current)
        self.assertTrue(h._statuses)

    def test_stale_load_seq_drops_outdated_detail(self):
        # Deferred _bg: resolve the SECOND selection first, then the
        # first — its callback must be dropped by the seq guard.
        pending = []
        h = _host(_workspaces=[_workspace("w1"),
                               _workspace("w2", name="Tweede")],
                  _bg=lambda fn, done: pending.append((fn, done)))
        svc = _ws_service(
            get=lambda wid: _res(data={"id": wid, "name": wid,
                                       "role": "member"}))
        with mock.patch.object(ct, "workspace_service", svc):
            p, h, _ = _pane(h, svc)
            p.select_workspace("w1")
            p.select_workspace("w2")
            # pending[0] = get(w1), pending[1] = get(w2)
            pending[1][1](pending[1][0]())   # w2 resolves first
            pending[0][1](pending[0][0]())   # stale w1 resolves late
        self.assertEqual(p.current["id"], "w2")

    def test_extras_only_fetch_invitations_for_managers(self):
        inv = _Svc(_res(data={"items": []}))
        svc = _ws_service(invitations=inv)
        h = _host(_workspaces=[_workspace(role="member")])
        with mock.patch.object(ct, "workspace_service", svc):
            p, h, _ = _pane(h, svc)
            p.current = _workspace(role="member")
            p._load_extras("w1")
        self.assertEqual(inv.calls, [])

        svc2 = _ws_service(invitations=inv)
        h2 = _host(_workspaces=[_workspace(role="admin")])
        with mock.patch.object(ct, "workspace_service", svc2):
            p2, h2, _ = _pane(h2, svc2)
            p2.current = _workspace(role="admin")
            p2._load_extras("w1")
        self.assertEqual(len(inv.calls), 1)


# ----------------------------------------------------------- actions --

class TestActions(unittest.TestCase):
    def _selected(self, role="member"):
        svc = _ws_service()
        h = _host(_workspaces=[_workspace(role=role)])
        p, h, fake = _pane(h, svc)
        p.current = _workspace(role=role)
        return p, h, fake

    def test_create_team_calls_service_and_refreshes(self):
        create = _Svc(_res(data={"id": "w-new"}))
        svc = _ws_service(create=create)
        h = _host()
        with mock.patch.object(ct, "workspace_service", svc):
            p, h, _ = _pane(h, svc)
            p._do_create_team("Natuurkunde", "Club")
        self.assertEqual(create.calls[0][0], ("Natuurkunde", "Club"))
        self.assertEqual(h._refreshed, 1)

    def test_invite_passes_email_and_role(self):
        invite = _Svc(_res(data={"invite_url": "https://x/inv"}))
        svc = _ws_service(invite=invite)
        h = _host()
        # avoid the messagebox on success
        with mock.patch.object(ct, "workspace_service", svc), \
                mock.patch.object(ct.messagebox, "showinfo"):
            p, h, _ = _pane(h, svc)
            p.current = _workspace(role="admin")
            p._do_invite("w1", "collega@school.nl", "member")
        args, kw = invite.calls[0]
        self.assertEqual(args, ("w1", "collega@school.nl", "member"))

    def test_revoke_invite(self):
        revoke = _Svc(_res(data={}))
        svc = _ws_service(invite_revoke=revoke)
        h = _host()
        with mock.patch.object(ct, "workspace_service", svc):
            p, h, _ = _pane(h, svc)
            p.current = _workspace()
            p._revoke_invite("inv-1")
        self.assertEqual(revoke.calls[0][0], ("w1", "inv-1"))

    def test_rename_uses_update_contract(self):
        update = _Svc(_res(data={}))
        svc = _ws_service(update=update)
        h = _host()
        with mock.patch.object(ct, "workspace_service", svc):
            p, h, _ = _pane(h, svc)
            p.current = _workspace()
            p._do_rename("w1", "Wiskunde B")
        args, kw = update.calls[0]
        self.assertEqual(args, ("w1",))
        self.assertEqual(kw, {"name": "Wiskunde B"})

    def test_leave_clears_selection_and_refreshes(self):
        leave = _Svc(_res(data={}))
        svc = _ws_service(leave=leave)
        h = _host()
        with mock.patch.object(ct, "workspace_service", svc):
            p, h, _ = _pane(h, svc)
            p.current = _workspace()
            p._do_leave("w1")
        self.assertIsNone(p.current)
        self.assertEqual(h._refreshed, 1)
        self.assertTrue(any("verlaten" in s.lower() or "left" in s.lower()
                            for s in h._statuses))

    def test_leave_failure_keeps_selection(self):
        leave = _Svc(_res(ok=False, message="forbidden"))
        svc = _ws_service(leave=leave)
        h = _host()
        with mock.patch.object(ct, "workspace_service", svc):
            p, h, _ = _pane(h, svc)
            p.current = _workspace()
            p._do_leave("w1")
        self.assertIsNotNone(p.current)
        self.assertTrue(h._statuses)

    def test_project_create(self):
        pc = _Svc(_res(data={}))
        svc = _ws_service(project_create=pc)
        h = _host()
        with mock.patch.object(ct, "workspace_service", svc):
            p, h, _ = _pane(h, svc)
            p.current = _workspace(role="admin")
            p._do_project_create("w1", "Period 1")
        self.assertEqual(pc.calls[0][0], ("w1", "Period 1"))

    def test_resource_link_document_type(self):
        link = _Svc(_res(data={}))
        svc = _ws_service(resource_link=link)
        h = _host()
        with mock.patch.object(ct, "workspace_service", svc):
            p, h, _ = _pane(h, svc)
            p._link_doc("w1", {"id": "doc-9"}, dlg=None)
        args, kw = link.calls[0]
        self.assertEqual(args, ("w1",))
        self.assertEqual(kw["resource_type"], "document")
        self.assertEqual(kw["resource_id"], "doc-9")

    def test_mutation_failure_sets_status(self):
        update = _Svc(_res(ok=False, message="denied"))
        svc = _ws_service(update=update)
        h = _host()
        with mock.patch.object(ct, "workspace_service", svc):
            p, h, _ = _pane(h, svc)
            p.current = _workspace()
            p._do_rename("w1", "X")
        self.assertTrue(h._statuses)


# ----------------------------------------------------------- opening --

class TestOpening(unittest.TestCase):
    def test_open_resource_document_uses_share_path(self):
        p, h, _ = _pane()
        p._open_resource({"resource_type": "document",
                          "resource_id": "doc-1",
                          "display_name": "Toets"})
        self.assertEqual(h._opened_docs, [
            {"doc_id": "doc-1", "title": "Toets",
             "doc_type": "document"}])

    def test_open_resource_non_document_is_noop(self):
        p, h, _ = _pane()
        p._open_resource({"resource_type": "link",
                          "resource_id": "x"})
        self.assertEqual(h._opened_docs, [])

    def test_open_team_chat_delegates_to_shell(self):
        p, h, _ = _pane()
        ws = _workspace()
        p._open_team_chat(ws)
        self.assertEqual(h._opened_ws_chats, [ws])


if __name__ == "__main__":
    unittest.main()
