"""Health and readiness endpoints."""

from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy import text
from sqlalchemy.orm import Session as DbSession

from app.db import get_db

router = APIRouter(tags=["health"])


@router.get("/health")
def health() -> dict:
    """Liveness: process is up. Does not touch the database."""
    return {"status": "ok"}


@router.get("/ready")
def ready(db: DbSession = Depends(get_db)) -> dict:
    """Readiness: database reachable and schema migrated.

    Never echoes exception details — driver errors can contain the
    database URL (with credentials) or filesystem paths.
    """
    try:
        db.execute(text("SELECT 1 FROM users LIMIT 1"))
        return {"status": "ready"}
    except Exception:  # noqa: BLE001 — readiness must not raise or leak
        return {"status": "not_ready"}
