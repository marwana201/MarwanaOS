"""Public share-link endpoints — /api/v1/public/share/{token}/*

Unauthenticated by design: the unguessable token *is* the credential.
Only its SHA-256 hash is stored. All failure modes that aren't 'wrong
password' collapse to ``share_unavailable`` — the API is not an oracle
for whether a document or link exists.

Password-protected links take the password via the ``X-Share-Password``
header (never the URL) on every request; the server re-verifies each
time and rate-limits attempts per IP+token.
"""

from __future__ import annotations

import base64

from fastapi import APIRouter, Depends, Header, HTTPException, Request, status
from sqlalchemy.orm import Session as DbSession

from api.deps import client_ip
from app.db import get_db
from schemas.share import (
    ContentOut, GalleryOut, PublicContentOut, PublicMetaOut, SaveRequest,
)
from security.rate_limit import limiter
from services import share_service as ss
from services.share_service import ShareError

router = APIRouter(prefix="/public/share", tags=["public-share"])


def _fail(e: ShareError, request: Request, token: str) -> None:
    if e.code == "share_unavailable":
        raise HTTPException(status.HTTP_404_NOT_FOUND,
                            {"code": "share_unavailable",
                             "message": "This share link is unavailable."})
    if e.code == "share_password_required":
        _pw_rate_limit(request, token, miss=True)
        raise HTTPException(status.HTTP_401_UNAUTHORIZED,
                            {"code": "share_password_required",
                             "message": "Password required."})
    if e.code == "share_password_invalid":
        _pw_rate_limit(request, token, miss=True)
        raise HTTPException(status.HTTP_401_UNAUTHORIZED,
                            {"code": "share_password_invalid",
                             "message": "Incorrect password."})
    if e.code == "version_conflict":
        raise HTTPException(status.HTTP_409_CONFLICT,
                            {"code": "version_conflict",
                             "message": e.message,
                             "current_version": e.current_version})
    if e.code == "collaboration_managed":
        raise HTTPException(status.HTTP_409_CONFLICT,
                            {"code": "collaboration_managed",
                             "message": e.message})
    if e.code == "forbidden":
        raise HTTPException(status.HTTP_403_FORBIDDEN,
                            {"code": "forbidden", "message": e.message})
    raise HTTPException(status.HTTP_400_BAD_REQUEST,
                        {"code": e.code, "message": e.message})


def _rate_limit(request: Request, bucket: str, limit: int,
                window: int) -> None:
    ip = client_ip(request) or "unknown"
    allowed, retry = limiter.check(f"{bucket}:{ip}", limit, window)
    if not allowed:
        raise HTTPException(
            status.HTTP_429_TOO_MANY_REQUESTS,
            detail={"code": "rate_limited",
                    "message": "Too many attempts. Try again later."},
            headers={"Retry-After": str(retry)})


def _pw_rate_limit(request: Request, token: str, miss: bool = False) -> None:
    """Per-IP+token password attempt limit (10/min)."""
    from app.config import get_settings
    ip = client_ip(request) or "unknown"
    # Hash the token for the bucket key — never log raw tokens.
    key = ss.hash_token(token)[:16]
    allowed, retry = limiter.check(
        f"sharepw:{ip}:{key}",
        get_settings().rate_limit_share_password_per_minute, 60)
    if not allowed:
        raise HTTPException(
            status.HTTP_429_TOO_MANY_REQUESTS,
            detail={"code": "rate_limited",
                    "message": "Too many attempts. Try again later."},
            headers={"Retry-After": str(retry)})


def _view_rate_limit(request: Request) -> None:
    from app.config import get_settings
    _rate_limit(request, "shareview",
                get_settings().rate_limit_share_view_per_minute, 60)


@router.get("/gallery", response_model=GalleryOut)
def gallery(request: Request, limit: int = 24, offset: int = 0,
            db: DbSession = Depends(get_db)):
    """WP-SHARE-26 (Community): publieke galerij-listing. MOET vóór de
    /{token}-route gedeclareerd worden — 'gallery' zou anders als
    token worden treated. Ref's zijn de bearer-refs zelf: content via
    de normale /{token}-routes (password/revocation applies there)."""
    _view_rate_limit(request)
    limit = max(1, min(int(limit), 50))
    offset = max(0, int(offset))
    return GalleryOut(**ss.gallery_listing(db, limit=limit,
                                          offset=offset))


@router.get("/{token}", response_model=PublicMetaOut)
def meta(token: str, request: Request,
         x_share_password: str | None = Header(None),
         db: DbSession = Depends(get_db)):
    _view_rate_limit(request)
    try:
        return PublicMetaOut(**ss.link_meta(
            db, token, password=x_share_password))
    except ShareError as e:
        _fail(e, request, token)


@router.get("/{token}/content", response_model=PublicContentOut)
def content(token: str, request: Request,
            x_share_password: str | None = Header(None),
            db: DbSession = Depends(get_db)):
    _view_rate_limit(request)
    try:
        raw, version, perm = ss.link_content(
            db, token, password=x_share_password)
    except ShareError as e:
        _fail(e, request, token)
    return PublicContentOut(
        content_base64=base64.b64encode(raw).decode("ascii"),
        version=version, permission=perm)


@router.put("/{token}/content", response_model=ContentOut)
def save(token: str, body: SaveRequest, request: Request,
         x_share_password: str | None = Header(None),
         db: DbSession = Depends(get_db)):
    _view_rate_limit(request)
    try:
        raw = base64.b64decode(body.content_base64, validate=True)
    except Exception:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT,
                            {"code": "invalid_content",
                             "message": "Invalid base64 content."})
    try:
        ver = ss.link_save(db, token, raw,
                           base_version=body.base_version,
                           password=x_share_password)
    except ShareError as e:
        _fail(e, request, token)
    db.commit()
    return ContentOut(content_base64=body.content_base64,
                      version=ver.version_no)
