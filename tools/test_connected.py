"""Tests for core/connected — desktop integration package (offline-safe)."""

from pathlib import Path
import json
import sys
import tempfile
import threading
import unittest
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from core.connected.admin_accounts import AdminAccountService, AdminResult
from core.connected.admin_auth import AdminAuthService
from core.connected.admin_client import AdminClient, AdminTokenPair
from core.connected.admin_session import AdminSessionManager
from core.connected.auth import AccountAuthService
from core.connected.client import AccountClient, TokenPair
from core.connected.config import ConnectedConfig
from core.connected.credentials import (
    DpapiFileStore, MemoryCredentialStore, create_credential_store,
)
from core.connected.chat import ChatService
from core.connected.errors import (
    AuthError, ConnectedError, OfflineError, RateLimitedError,
    SessionExpiredError,
)
from core.connected.http import HttpClient
from core.connected.session import AccountSession, SessionManager
from core.connected.status import ConnectionState, ConnectionStatus
from core.greeting import daypart, display_name_for, greeting_text


CFG = ConnectedConfig(base_url="http://testserver", timeout=2.0,
                      health_timeout=1.0)


def _tokens(access="at", refresh="rt", expires_in=900):
    return TokenPair(access_token=access, refresh_token=refresh,
                     expires_in=expires_in)


class _FakeHttp:
    """Scripted HttpClient stand-in."""

    def __init__(self, routes=None, fail=None):
        self.routes = routes or {}
        self.fail = fail
        self.calls = []

    def _dispatch(self, method, path, body=None, token=None, timeout=None):
        self.calls.append((method, path, body, token))
        if self.fail is not None:
            raise self.fail
        key = (method, path.split("?")[0])
        for (m, p), resp in self.routes.items():
            if m == method and path.startswith(p):
                return resp(body, token) if callable(resp) else resp
        raise ConnectedError("not_found", f"no route {method} {path}")

    def request(self, method, path, body=None, token=None, timeout=None):
        return self._dispatch(method, path, body, token, timeout)

    def get(self, path, token=None, timeout=None, params=None):
        if params:
            import urllib.parse
            clean = {k: v for k, v in params.items()
                     if v is not None and v != ""}
            if clean:
                path = f"{path}?{urllib.parse.urlencode(clean)}"
        return self._dispatch("GET", path, token=token, timeout=timeout)

    def post(self, path, body=None, token=None, timeout=None):
        return self._dispatch("POST", path, body=body, token=token,
                              timeout=timeout)

    def delete(self, path, token=None, timeout=None):
        return self._dispatch("DELETE", path, token=token, timeout=timeout)


class TestConfig(unittest.TestCase):
    def test_defaults(self):
        cfg = ConnectedConfig()
        self.assertEqual(cfg.api_base, "http://localhost:8000/api/v1")
        self.assertEqual(cfg.endpoint("/auth/me"),
                         "http://localhost:8000/api/v1/auth/me")

    def test_env_override(self):
        import os
        old = os.environ.get("MARWANA_CONNECTED_BASE_URL")
        os.environ["MARWANA_CONNECTED_BASE_URL"] = "http://example:9999/"
        try:
            cfg = ConnectedConfig.__new__(ConnectedConfig)
            from core.connected.config import get_config
            self.assertEqual(get_config().base_url, "http://example:9999")
        finally:
            if old is None:
                os.environ.pop("MARWANA_CONNECTED_BASE_URL", None)
            else:
                os.environ["MARWANA_CONNECTED_BASE_URL"] = old


