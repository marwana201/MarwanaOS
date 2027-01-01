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

import asyncio
import base64
import json
import queue as _queue

from fastapi import APIRouter, Depends, Header, HTTPException, Request, status
from fastapi.responses import StreamingResponse
from sqlalchemy.orm import Session as DbSession

from api.deps import client_ip
from app.db import get_db
from schemas.collab import (
    GuestHeartbeat, GuestJoin, GuestLeave, GuestOps,
)
from schemas.share import (
    ContentOut, GalleryOut, PublicContentOut, PublicMetaOut, SaveRequest,
)
from security.rate_limit import limiter
from services import collab_events, share_service as ss
from services.collab_guest import (
    CollabError as GuestCollabError, clean_guest_name, doc_for_link,
    guest_heartbeat, guest_join, guest_leave, guest_operations,
    guest_ops, guest_state,
)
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
                window: int, scope: str = "") -> None:
    ip = client_ip(request) or "unknown"
    # scope (bijv. session_id of token-hash) maakt het bucket
    # per-deelnemer i.p.v. per-IP — CAST/IP-shared netwerken zou
    # anders al bij een paar cursors tegen het limiet lopen.
    key = f"{bucket}:{ip}:{scope[:48]}" if scope else f"{bucket}:{ip}"
    allowed, retry = limiter.check(key, limit, window)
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


# ---------------------------------------------------------------------------
# WP-COLLAB-D — anonieme live-samenwerking via de publieke link.
# De link (token/gallery_ref + wachtwoord) is de credential; guests
# krijgen een synthetische actor-id en pollen state/ops/participants.
# Writes vereisen link.permission == 'editor' (zelfde als PUT content).
# ---------------------------------------------------------------------------

def _guest_fail(e: GuestCollabError, request: Request,
                token: str) -> None:
    code = e.code
    if code == "collab_unavailable":
        raise HTTPException(status.HTTP_404_NOT_FOUND,
                            {"code": code, "message": e.message})
    if code == "session_expired":
        raise HTTPException(status.HTTP_409_CONFLICT,
                            {"code": code, "message": e.message})
    if code == "resync_required":
        raise HTTPException(status.HTTP_409_CONFLICT,
                            {"code": code, "message": e.message,
                             "current_revision": e.current_revision})
    if code == "forbidden":
        raise HTTPException(status.HTTP_403_FORBIDDEN,
                            {"code": code, "message": e.message})
    if code in ("share_unavailable", "share_password_required",
                "share_password_invalid"):
        _fail(ShareError(code, e.message), request, token)
    raise HTTPException(status.HTTP_400_BAD_REQUEST,
                        {"code": code, "message": e.message})


def _guest_doc(db: DbSession, token: str, password: str | None,
               request: Request):
    try:
        return doc_for_link(db, token, password)
    except GuestCollabError as e:
        _guest_fail(e, request, token)


@router.post("/{token}/collab/session")
def guest_join_session(token: str, body: GuestJoin, request: Request,
                       x_share_password: str | None = Header(None),
                       db: DbSession = Depends(get_db)):
    """Join als named guest. Per-IP limiet ruim genoeg voor een
    klas die tegelijk binnenkomt via dezelfde NAT."""
    _rate_limit(request, "collabjoin", 30, 60)
    cdoc, link, perm = _guest_doc(db, token, x_share_password, request)
    try:
        name = clean_guest_name(body.name)
        out = guest_join(db, cdoc, name, body.state, perm)
        db.commit()
    except GuestCollabError as e:
        db.rollback()
        _guest_fail(e, request, token)
    return {**out, "permission": perm}


def _collab_view_rl(request: Request, token: str) -> None:
    """Read-polls (state/operations/participants) per IP+link.
    Cursor-vloei vereist snellere polls dan shareview's 60/min.
    Budget dekt ~8 guests op één IP (ieder ~400 polls/min:
    ops 450/250ms + presence 250ms); ops/heartbeat-polls hebben
    eigen per-sessie buckets."""
    _rate_limit(request, "collabview", 3600, 60,
                scope=ss.hash_token(token)[:16])


def _collab_session_rl(request: Request, session_id: str,
                       bucket: str, limit: int) -> None:
    """Writes/presence per IP+sessie — sessie-id is unguessable en
    voorkomt dat een volle klas op één IP elkaars budget opeet."""
    _rate_limit(request, bucket, limit, 60,
                scope=(session_id or "anonymous")[:48])


@router.get("/{token}/collab/state")
def guest_collab_state(token: str, request: Request,
                       x_share_password: str | None = Header(None),
                       db: DbSession = Depends(get_db)):
    _collab_view_rl(request, token)
    cdoc, _link, _perm = _guest_doc(db, token, x_share_password, request)
    return guest_state(db, cdoc)


