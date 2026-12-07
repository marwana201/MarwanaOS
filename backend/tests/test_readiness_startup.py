"""WP-Connected-7N: safe PostgreSQL startup-rejection classification.

psycopg3 surfaces pooler/Postgres startup FATALs (tenant routing,
auth, missing database) as OperationalError WITHOUT SQLSTATE and
WITHOUT a usable exception chain. The rejection detail exists only in
the exception text — inspected in memory against a strict allowlist,
never logged. These tests use synthetic messages only.
"""

from __future__ import annotations

import logging

import psycopg
import pytest
from sqlalchemy.exc import OperationalError, ProgrammingError

from api.v1 import health as health_mod

# Synthetic secret-bearing fragments that must never reach logs.
_SECRET = "user:SECRET@db.internal:6543/postgres password=hunter2"

# Mirrors the real pooler rejection reproduced in WP-Connected-7M,
# with synthetic host/credentials substituted.
_ENOIDENTIFIER_MSG = (
    'connection failed: connection to server at "10.1.2.3", port 6543 '
    'failed: FATAL:  (ENOIDENTIFIER) no tenant identifier provided '
    f'(external_id or sni_hostname required) {_SECRET}\n'
    'Multiple connection attempts failed. All failures were:\n'
    '- host: \'db.internal\', port: \'6543\': connection failed'
)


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
    for s in ("SECRET", "hunter2", "db.internal", "10.1.2.3", "6543",
              "postgresql", "password", "tenant identifier",
              "ENOIDENTIFIER", "FATAL"):
        assert s not in log_text


def test_pooler_missing_tenant(caplog):
    orig = psycopg.OperationalError(_ENOIDENTIFIER_MSG)
    log = _probe(_sa(orig), caplog)
    assert "category=pooler_missing_tenant" in log
    assert "driver=psycopg.OperationalError" in log
    assert "sqlstate=-" in log
    _assert_clean(log)


def test_pooler_missing_tenant_non_psycopg_orig(caplog):
    """Signature detection is driver-agnostic — any orig whose text
    matches the allowlist classifies identically."""
    orig = Exception(_ENOIDENTIFIER_MSG)
    log = _probe(_sa(orig), caplog)
    assert "category=pooler_missing_tenant" in log
    _assert_clean(log)


def test_generic_startup_fatal(caplog):
    orig = psycopg.OperationalError(
        f'connection failed: FATAL:  (XX000) internal error {_SECRET}')
    log = _probe(_sa(orig), caplog)
    assert "category=pooler_startup_rejected" in log
    _assert_clean(log)


def test_auth_failure_without_sqlstate(caplog):
    orig = psycopg.OperationalError(
        f'FATAL:  password authentication failed for user "u" {_SECRET}')
    log = _probe(_sa(orig), caplog)
    assert "category=authentication_failure" in log
    _assert_clean(log)


def test_database_not_found(caplog):
    orig = psycopg.OperationalError(
        f'FATAL:  database "appdb" does not exist {_SECRET}')
    log = _probe(_sa(orig), caplog)
    assert "category=database_not_found" in log
    _assert_clean(log)


def test_sqlstate_still_wins_over_message(caplog):
    """A real SQLSTATE classification takes precedence over any
    message-signature matching."""
    orig = psycopg.OperationalError(
        f'FATAL: something with fatal and tenant words {_SECRET}')
    orig.sqlstate = "28P01"
    orig.pgcode = "28P01"
    log = _probe(_sa(orig), caplog)
    assert "category=authentication_failure" in log
    assert "sqlstate=28P01" in log


def test_database_not_found_sqlstate_3d000(caplog):
    orig = psycopg.OperationalError("db missing")
    orig.sqlstate = "3D000"
    orig.pgcode = "3D000"
    log = _probe(_sa(orig), caplog)
    assert "category=database_not_found" in log
    assert "sqlstate=3D000" in log


def test_unrelated_operational_error_unchanged(caplog):
    """Transport-style OperationalError with no signature still falls
    through to the generic connection_failure category."""
    orig = psycopg.OperationalError(
        f"connection failed: could not translate host name {_SECRET}")
    log = _probe(_sa(orig), caplog)
    assert "category=connection_failure" in log
    assert "cause=-" in log
    _assert_clean(log)


def test_programming_error_not_signature_matched(caplog):
    """Signature inspection is gated to connection-ish errors — a
    ProgrammingError mentioning 'fatal' must not be misclassified."""
    orig = psycopg.ProgrammingError("syntax error near fatal SECRET")
    err = ProgrammingError("SELECT 1", {}, orig)
    log = _probe(err, caplog)
    assert "pooler_startup_rejected" not in log
    assert "category=" in log
    _assert_clean(log)


def test_signature_does_not_leak_message(caplog):
    """Brute-force: message contains URL, IP, password, tenant phrase —
    none may appear in the log record."""
    orig = psycopg.OperationalError(_ENOIDENTIFIER_MSG)
    log = _probe(_sa(orig), caplog)
    assert "pooler_missing_tenant" in log  # category present
    _assert_clean(log)


def test_response_contract_unchanged():
    orig = psycopg.OperationalError(_ENOIDENTIFIER_MSG)
    resp = health_mod.ready(db=_RaisingDb(_sa(orig)))
    assert resp == {"status": "not_ready"}
    assert "pooler" not in str(resp)
    assert "tenant" not in str(resp)