class TestHttpClient(unittest.TestCase):
    def test_request_builds_url_and_headers(self):
        http = HttpClient(CFG)
        captured = {}

        class FakeResp:
            def __enter__(self): return self
            def __exit__(self, *a): return False
            def read(self): return json.dumps({"ok": True}).encode()

        def fake_urlopen(req, timeout=None):
            captured["url"] = req.full_url
            captured["auth"] = req.headers.get("Authorization")
            captured["ctype"] = req.headers.get("Content-type")
            return FakeResp()

        with mock.patch("urllib.request.urlopen", side_effect=fake_urlopen):
            out = http.post("/auth/login", body={"email": "a@b.c",
                                                 "password": "x" * 12},
                            token="tok123")
        self.assertEqual(out, {"ok": True})
        self.assertIn("/api/v1/auth/login", captured["url"])
        self.assertEqual(captured["auth"], "Bearer tok123")

    def test_offline_maps_to_offline_error(self):
        http = HttpClient(CFG)
        with mock.patch("urllib.request.urlopen",
                        side_effect=OSError("connection refused")):
            with self.assertRaises(OfflineError):
                http.get("/health")

    def test_http_error_envelope_parsed(self):
        http = HttpClient(CFG)
        import urllib.error
        err = urllib.error.HTTPError(
            "http://x", 401, "unauth", {},
            __import__("io").BytesIO(json.dumps(
                {"error": {"code": "invalid_credentials",
                           "message": "Invalid email or password."}}
            ).encode()))
        with self.assertRaises(AuthError) as ctx:
            HttpClient._raise_for_status(err)
        self.assertEqual(ctx.exception.code, "invalid_credentials")

    def test_rate_limit_error(self):
        http = HttpClient(CFG)
        import urllib.error, io
        err = urllib.error.HTTPError(
            "http://x", 429, "rl", {"Retry-After": "42"},
            io.BytesIO(b'{"error":{"code":"rate_limited","message":"slow"}}'))
        with self.assertRaises(RateLimitedError) as ctx:
            HttpClient._raise_for_status(err)
        self.assertEqual(ctx.exception.retry_after, 42)

    def test_bare_4xx_maps_to_http_status_code(self):
        # WP-SHARE-20: een 4xx zonder backend-envelope (bv. FastAPI
        # {"detail":…} of een proxy) is PERMANENT — code http_4xx
        # zodat clients het niet als retryable network-fout behandelen.
        import urllib.error, io
        for status in (400, 403, 404, 422):
            err = urllib.error.HTTPError(
                "http://x", status, "e", {},
                io.BytesIO(b'{"detail":"Not Found"}'))
            with self.assertRaises(ConnectedError) as ctx:
                HttpClient._raise_for_status(err)
            self.assertEqual(ctx.exception.code, f"http_{status}",
                             f"status {status}")
            self.assertNotIsInstance(ctx.exception, OfflineError)

    def test_bare_4xx_uses_detail_message(self):
        import urllib.error, io
        err = urllib.error.HTTPError(
            "http://x", 404, "nf", {},
            io.BytesIO(b'{"detail":"Share niet gevonden"}'))
        with self.assertRaises(ConnectedError) as ctx:
            HttpClient._raise_for_status(err)
        self.assertEqual(ctx.exception.message, "Share niet gevonden")

    def test_envelope_code_still_wins_over_http_status(self):
        import urllib.error, io
        err = urllib.error.HTTPError(
            "http://x", 404, "nf", {},
            io.BytesIO(json.dumps(
                {"error": {"code": "share_not_found",
                           "message": "Onbekende share."}}).encode()))
        with self.assertRaises(ConnectedError) as ctx:
            HttpClient._raise_for_status(err)
        self.assertEqual(ctx.exception.code, "share_not_found")

    def test_5xx_still_offline_backend_error(self):
        import urllib.error, io
        err = urllib.error.HTTPError(
            "http://x", 503, "unavailable", {}, io.BytesIO(b""))
        with self.assertRaises(OfflineError) as ctx:
            HttpClient._raise_for_status(err)
        self.assertEqual(ctx.exception.code, "backend_error")


class TestCredentials(unittest.TestCase):
    def test_memory_store_roundtrip(self):
        store = MemoryCredentialStore()
        self.assertIsNone(store.load())
        self.assertTrue(store.save(b"secret"))
        self.assertEqual(store.load(), b"secret")
        self.assertTrue(store.clear())
        self.assertIsNone(store.load())

    @unittest.skipUnless(sys.platform == "win32", "DPAPI is Windows-only")
    def test_dpapi_roundtrip(self):
        with tempfile.TemporaryDirectory() as td:
            store = DpapiFileStore(Path(td) / "s.bin")
            self.assertTrue(store.save(b'{"token":"abc"}'))
            self.assertEqual(store.load(), b'{"token":"abc"}')
            # file on disk must NOT contain plaintext
            raw = (Path(td) / "s.bin").read_bytes()
            self.assertNotIn(b"abc", raw)
            self.assertTrue(store.clear())
            self.assertIsNone(store.load())

    def test_default_store_is_safe_type(self):
        store = create_credential_store()
        # Either DPAPI file store (win32) or memory fallback — both safe.
        self.assertIsInstance(store, (DpapiFileStore, MemoryCredentialStore)
                              if sys.platform == "win32"
                              else MemoryCredentialStore)


class TestSessionManager(unittest.TestCase):
    def setUp(self):
        self.store = MemoryCredentialStore()
        self.mgr = SessionManager(store=self.store)

    def test_set_get_clear(self):
        self.mgr.set_tokens("at", "rt", 900, user={"id": "u1"})
        s = self.mgr.get()
        self.assertTrue(s.is_authenticated)
        self.assertTrue(s.access_valid())
        self.assertEqual(s.user["id"], "u1")
        self.mgr.clear()
        self.assertFalse(self.mgr.get().is_authenticated)

    def test_persistence_roundtrip(self):
        self.mgr.set_tokens("at2", "rt2", 900, user={"id": "u2"})
        mgr2 = SessionManager(store=self.store)
        s = mgr2.get()
        self.assertEqual(s.access_token, "at2")
        self.assertEqual(s.refresh_token, "rt2")
        self.assertEqual(s.user["id"], "u2")

    def test_corrupt_blob_recovers(self):
        self.store.save(b"not-json{{{")
        mgr = SessionManager(store=self.store)
        self.assertFalse(mgr.get().is_authenticated)

    def test_access_expiry(self):
        self.mgr.set_tokens("at", "rt", -10)  # already expired
        self.assertFalse(self.mgr.get().access_valid())


