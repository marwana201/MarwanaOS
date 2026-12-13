"""WP-U-1a — generic activate_app contract tests.

All windows, registries and auth state are faked; no Tk, no network.
"""

import unittest
from unittest import mock

from core import app_navigation as an
from core.connected import navigation as nav


# ----------------------------------------------------------------- fakes

class _FakeWindow:
    def __init__(self, app_id=None, controller=None):
        self._app_id = app_id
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


class _FakeDefinition:
    def __init__(self, name, requires_auth=False):
        self.name = name
        self.requires_authentication = requires_auth


class _FakeRegistry:
    def __init__(self, apps):
        self._apps = {a.name: a for a in apps}
        self.launched = []

    def by_name(self, name, include_hidden=False):
        return self._apps.get(name)

    def launch(self, definition, **nav_kwargs):
        self.launched.append((definition.name, nav_kwargs))
        win = _FakeWindow(app_id=definition.name)
        return win


class _FakeApp:
    def __init__(self, apps=()):
        self.registry = _FakeRegistry(list(apps))


_CONNECTED = _FakeDefinition("Connected", requires_auth=True)
_CHAT = _FakeDefinition("Chat", requires_auth=True)
_NOTES = _FakeDefinition("Notes")


def _app():
    return _FakeApp([_CONNECTED, _CHAT, _NOTES])


class _CleanWindows(unittest.TestCase):
    def setUp(self):
        from core import window_manager
        self._wm = window_manager
        self._saved = dict(window_manager.OPEN_WINDOWS)
        window_manager.OPEN_WINDOWS.clear()

    def tearDown(self):
        self._wm.OPEN_WINDOWS.clear()
        self._wm.OPEN_WINDOWS.update(self._saved)


# ------------------------------------------------------------- contract

class TestActivationBasics(_CleanWindows):
    def test_unknown_app_returns_none(self):
        self.assertIsNone(an.activate_app(_app(), "No Such App"))

    def test_invalid_app_id_rejected(self):
        for bad in ["", "  ", "x" * 100, None, 42]:
            self.assertIsNone(an.activate_app(_app(), bad), bad)

    def test_registered_app_launches_untargeted(self):
        app = _app()
        win = an.activate_app(app, "Notes")
        self.assertIsNotNone(win)
        self.assertEqual(app.registry.launched,
                         [("Notes", {})])
        self.assertEqual(win._app_id, "Notes")

    def test_hidden_app_id_shape_allowed_but_unregistered_fails(self):
        # "MarwanaCraft" is hidden; shape-valid but not in fake registry.
        self.assertIsNone(an.activate_app(_app(), "MarwanaCraft"))


class TestWindowReuse(_CleanWindows):
    def test_reuses_app_id_tagged_window(self):
        app = _app()
        win = _FakeWindow(app_id="Notes")
        self._wm.OPEN_WINDOWS[win] = {"title": "NOTES"}
        out = an.activate_app(app, "Notes")
        self.assertIs(out, win)
        self.assertTrue(win.lifted and win.focused)
        self.assertEqual(app.registry.launched, [])

    def test_window_key_fallback_for_untagged_window(self):
        app = _app()
        win = _FakeWindow()  # no _app_id — opened outside registry
        self._wm.OPEN_WINDOWS[win] = {"title": "CHAT"}
        out = an.activate_app(app, "Chat")
        self.assertIs(out, win)
        self.assertTrue(win.lifted)

    def test_dead_window_not_reused(self):
        app = _app()
        win = _FakeWindow(app_id="Notes")
        win._alive = False
        self._wm.OPEN_WINDOWS[win] = {"title": "NOTES"}
        out = an.activate_app(app, "Notes")
        self.assertIsNot(out, win)
        self.assertEqual(app.registry.launched[0][0], "Notes")

    def test_multi_instance_route_launches_per_target(self):
        """WP-U-2 refinement: ``multi_instance`` skips reuse for TARGETED
        activation (each deep link opens its payload) while an untargeted
        activate still reuses the running window."""
        previous = an._ROUTES.get("Notes")
        an.register_route(an.AppRoute(app_id="Notes",
                                     multi_instance=True))
        try:
            app = _app()
            win = _FakeWindow(app_id="Notes")
            self._wm.OPEN_WINDOWS[win] = {"title": "NOTES"}
            # Untargeted -> reuse.
            out = an.activate_app(app, "Notes")
            self.assertIs(out, win)
            self.assertEqual(len(app.registry.launched), 0)
            # Targeted -> fresh launch carrying the payload.
            out = an.activate_app(app, "Notes", kind="note",
                                  target_id="n1")
            self.assertIsNot(out, win)
            self.assertEqual(len(app.registry.launched), 1)
        finally:
            if previous is None:
                an._ROUTES.pop("Notes", None)
            else:
                an._ROUTES["Notes"] = previous


