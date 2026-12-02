"""Public invitation landing endpoint — /api/v1/public/invitations/{token}

Unauthenticated: the unguessable token is the credential; only its
hash is stored. Every failure mode returns the same
``invitation_unavailable`` 404 — the endpoint is not an oracle for
whether an invitation, account or document exists.
"""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy.orm import Session as DbSession

from app.config import get_settings
from app.db import get_db
from schemas.invitations import PublicInvitationOut
from security.rate_limit import limiter
from services import invitation_service as inv_svc
from services.invitation_service import InvitationError

router = APIRouter(prefix="/public/invitations", tags=["public-invitations"])


@router.get("/{token}", response_model=PublicInvitationOut)
def public_info(token: str, request: Request,
                db: DbSession = Depends(get_db)):
    settings = get_settings()
    ip = request.client.host if request.client else "unknown"
    allowed, retry = limiter.check(
        f"invite_token:{ip}",
        settings.rate_limit_invite_token_per_minute, 60)
    if not allowed:
        raise HTTPException(
            status.HTTP_429_TOO_MANY_REQUESTS,
            detail={"code": "rate_limited",
                    "message": "Too many attempts. Try again later."},
            headers={"Retry-After": str(retry)})
    try:
        return inv_svc.public_info(db, token)
    except InvitationError as e:
        if e.code == "invitation_unavailable":
            raise HTTPException(
                status.HTTP_404_NOT_FOUND,
                {"code": "invitation_unavailable",
                 "message": "This invitation is not available."})
        raise HTTPException(status.HTTP_400_BAD_REQUEST,
                            {"code": e.code, "message": e.message})
