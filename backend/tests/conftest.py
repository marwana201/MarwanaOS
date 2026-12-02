"""Pytest fixtures for the MarwanaOS Connected backend tests.

Environment variables are set BEFORE any backend import so the settings
singleton picks up the test configuration. Each test gets a fresh
in-memory-ish SQLite file and clean tables.
"""

from __future__ import annotations

import os
import sys
import tempfile
from pathlib import Path

import pytest

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

_TMP = Path(tempfile.mkdtemp(prefix="marwana_backend_tests_"))
_DB_FILE = _TMP / "test.db"

# setdefault (not assignment) so an explicit MARWANA_DATABASE_URL — e.g. a
# PostgreSQL instance for B.2 verification — can override the SQLite
# default without touching the rest of the test configuration.
os.environ.setdefault(
    "MARWANA_DATABASE_URL", f"sqlite:///{_DB_FILE.as_posix()}")
os.environ.setdefault(
    "MARWANA_JWT_SECRET",
    "test-secret-not-for-production-0123456789abcdef0123456789abcdef")
os.environ.setdefault("MARWANA_REGISTRATION_ENABLED", "true")
os.environ.setdefault("MARWANA_DEV_MODE", "true")
os.environ.setdefault("MARWANA_ACCESS_TOKEN_TTL_SECONDS", "900")
os.environ.setdefault("MARWANA_REFRESH_TOKEN_TTL_SECONDS", "3600")
# Fast argon2 for tests (still argon2id, just cheaper parameters).
os.environ.setdefault("MARWANA_ARGON2_TIME_COST", "1")
os.environ.setdefault("MARWANA_ARGON2_MEMORY_COST", "8192")
os.environ.setdefault("MARWANA_ARGON2_PARALLELISM", "1")
os.environ.setdefault(
    "MARWANA_SHARE_STORAGE_DIR", str(_TMP / "share_storage"))

from sqlalchemy import delete  # noqa: E402

from app.db import SessionLocal, engine  # noqa: E402
from models.base import Base  # noqa: E402
import models  # noqa: E402,F401 — register all tables
from models.admin import Admin  # noqa: E402
from models.admin_event import AdminEvent  # noqa: E402
from models.admin_session import AdminSession  # noqa: E402
from models.auth_event import AuthEvent  # noqa: E402
from models.email_token import EmailToken  # noqa: E402
from models.invitation import Invitation, InvitationEvent  # noqa: E402
from models.notification import (  # noqa: E402
    Notification, NotificationPreference, NotificationRecipient,
)
from models.session import Session as SessionModel  # noqa: E402
from models.workspace import (  # noqa: E402
    Project, Workspace, WorkspaceActivity, WorkspaceMember,
    WorkspaceResource,
)
from models.share import (  # noqa: E402
    DocumentEvent, DocumentShare, DocumentVersion, SharedDocument,
    ShareLink,
)
from models.collab import (  # noqa: E402
    CollabDocument, CollabOperation, CollabSnapshot,
)
from models.user import User  # noqa: E402
from security.rate_limit import limiter  # noqa: E402


@pytest.fixture(scope="session", autouse=True)
def _create_schema():
    Base.metadata.drop_all(engine)
    Base.metadata.create_all(engine)
    yield
    Base.metadata.drop_all(engine)


@pytest.fixture(autouse=True)
def _clean_tables():
    limiter.reset()
    from services.email_service import DevOutboxEmailService, email_service
    if isinstance(email_service, DevOutboxEmailService):
        email_service.clear()
    db = SessionLocal()
    try:
        for model in (CollabOperation, CollabSnapshot, CollabDocument,
                      WorkspaceActivity, WorkspaceResource, Project,
                      WorkspaceMember, Workspace,
                      InvitationEvent, Invitation,
                      AdminEvent, AdminSession, Admin,
                      DocumentEvent, DocumentVersion, DocumentShare,
                      ShareLink, SharedDocument,
                      EmailToken, SessionModel, AuthEvent, User,
                      NotificationRecipient, NotificationPreference,
                      Notification):
            db.execute(delete(model))
        db.commit()
    finally:
        db.close()
    yield


@pytest.fixture()
def db_session():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


@pytest.fixture(scope="session")
def client():
    """One TestClient for the whole session — the app is stateless per
    request (DB session per request), and ~140 per-test clients exhaust
    portal threads on Windows."""
    from fastapi.testclient import TestClient
    from app.main import create_app
    with TestClient(create_app()) as c:
        yield c


@pytest.fixture()
def register_user(client):
    """Register a user and return (tokens_dict, credentials)."""
    def _make(email="user@example.com", password="Str0ngPassw0rd!",
              display_name="Test User", username=None, age=30):
        # Default username derives from the email local part so repeated
        # registrations in one test stay unique; sanitized so reserved
        # names (admin@…, support@…) and odd local parts stay valid.
        if username is None:
            import re
            from security import usernames as un
            local = re.sub(r"[^a-z0-9_.\-]", "", email.split("@", 1)[0]
                           .lower()).strip("_.-")[:20] or "user"
            username = (local + "111")[:24].rstrip("_.-") or "user1"
            if un.validate_username(username):
                username = f"{local[:20].rstrip('_.-') or 'user'}_u1"
        r = client.post("/api/v1/auth/register", json={
            "email": email, "password": password,
            "username": username, "display_name": display_name,
            "age": age})
        assert r.status_code == 201, r.text
        return r.json(), {"email": email, "password": password,
                          "username": username, "age": age}
    return _make


@pytest.fixture()
def auth_headers(client, register_user):
    """Register + login; return dict with tokens and auth header."""
    tokens, creds = register_user()
    r = client.post("/api/v1/auth/login", json=creds)
    assert r.status_code == 200, r.text
    body = r.json()
    return {
        "access_token": body["access_token"],
        "refresh_token": body["refresh_token"],
        "headers": {"Authorization": f"Bearer {body['access_token']}"},
    }
