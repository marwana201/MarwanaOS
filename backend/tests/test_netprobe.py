"""WP-Connected-7L: NETPROBE network-stage diagnostics.

The probe must distinguish DNS / TCP / TLS reachability of the
configured Postgres endpoint using only safe log fields — never URLs,
hosts, ports, credentials, SQL or exception messages. All network I/O
is mocked; no test touches a real socket.
"""

from __future__ import annotations

import logging
import socket
import ssl
from types import SimpleNamespace

import pytest

from app import netprobe

SECRET_URL = ("postgresql+psycopg://user:SECRET@db.example.internal"
              ":6543/postgres")
HOST = "db.example.internal"


class FakeSock:
    def __init__(self, recv_bytes: bytes = b"S", wrap_exc=None):
        self.sent: list[bytes] = []
        self.recv_bytes = recv_bytes
        self.wrap_exc = wrap_exc
        self.timeout = None
        self.closed = False

    def sendall(self, data):
        self.sent.append(data)

    def recv(self, n):
        return self.recv_bytes

    def settimeout(self, t):
        self.timeout = t

    def close(self):
        self.closed = True


class FakeTLS:
    def __init__(self, sock):
        self._sock = sock
        self.closed = False

    def close(self):
        self.closed = True
        self._sock.closed = True


class FakeCtx:
    def __init__(self, sock):
        self._sock = sock

    def wrap_socket(self, sock, server_side=False,
                    do_handshake_on_connect=True,
                    suppress_ragged_eofs=True,
                    server_hostname=None, session=None):
        # Mirrors the real ssl.SSLContext.wrap_socket signature — a
        # wrong kwarg (e.g. do_handshake_on_wrap) raises TypeError.
        assert server_side is False
        assert server_hostname == HOST  # SNI uses real hostname
        if self._sock.wrap_exc:
            raise self._sock.wrap_exc
        return FakeTLS(sock)


@pytest.fixture
def probe_env(monkeypatch):
    """Patch settings + all network primitives; return fakes dict."""
    fakes = {"sock": FakeSock()}
    monkeypatch.setattr(
        netprobe, "get_settings",
        lambda: SimpleNamespace(database_url=SECRET_URL))
    monkeypatch.setattr(
        socket, "getaddrinfo",
        lambda *a, **k: [(socket.AF_INET, socket.SOCK_STREAM, 6, "",
                          ("10.9.9.9", 6543))])
    monkeypatch.setattr(
        socket, "create_connection",
        lambda addr, timeout=None: fakes["sock"])
    monkeypatch.setattr(
        ssl, "create_default_context",
        lambda: FakeCtx(fakes["sock"]))
    return fakes


def _lines(caplog):
    return [r.getMessage() for r in caplog.records
            if r.name == "marwanaos"]


def _assert_no_secrets(text: str) -> None:
    for s in ("SECRET", "db.example.internal", "10.9.9.9", "6543",
              SECRET_URL, "user:"):
        assert s not in text


def test_full_path_dns_tcp_tls_ok(probe_env, caplog):
    with caplog.at_level(logging.WARNING, logger="marwanaos"):
        netprobe._run_probe()
    lines = _lines(caplog)
    assert "NETPROBE: stage=dns result=ok errno_class=- reason=-" in lines
    assert "NETPROBE: stage=tcp result=ok errno_class=- reason=-" in lines
    assert "NETPROBE: stage=tls result=ok errno_class=- reason=-" in lines
    # Only the SSLRequest bytes were sent — no credentials, no SQL.
    assert probe_env["sock"].sent == [netprobe._SSLREQUEST]
    assert probe_env["sock"].timeout == netprobe._TCP_TIMEOUT
    assert probe_env["sock"].closed
    _assert_no_secrets(caplog.text)


def test_non_postgres_skipped(probe_env, monkeypatch, caplog):
    monkeypatch.setattr(
        netprobe, "get_settings",
        lambda: SimpleNamespace(
            database_url="sqlite:///./marwanaos_dev.db"))
    with caplog.at_level(logging.WARNING, logger="marwanaos"):
        netprobe._run_probe()
    lines = _lines(caplog)
    assert len(lines) == 1
    assert "result=skipped" in lines[0]
    assert "non_postgres_backend" in lines[0]


def test_dns_failure_stops_pipeline(probe_env, monkeypatch, caplog):
    def _gai(*a, **k):
        raise socket.gaierror(-2, "name or service not known SECRET")
    monkeypatch.setattr(socket, "getaddrinfo", _gai)
    with caplog.at_level(logging.WARNING, logger="marwanaos"):
        netprobe._run_probe()
    lines = _lines(caplog)
    assert any("stage=dns result=fail" in l
               and "errno_class=gaierror" in l for l in lines)
    assert not any("stage=tcp" in l or "stage=tls" in l for l in lines)
    _assert_no_secrets(caplog.text)


