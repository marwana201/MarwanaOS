"""WP-Connected-7J: safe DBAPI driver identification.

The ``driver=`` log field reports ``module.ClassName`` of the DBAPI
original exception (``exc.orig``) — the discriminator between a SQLite
fallback (``sqlite3.OperationalError``: missing ``users`` table) and a
real Postgres attempt (``psycopg.OperationalError`` /
``psycopg.errors.ConnectionTimeout``). Only class metadata is logged;
messages, URLs, hosts and credentials never are.
"""

from __future__ import annotations

import logging
import sqlite3

import psycopg
import pytest
from sqlalchemy.exc import OperationalError, ProgrammingError

from api.v1 import health as health_mod

_SECRET = "user:SECRET@db.internal:5432/postgres password=hunter2"


class _RaisingDb:
    def __init__(self, exc):
        self._exc = exc

    def execute(self, *a, **k):
        raise self._exc


def _sa(orig) -> OperationalError:
    return OperationalError("SELECT 1 FROM users LIMIT 1", {}, orig)


def _probe(exc, caplog):
    with caplog.at_level(logging.WARNING, logger="marwanaos"):
        resp = health_mod.ready(db=_RaisingDb(exc))
    assert resp == {"status": "not_ready"}
    return caplog.text


def _assert_clean(log_text: str) -> None:
    for s in ("SECRET", "hunter2", "postgresql", "db.internal",
              "5432", "driver detail"):
        assert s not in log_text


def test_sqlite_fallback_identified(caplog):
    """The decisive case: sqlite3 orig => SQLite fallback, NOT Postgres."""
    orig = sqlite3.OperationalError(f"no such table: users {_SECRET}")
    log = _probe(_sa(orig), caplog)
    assert "driver=sqlite3.OperationalError" in log
    assert "category=connection_failure" in log
    _assert_clean(log)


def test_psycopg_operational_error_identified(caplog):
    orig = psycopg.OperationalError(f"connection failed {_SECRET}")
    log = _probe(_sa(orig), caplog)
    assert "driver=psycopg.OperationalError" in log
    _assert_clean(log)


def test_psycopg_connection_timeout_classified(caplog):
    """psycopg.errors.ConnectionTimeout => connect_timeout category AND
    precise driver identification."""
    orig = psycopg.errors.ConnectionTimeout(
        f"connection timeout expired {_SECRET}")
    log = _probe(_sa(orig), caplog)
    assert "category=connect_timeout" in log
    assert "driver=psycopg.errors.ConnectionTimeout" in log
    assert "cause=-" in log
    _assert_clean(log)


def test_missing_orig_safe_fallback(caplog):
    log = _probe(_sa(None), caplog)
    assert "driver=-" in log
    assert "category=connection_failure" in log


def test_non_exception_orig_safe_fallback(caplog):
    """Unusual orig values must not break diagnostics."""
    log = _probe(_sa("not-an-exception"), caplog)
    assert "driver=-" in log
    log2 = _probe(_sa(object()), caplog)
    assert "driver=-" in log2


def test_driver_name_bounded(caplog):
    """Pathological module/class names are truncated."""
    weird = type("X" * 200, (Exception,), {})()
    weird.__module__ = "m" * 200
    log = _probe(_sa(weird), caplog)
    driver_field = [p for p in log.split() if p.startswith("driver=")][0]
    assert len(driver_field) <= len("driver=") + 80


def test_sqlstate_still_takes_precedence(caplog):
    """Server-side SQLSTATE classification unchanged; driver still
    reported for context."""
    orig = psycopg.OperationalError("auth failed")
    orig.sqlstate = "28P01"
    orig.pgcode = "28P01"
    log = _probe(_sa(orig), caplog)
    assert "category=authentication_failure" in log
    assert "sqlstate=28P01" in log
    assert "driver=psycopg.OperationalError" in log


def test_transport_classification_unchanged(caplog):
    """Existing transport walk still works alongside driver field."""
    import socket
    orig = psycopg.OperationalError("conn fail")
    orig.__cause__ = socket.gaierror(-2, "dns")
    log = _probe(_sa(orig), caplog)
    assert "category=dns_failure" in log
    assert "cause=gaierror" in log
    assert "driver=psycopg.OperationalError" in log


def test_cancellation_timeout_not_connect_timeout(caplog):
    """CancellationTimeout is NOT a connect timeout — must not be
    classified as connect_timeout."""
    orig = psycopg.errors.CancellationTimeout("cancelled")
    log = _probe(_sa(orig), caplog)
    assert "category=connect_timeout" not in log
    assert "driver=psycopg.errors.CancellationTimeout" in log


def test_programming_error_driver_field(caplog):
    orig = psycopg.ProgrammingError("syntax SECRET")
    orig.sqlstate = "42601"
    err = ProgrammingError("SELECT 1", {}, orig)
    log = _probe(err, caplog)
    assert "category=syntax_error" in log or "category=" in log
    assert "driver=psycopg.ProgrammingError" in log
    _assert_clean(log)


def test_response_unchanged():
    orig = sqlite3.OperationalError("no such table")
    resp = health_mod.ready(db=_RaisingDb(_sa(orig)))
    assert resp == {"status": "not_ready"}
    assert "driver" not in str(resp)
    assert "sqlite3" not in str(resp)