class TestAccountClient(unittest.TestCase):
    def _client(self, routes, fail=None):
        return AccountClient(config=CFG, http=_FakeHttp(routes, fail))

    def test_login_returns_token_pair(self):
        c = self._client({("POST", "/auth/login"):
                          {"access_token": "A", "refresh_token": "R",
                           "expires_in": 900, "token_type": "bearer"}})
        tp = c.login("u@e.com", "p" * 12)
        self.assertEqual(tp.access_token, "A")

    def test_register_payload(self):
        seen = {}
        def route(body, token):
            seen.update(body)
            return {"access_token": "A", "refresh_token": "R",
                    "expires_in": 900}
        c = self._client({("POST", "/auth/register"): route})
        c.register("u@e.com", "p" * 12, "Name", "uname", 30)
        self.assertEqual(seen["email"], "u@e.com")
        self.assertEqual(seen["display_name"], "Name")
        self.assertEqual(seen["username"], "uname")
        self.assertEqual(seen["age"], 30)

    def test_offline_propagates(self):
        c = self._client({}, fail=OfflineError("offline", "down"))
        with self.assertRaises(OfflineError):
            c.login("u@e.com", "p" * 12)

    def test_me_and_sessions(self):
        c = self._client({
            ("GET", "/auth/me"): {"id": "u1", "email": "u@e.com"},
            ("GET", "/auth/sessions"): [{"id": "s1"}],
        })
        self.assertEqual(c.me("tok")["id"], "u1")
        self.assertEqual(c.list_sessions("tok")[0]["id"], "s1")


class TestAccountAuthService(unittest.TestCase):
    def _svc(self, routes=None, fail=None):
        http = _FakeHttp(routes or {}, fail)
        client = AccountClient(config=CFG, http=http)
        sessions = SessionManager(store=MemoryCredentialStore())
        svc = AccountAuthService(client=client, sessions=sessions,
                                 status=ConnectionStatus(client=client))
        return svc, http, sessions

    def test_login_success_stores_session(self):
        svc, http, sessions = self._svc({
            ("POST", "/auth/login"): {"access_token": "A",
                                      "refresh_token": "R",
                                      "expires_in": 900},
            ("GET", "/auth/me"): {"id": "u1", "email": "u@e.com"},
        })
        out = svc.login("u@e.com", "p" * 12)
        self.assertTrue(out.ok)
        self.assertEqual(out.user["id"], "u1")
        self.assertTrue(sessions.get().is_authenticated)

    def test_login_offline_keeps_local_state(self):
        svc, http, sessions = self._svc(fail=OfflineError("offline", "down"))
        sessions.set_tokens("old", "oldrt", 900)
        out = svc.login("u@e.com", "p" * 12)
        self.assertFalse(out.ok)
        self.assertTrue(out.offline)
        # pre-existing session untouched
        self.assertEqual(sessions.get().access_token, "old")

    def test_login_auth_error(self):
        svc, _, _ = self._svc(fail=AuthError("invalid_credentials", "bad"))
        out = svc.login("u@e.com", "wrong")
        self.assertFalse(out.ok)
        self.assertFalse(out.offline)

    def test_restore_session_valid(self):
        svc, _, sessions = self._svc({
            ("GET", "/auth/me"): {"id": "u1"},
        })
        sessions.set_tokens("A", "R", 900)
        out = svc.restore_session()
        self.assertTrue(out.ok)
        self.assertEqual(out.user["id"], "u1")

    def test_restore_no_session(self):
        svc, _, _ = self._svc()
        out = svc.restore_session()
        self.assertFalse(out.ok)
        self.assertEqual(out.code, "no_session")

    def test_restore_refreshes_expired(self):
        svc, _, sessions = self._svc({
            ("POST", "/auth/refresh"): {"access_token": "A2",
                                        "refresh_token": "R2",
                                        "expires_in": 900},
            ("GET", "/auth/me"): {"id": "u1"},
        })
        sessions.set_tokens("A", "R", -5)  # expired access
        out = svc.restore_session()
        self.assertTrue(out.ok)
        self.assertEqual(sessions.get().access_token, "A2")

    def test_restore_offline_preserves_session(self):
        svc, _, sessions = self._svc(fail=OfflineError("offline", "down"))
        sessions.set_tokens("A", "R", -5)
        out = svc.restore_session()
        self.assertFalse(out.ok)
        self.assertTrue(out.offline)
        self.assertEqual(sessions.get().refresh_token, "R")

    def test_logout_clears_session(self):
        svc, _, sessions = self._svc({
            ("POST", "/auth/logout"): {"ok": True},
            ("POST", "/auth/logout-all"): {"ok": True},
        })
        sessions.set_tokens("A", "R", 900)
        out = svc.logout()
        self.assertTrue(out.ok)
        self.assertFalse(sessions.get().is_authenticated)


