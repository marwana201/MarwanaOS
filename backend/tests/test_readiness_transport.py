"""WP-Connected-7H: transport-level readiness diagnostics.

When the readiness probe fails before any PostgreSQL server response
(no SQLSTATE), the log must identify the transport cause — DNS, refused,
timeout, TLS, reset/unreachable — using only safe fields: category,
exception class names, SQLSTATE. Exception messages, URLs, hostnames,
usernames and credentials must never appear.
"""

from __future__ import annotations

import errno
import logging
import socket
import ssl

from sqlalchemy.exc import OperationalError

from api.v1 import health as health_mod

_SECRET = "user:SECRET@db.internal:5432/postgres password=hunter2"


def _driver_error(cause: BaseException | None = None,
                  sqlstate: str | None = None) -> OperationalError:
    """SQLAlchemy OperationalError wrapping a psycopg-like orig whose
    __cause__ chain holds the transport error."""
    orig = Exception(f"driver detail {_SECRET}")
    orig.sqlstate = sqlstate
    orig.pgcode = sqlstate
    if cause is not None:
        orig.__cause__ = cause
    return OperationalError("SELECT 1 FROM users LIMIT 1", {}, orig)


class _RaisingDb:
    def __init__(self, exc):
        self._exc = exc

    def execute(self, *a, **k):
        raise self._exc


def _probe(exc, caplog):
    with caplog.at_level(logging.WARNING, logger="marwanaos"):
        resp = health_mod.ready(db=_RaisingDb(exc))
    assert resp == {"status": "not_ready"}
    return caplog.text


def _assert_clean(log_text: str) -> None:
    for s in ("SECRET", "hunter2", "postgresql", "db.internal",
              "5432", "driver detail", "SELECT 1 FROM users"):
        assert s not in log_text


def test_dns_failure(caplog):
    err = _driver_error(socket.gaierror(-2, f"name resolution {_SECRET}"))
    log = _probe(err, caplog)
    assert "category=dns_failure" in log
    assert "cause=gaierror" in log
    assert "exc=OperationalError" in log
    assert "sqlstate=-" in log
    _assert_clean(log)


def test_connection_refused(caplog):
    err = _driver_error(ConnectionRefusedError(111, f"refused {_SECRET}"))
    log = _probe(err, caplog)
    assert "category=connection_refused" in log
    assert "cause=ConnectionRefusedError" in log
    _assert_clean(log)


def test_connect_timeout(caplog):
    err = _driver_error(TimeoutError(f"timed out {_SECRET}"))
    log = _probe(err, caplog)
    assert "category=connect_timeout" in log
    assert "cause=TimeoutError" in log
    _assert_clean(log)


def test_tls_failure(caplog):
    err = _driver_error(
        ssl.SSLError(f"certificate verify failed {_SECRET}"))
    log = _probe(err, caplog)
    assert "category=tls_error" in log
    assert "cause=SSLError" in log
    _assert_clean(log)


def test_connection_reset(caplog):
    err = _driver_error(ConnectionResetError(104, f"reset {_SECRET}"))
    log = _probe(err, caplog)
    assert "category=connection_reset" in log
    assert "cause=ConnectionResetError" in log
    _assert_clean(log)


def test_network_unreachable(caplog):
    err = _driver_error(
        OSError(getattr(errno, "ENETUNREACH", 101), f"unreachable {_SECRET}"))
    log = _probe(err, caplog)
    assert "category=network_unreachable" in log
    _assert_clean(log)


def test_nested_chained_exceptions(caplog):
    """Transport error two levels deep still resolves."""
    inner = ConnectionRefusedError(111, "refused")
    middle = ssl.SSLError("tls wrapper")
    middle.__cause__ = inner
    err = _driver_error(middle)
    log = _probe(err, caplog)
    # SSLError is encountered first in the chain -> tls_error.
    assert "category=tls_error" in log
    assert "cause=SSLError" in log
    _assert_clean(log)


def test_auth_failure_still_uses_sqlstate(caplog):
    """Server-side auth errors keep SQLSTATE classification and win over
    any transport noise in the chain."""
    err = _driver_error(ConnectionRefusedError(111, "x"), sqlstate="28P01")
    log = _probe(err, caplog)
    assert "category=authentication_failure" in log
    assert "sqlstate=28P01" in log
    _assert_clean(log)


def test_missing_relation_still_uses_sqlstate(caplog):
    err = _driver_error(None, sqlstate="42P01")
    log = _probe(err, caplog)
    assert "category=missing_relation" in log
    assert "sqlstate=42P01" in log


def test_unknown_connection_failure_fallback(caplog):
    """OperationalError with no identifiable transport cause keeps the
    existing generic category."""
    err = _driver_error(Exception("opaque driver failure"))
    log = _probe(err, caplog)
    assert "category=connection_failure" in log
    assert "cause=-" in log
    _assert_clean(log)


def test_non_connection_error_unaffected(caplog):
    """ProgrammingError with an OSError in context must NOT be
    misclassified as a transport failure — transport digging is gated
    to connection-ish SQLAlchemy errors."""
    from sqlalchemy.exc import ProgrammingError
    orig = Exception("syntax error near SECRET")
    orig.__context__ = socket.gaierror(-2, "unrelated earlier failure")
    err = ProgrammingError("SELECT 1", {}, orig)
    with caplog.at_level(logging.WARNING, logger="marwanaos"):
        resp = health_mod.ready(db=_RaisingDb(err))
    assert resp == {"status": "not_ready"}
    assert "category=schema_error" in caplog.text
    _assert_clean(caplog.text)


def test_response_never_contains_diagnostics():
    err = _driver_error(socket.gaierror(-2, "dns SECRET"))
    resp = health_mod.ready(db=_RaisingDb(err))
    assert resp == {"status": "not_ready"}
    assert "dns_failure" not in str(resp)
    assert "gaierror" not in str(resp)
    assert "SECRET" not in str(resp)
