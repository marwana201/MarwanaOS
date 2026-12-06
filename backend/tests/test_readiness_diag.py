"""WP-Connected-7F: safe readiness diagnostics.

The /ready probe must keep its exact public contract — {"status":
"ready"} / {"status": "not_ready"} — while logging enough server-side
detail (category + exception class + SQLSTATE) to diagnose production
failures. Exception messages, URLs, hosts, credentials and SQL
parameters must never reach logs or the HTTP response.
"""

from __future__ import annotations

import logging

import pytest
from sqlalchemy.exc import (
    DBAPIError, InterfaceError, OperationalError, ProgrammingError,
    TimeoutError as SATimeoutError,
)

from api.v1 import health as health_mod

_SECRET_MESSAGE = (
    "could not connect to postgresql://user:SECRET@db.internal:5432/x "
    "password=hunter2")


class _FakeOrig(Exception):
    """Mimics a psycopg error: carries sqlstate/pgcode, message holds
    secret-bearing text that must never be logged."""

    def __init__(self, message: str, sqlstate: str | None):
        super().__init__(message)
        self.sqlstate = sqlstate
        self.pgcode = sqlstate


def _sa_error(cls, sqlstate: str | None):
    return cls("SELECT 1 FROM users LIMIT 1", {}, _FakeOrig(_SECRET_MESSAGE, sqlstate))


class _RaisingDb:
    def __init__(self, exc: BaseException):
        self._exc = exc

    def execute(self, *a, **k):
        raise self._exc


def _probe(exc: BaseException):
    return health_mod.ready(db=_RaisingDb(exc))


def test_ready_success_real_db(db_session):
    assert health_mod.ready(db=db_session) == {"status": "ready"}


def test_connection_failure_logged_safely(caplog):
    with caplog.at_level(logging.WARNING, logger="marwanaos"):
        resp = _probe(_sa_error(OperationalError, "08006"))
    assert resp == {"status": "not_ready"}
    assert "category=connection_failure" in caplog.text
    assert "OperationalError" in caplog.text
    assert "08006" in caplog.text
    _assert_no_secrets(caplog.text)


def test_missing_relation_category(caplog):
    with caplog.at_level(logging.WARNING, logger="marwanaos"):
        resp = _probe(_sa_error(ProgrammingError, "42P01"))
    assert resp == {"status": "not_ready"}
    assert "category=missing_relation" in caplog.text
    assert "42P01" in caplog.text
    _assert_no_secrets(caplog.text)


def test_authentication_failure_category(caplog):
    with caplog.at_level(logging.WARNING, logger="marwanaos"):
        resp = _probe(_sa_error(OperationalError, "28P01"))
    assert resp == {"status": "not_ready"}
    assert "category=authentication_failure" in caplog.text
    assert "28P01" in caplog.text
    _assert_no_secrets(caplog.text)


def test_timeout_category_without_sqlstate(caplog):
    err = SATimeoutError(
        "SELECT 1 FROM users LIMIT 1", {}, Exception(_SECRET_MESSAGE))
    with caplog.at_level(logging.WARNING, logger="marwanaos"):
        resp = _probe(err)
    assert resp == {"status": "not_ready"}
    assert "category=timeout" in caplog.text
    _assert_no_secrets(caplog.text)


def test_unexpected_error_category(caplog):
    with caplog.at_level(logging.WARNING, logger="marwanaos"):
        resp = _probe(RuntimeError(_SECRET_MESSAGE))
    assert resp == {"status": "not_ready"}
    assert "category=unexpected_error" in caplog.text
    assert "RuntimeError" in caplog.text
    _assert_no_secrets(caplog.text)


def test_interface_error_is_connection_failure(caplog):
    err = InterfaceError(
        "SELECT 1", {}, Exception(_SECRET_MESSAGE))
    with caplog.at_level(logging.WARNING, logger="marwanaos"):
        resp = _probe(err)
    assert resp == {"status": "not_ready"}
    assert "category=connection_failure" in caplog.text


def test_generic_dbapi_error(caplog):
    err = DBAPIError("SELECT 1", {}, Exception(_SECRET_MESSAGE))
    with caplog.at_level(logging.WARNING, logger="marwanaos"):
        resp = _probe(err)
    assert resp == {"status": "not_ready"}
    assert "category=database_error" in caplog.text


def test_response_never_contains_diagnostics():
    """Public contract: exactly {"status": "not_ready"} — no category,
    class name, SQLSTATE or exception text leaks into the response."""
    resp = _probe(_sa_error(OperationalError, "08006"))
    assert resp == {"status": "not_ready"}
    assert "category" not in str(resp)
    assert "08006" not in str(resp)
    assert "OperationalError" not in str(resp)
    assert "SECRET" not in str(resp)


def test_log_never_contains_exception_message(caplog):
    """Even though the underlying error embeds a URL + password, the log
    record must contain only the safe fields."""
    with caplog.at_level(logging.WARNING, logger="marwanaos"):
        _probe(_sa_error(ProgrammingError, "42P01"))
    for secret in ("SECRET", "hunter2", "postgresql", "db.internal",
                   "5432", "SELECT 1 FROM users"):
        assert secret not in caplog.text


def _assert_no_secrets(log_text: str) -> None:
    for secret in ("SECRET", "hunter2", "postgresql", "db.internal",
                   "5432"):
        assert secret not in log_text