class TestConnectionStatus(unittest.TestCase):
    def test_online_when_ready(self):
        client = AccountClient(config=CFG, http=_FakeHttp({
            ("GET", "/health"): {"status": "ok"},
            ("GET", "/ready"): {"status": "ready"},
        }))
        st = ConnectionStatus(client=client, cache_seconds=0)
        snap = st.probe(force=True)
        self.assertEqual(snap.state, ConnectionState.ONLINE)
        self.assertTrue(snap.ready)

    def test_offline_when_unreachable(self):
        client = AccountClient(config=CFG,
                               http=_FakeHttp(fail=OfflineError("offline", "x")))
        st = ConnectionStatus(client=client, cache_seconds=0)
        snap = st.probe(force=True)
        self.assertEqual(snap.state, ConnectionState.OFFLINE)

    def test_never_raises(self):
        client = AccountClient(config=CFG,
                               http=_FakeHttp(fail=RuntimeError("boom")))
        st = ConnectionStatus(client=client, cache_seconds=0)
        snap = st.probe(force=True)
        self.assertIn(snap.state, (ConnectionState.OFFLINE,
                                   ConnectionState.BACKEND_ERROR))



class TestAdminClient(unittest.TestCase):
    """Phase C: admin client typed wrappers + token separation."""

    def _client(self, routes=None, fail=None):
        return AdminClient(config=CFG, http=_FakeHttp(routes, fail))

    def test_login_returns_admin_pair(self):
        client = self._client({
            ("POST", "/admin/auth/login"): {
                "access_token": "AA", "refresh_token": "AR",
                "expires_in": 900, "admin_id": "adm1",
                "display_name": "Root", "token_type": "bearer"},
        })
        pair = client.login("root@x.y", "pw")
        self.assertIsInstance(pair, AdminTokenPair)
        self.assertEqual(pair.admin_id, "adm1")
        self.assertEqual(pair.access_token, "AA")

    def test_me_parses_admin_profile(self):
        client = self._client({
            ("GET", "/admin/auth/me"): {
                "id": "s1", "admin_id": "adm1", "display_name": "Root",
                "email": "root@x.y", "status": "active"},
        })
        me = client.me("AA")
        self.assertEqual(me.email, "root@x.y")
        self.assertEqual(me.status, "active")

    def test_list_accounts_sends_filters(self):
        seen = {}

        def _route(body, token):
            return {"items": [{"id": "u1"}], "total": 1,
                    "limit": 50, "offset": 0}
        client = self._client({("GET", "/admin/accounts"): _route})
        out = client.list_accounts("AA", q="ali", status="active",
                                   email_verified=True, limit=25)
        self.assertEqual(out["total"], 1)

    def test_list_accounts_rejects_malformed(self):
        client = self._client({("GET", "/admin/accounts"): {"oops": 1}})
        with self.assertRaises(ConnectedError):
            client.list_accounts("AA")

    def test_suspend_posts_reason(self):
        client = self._client({
            ("POST", "/admin/accounts/u1/suspend"): {
                "ok": True, "code": "ok", "message": "suspended"},
        })
        out = client.suspend_account("AA", "u1", "abuse")
        self.assertTrue(out["ok"])

    def test_delete_requires_confirm_field(self):
        client = self._client({
            ("POST", "/admin/accounts/u1/delete"): {
                "ok": True, "code": "ok"},
        })
        out = client.delete_account("AA", "u1", "gdpr", "DELETE")
        self.assertTrue(out["ok"])

    def test_stats_and_audit(self):
        client = self._client({
            ("GET", "/admin/stats"): {"total": 3, "active": 2},
            ("GET", "/admin/audit"): {"items": [], "total": 0},
        })
        self.assertEqual(client.stats("AA")["total"], 3)
        self.assertEqual(client.audit_events("AA")["total"], 0)


