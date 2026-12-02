"""Admin collaboration oversight — /api/v1/admin/collaboration/*

Aggregate operational metrics only: document/session/op/version
counts and connection health. Administrators get NO document content,
no operation payloads, no participant identities beyond counts.
"""

from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session as DbSession

from api.admin_deps import AdminContext, get_current_admin
from app.db import get_db
from services import collab_service as cs
from services.admin_auth_service import record_event

router = APIRouter(prefix="/admin/collaboration",
                   tags=["admin-collaboration"])


@router.get("/overview")
def overview(ctx: AdminContext = Depends(get_current_admin),
             db: DbSession = Depends(get_db)):
    record_event(db, "collab_overview_viewed", ctx.admin.id,
                 detail={"action": "collab_overview"})
    db.commit()
    return cs.overview(db)
