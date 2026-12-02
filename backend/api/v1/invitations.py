"""Authenticated invitation endpoints — /api/v1/invitations/*

Users manage invitations they sent or received. All authorization is
server-side: acceptance/decline requires being the intended recipient
(bound account or verified matching email); revoke requires being the
inviter. Token hashes are never exposed.
"""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy.orm import Session as DbSession

from api.deps import AuthContext, get_current_auth
from app.config import get_settings
from app.db import get_db
from schemas.invitations import (
    AcceptRequest, InvitationCreate, InvitationListOut, InvitationOut,
)
from security import passwords as pw
from security.rate_limit import limiter
from services import invitation_service as inv_svc
from services.invitation_service import InvitationError

router = APIRouter(prefix="/invitations", tags=["invitations"])


def _rate_limit(request: Request, bucket: str, limit: int,
                window: int) -> None:
    ip = request.client.host if request.client else "unknown"
    allowed, retry = limiter.check(f"{bucket}:{ip}", limit, window)
    if not allowed:
        raise HTTPException(
            status.HTTP_429_TOO_MANY_REQUESTS,
            detail={"code": "rate_limited",
                    "message": "Too many attempts. Try again later."},
            headers={"Retry-After": str(retry)})


def _fail(e: InvitationError) -> None:
    code_map = {
        "not_found": status.HTTP_404_NOT_FOUND,
        "forbidden": status.HTTP_403_FORBIDDEN,
        "invitation_unavailable": status.HTTP_404_NOT_FOUND,
        "invitation_closed": status.HTTP_409_CONFLICT,
        "duplicate_pending": status.HTTP_409_CONFLICT,
        "email_mismatch": status.HTTP_403_FORBIDDEN,
        "email_unverified": status.HTTP_403_FORBIDDEN,
        "account_inactive": status.HTTP_403_FORBIDDEN,
        "target_unavailable": status.HTTP_410_GONE,
        "unsupported_type": status.HTTP_400_BAD_REQUEST,
        "invalid_email": status.HTTP_400_BAD_REQUEST,
        "invalid_expiry": status.HTTP_400_BAD_REQUEST,
        "invalid_permission": status.HTTP_400_BAD_REQUEST,
        "invalid_target": status.HTTP_400_BAD_REQUEST,
        "recipient_mismatch": status.HTTP_400_BAD_REQUEST,
        "recipient_ineligible": status.HTTP_400_BAD_REQUEST,
        "invalid_recipient": status.HTTP_400_BAD_REQUEST,
        "invitations_disabled": status.HTTP_403_FORBIDDEN,
    }
    sc = code_map.get(e.code, status.HTTP_400_BAD_REQUEST)
    raise HTTPException(sc, {"code": e.code, "message": e.message})


def _invitation_out(db, inv) -> InvitationOut:
    return InvitationOut(**inv_svc._out_dict(db, inv))


# ------------------------------------------------------------ collections
@router.get("/received", response_model=InvitationListOut)
def received(page: int = 1, page_size: int = 50,
              include_closed: bool = False,
              auth: AuthContext = Depends(get_current_auth),
              db: DbSession = Depends(get_db)):
    page_size = min(max(page_size, 1), 100)
    return inv_svc.list_received(db, auth.user, page=page,
                                 page_size=page_size,
                                 include_closed=include_closed)


@router.get("/sent", response_model=InvitationListOut)
def sent(page: int = 1, page_size: int = 50,
         auth: AuthContext = Depends(get_current_auth),
         db: DbSession = Depends(get_db)):
    page_size = min(max(page_size, 1), 100)
    return inv_svc.list_sent(db, auth.user, page=page,
                             page_size=page_size)


