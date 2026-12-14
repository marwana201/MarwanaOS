"""Tests for bounded retry in core.connected.http.HttpClient.

Only idempotent GET/HEAD requests retry, only on transient
transport/server failures, within a strict time/attempt budget —
writes must never be replayed during recovery.
"""

from __future__ import annotations

import io
import ssl
import sys
import unittest
import urllib.error
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from core.connected.config import ConnectedConfig
from core.connected.errors import ConnectedError, OfflineError
from core.connected.http import HttpClient


CFG = ConnectedConfig(
    base_url="http://testserver", timeout=1.0,
    retry_budget_seconds=30.0, retry_initial_delay=0.01,
    retry_max_delay=0.05, retry_max_attempts=4)


class _Resp:
    def __init__(self, payload: bytes):
        self._payload = payload

    def read(self):
        return self._payload

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False


def _http_error(code: int) -> urllib.error.HTTPError:
    body = b'{"error": {"code": "x", "message": "m"}}'
    return urllib.error.HTTPError(
        "http://testserver/api/v1/x", code, "err", {},
        io.BytesIO(body))


class TestRetryPolicy(unittest.TestCase):
    def setUp(self):
        self.http = HttpClient(CFG)
        self._sleep = mock.patch("time.sleep").start()
        self.addCleanup(mock.patch.stopall)

    def test_get_retries_timeout_then_succeeds(self):
        with mock.patch("urllib.request.urlopen") as m:
            m.side_effect = [
                TimeoutError("timed out"),
                _Resp(b'{"status": "ok"}'),
            ]
            result = self.http.get("/health")
        self.assertEqual(result, {"status": "ok"})
        self.assertEqual(m.call_count, 2)
        self.assertGreaterEqual(self._sleep.call_count, 1)

    def test_post_never_retries(self):
        with mock.patch("urllib.request.urlopen") as m:
            m.side_effect = TimeoutError("timed out")
            with self.assertRaises(OfflineError):
                self.http.post("/auth/login", {"a": 1})
        self.assertEqual(m.call_count, 1)
        self.assertEqual(self._sleep.call_count, 0)

    def test_put_patch_delete_never_retry(self):
        for call in (self.http.put, self.http.patch, self.http.delete):
            with mock.patch("urllib.request.urlopen") as m:
                m.side_effect = TimeoutError("timed out")
                with self.assertRaises(OfflineError):
                    if call is self.http.delete:
                        call("/x")
                    else:
                        call("/x", {"a": 1})
                self.assertEqual(m.call_count, 1)

    def test_http_503_retried_for_get(self):
        with mock.patch("urllib.request.urlopen") as m:
            m.side_effect = [
                _http_error(503),
                _Resp(b'{"status": "ready"}'),
            ]
            result = self.http.get("/ready")
        self.assertEqual(result, {"status": "ready"})
        self.assertEqual(m.call_count, 2)

    def test_tls_error_not_retried(self):
        err = urllib.error.URLError(
            ssl.SSLError("certificate verify failed"))
        with mock.patch("urllib.request.urlopen") as m:
            m.side_effect = err
            with self.assertRaises(OfflineError) as ctx:
                self.http.get("/health")
        self.assertEqual(ctx.exception.code, "tls_error")
        self.assertEqual(m.call_count, 1)

    def test_client_errors_not_retried(self):
        with mock.patch("urllib.request.urlopen") as m:
            m.side_effect = _http_error(400)
            with self.assertRaises(ConnectedError):
                self.http.get("/health")
        self.assertEqual(m.call_count, 1)

    def test_retry_budget_exhausted_raises_offline(self):
        with mock.patch("urllib.request.urlopen") as m:
            m.side_effect = TimeoutError("timed out")
            with self.assertRaises(OfflineError) as ctx:
                self.http.get("/health")
        self.assertEqual(ctx.exception.code, "timeout")
        # bounded: attempts capped by retry_max_attempts
        self.assertEqual(m.call_count, CFG.retry_max_attempts)

    def test_retry_disabled_with_zero_budget(self):
        cfg = ConnectedConfig(
            base_url="http://testserver", timeout=1.0,
            retry_budget_seconds=0.0)
        http = HttpClient(cfg)
        with mock.patch("urllib.request.urlopen") as m:
            m.side_effect = TimeoutError("timed out")
            with self.assertRaises(OfflineError):
                http.get("/health")
        self.assertEqual(m.call_count, 1)


if __name__ == "__main__":
    unittest.main()
