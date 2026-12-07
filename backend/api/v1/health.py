"""Health and readiness endpoints."""

from __future__ import annotations

import errno
import logging
import socket
import ssl

from fastapi import APIRouter, Depends
from sqlalchemy import text
from sqlalchemy.exc import (
    DBAPIError, InterfaceError, OperationalError, ProgrammingError,
    TimeoutError as SATimeoutError,
)
from sqlalchemy.orm import Session as DbSession

from app.db import get_db

router = APIRouter(tags=["health"])
_log = logging.getLogger("marwanaos")


@router.get("/health")
def health() -> dict:
    """Liveness: process is up. Does not touch the database."""
    return {"status": "ok"}


# Postgres SQLSTATE classes (first two chars of the 5-char code) mapped to
# safe diagnostic categories. SQLSTATEs are fixed protocol identifiers —
# they never contain hostnames, usernames, passwords or URLs.
_SQLSTATE_CATEGORIES = {
    "08": "connection_failure",      # connection exception
    "28": "authentication_failure",  # invalid authorization
    "3D": "database_unavailable",     # invalid catalog name
    "42": "schema_error",             # undefined table/column etc.
    "53": "permission_denied",
    "55": "database_unavailable",     # object not in prerequisite state
    "57": "database_unavailable",     # operator intervention / shutdown
    "58": "system_error",
}

_SQLSTATE_EXACT = {
    "42P01": "missing_relation",
    "42703": "missing_column",
    "3D000": "database_not_found",
}

# Transport-level failure classes, checked against every exception in
# the chain (SQLAlchemy wrapper -> .orig DBAPI error -> __cause__ /
# __context__ socket/ssl errors). Order matters: more specific classes
# first. All matches are by exception TYPE only — never by message.
_TRANSPORT_CHECKS = (
    (socket.gaierror, "dns_failure"),
    (ssl.SSLError, "tls_error"),
    (ConnectionRefusedError, "connection_refused"),
    (TimeoutError, "connect_timeout"),
    (ConnectionResetError, "connection_reset"),
    (ConnectionAbortedError, "connection_aborted"),
)

# OSError errnos for unreachable networks (values differ per platform,
# so both the errno-module name and the common numeric values are used).
_NET_UNREACHABLE_ERRNOS = {
    getattr(errno, "ENETUNREACH", 101),
    getattr(errno, "EHOSTUNREACH", 113),
    getattr(errno, "ENETDOWN", 100),
}

_CHAIN_LIMIT = 16


def _iter_chain(exc: BaseException):
    """Yield exc plus its DBAPI ``orig``, ``__cause__`` and
    ``__context__`` chain — bounded and cycle-safe."""
    seen: set[int] = set()
    stack = [exc]
    while stack and len(seen) < _CHAIN_LIMIT:
        cur = stack.pop()
        if cur is None or id(cur) in seen:
            continue
        seen.add(id(cur))
        yield cur
        nxt = (getattr(cur, "__cause__", None)
               or getattr(cur, "__context__", None))
        if nxt is not None:
            stack.append(nxt)
        orig = getattr(cur, "orig", None)
        if orig is not None and orig is not cur:
            stack.append(orig)


def _transport_diagnostic(exc: BaseException) -> tuple[str, str]:
    """Return ``(category, cause_class_name)`` for transport failures.

    Walks the full exception chain for socket/SSL/OSError types. Returns
    ``("", "")`` when nothing transport-specific is found. Class names
    like ``gaierror`` or ``SSLError`` are safe to log; messages are not
    inspected at all.
    """
    for node in _iter_chain(exc):
        for cls, category in _TRANSPORT_CHECKS:
            if isinstance(node, cls):
                return category, type(node).__name__
        if (isinstance(node, OSError)
                and node.errno in _NET_UNREACHABLE_ERRNOS):
            return "network_unreachable", type(node).__name__
    return "", ""


# psycopg3 raises this dedicated class (subclass of OperationalError)
# only for connect-timeouts — CancellationTimeout is deliberately NOT
# mapped here because it also covers query cancellation.
_PSYCOPG_CONNECT_TIMEOUT = "ConnectionTimeout"

_DRIVER_NAME_MAX = 80


def _driver_name(exc: BaseException) -> str:
    """``module.ClassName`` of the DBAPI original exception — the key
    discriminator between e.g. ``sqlite3.OperationalError`` (fallback)
    and ``psycopg.OperationalError`` / ``psycopg.errors.ConnectionTimeout``
    (real Postgres attempt). Class metadata only; messages are never
    inspected. Returns ``-`` when no usable orig exists."""
    orig = getattr(exc, "orig", None)
    if not isinstance(orig, BaseException):
        return "-"
    name = f"{type(orig).__module__}.{type(orig).__name__}"
    return name[:_DRIVER_NAME_MAX]


