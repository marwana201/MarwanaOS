"""Tests for ui.auth_gate — centralized sign-in navigation (offline-safe).

Covers return-destination validation, pending-return consumption and
the App Registry ``requires_authentication`` metadata. No Tkinter
widgets are created — ``install_gate``/``login_card`` are UI-only.
"""

from pathlib import Path
import sys
import unittest
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from ui import auth_gate
from core.connected.auth import AccountAuthService


class _FakeDefinition:
    def __init__(self, name, requires_auth=False):
        self.name = name
        self.requires_authentication = requires_auth


class _FakeRegistry:
    def __init__(self, defs):
        self._defs = {d.name: d for d in defs}
        self.launched = []

    def by_name(self, name, include_hidden=False):
        return self._defs.get(name)

    def launch(self, definition):
        self.launched.append(definition.name)


class _FakeApp:
    def __init__(self, defs):
        self.registry = _FakeRegistry(defs)


def _app():
    return _FakeApp([
        _FakeDefinition("Chat", requires_auth=True),
        _FakeDefinition("Workspaces", requires_auth=True),
        _FakeDefinition("Notes"),           # local app — no auth
        _FakeDefinition("My Account"),
    ])


class ValidateReturnAppTests(unittest.TestCase):
    def setUp(self):
        self.app = _app()

    def test_registered_app_accepted(self):
        self.assertEqual(auth_gate.validate_return_app(self.app, "Chat"),
                         "Chat")

    def test_hidden_app_accepted(self):
        app = _FakeApp([_FakeDefinition("AHK Center")])
        self.assertEqual(
            auth_gate.validate_return_app(app, "AHK Center"), "AHK Center")

    def test_unknown_name_rejected(self):
        self.assertIsNone(
            auth_gate.validate_return_app(self.app, "Evil App"))

    def test_external_url_rejected(self):
        for bad in ("https://evil.example.com",
                    "http://localhost:8080/admin",
                    "//evil.example.com",
                    "/w", "C:\\Windows", "chat;rm -rf",
                    "", "   ", None, 42, ["Chat"]):
            self.assertIsNone(
                auth_gate.validate_return_app(self.app, bad), bad)

    def test_missing_registry_rejected(self):
        self.assertIsNone(auth_gate.validate_return_app(object(), "Chat"))
        self.assertIsNone(auth_gate.validate_return_app(None, "Chat"))


class RequiresAuthTests(unittest.TestCase):
    def test_flag_read_from_definition(self):
        app = _app()
        self.assertTrue(auth_gate.app_requires_auth(app, "Chat"))
        self.assertTrue(auth_gate.app_requires_auth(app, "Workspaces"))
        self.assertFalse(auth_gate.app_requires_auth(app, "Notes"))
        self.assertFalse(auth_gate.app_requires_auth(app, "Nope"))
        self.assertFalse(auth_gate.app_requires_auth(app, None))


class PendingReturnTests(unittest.TestCase):
    def setUp(self):
        auth_gate.set_pending(None, None, app=None)  # reset

    def tearDown(self):
        auth_gate.set_pending(None, None, app=None)

    def test_consume_launches_valid_app_and_runs_callback(self):
        app = _app()
        calls = []
        auth_gate.set_pending("Workspaces",
                              on_success=lambda: calls.append("cb"),
                              app=app)
        handled = auth_gate.consume_pending(app)
        self.assertTrue(handled)
        self.assertEqual(calls, ["cb"])
        self.assertEqual(app.registry.launched, ["Workspaces"])

    def test_consume_rejects_invalid_target(self):
        app = _app()
        auth_gate.set_pending("https://evil.example.com", app=app)
        handled = auth_gate.consume_pending(app)
        self.assertFalse(handled)
        self.assertEqual(app.registry.launched, [])

    def test_pending_cleared_after_consume(self):
        app = _app()
        auth_gate.set_pending("Chat", app=app)
        auth_gate.consume_pending(app)
        # Second consume finds nothing.
        self.assertFalse(auth_gate.consume_pending(app))
        self.assertEqual(app.registry.launched, ["Chat"])

    def test_callback_only_still_handled(self):
        calls = []
        auth_gate.set_pending(None, on_success=lambda: calls.append(1))
        self.assertTrue(auth_gate.consume_pending())
        self.assertEqual(calls, [1])

    def test_alive_window_skips_relaunch(self):
        # Originating window still open → it refreshes via the auth
        # listener, so consume_pending must not open a duplicate.
        app = _app()
        auth_gate.set_pending("Chat", app=app, alive=lambda: True)
        handled = auth_gate.consume_pending(app)
        self.assertTrue(handled)
        self.assertEqual(app.registry.launched, [])

    def test_dead_window_relaunches(self):
        app = _app()
        auth_gate.set_pending("Chat", app=app, alive=lambda: False)
        handled = auth_gate.consume_pending(app)
        self.assertTrue(handled)
        self.assertEqual(app.registry.launched, ["Chat"])

    def test_alive_error_treated_as_dead(self):
        app = _app()

        def _boom():
            raise RuntimeError("window gone")

        auth_gate.set_pending("Chat", app=app, alive=_boom)
        handled = auth_gate.consume_pending(app)
        self.assertTrue(handled)
        self.assertEqual(app.registry.launched, ["Chat"])


class AuthListenerTests(unittest.TestCase):
    """AccountAuthService listener plumbing (no network)."""

    def _service(self, signed_in):
        sessions = mock.Mock()
        session = mock.Mock()
        session.is_authenticated = signed_in
        sessions.get.return_value = session
        svc = AccountAuthService(client=mock.Mock(), sessions=sessions,
                                 status=mock.Mock())
        return svc

    def test_listener_notified_on_accept(self):
        svc = self._service(False)
        seen = []
        svc.add_listener(lambda s: seen.append(s))
        svc._notify()
        self.assertEqual(seen, [False])
        svc.remove_listener(seen and (lambda s: None) or None)

    def test_listener_receives_signed_in_state(self):
        svc = self._service(True)
        seen = []
        cb = lambda s: seen.append(s)
        svc.add_listener(cb)
        svc.add_listener(cb)          # dedup
        svc._notify()
        self.assertEqual(seen, [True])
        svc.remove_listener(cb)
        svc._notify()
        self.assertEqual(seen, [True])

    def test_listener_errors_isolated(self):
        svc = self._service(True)
        seen = []
        svc.add_listener(lambda s: 1 / 0)
        svc.add_listener(lambda s: seen.append(s))
        svc._notify()
        self.assertEqual(seen, [True])


if __name__ == "__main__":
    unittest.main()
