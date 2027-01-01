"""User share endpoints — /api/v1/share/*

Identity comes only from the bearer token. Ownership and share
permissions are re-checked server-side on every call; document content
is returned as base64 inside the standard JSON envelope (dev-appropriate;
a binary endpoint is a documented future optimization).
"""

from __future__ import annotations

import base64
import binascii
from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session as DbSession

from api.deps import AuthContext, client_ip, get_current_auth
from app.config import get_settings
from app.db import get_db
from models import (
    DocumentEvent, DocumentShare, SharedDocument, ShareLink, User,
)
from models.share import DocumentType
from schemas.share import (
    ContentOut, DocumentCreate, DocumentOut, EventOut, LinkCreate,
    LinkCreatedOut, LinkOut, LinkUpdate, SaveRequest, ShareCreate,
    ShareOut, SharePermissionUpdate, SharedWithMeOut, VersionOut,
)
from services import share_service as ss
from services.share_service import ShareError

router = APIRouter(prefix="/share", tags=["share"])

_STATUS = {
    "not_found": status.HTTP_404_NOT_FOUND,
    "forbidden": status.HTTP_403_FORBIDDEN,
    "share_unavailable": status.HTTP_404_NOT_FOUND,
    "share_password_required": status.HTTP_401_UNAUTHORIZED,
    "share_password_invalid": status.HTTP_401_UNAUTHORIZED,
    "invalid_permission": status.HTTP_422_UNPROCESSABLE_CONTENT,
    "invalid_recipient": status.HTTP_422_UNPROCESSABLE_CONTENT,
    "recipient_not_found": status.HTTP_422_UNPROCESSABLE_CONTENT,
    "recipient_ineligible": status.HTTP_422_UNPROCESSABLE_CONTENT,
    "unsupported_type": status.HTTP_422_UNPROCESSABLE_CONTENT,
    "invalid_content": status.HTTP_422_UNPROCESSABLE_CONTENT,
    "file_too_large": status.HTTP_413_CONTENT_TOO_LARGE,
    "storage_error": status.HTTP_500_INTERNAL_SERVER_ERROR,
    "version_conflict": status.HTTP_409_CONFLICT,
    "collaboration_managed": status.HTTP_409_CONFLICT,
    "share_revoked": status.HTTP_409_CONFLICT,
    "link_revoked": status.HTTP_409_CONFLICT,
    "invalid_expiry": status.HTTP_422_UNPROCESSABLE_CONTENT,
    "invalid_token": status.HTTP_422_UNPROCESSABLE_CONTENT,
    "token_in_use": status.HTTP_409_CONFLICT,
}


def _fail(e: ShareError) -> None:
    code = _STATUS.get(e.code, status.HTTP_400_BAD_REQUEST)
    detail: dict = {"code": e.code, "message": e.message}
    if isinstance(e, ss.SaveConflict):
        detail["current_version"] = e.current_version
    raise HTTPException(code, detail=detail)


def _b64e(raw: bytes) -> str:
    return base64.b64encode(raw).decode("ascii")


def _b64d(s: str) -> bytes:
    try:
        return base64.b64decode(s, validate=True)
    except (binascii.Error, ValueError):
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT,
                            {"code": "invalid_content",
                             "message": "Invalid base64 content."})


def _get_doc_or_404(db: DbSession, doc_id: str) -> SharedDocument:
    doc = db.get(SharedDocument, doc_id)
    if doc is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND,
                            {"code": "not_found"})
    return doc


def _meta(db: DbSession, doc: SharedDocument, user: User) -> dict:
    perm = ss.effective_permission(db, doc, user)
    if perm is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND,
                            {"code": "not_found"})
    return ss.document_meta(db, doc, perm)


# ---------------------------------------------------------------------------
# Documents
# ---------------------------------------------------------------------------

@router.get("/config")
def share_config(auth: AuthContext = Depends(get_current_auth)):
    """WP-SHARE-07: publicatie-config voor de desktop ('early link').

    Geeft de officiële publieke basis-URL terug waarmee de desktop de
    deel-link direct kan opbouwen — nog voordat de backend (Render
    cold start) de publicatie heeft bevestigd. Bevat geen secrets.
    """
    return {"public_base_url":
            get_settings().share_public_base_url.rstrip("/")}


@router.get("/documents", response_model=list[DocumentOut])
def list_documents(auth: AuthContext = Depends(get_current_auth),
                   db: DbSession = Depends(get_db)):
    return [_meta_out(db, d, auth.user)
            for d in ss.list_own(db, auth.user)]


def _meta_out(db, doc, user) -> DocumentOut:
    perm = ss.effective_permission(db, doc, user) or "owner"
    return DocumentOut(**ss.document_meta(db, doc, perm))


@router.get("/documents/shared-with-me",
            response_model=list[SharedWithMeOut])
def shared_with_me(auth: AuthContext = Depends(get_current_auth),
                   db: DbSession = Depends(get_db)):
    out = []
    for row in ss.list_shared_with_me(db, auth.user):
        d = row["document"]
        out.append(SharedWithMeOut(
            id=d.id, doc_type=d.doc_type, filename=d.filename,
            display_name=d.display_name, size_bytes=d.size_bytes,
            current_version=d.current_version,
            permission=row["permission"],
            owner_user_id=row["owner_user_id"]))
    return out