class TestConnectedAdapter(_CleanWindows):
    def test_reuse_navigates_with_destination_object(self):
        app = _app()
        ctrl = _FakeController()
        win = _FakeWindow(controller=ctrl)
        self._wm.OPEN_WINDOWS[win] = {"title": "CONNECTED"}
        dest = nav.Destination("conversation", "c9")
        out = an.activate_app(app, "Connected", destination=dest)
        self.assertIs(out, win)
        self.assertEqual(ctrl.navigated, [dest])

    def test_generic_kind_target_builds_destination(self):
        app = _app()
        ctrl = _FakeController()
        win = _FakeWindow(controller=ctrl)
        self._wm.OPEN_WINDOWS[win] = {"title": "CONNECTED"}
        an.activate_app(app, "Connected", kind="workspace",
                        target_id="w1")
        self.assertEqual(ctrl.navigated[0].kind, "workspace")
        self.assertEqual(ctrl.navigated[0].id, "w1")

    def test_invalid_connected_target_does_not_navigate(self):
        """Hints never bypass validation: bad kind -> no _navigate_to."""
        app = _app()
        ctrl = _FakeController()
        win = _FakeWindow(controller=ctrl)
        self._wm.OPEN_WINDOWS[win] = {"title": "CONNECTED"}
        an.activate_app(app, "Connected", kind="admin",
                        target_id="x")
        # "admin" fails the shape check too -> untargeted activation.
        self.assertEqual(ctrl.navigated, [])
        self.assertTrue(win.lifted)

    def test_connected_launch_kwargs_pass_navigate_to(self):
        app = _app()
        dest = nav.Destination("document", "d1")
        with mock.patch.object(an, "_signed_in", return_value=True):
            an.activate_app(app, "Connected", destination=dest)
        name, kwargs = app.registry.launched[0]
        self.assertEqual(name, "Connected")
        self.assertIs(kwargs["navigate_to"], dest)

    def test_activate_connected_delegates(self):
        app = _app()
        dest = nav.Destination("notification", "n1")
        with mock.patch.object(an, "_signed_in", return_value=True):
            win = nav.activate_connected(app, dest)
        self.assertIsNotNone(win)
        name, kwargs = app.registry.launched[0]
        self.assertEqual(name, "Connected")
        self.assertIs(kwargs["navigate_to"], dest)


class TestAuthPending(_CleanWindows):
    def test_targeted_gated_app_routes_through_login(self):
        app = _app()
        with mock.patch.object(an, "_signed_in", return_value=False), \
             mock.patch("ui.auth_gate.request_login",
                        return_value="loginwin") as req:
            out = an.activate_app(app, "Connected",
                                  kind="conversation",
                                  target_id="c1")
        self.assertEqual(out, "loginwin")
        req.assert_called_once()
        self.assertIsNone(req.call_args.kwargs["return_app"])
        # No window launched yet — activation is deferred.
        self.assertEqual(app.registry.launched, [])

    def test_pending_resume_replays_full_activation(self):
        app = _app()
        captured = {}

        def fake_login(a, return_app=None, on_success=None, **kw):
            captured["cb"] = on_success
            return "loginwin"

        with mock.patch.object(an, "_signed_in", return_value=False), \
             mock.patch("ui.auth_gate.request_login",
                        side_effect=fake_login):
            an.activate_app(app, "Connected", kind="conversation",
                            target_id="c1")
        # Simulate successful sign-in -> consume_pending runs callback.
        with mock.patch.object(an, "_signed_in", return_value=True):
            captured["cb"]()
        name, kwargs = app.registry.launched[0]
        self.assertEqual(name, "Connected")
        self.assertEqual(kwargs["navigate_to"].kind, "conversation")
        self.assertEqual(kwargs["navigate_to"].id, "c1")

    def test_untargeted_gated_app_launches_normally(self):
        """No deep link -> the app's own gate handles sign-in (today's
        behavior preserved)."""
        app = _app()
        with mock.patch.object(an, "_signed_in", return_value=False):
            win = an.activate_app(app, "Connected")
        self.assertIsNotNone(win)
        self.assertEqual(app.registry.launched[0][0], "Connected")

    def test_signed_in_targeted_app_launches_directly(self):
        app = _app()
        with mock.patch.object(an, "_signed_in", return_value=True):
            win = an.activate_app(app, "Connected",
                                  kind="workspace", target_id="w2")
        self.assertIsNotNone(win)
        _, kwargs = app.registry.launched[0]
        self.assertEqual(kwargs["navigate_to"].id, "w2")


class TestFallbackAndValidation(_CleanWindows):
    def test_malformed_kind_target_degrades_to_untargeted(self):
        app = _app()
        with mock.patch.object(an, "_signed_in", return_value=True):
            win = an.activate_app(app, "Notes", kind="BAD KIND!",
                                  target_id="x")
        self.assertIsNotNone(win)
        self.assertEqual(app.registry.launched, [("Notes", {})])

    def test_target_without_kind_is_untargeted(self):
        app = _app()
        with mock.patch.object(an, "_signed_in", return_value=True):
            an.activate_app(app, "Connected", target_id="c1")
        _, kwargs = app.registry.launched[0]
        self.assertNotIn("navigate_to", kwargs)

    def test_registry_launch_exception_returns_none(self):
        app = _app()
        app.registry.launch = mock.Mock(side_effect=RuntimeError("x"))
        self.assertIsNone(an.activate_app(app, "Notes"))

    def test_no_registry_unknown_app_returns_none(self):
        class _Bare:
            pass
        self.assertIsNone(an.activate_app(_Bare(), "Notes"))

    def test_connected_direct_fallback_without_registry(self):
        """Headless path: Connected opens via its open_* directly."""
        class _Bare:
            pass
        with mock.patch(
                "ui.connected_window.open_connected_window",
                return_value="win") as opener:
            out = an.activate_app(_Bare(), "Connected",
                                  destination=nav.Destination(
                                      "workspace", "w3"))
        self.assertEqual(out, "win")
        self.assertIs(opener.call_args.kwargs["navigate_to"].id, "w3")


if __name__ == "__main__":
    unittest.main()
