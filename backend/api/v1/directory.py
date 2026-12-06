"""Colleague directory endpoint (WP-Connected-3)."""

from fastapi import APIRouter, Depends, Query, Request

from api.deps import AuthContext, get_current_auth
from api.v1.auth import _rate_limit
from app.db import get_db
from sqlalchemy.orm import Session as DbSession
from services import directory_service

router = APIRouter(prefix="/directory", tags=["directory"])


@router.get("/colleagues")
def colleagues(request: Request, q: str | None = Query(default=None,
                                                     max_length=80),
               auth: AuthContext = Depends(get_current_auth),
               db: DbSession = Depends(get_db)) -> dict:
    _rate_limit(request, "directory", 60, 60)
    items = directory_service.list_colleagues(db, auth.user, q=q)
    return {"colleagues": items, "count": len(items)}