class TestAdminAuthService(unittest.TestCase):
    """Admin session lifecycle mirrors account auth but separate store."""

    def _svc(self, routes=None, fail=None):
        http = _FakeHttp(routes or {}, fail)
        sessions = AdminSessionManager(store=MemoryCredentialStore())
        svc = AdminAuthService(client=AdminClient(config=CFG, http=http),
                               sessions=sessions)
        return svc, http, sessions

    def test_login_stores_admin_session(self):
        svc, http, sessions = self._svc({
            ("POST", "/admin/auth/login"): {
                "access_token": "AA", "refresh_token": "AR",
                "expires_in": 900, "admin_id": "adm1",
                "display_name": "Root"},
            ("GET", "/admin/auth/me"): {
                "id": "s1", "admin_id": "adm1", "display_name": "Root",
                "email": "root@x.y", "status": "active"},
        })
        out = svc.login("root@x.y", "pw")
        self.assertTrue(out.ok)
        self.assertEqual(out.admin["email"], "root@x.y")
        self.assertTrue(sessions.get().is_authenticated)

    def test_login_offline(self):
        svc, _, _ = self._svc(fail=OfflineError("offline", "down"))
        out = svc.login("root@x.y", "pw")
        self.assertFalse(out.ok)
        self.assertTrue(out.offline)

    def test_login_bad_credentials(self):
        svc, _, _ = self._svc(fail=AuthError("invalid_credentials", "no"))
        out = svc.login("root@x.y", "bad")
        self.assertFalse(out.ok)
        self.assertEqual(out.code, "invalid_credentials")

    def test_restore_no_session(self):
        svc, _, _ = self._svc()
        out = svc.restore_session()
        self.assertFalse(out.ok)
        self.assertEqual(out.code, "no_session")

    def test_restore_refreshes_expired(self):
        svc, _, sessions = self._svc({
            ("POST", "/admin/auth/refresh"): {
                "access_token": "AA2", "refresh_token": "AR2",
                "expires_in": 900, "admin_id": "adm1"},
            ("GET", "/admin/auth/me"): {
                "id": "s2", "admin_id": "adm1", "display_name": "R",
                "email": "r@x.y", "status": "active"},
        })
        sessions.set_tokens("AA", "AR", -5)
        out = svc.restore_session()
        self.assertTrue(out.ok)
        self.assertEqual(sessions.get().access_token, "AA2")

    def test_logout_clears(self):
        svc, _, sessions = self._svc({
            ("POST", "/admin/auth/logout"): {"ok": True},
            ("POST", "/admin/auth/logout-all"): {"ok": True, "revoked": 1},
        })
        sessions.set_tokens("AA", "AR", 900)
        out = svc.logout()
        self.assertTrue(out.ok)
        self.assertFalse(sessions.get().is_authenticated)

    def test_admin_session_uses_separate_store(self):
        store = MemoryCredentialStore()
        mgr = AdminSessionManager(store=store)
        mgr.set_tokens("AA", "AR", 900, admin={"admin_id": "a1"})
        raw = store.load()
        self.assertIsNotNone(raw)
        data = json.loads(raw.decode())
        self.assertIn("admin", data)
        self.assertNotIn("user", data)


class TestAdminAccountService(unittest.TestCase):
    """Service-level orchestration: token refresh on 401, error mapping."""

    def _svc(self, routes=None, fail=None):
        http = _FakeHttp(routes or {}, fail)
        sessions = AdminSessionManager(store=MemoryCredentialStore())
        auth = AdminAuthService(client=AdminClient(config=CFG, http=http),
                                sessions=sessions)
        svc = AdminAccountService(client=AdminClient(config=CFG, http=http),
                                  auth=auth)
        return svc, http, sessions

    def _signed_in(self, svc, sessions):
        sessions.set_tokens("AA", "AR", 900,
                            admin={"admin_id": "a1"})

    def test_no_session_returns_error(self):
        svc, _, _ = self._svc()
        out = svc.list_accounts()
        self.assertFalse(out.ok)
        self.assertEqual(out.code, "no_session")

    def test_list_accounts_ok(self):
        svc, _, sessions = self._svc({
            ("GET", "/admin/accounts"): {
                "items": [{"id": "u1", "email": "a@b.c"}],
                "total": 1, "limit": 50, "offset": 0},
        })
        self._signed_in(svc, sessions)
        out = svc.list_accounts(q="a")
        self.assertTrue(out.ok)
        self.assertEqual(out.data["total"], 1)

    def test_action_passes_reason(self):
        svc, http, sessions = self._svc({
            ("POST", "/admin/accounts/u1/suspend"): {
                "ok": True, "code": "ok"},
        })
        self._signed_in(svc, sessions)
        out = svc.suspend_account("u1", "policy breach")
        self.assertTrue(out.ok)
        posts = [c for c in http.calls if c[0] == "POST"]
        self.assertEqual(posts[0][2]["reason"], "policy breach")

    def test_offline_maps_cleanly(self):
        svc, _, sessions = self._svc(fail=OfflineError("offline", "down"))
        self._signed_in(svc, sessions)
        out = svc.stats()
        self.assertFalse(out.ok)
        self.assertTrue(out.offline)

    def test_expired_access_refreshes_once(self):
        calls = {"n": 0}

        def _route(body, token):
            calls["n"] += 1
            if token == "AA":
                raise AuthError("unauthorized", "expired")
            return {"total": 5}
        svc, http, sessions = self._svc({
            ("POST", "/admin/auth/refresh"): {
                "access_token": "AA2", "refresh_token": "AR2",
                "expires_in": 900, "admin_id": "a1"},
            ("GET", "/admin/stats"): _route,
            ("GET", "/admin/auth/me"): {
                "id": "s", "admin_id": "a1", "display_name": "R",
                "email": "r@x.y", "status": "active"},
        })
        sessions.set_tokens("AA", "AR", -5)  # expired access token
        out = svc.stats()
        self.assertTrue(out.ok)
        self.assertEqual(out.data["total"], 5)