@router.get("/{token}/collab/operations")
def guest_collab_operations(token: str, request: Request,
                            after_seq: int = 0,
                            x_share_password: str | None = Header(None),
                            db: DbSession = Depends(get_db)):
    _collab_view_rl(request, token)
    cdoc, _link, _perm = _guest_doc(db, token, x_share_password, request)
    return guest_operations(db, cdoc, max(0, int(after_seq)))


@router.get("/{token}/collab/participants")
def guest_collab_participants(token: str, request: Request,
                              x_share_password: str | None = Header(None),
                              db: DbSession = Depends(get_db)):
    _collab_view_rl(request, token)
    cdoc, _link, _perm = _guest_doc(db, token, x_share_password, request)
    from services import collab_events
    return {"participants": collab_events.participants(cdoc.id)}


@router.post("/{token}/collab/heartbeat")
def guest_collab_heartbeat(token: str, body: GuestHeartbeat,
                           request: Request,
                           x_share_password: str | None = Header(None),
                           db: DbSession = Depends(get_db)):
    _collab_session_rl(request, body.session_id, "collabhb", 700)
    cdoc, _link, perm = _guest_doc(db, token, x_share_password, request)
    try:
        return guest_heartbeat(db, cdoc, body.session_id, body.state,
                               body.cursor, perm)
    except GuestCollabError as e:
        _guest_fail(e, request, token)


@router.post("/{token}/collab/leave")
def guest_collab_leave(token: str, body: GuestLeave,
                       request: Request,
                       x_share_password: str | None = Header(None),
                       db: DbSession = Depends(get_db)):
    _collab_session_rl(request, body.session_id, "collableave", 120)
    cdoc, _link, _perm = _guest_doc(db, token, x_share_password, request)
    if body.session_id:
        guest_leave(db, cdoc, body.session_id)
        db.commit()
    return {"left": True}


@router.get("/{token}/collab/events")
def guest_collab_events(token: str, request: Request,
                              session_id: str = "",
                              x_share_password: str | None = Header(None),
                              db: DbSession = Depends(get_db)):
    """Guest SSE-stream: collab.ops / collab.presence / collab.cursor
    events voor deze sessie. De session_id (uit de join-response) is
    de credential — events zijn hints; de ops-log blijft autoriteit.
    Clients pollen als fallback als de stream niet beschikbaar is
    (bijv. proxies die streaming niet doorlaten)."""
    _rate_limit(request, "collabsse", 30, 60)
    cdoc, _link, _perm = _guest_doc(db, token, x_share_password, request)
    rec = collab_events.session_record(cdoc.id, session_id)
    if rec is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND,
                            {"code": "session_expired",
                             "message": "Guest session is not active."})
    uid = str(rec.get("user_id") or "")
    q = collab_events.subscribe(uid)
    # StreamingResponse houdt de request open — de yield-dependency
    # zou de db-session (en z'n SQLite-lock) pas na afloop sluiten.
    # Vroeg closen: validatie is klaar, de stream zelf gebruikt geen db.
    db.close()

    async def _gen():
        missed = 0
        try:
            yield 'data: {"type": "connected"}\n\n'
            while True:
                try:
                    evt = await asyncio.to_thread(q.get, True, 25)
                    # Only events for THIS doc (uid is per-doc uniquely
                    # for guests, maar filter is gratiscertainheid).
                    if evt.get("document_id") in (None, cdoc.id):
                        yield f"data: {json.dumps(evt)}\n\n"
                    missed = 0
                except _queue.Empty:
                    missed += 1
                    yield ": heartbeat\n\n"
                    # sessie-expiry detecteren: heartbeat stopt →
                    # na ~2min zonder heartbeat de stream sluiten
                    # i.p.v. een dode connectie oneindig open te houden
                    if missed >= 5 and collab_events.session_record(
                            cdoc.id, session_id) is None:
                        return
        finally:
            collab_events.unsubscribe(uid, q)

    return StreamingResponse(
        _gen(), media_type="text/event-stream",
        headers={"Cache-Control": "no-cache",
                 "X-Accel-Buffering": "no"})


@router.post("/{token}/collab/ops")
def guest_collab_ops(token: str, body: GuestOps, request: Request,
                     x_share_password: str | None = Header(None),
                     db: DbSession = Depends(get_db)):
    _collab_session_rl(request, body.session_id, "collabops", 120)
    cdoc, link, perm = _guest_doc(db, token, x_share_password, request)
    try:
        return guest_ops(db, cdoc, perm, body.session_id,
                         [o.model_dump() for o in body.ops],
                         body.base_revision)
    except GuestCollabError as e:
        db.rollback()
        _guest_fail(e, request, token)
