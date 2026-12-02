"""Admin Share overview — /api/v1/admin/share/*

Metadata counts only. Administrators get NO access to document content
or share tokens — that boundary is architectural, not configurable.
"""

from __future__ import annotations

from datetime import datetime, timezone

from fastapi import APIRouter, Depends
from sqlalchemy import func, select
from sqlalchemy.orm import Session as DbSession

from api.admin_deps import AdminContext, get_current_admin
from app.db import get_db
from models.share import (
    DocumentShare, DocumentStatus, SharedDocument, ShareLink,
)

router = APIRouter(prefix="/admin/share", tags=["admin-share"])


@router.get("/overview")
def overview(ctx: AdminContext = Depends(get_current_admin),
             db: DbSession = Depends(get_db)):
    now = datetime.now(timezone.utc)

    def _count(model, *conds):
        q = select(func.count()).select_from(model)
        for c in conds:
            q = q.where(c)
        return db.execute(q).scalar_one()

    return {
        "documents_total": _count(SharedDocument),
        "documents_active": _count(
            SharedDocument,
            SharedDocument.status == DocumentStatus.ACTIVE.value),
        "documents_archived": _count(
            SharedDocument,
            SharedDocument.status == DocumentStatus.ARCHIVED.value),
        "account_shares_active": _count(
            DocumentShare, DocumentShare.revoked_at.is_(None)),
        "account_shares_revoked": _count(
            DocumentShare, DocumentShare.revoked_at.isnot(None)),
        "links_total": _count(ShareLink),
        "links_active": _count(
            ShareLink, ShareLink.revoked_at.is_(None),
            ShareLink.expires_at.is_(None)),
        "links_revoked": _count(
            ShareLink, ShareLink.revoked_at.isnot(None)),
        "links_expired": _count(
            ShareLink, ShareLink.revoked_at.is_(None),
            ShareLink.expires_at.isnot(None),
            ShareLink.expires_at <= now),
        "links_password_protected": _count(
            ShareLink, ShareLink.password_hash.isnot(None),
            ShareLink.revoked_at.is_(None)),
        "storage_bytes": db.execute(
            select(func.coalesce(func.sum(SharedDocument.size_bytes), 0))
        ).scalar_one(),
        # Explicit boundary marker for API consumers.
        "content_access": "not_available_to_administrators",
    }