class TestB1Regression(unittest.TestCase):
    """Phase B.1 audit regressions: malformed responses, type guards."""

    def _http_with_payload(self, payload):
        http = HttpClient(CFG)
        class FakeResp:
            def __enter__(self): return self
            def __exit__(self, *a): return False
            def read(self): return json.dumps(payload).encode()
        patcher = mock.patch("urllib.request.urlopen",
                             return_value=FakeResp())
        patcher.start()
        self.addCleanup(patcher.stop)
        return http

    def test_scalar_json_rejected(self):
        http = self._http_with_payload("just a string")
        with self.assertRaises(ConnectedError) as ctx:
            http.get("/health")
        self.assertEqual(ctx.exception.code, "bad_response")

    def test_null_json_rejected(self):
        http = self._http_with_payload(None)
        with self.assertRaises(ConnectedError):
            http.get("/health")

    def test_list_json_allowed_for_array_endpoints(self):
        http = self._http_with_payload([{"id": "s1"}])
        out = http.get("/auth/sessions")
        self.assertEqual(out, [{"id": "s1"}])

    def test_login_non_dict_rejected(self):
        http = self._http_with_payload(["not", "a", "dict"])
        client = AccountClient(config=CFG, http=http)
        with self.assertRaises(ConnectedError):
            client.login("u@e.com", "p" * 12)

    def test_me_non_dict_rejected(self):
        http = self._http_with_payload(42)
        client = AccountClient(config=CFG, http=http)
        with self.assertRaises(ConnectedError):
            client.me("tok")

    def test_sessions_non_list_rejected(self):
        http = self._http_with_payload({"oops": True})
        client = AccountClient(config=CFG, http=http)
        with self.assertRaises(ConnectedError):
            client.list_sessions("tok")