@router.post("", response_model=dict, status_code=status.HTTP_201_CREATED)
def create(body: InvitationCreate, request: Request,
           auth: AuthContext = Depends(get_current_auth),
           db: DbSession = Depends(get_db)):
    settings = get_settings()
    _rate_limit(request, "invite_create",
                settings.rate_limit_invite_create_per_day, 86400)

    # Per-inviter daily cap (DB-backed, survives restarts).
    from datetime import datetime, timedelta, timezone
    from sqlalchemy import func, select
    from models import Invitation, InvitationStatus
    day_ago = datetime.now(timezone.utc) - timedelta(hours=24)
    recent = db.execute(
        select(func.count()).select_from(Invitation).where(
            Invitation.inviter_user_id == auth.user.id,
            Invitation.created_at >= day_ago)
    ).scalar_one()
    if recent >= settings.rate_limit_invite_create_per_day:
        raise HTTPException(
            status.HTTP_429_TOO_MANY_REQUESTS,
            detail={"code": "rate_limited",
                    "message": "Daily invitation limit reached."})

    # Resolve optional existing-account recipient server-side.
    recipient_user = None
    if body.recipient:
        from services import share_service as ss
        try:
            recipient_user = ss._resolve_recipient(db, body.recipient)
        except ss.ShareError:
            recipient_user = None
        if recipient_user is not None:
            # _resolve_recipient hides existence; for invitations we
            # still accept the email field as canonical binding.
            try:
                body.recipient_email = recipient_user.email
            except Exception:
                pass

    try:
        inv, token = inv_svc.create_invitation(
            db, invitation_type=body.invitation_type,
            recipient_email=body.recipient_email,
            inviter_user=auth.user, recipient_user=recipient_user,
            target_type=body.target_type, target_id=body.target_id,
            permission=body.permission, expires_at=body.expires_at)
    except InvitationError as e:
        _fail(e)
    inv_svc.notify_invitation_created(db, inv)
    # Dev email event for invites to addresses without an account —
    # contains no token (see services/email_service.py).
    if inv.recipient_user_id is None:
        from services.email_service import email_service
        try:
            email_service.send_invitation(
                inv.recipient_email, inv.id,
                inv_svc._inviter_name(db, inv))
        except Exception:
            pass
    db.commit()
    url = inv_svc.invite_url(db, inv, token)
    return {"invitation": inv_svc._out_dict(db, inv, viewer=auth.user),
            "url": url, "token": token}


@router.get("/{invitation_id}", response_model=InvitationOut)
def detail(invitation_id: str,
           auth: AuthContext = Depends(get_current_auth),
           db: DbSession = Depends(get_db)):
    try:
        return inv_svc.detail_for_user(db, invitation_id, auth.user)
    except InvitationError as e:
        _fail(e)


@router.post("/{invitation_id}/accept", response_model=InvitationOut)
def accept(invitation_id: str,
           auth: AuthContext = Depends(get_current_auth),
           db: DbSession = Depends(get_db)):
    try:
        inv = inv_svc.accept(db, auth.user, invitation_id=invitation_id)
    except InvitationError as e:
        # Persist the ACCEPT_FAILED audit event (claim already rolled
        # back inside the service), then report the error.
        db.commit()
        _fail(e)
    inv_svc.notify_invitation_accepted(db, inv, auth.user)
    db.commit()
    return InvitationOut(**inv_svc._out_dict(db, inv, viewer=auth.user))


@router.post("/accept-by-token", response_model=InvitationOut)
def accept_by_token(body: AcceptRequest,
                    auth: AuthContext = Depends(get_current_auth),
                    db: DbSession = Depends(get_db)):
    """Accept using the bearer token (e.g. from an email link) — the
    authenticated account must still satisfy the recipient binding."""
    if not body.token:
        raise HTTPException(status.HTTP_400_BAD_REQUEST,
                            {"code": "invalid_request",
                             "message": "token is required."})
    try:
        inv = inv_svc.accept(db, auth.user, token=body.token)
    except InvitationError as e:
        db.commit()
        _fail(e)
    inv_svc.notify_invitation_accepted(db, inv, auth.user)
    db.commit()
    return InvitationOut(**inv_svc._out_dict(db, inv, viewer=auth.user))


@router.post("/{invitation_id}/decline", response_model=InvitationOut)
def decline(invitation_id: str,
            auth: AuthContext = Depends(get_current_auth),
            db: DbSession = Depends(get_db)):
    try:
        inv = inv_svc.decline(db, auth.user, invitation_id)
    except InvitationError as e:
        _fail(e)
    inv_svc.notify_invitation_declined(db, inv, auth.user)
    db.commit()
    return InvitationOut(**inv_svc._out_dict(db, inv, viewer=auth.user))


@router.post("/{invitation_id}/revoke", response_model=InvitationOut)
def revoke(invitation_id: str,
           auth: AuthContext = Depends(get_current_auth),
           db: DbSession = Depends(get_db)):
    try:
        inv = inv_svc.revoke(db, auth.user, invitation_id)
    except InvitationError as e:
        _fail(e)
    inv_svc.notify_invitation_revoked(db, inv)
    db.commit()
    return InvitationOut(**inv_svc._out_dict(db, inv, viewer=auth.user))
