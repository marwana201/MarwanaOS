"""Admin invitation management — /api/v1/admin/invitations/*

Aggregate overview, search/filter, detail with audit history, and
revocation of pending *platform* invitations. Admins never see tokens,
never accept on behalf of users, and get no document-content access.
Every mutation is recorded via the admin audit trail.
"""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy.orm import Session as DbSession

from api.admin_deps import AdminContext, get_current_admin
from app.db import get_db
from schemas.invitations import RevokeRequest
from services import invitation_service as inv_svc
from services.admin_auth_service import record_event
from services.invitation_service import InvitationError
from models.admin_event import AdminEventType

router = APIRouter(prefix="/admin/invitations", tags=["admin-invitations"])


def _fail(e: InvitationError) -> None:
    code_map = {
        "not_found": status.HTTP_404_NOT_FOUND,
        "forbidden": status.HTTP_403_FORBIDDEN,
        "invitation_closed": status.HTTP_409_CONFLICT,
        "invitation_unavailable": status.HTTP_404_NOT_FOUND,
    }
    sc = code_map.get(e.code, status.HTTP_400_BAD_REQUEST)
    raise HTTPException(sc, {"code": e.code, "message": e.message})


@router.get("/overview")
def overview(ctx: AdminContext = Depends(get_current_admin),
             db: DbSession = Depends(get_db)):
    return inv_svc.admin_overview(db)


@router.get("")
def listing(invitation_type: str | None = None,
            status_filter: str | None = None,
            q: str | None = None,
            page: int = 1, page_size: int = 50,
            ctx: AdminContext = Depends(get_current_admin),
            db: DbSession = Depends(get_db)):
    page_size = min(max(page_size, 1), 100)
    return inv_svc.admin_list(
        db, invitation_type=invitation_type,
        status=status_filter, q=q, page=page, page_size=page_size)


@router.get("/{invitation_id}")
def detail(invitation_id: str,
           ctx: AdminContext = Depends(get_current_admin),
           db: DbSession = Depends(get_db)):
    try:
        return inv_svc.admin_detail(db, invitation_id)
    except InvitationError as e:
        _fail(e)


@router.post("/{invitation_id}/revoke")
def revoke(invitation_id: str, body: RevokeRequest,
           request: Request,
           ctx: AdminContext = Depends(get_current_admin),
           db: DbSession = Depends(get_db)):
    try:
        inv = inv_svc.admin_revoke(db, ctx.admin, invitation_id,
                                   body.reason)
    except InvitationError as e:
        record_event(
            db, AdminEventType.AUTHORIZATION_DENIED, ctx.admin.id,
            target_type="invitation", target_id=invitation_id,
            result="denied", reason=e.code)
        db.commit()
        _fail(e)
    record_event(
        db, "invitation_admin_revoked", ctx.admin.id,
        target_type="invitation", target_id=inv.id,
        detail={"type": inv.invitation_type})
    db.commit()
    return {"ok": True, "status": inv.status}