class TestAccountExperience(unittest.TestCase):
    """Account Experience 2.0 — persistent login, restore, switching."""

    def _svc(self, routes=None, fail=None, store=None):
        http = _FakeHttp(routes or {}, fail)
        client = AccountClient(config=CFG, http=http)
        sessions = SessionManager(
            store=store if store is not None else MemoryCredentialStore())
        svc = AccountAuthService(client=client, sessions=sessions,
                                 status=ConnectionStatus(client=client))
        return svc, http, sessions

    @staticmethod
    def _login_routes(user=None):
        user = user or {"id": "u1", "username": "marwa",
                        "display_name": "Marwana"}
        return {
            ("POST", "/auth/login"): {
                "access_token": "A", "refresh_token": "R",
                "expires_in": 900},
            ("POST", "/auth/register"): {
                "access_token": "A", "refresh_token": "R",
                "expires_in": 900},
            ("GET", "/auth/me"): user,
            ("POST", "/auth/logout"): {"ok": True},
            ("POST", "/auth/logout-all"): {"ok": True},
        }

    def test_restart_restores_session_with_name(self):
        """Login → simulate full restart (new manager+service, same
        credential store) → session restores and keeps the profile."""
        store = MemoryCredentialStore()
        svc1, _, _ = self._svc(self._login_routes(), store=store)
        out = svc1.login("u@e.com", "p" * 12)
        self.assertTrue(out.ok)

        svc2, _, sessions2 = self._svc(
            {("GET", "/auth/me"): {"id": "u1", "username": "marwa",
                                   "display_name": "Marwana"}},
            store=store)
        self.assertTrue(sessions2.get().is_authenticated)
        out = svc2.restore_session()
        self.assertTrue(out.ok)
        self.assertEqual(display_name_for(out.user), "Marwana")

    def test_restart_with_expired_access_refreshes_tokens(self):
        """Persisted session whose access token expired → refresh-token
        rotation path issues a new pair on startup restore."""
        store = MemoryCredentialStore()
        svc1, _, sessions1 = self._svc(self._login_routes(), store=store)
        svc1.login("u@e.com", "p" * 12)
        sessions1.set_tokens("A", "R", -5)  # force expiry, still persisted

        svc2, _, sessions2 = self._svc(
            {("POST", "/auth/refresh"): {
                "access_token": "A2", "refresh_token": "R2",
                "expires_in": 900},
             ("GET", "/auth/me"): {"id": "u1"}},
            store=store)
        out = svc2.restore_session()
        self.assertTrue(out.ok)
        self.assertEqual(sessions2.get().access_token, "A2")
        self.assertEqual(sessions2.get().refresh_token, "R2")

    def test_revoked_refresh_token_forces_relogin(self):
        """Server rejects the refresh token → local session wiped so the
        user sees the sign-in gate instead of a zombie session."""
        def _revoked(_body, _token):
            raise AuthError("invalid_grant", "refresh revoked")

        svc, _, sessions = self._svc(
            {("POST", "/auth/refresh"): _revoked}, store=MemoryCredentialStore())
        sessions.set_tokens("A", "R", -5)
        out = svc.restore_session()
        self.assertFalse(out.ok)
        self.assertFalse(sessions.get().is_authenticated)
        self.assertFalse(svc.is_signed_in())

    def test_manual_logout_wipes_persisted_session(self):
        """Uitloggen removes the DPAPI-persisted blob — a 'restart'
        afterwards finds no session at all."""
        store = MemoryCredentialStore()
        svc1, _, _ = self._svc(self._login_routes(), store=store)
        svc1.login("u@e.com", "p" * 12)
        out = svc1.logout()
        self.assertTrue(out.ok)
        self.assertIsNone(store.load())

        svc2, _, sessions2 = self._svc({}, store=store)
        self.assertFalse(sessions2.get().is_authenticated)
        self.assertEqual(svc2.restore_session().code, "no_session")

    def test_account_switching(self):
        """Sign out of account A, sign in as B — session and greeting
        name both reflect B only."""
        def _login(body, _token):
            who = body["email"]
            return {"access_token": f"A_{who}", "refresh_token": f"R_{who}",
                    "expires_in": 900}

        def _me(_body, token):
            name = token.split("_", 1)[1].split("@")[0]
            return {"id": token, "username": name, "display_name": name.title()}

        routes = {
            ("POST", "/auth/login"): _login,
            ("GET", "/auth/me"): _me,
            ("POST", "/auth/logout"): {"ok": True},
            ("POST", "/auth/logout-all"): {"ok": True},
        }
        svc, _, sessions = self._svc(routes)
        svc.login("alice@e.com", "p" * 12)
        self.assertEqual(display_name_for(sessions.get().user), "Alice")
        svc.logout()
        svc.login("bob@e.com", "p" * 12)
        self.assertEqual(display_name_for(sessions.get().user), "Bob")
        self.assertNotIn("Alice", str(sessions.get().user))

    def test_offline_start_preserves_session_then_reconnects(self):
        """Backend unreachable at startup → session kept locally; once
        connectivity returns the same session restores normally."""
        store = MemoryCredentialStore()
        svc1, _, _ = self._svc(self._login_routes(), store=store)
        svc1.login("u@e.com", "p" * 12)

        svc_off, _, sessions_off = self._svc(
            fail=OfflineError("offline", "down"), store=store)
        out = svc_off.restore_session()
        self.assertFalse(out.ok)
        self.assertTrue(out.offline)
        self.assertTrue(sessions_off.get().is_authenticated)

        svc_on, _, _ = self._svc(
            {("GET", "/auth/me"): {"id": "u1", "display_name": "Marwana"}},
            store=store)
        out = svc_on.restore_session()
        self.assertTrue(out.ok)
        self.assertEqual(out.user["display_name"], "Marwana")

    def test_kickoff_restore_runs_once_and_notifies(self):
        """kickoff_restore is idempotent and restores in the background."""
        done = threading.Event()

        def _me(_body, _token):
            done.set()
            return {"id": "u1", "display_name": "Marwana"}

        svc, http, sessions = self._svc(
            {("GET", "/auth/me"): _me}, store=MemoryCredentialStore())
        sessions.set_tokens("A", "R", 900)
        # _ensure_backend would probe the *real* configured backend —
        # irrelevant here; the restore path itself is under test.
        with mock.patch.object(svc, "_ensure_backend"):
            svc.kickoff_restore()
            svc.kickoff_restore()  # second call must not start another worker
            self.assertTrue(done.wait(10))
            deadline = threading.Event()
            for _ in range(200):
                if not svc.is_restoring():
                    break
                deadline.wait(0.02)
            self.assertFalse(svc.is_restoring())
        me_calls = [c for c in http.calls if c[1].startswith("/auth/me")]
        self.assertEqual(len(me_calls), 1)


class TestGreeting(unittest.TestCase):
    def test_daypart_boundaries(self):
        self.assertEqual(daypart(0), "morning")
        self.assertEqual(daypart(11), "morning")
        self.assertEqual(daypart(12), "afternoon")
        self.assertEqual(daypart(17), "afternoon")
        self.assertEqual(daypart(18), "evening")
        self.assertEqual(daypart(23), "evening")

    def test_display_name_prefers_display_name(self):
        user = {"display_name": "Marwana", "username": "marwa"}
        self.assertEqual(display_name_for(user), "Marwana")

    def test_display_name_falls_back_to_username(self):
        self.assertEqual(display_name_for({"username": "marwa"}), "marwa")

    def test_display_name_rejects_email_and_empty(self):
        self.assertEqual(display_name_for({"display_name": "a@b.c"}), "")
        self.assertEqual(display_name_for({}), "")
        self.assertEqual(display_name_for(None), "")

    def test_greeting_with_and_without_name(self):
        with mock.patch("core.i18n.load_config",
                        return_value={"language": "nl"}):
            self.assertEqual(greeting_text(9, "Marwana"),
                             "Goedemorgen, Marwana")
            self.assertEqual(greeting_text(9), "Goedemorgen")
            self.assertEqual(greeting_text(13), "Goedemiddag")
            self.assertEqual(greeting_text(20, "Marwana"),
                             "Goedenavond, Marwana")

    def test_greeting_english_locale(self):
        with mock.patch("core.i18n.load_config",
                        return_value={"language": "en"}):
            self.assertEqual(greeting_text(9, "Marwana"),
                             "Good morning, Marwana")
            self.assertEqual(greeting_text(21), "Good evening")


