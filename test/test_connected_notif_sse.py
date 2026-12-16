"""WP-Connected-11A — notification SSE stream + i18n key tests.

All backend interaction is mocked; no network, no production data.
"""

import json
import threading
import time
import unittest
from pathlib import Path

from core.connected.errors import AuthError, OfflineError
from core.connected.notifications import NotificationService


# ------------------------------------------------------------------ fakes

class _Session:
    def __init__(self):
        self.is_authenticated = True
        self.access_token = "fake-access"
        self.refresh_token = "fake-refresh"

    def access_valid(self, skew=30.0):
        return True


class _Sessions:
    def __init__(self):
        self._s = _Session()

    def get(self):
        return self._s

    def clear(self):
        self._s.is_authenticated = False


class _Auth:
    def __init__(self, client=None):
        self._client = client
        self.accepted = []

    def restore_session(self):
        from core.connected.notifications import NotificationResult
        return NotificationResult(True, "ok", "")

    def refresh_session(self, rejected_token=""):
        """Mimic AccountAuthService.refresh_session for the stream loop."""
        from core.connected.auth import AuthOutcome
        if self._client is None:
            return AuthOutcome(False, "no_session", "no client")
        try:
            self._client.refresh("fake-refresh")
        except Exception as err:
            return AuthOutcome(False, "error", str(err))
        return AuthOutcome(True, "ok", "")

    def _accept_tokens(self, tokens):
        self.accepted.append(tokens)


class _Outcome:
    def __init__(self, ok=True):
        self.ok = ok


class _FakeHttp:
    """Scriptable stream_sse; records calls, never touches network."""

    def __init__(self, script):
        # script: list of items; each is dict (yielded), Exception (raised),
        # or "block" (sleep loop until stop).
        self.script = list(script)
        self.calls = []

    def stream_sse(self, path, token=None, timeout=45.0,
                   include_heartbeat=False):
        self.calls.append({"path": path, "token": token,
                           "include_heartbeat": include_heartbeat})
        for item in self.script:
            if item == "block":
                # Simulate an open idle stream: heartbeat every 50 ms.
                while True:
                    yield {"type": "_heartbeat"}
                    time.sleep(0.05)
            elif isinstance(item, Exception):
                raise item
            else:
                yield item
        return


class _FakeClient:
    def __init__(self, script):
        self.http = _FakeHttp(script)
        self.refreshed = []

    def refresh(self, refresh_token):
        self.refreshed.append(refresh_token)
        return {"access_token": "new-access",
                "refresh_token": "new-refresh"}


def _svc(script):
    client = _FakeClient(script)
    return NotificationService(client=client, auth=_Auth(client),
                               sessions=_Sessions()), client


def _wait_for(pred, timeout=5.0):
    deadline = time.time() + timeout
    while time.time() < deadline:
        if pred():
            return True
        time.sleep(0.02)
    return False


# ------------------------------------------------------------------ tests

class TestSubscribeLifecycle(unittest.TestCase):
    def test_subscribe_starts_stream_and_counts(self):
        svc, client = _svc(["block"])
        try:
            tok = svc.subscribe(lambda e: None)
            self.assertTrue(tok)
            self.assertEqual(svc.listener_count(), 1)
            self.assertTrue(_wait_for(
                lambda: client.http.calls and
                client.http.calls[0]["path"] == "/notifications/stream"))
            self.assertTrue(client.http.calls[0]["include_heartbeat"])
            self.assertTrue(_wait_for(svc.realtime_active))
        finally:
            svc.unsubscribe(tok)
            svc.stop_stream()

    def test_unsubscribe_last_stops_stream(self):
        svc, _ = _svc(["block"])
        tok = svc.subscribe()
        svc.unsubscribe(tok)
        self.assertEqual(svc.listener_count(), 0)
        self.assertFalse(svc.realtime_active())

    def test_multiple_listeners_all_receive(self):
        svc, _ = _svc([{"type": "notification",
                        "notification_id": "n1"}, "block"])
        got = []
        t1 = svc.subscribe(lambda e: got.append(("a", e)))
        t2 = svc.subscribe(lambda e: got.append(("b", e)))
        try:
            self.assertTrue(_wait_for(lambda: len(got) >= 2))
            kinds = {k for k, _ in got}
            self.assertEqual(kinds, {"a", "b"})
        finally:
            svc.unsubscribe(t1)
            svc.unsubscribe(t2)
            svc.stop_stream()