@router.post("/documents", response_model=DocumentOut,
             status_code=status.HTTP_201_CREATED)
def create_document(body: DocumentCreate,
                    auth: AuthContext = Depends(get_current_auth),
                    db: DbSession = Depends(get_db)):
    content = _b64d(body.content_base64)
    try:
        doc = ss.create_document(
            db, auth.user, doc_type=body.doc_type,
            filename=body.filename, display_name=body.display_name or "",
            content=content, publish_mode=body.publish_mode,
            client_token=body.client_token)
    except ShareError as e:
        _fail(e)
    db.commit()
    return _meta_out(db, doc, auth.user)


@router.get("/documents/{doc_id}", response_model=DocumentOut)
def get_document(doc_id: str,
                 auth: AuthContext = Depends(get_current_auth),
                 db: DbSession = Depends(get_db)):
    doc = _get_doc_or_404(db, doc_id)
    return _meta_out_or_deny(db, doc, auth.user)


def _meta_out_or_deny(db, doc, user) -> DocumentOut:
    perm = ss.effective_permission(db, doc, user)
    if perm is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND,
                            {"code": "not_found"})
    return DocumentOut(**ss.document_meta(db, doc, perm))


@router.get("/documents/{doc_id}/content", response_model=ContentOut)
def get_content(doc_id: str,
                auth: AuthContext = Depends(get_current_auth),
                db: DbSession = Depends(get_db)):
    doc = _get_doc_or_404(db, doc_id)
    try:
        ss.require_access(db, doc, auth.user, "viewer")
        content, version = ss.read_content(db, doc)
    except ShareError as e:
        _fail(e)
    return ContentOut(content_base64=_b64e(content), version=version)


@router.put("/documents/{doc_id}/content", response_model=ContentOut)
def save_content(doc_id: str, body: SaveRequest,
                 auth: AuthContext = Depends(get_current_auth),
                 db: DbSession = Depends(get_db)):
    doc = _get_doc_or_404(db, doc_id)
    content = _b64d(body.content_base64)
    try:
        ss.require_access(db, doc, auth.user, "editor")
        actor = ("owner" if doc.owner_user_id == auth.user.id
                 else f"share:{auth.user.id}")
        ver = ss.save_content(db, doc, content,
                              base_version=body.base_version,
                              actor=actor)
    except ShareError as e:
        _fail(e)
    db.commit()
    return ContentOut(content_base64=body.content_base64,
                      version=ver.version_no)


@router.post("/documents/{doc_id}/archive", response_model=DocumentOut)
def archive_document(doc_id: str,
                     auth: AuthContext = Depends(get_current_auth),
                     db: DbSession = Depends(get_db)):
    doc = _get_doc_or_404(db, doc_id)
    try:
        ss.archive_document(db, doc, auth.user)
    except ShareError as e:
        _fail(e)
    db.commit()
    return _meta_out(db, doc, auth.user)


@router.get("/documents/{doc_id}/versions",
            response_model=list[VersionOut])
def list_versions(doc_id: str,
                  auth: AuthContext = Depends(get_current_auth),
                  db: DbSession = Depends(get_db)):
    doc = _get_doc_or_404(db, doc_id)
    try:
        ss.require_access(db, doc, auth.user, "viewer")
    except ShareError as e:
        _fail(e)
    return [VersionOut(version_no=v.version_no, size_bytes=v.size_bytes,
                       created_by=v.created_by,
                       created_at=v.created_at)
            for v in ss.list_versions(db, doc)]


@router.get("/documents/{doc_id}/events",
            response_model=list[EventOut])
def list_events(doc_id: str,
                auth: AuthContext = Depends(get_current_auth),
                db: DbSession = Depends(get_db)):
    doc = _get_doc_or_404(db, doc_id)
    if doc.owner_user_id != auth.user.id:
        raise HTTPException(status.HTTP_404_NOT_FOUND,
                            {"code": "not_found"})
    rows = db.query(DocumentEvent).filter(
        DocumentEvent.document_id == doc.id
    ).order_by(DocumentEvent.created_at.desc()).limit(100).all()
    return rows


# ---------------------------------------------------------------------------
# Account shares
# ---------------------------------------------------------------------------

def _owned_doc(db: DbSession, doc_id: str, user: User) -> SharedDocument:
    doc = _get_doc_or_404(db, doc_id)
    if doc.owner_user_id != user.id:
        raise HTTPException(status.HTTP_404_NOT_FOUND,
                            {"code": "not_found"})
    return doc


@router.get("/documents/{doc_id}/shares", response_model=list[ShareOut])
def list_shares(doc_id: str,
                auth: AuthContext = Depends(get_current_auth),
                db: DbSession = Depends(get_db)):
    doc = _owned_doc(db, doc_id, auth.user)
    return [ShareOut(**s) for s in ss.list_shares(db, doc)]