# Startup-phase rejections (pooler FATAL / auth) carry NO SQLSTATE in
# psycopg3 — the only carrier is the exception text. The text is
# inspected IN MEMORY ONLY and matched against this strict allowlist of
# fixed protocol phrases; the message itself is never logged, returned,
# or included in any output.
_STARTUP_SIGNATURES = (
    # Supabase pooler / pgbouncer tenant routing rejection.
    ("pooler_missing_tenant", ("enoidentifier", "no tenant identifier")),
    # PostgreSQL authentication rejection without a SQLSTATE.
    ("authentication_failure",
     ("password authentication failed", "authentication failed")),
    # Database named in the startup packet does not exist.
    ("database_not_found", ('database "', "does not exist")),
)

# Any startup FATAL that reached the server but matched no specific
# signature above.
_STARTUP_FATAL_MARKER = "fatal"


def _startup_signature(exc: BaseException) -> str:
    """Return a safe category for a recognized server startup rejection.

    Inspects ``str()`` of the DBAPI original (and the wrapper) purely in
    memory against fixed allowlisted phrases. Returns ``""`` when no
    signature matches. The message text is never propagated.
    """
    orig = getattr(exc, "orig", None)
    text = ""
    for candidate in (orig, exc):
        if candidate is None:
            continue
        try:
            text = str(candidate)
        except Exception:  # noqa: BLE001 — str() must never break logging
            text = ""
        if text:
            break
    if not text:
        return ""
    low = text.lower()
    for category, needles in _STARTUP_SIGNATURES:
        if all(n in low for n in needles):
            return category
    if _STARTUP_FATAL_MARKER in low:
        return "pooler_startup_rejected"
    return ""


def _readiness_diagnostic(exc: BaseException) -> tuple[str, str, str]:
    """Classify a readiness failure into ``(category, cause, sqlstate)``.

    Never inspects or returns the exception message — driver errors can
    embed the database URL (with credentials), hostnames or paths.
    Only exception class names and the SQLSTATE protocol code are safe
    to log.
    """
    orig = getattr(exc, "orig", None)
    sqlstate = getattr(orig, "sqlstate", None) or getattr(orig, "pgcode", None)
    sqlstate = (
        sqlstate if isinstance(sqlstate, str) and len(sqlstate) == 5 else "")
    if sqlstate:
        if sqlstate in _SQLSTATE_EXACT:
            return _SQLSTATE_EXACT[sqlstate], "-", sqlstate
        return (_SQLSTATE_CATEGORIES.get(sqlstate[:2], "database_error"),
                "-", sqlstate)
    # No server response (no SQLSTATE): for connection-ish errors, dig
    # into the chain for the transport-level cause (DNS/refused/TLS/...).
    if isinstance(exc, (OperationalError, InterfaceError)):
        orig = getattr(exc, "orig", None)
        if (orig is not None
                and type(orig).__name__ == _PSYCOPG_CONNECT_TIMEOUT
                and type(orig).__module__.startswith("psycopg")):
            return "connect_timeout", "-", ""
        # Server responded during startup (FATAL/auth) but sent no
        # SQLSTATE — recognize allowlisted rejection signatures before
        # falling back to transport classification.
        signature = _startup_signature(exc)
        if signature:
            return signature, "-", ""
        category, cause = _transport_diagnostic(exc)
        if category:
            return category, cause, ""
    if isinstance(exc, SATimeoutError):
        return "timeout", "-", ""
    if isinstance(exc, (OperationalError, InterfaceError)):
        return "connection_failure", "-", ""
    if isinstance(exc, ProgrammingError):
        return "schema_error", "-", ""
    if isinstance(exc, DBAPIError):
        return "database_error", "-", ""
    return "unexpected_error", "-", ""


@router.get("/ready")
def ready(db: DbSession = Depends(get_db)) -> dict:
    """Readiness: database reachable and schema migrated.

    Never echoes exception details — driver errors can contain the
    database URL (with credentials) or filesystem paths. Failures are
    logged server-side as a safe category + exception class + SQLSTATE
    only (see ``_readiness_diagnostic``).
    """
    try:
        db.execute(text("SELECT 1 FROM users LIMIT 1"))
        return {"status": "ready"}
    except Exception as exc:  # noqa: BLE001 — readiness must not raise or leak
        category, cause, sqlstate = _readiness_diagnostic(exc)
        _log.warning(
            "READINESS: probe failed category=%s exc=%s cause=%s "
            "driver=%s sqlstate=%s",
            category, type(exc).__name__, cause, _driver_name(exc),
            sqlstate or "-")
        return {"status": "not_ready"}