class TestEventDispatch(unittest.TestCase):
    def test_notification_event_dispatched_heartbeat_not(self):
        svc, _ = _svc([{"type": "_heartbeat"},
                       {"type": "notification", "notification_id": "x"},
                       "block"])
        got = []
        tok = svc.subscribe(lambda e: got.append(e))
        try:
            self.assertTrue(_wait_for(lambda: len(got) == 1))
            self.assertEqual(got[0]["type"], "notification")
            self.assertTrue(svc.realtime_active())
        finally:
            svc.unsubscribe(tok)
            svc.stop_stream()

    def test_events_after_unsubscribe_not_dispatched(self):
        svc, _ = _svc(["block"])
        got = []
        tok = svc.subscribe(lambda e: got.append(e))
        svc.unsubscribe(tok)
        svc.stop_stream()
        self.assertEqual(got, [])

    def test_gen_invalidation_drops_stale_dispatch(self):
        svc, _ = _svc(["block"])
        got = []
        tok = svc.subscribe(lambda e: got.append(e))
        svc.stop_stream()           # invalidate gen
        svc.start_stream()          # new gen; same listeners remain
        try:
            # stream thread reconnected; heartbeat only, no events
            self.assertTrue(_wait_for(svc.realtime_active))
            self.assertEqual(got, [])
        finally:
            svc.unsubscribe(tok)
            svc.stop_stream()


class TestFailureAndReconnect(unittest.TestCase):
    def test_offline_sets_status_and_realtime_false(self):
        svc, _ = _svc([OfflineError("offline", "down")])
        statuses = []
        tok = svc.subscribe(lambda e: None, statuses.append)
        try:
            self.assertTrue(_wait_for(
                lambda: "offline" in statuses))
            self.assertFalse(svc.realtime_active())
        finally:
            svc.unsubscribe(tok)
            svc.stop_stream()

    def test_auth_error_triggers_refresh(self):
        svc, client = _svc([AuthError("auth", "expired")])
        statuses = []
        tok = svc.subscribe(lambda e: None, statuses.append)
        try:
            self.assertTrue(_wait_for(
                lambda: client.refreshed, timeout=8))
            self.assertTrue(client.refreshed)
        finally:
            svc.unsubscribe(tok)
            svc.stop_stream()

    def test_reconnect_after_eof(self):
        # First script exhausts (EOF) -> reconnecting; fake then blocks.
        svc, client = _svc([{"type": "_heartbeat"}])
        statuses = []
        tok = svc.subscribe(lambda e: None, statuses.append)
        try:
            self.assertTrue(_wait_for(lambda: "reconnecting" in statuses
                                      or "connecting" in statuses))
            # second call blocks -> stream stays alive
            self.assertTrue(_wait_for(
                lambda: len(client.http.calls) >= 2, timeout=10))
        finally:
            svc.unsubscribe(tok)
            svc.stop_stream()


class TestPollingFallbackContract(unittest.TestCase):
    def test_realtime_active_gates_polling(self):
        svc, _ = _svc(["block"])
        tok = svc.subscribe()
        try:
            self.assertFalse(svc.realtime_active())
            self.assertTrue(_wait_for(svc.realtime_active))
        finally:
            svc.unsubscribe(tok)
            svc.stop_stream()

    def test_poll_unread_still_works_without_stream(self):
        svc = NotificationService(
            client=_FakeClient([]), auth=_Auth(), sessions=_Sessions())
        svc._client.notifications_unread_count = (
            lambda t: 7)
        self.assertEqual(svc.poll_unread(), 7)
        self.assertFalse(svc.realtime_active())


class TestI18nConnectedKeys(unittest.TestCase):
    """All connected.* keys must exist in both locale files (WP-10 fix)."""

    ROOT = Path(__file__).resolve().parent.parent

    def _keys(self, lang):
        data = json.loads(
            (self.ROOT / "locales" / f"{lang}.json")
            .read_text(encoding="utf-8"))
        return {k for k in data if k.startswith("connected.")}

    def test_en_nl_parity_and_count(self):
        en, nl = self._keys("en"), self._keys("nl")
        self.assertGreaterEqual(len(en), 81)
        self.assertEqual(en, nl)

    def test_all_used_keys_defined(self):
        import re
        used = set()
        for name in ("connected_window.py", "connected_chat.py",
                     "connected_common.py", "connected_teams.py"):
            src = (self.ROOT / "ui" / name) \
                .read_text(encoding="utf-8")
            used |= set(re.findall(
                r'(?:tr|T)\("(connected\.[^"]+)"', src))
        en = json.loads((self.ROOT / "locales" / "en.json")
                        .read_text(encoding="utf-8"))
        missing = {k for k in used
                   if k not in en or not en[k]}
        self.assertEqual(missing, set())


if __name__ == "__main__":
    unittest.main()