@router.post("/documents/{doc_id}/shares", response_model=ShareOut,
             status_code=status.HTTP_201_CREATED)
def create_share(doc_id: str, body: ShareCreate,
                 auth: AuthContext = Depends(get_current_auth),
                 db: DbSession = Depends(get_db)):
    doc = _owned_doc(db, doc_id, auth.user)
    try:
        share = ss.create_share(db, doc, auth.user,
                                recipient=body.recipient,
                                permission=body.permission)
    except ShareError as e:
        _fail(e)
    db.commit()
    for s in ss.list_shares(db, doc):
        if s["id"] == share.id:
            return ShareOut(**s)
    raise HTTPException(status.HTTP_500_INTERNAL_SERVER_ERROR)


@router.patch("/documents/{doc_id}/shares/{share_id}",
              response_model=ShareOut)
def update_share(doc_id: str, share_id: str, body: SharePermissionUpdate,
                 auth: AuthContext = Depends(get_current_auth),
                 db: DbSession = Depends(get_db)):
    doc = _owned_doc(db, doc_id, auth.user)
    share = db.get(DocumentShare, share_id)
    if share is None or share.document_id != doc.id:
        raise HTTPException(status.HTTP_404_NOT_FOUND,
                            {"code": "not_found"})
    try:
        ss.update_share_permission(db, share, auth.user,
                                   body.permission)
    except ShareError as e:
        _fail(e)
    db.commit()
    for s in ss.list_shares(db, doc):
        if s["id"] == share.id:
            return ShareOut(**s)
    raise HTTPException(status.HTTP_404_NOT_FOUND,
                        {"code": "not_found"})


@router.delete("/documents/{doc_id}/shares/{share_id}")
def revoke_share(doc_id: str, share_id: str,
                 auth: AuthContext = Depends(get_current_auth),
                 db: DbSession = Depends(get_db)):
    doc = _owned_doc(db, doc_id, auth.user)
    share = db.get(DocumentShare, share_id)
    if share is None or share.document_id != doc.id:
        raise HTTPException(status.HTTP_404_NOT_FOUND,
                            {"code": "not_found"})
    try:
        ss.revoke_share(db, share, auth.user)
    except ShareError as e:
        _fail(e)
    db.commit()
    return {"ok": True}


# ---------------------------------------------------------------------------
# Share links
# ---------------------------------------------------------------------------

@router.get("/documents/{doc_id}/links", response_model=list[LinkOut])
def list_links(doc_id: str,
               auth: AuthContext = Depends(get_current_auth),
               db: DbSession = Depends(get_db)):
    doc = _owned_doc(db, doc_id, auth.user)
    return [LinkOut(**l) for l in ss.list_links(db, doc)]


@router.post("/documents/{doc_id}/links", response_model=LinkCreatedOut,
             status_code=status.HTTP_201_CREATED)
def create_link(doc_id: str, body: LinkCreate,
                auth: AuthContext = Depends(get_current_auth),
                db: DbSession = Depends(get_db)):
    doc = _owned_doc(db, doc_id, auth.user)
    try:
        link, token = ss.create_link(
            db, doc, auth.user, permission=body.permission,
            password=body.password, expires_at=body.expires_at,
            token=body.token)
    except ShareError as e:
        _fail(e)
    db.commit()
    base = get_settings().share_public_base_url.rstrip("/")
    # WP-SHARE-02: canonieke publieke route is /les/<token> (website);
    # de backend bedient /les/ zelf ook (dev/back-compat).
    return LinkCreatedOut(link=ss._link_out(link),
                          url=f"{base}/les/{token}", token=token)


@router.patch("/documents/{doc_id}/links/{link_id}", response_model=LinkOut)
def update_link(doc_id: str, link_id: str, body: LinkUpdate,
                auth: AuthContext = Depends(get_current_auth),
                db: DbSession = Depends(get_db)):
    doc = _owned_doc(db, doc_id, auth.user)
    link = db.get(ShareLink, link_id)
    if link is None or link.document_id != doc.id:
        raise HTTPException(status.HTTP_404_NOT_FOUND,
                            {"code": "not_found"})
    try:
        ss.update_link(
            db, link, auth.user, permission=body.permission,
            expires_at=body.expires_at, set_expires=body.set_expires,
            password=body.password, clear_password=body.clear_password,
            gallery_listed=body.gallery_listed)
    except ShareError as e:
        _fail(e)
    db.commit()
    return LinkOut(**ss._link_out(link))


@router.delete("/documents/{doc_id}/links/{link_id}")
def revoke_link(doc_id: str, link_id: str,
                auth: AuthContext = Depends(get_current_auth),
                db: DbSession = Depends(get_db)):
    doc = _owned_doc(db, doc_id, auth.user)
    link = db.get(ShareLink, link_id)
    if link is None or link.document_id != doc.id:
        raise HTTPException(status.HTTP_404_NOT_FOUND,
                            {"code": "not_found"})
    try:
        ss.revoke_link(db, link, auth.user)
    except ShareError as e:
        _fail(e)
    db.commit()
    return {"ok": True}