def test_tcp_refused_stops_before_tls(probe_env, monkeypatch, caplog):
    def _conn(addr, timeout=None):
        raise ConnectionRefusedError(111, "refused SECRET")
    monkeypatch.setattr(socket, "create_connection", _conn)
    with caplog.at_level(logging.WARNING, logger="marwanaos"):
        netprobe._run_probe()
    lines = _lines(caplog)
    assert any("stage=tcp result=fail" in l
               and "errno_class=ConnectionRefusedError" in l
               for l in lines)
    assert not any("stage=tls" in l for l in lines)
    _assert_no_secrets(caplog.text)


def test_tcp_timeout_classified(probe_env, monkeypatch, caplog):
    def _conn(addr, timeout=None):
        raise TimeoutError("timed out SECRET")
    monkeypatch.setattr(socket, "create_connection", _conn)
    with caplog.at_level(logging.WARNING, logger="marwanaos"):
        netprobe._run_probe()
    assert any("stage=tcp result=fail" in l
               and "errno_class=TimeoutError" in l for l in _lines(caplog))


def test_ssl_not_offered_skips_tls(probe_env, caplog):
    probe_env["sock"].recv_bytes = b"N"
    with caplog.at_level(logging.WARNING, logger="marwanaos"):
        netprobe._run_probe()
    lines = _lines(caplog)
    assert any("stage=tls result=skipped" in l
               and "ssl_not_offered" in l for l in lines)
    assert not any("stage=tls result=ok" in l or "stage=tls result=fail" in l
                   for l in lines)
    assert probe_env["sock"].closed


def test_tls_handshake_failure(probe_env, caplog):
    probe_env["sock"].wrap_exc = ssl.SSLError(
        "certificate verify failed SECRET")
    with caplog.at_level(logging.WARNING, logger="marwanaos"):
        netprobe._run_probe()
    lines = _lines(caplog)
    assert any("stage=tls result=fail" in l
               and "errno_class=SSLError" in l for l in lines)
    _assert_no_secrets(caplog.text)


def test_cert_verification_failure_class(probe_env, caplog):
    probe_env["sock"].wrap_exc = ssl.SSLCertVerificationError(
        1, "self-signed certificate SECRET")
    with caplog.at_level(logging.WARNING, logger="marwanaos"):
        netprobe._run_probe()
    assert any("stage=tls result=fail" in l
               and "errno_class=SSLCertVerificationError" in l
               for l in _lines(caplog))


def test_unexpected_internal_error_safe(probe_env, monkeypatch, caplog):
    monkeypatch.setattr(
        socket, "getaddrinfo",
        lambda *a, **k: (_ for _ in ()).throw(RuntimeError("boom SECRET")))
    with caplog.at_level(logging.WARNING, logger="marwanaos"):
        netprobe._run_probe()  # must not raise
    lines = _lines(caplog)
    assert any("result=fail" in l and "errno_class=RuntimeError" in l
               for l in lines)
    _assert_no_secrets(caplog.text)


def test_probe_runs_once_per_process(monkeypatch):
    spawned = []

    class FakeThread:
        def __init__(self, target=None, name=None, daemon=None):
            self.target = target
            self.name = name
            self.daemon = daemon
            spawned.append(self)

        def start(self):
            pass

    monkeypatch.setattr(netprobe.threading, "Thread", FakeThread)
    monkeypatch.setattr(netprobe, "_started", False)
    netprobe.start()
    netprobe.start()
    netprobe.start()
    assert len(spawned) == 1
    assert spawned[0].daemon is True
    assert spawned[0].name == "marwana-netprobe"


def test_start_is_threaded_not_blocking(monkeypatch):
    """start() must return immediately — probe runs in daemon thread."""
    started = []

    class FakeThread:
        def __init__(self, target=None, **kw):
            self._target = target

        def start(self):
            started.append(self._target)
            # do NOT run target — proves start() didn't execute probe

    monkeypatch.setattr(netprobe.threading, "Thread", FakeThread)
    monkeypatch.setattr(netprobe, "_started", False)
    monkeypatch.setattr(
        netprobe, "get_settings",
        lambda: SimpleNamespace(database_url=SECRET_URL))
    netprobe.start()
    assert len(started) == 1  # thread spawned, probe not yet run inline


def test_public_readiness_unchanged(probe_env):
    from api.v1 import health as health_mod

    class _B:
        def execute(self, *a, **k):
            from sqlalchemy.exc import OperationalError
            raise OperationalError("SELECT 1", {}, Exception("x"))

    assert health_mod.ready(db=_B()) == {"status": "not_ready"}