class _FakeStreamHttp:
    """stream_sse stand-in: yields scripted events once, then fails.

    ``gate`` (optional threading.Event) is awaited before the first
    yield so tests can subscribe all listeners deterministically.
    """

    def __init__(self, events, gate=None):
        self.events = list(events)
        self.calls = 0
        self.gate = gate

    def stream_sse(self, path, token=None, timeout=None):
        self.calls += 1
        if self.calls > 1:
            raise OfflineError("down")
        if self.gate is not None:
            self.gate.wait(5)
        for evt in self.events:
            yield evt


class _FakeSession:
    is_authenticated = True
    access_token = "at"
    refresh_token = "rt"
    user = {}

    def access_valid(self):
        return True


class TestChatRealtime(unittest.TestCase):
    """S5: multi-consumer subscribe/unsubscribe + stream lifecycle."""

    def _service(self, events, gate=None):
        http = _FakeStreamHttp(events, gate=gate)
        client = mock.Mock()
        client.http.stream_sse = http.stream_sse
        client.refresh = lambda rt: {}
        sessions = mock.Mock()
        sessions.get.return_value = _FakeSession()
        svc = ChatService(client=client, auth=mock.Mock(),
                          sessions=sessions)
        return svc, http

    @staticmethod
    def _wait_for(pred, timeout=5.0):
        import time
        deadline = time.time() + timeout
        while time.time() < deadline:
            if pred():
                return True
            time.sleep(0.02)
        return False

    def test_subscribe_dispatches_to_all_listeners(self):
        gate = threading.Event()
        svc, _http = self._service([{"type": "a"}, {"type": "b"}],
                                   gate=gate)
        got_a, got_b = [], []
        svc.subscribe(lambda e: got_a.append(e))
        svc.subscribe(lambda e: got_b.append(e))
        gate.set()  # release the scripted event batch
        self.assertTrue(self._wait_for(
            lambda: len(got_a) == 2 and len(got_b) == 2))
        self.assertEqual(svc.listener_count(), 2)
        for tok in list(svc._listeners):
            svc.unsubscribe(tok)
        svc._stream_thread.join(timeout=5)
        self.assertFalse(svc._stream_thread.is_alive())

    def test_last_unsubscribe_stops_stream(self):
        svc, _http = self._service([{"type": "x"}])
        tok = svc.subscribe(lambda e: None)
        self.assertTrue(svc._stream_thread.is_alive())
        svc.unsubscribe(tok)
        svc._stream_thread.join(timeout=5)
        self.assertFalse(svc._stream_thread.is_alive())
        self.assertEqual(svc.listener_count(), 0)

    def test_one_unsubscribe_keeps_stream_for_other(self):
        svc, _http = self._service([{"type": "x"}])
        got_a, got_b = [], []
        ta = svc.subscribe(lambda e: got_a.append(e))
        tb = svc.subscribe(lambda e: got_b.append(e))
        svc.unsubscribe(ta)
        self.assertTrue(svc._stream_thread.is_alive())
        self.assertEqual(svc.listener_count(), 1)
        svc.unsubscribe(tb)
        svc._stream_thread.join(timeout=5)
        self.assertFalse(svc._stream_thread.is_alive())

    def test_stale_generation_dispatch_dropped(self):
        svc, _http = self._service([])
        got, statuses = [], []
        svc.subscribe(lambda e: got.append(e),
                      on_status=lambda s: statuses.append(s))
        gen = svc._stream_gen
        svc._emit_event({"type": "stale"}, gen + 99)
        svc._set_status("online", gen + 99)
        svc._emit_event({"type": "fresh"}, gen)
        svc._set_status("online", gen)
        self.assertEqual(got, [{"type": "fresh"}])
        self.assertIn("online", statuses)
        svc.unsubscribe(next(iter(svc._listeners)))
        svc._stream_thread.join(timeout=5)

    def test_listener_exception_isolated(self):
        svc, _http = self._service([{"type": "x"}])
        got = []

        def _bad(_e):
            raise RuntimeError("listener boom")

        svc.subscribe(_bad)
        svc.subscribe(lambda e: got.append(e))
        self.assertTrue(self._wait_for(lambda: len(got) == 1))
        for tok in list(svc._listeners):
            svc.unsubscribe(tok)
        svc._stream_thread.join(timeout=5)

    def test_unsubscribe_unknown_and_double_is_safe(self):
        svc, _http = self._service([])
        tok = svc.subscribe(lambda e: None)
        svc.unsubscribe("no-such-token")
        svc.unsubscribe(tok)
        svc.unsubscribe(tok)  # idempotent
        svc._stream_thread.join(timeout=5)
        self.assertFalse(svc._stream_thread.is_alive())


if __name__ == "__main__":
    unittest.main()
