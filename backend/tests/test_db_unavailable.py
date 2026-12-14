"""DB-outage error mapping: transient SQLAlchemy failures must surface
as a clean, classifiable 503 — never an unhandled 500 and never with
leaked connection details. Data/constraint errors keep default 500.
"""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.exc import IntegrityError, OperationalError

from app.main import create_app


@pytest.fixture()
def app_with_failures():
    app = create_app()

    @app.get("/api/v1/_test_db_down")
    def _down():
        raise OperationalError("SELECT 1", {}, Exception("conn lost"))

    @app.get("/api/v1/_test_integrity")
    def _integ():
        raise IntegrityError("INSERT", {}, Exception("duplicate key"))

    with TestClient(app) as client:
        yield client


def test_operational_error_returns_503(app_with_failures):
    r = app_with_failures.get("/api/v1/_test_db_down")
    assert r.status_code == 503
    body = r.json()
    assert body["error"]["code"] == "database_unavailable"
    # No internals may leak through the error envelope.
    assert "conn lost" not in r.text
    assert "SELECT 1" not in r.text


def test_integrity_error_is_not_mapped_to_503(app_with_failures):
    """Data errors are not availability problems — they must not be
    dressed up as a transient 503 the client would retry. TestClient
    re-raises unhandled exceptions, proving no handler converted it."""
    with pytest.raises(IntegrityError):
        app_with_failures.get("/api/v1/_test_integrity")
