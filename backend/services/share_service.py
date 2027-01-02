"""Phase E — MarwanaOS Share service: documents, sharing, links.

Authorization is enforced here, server-side, on every operation:

- Only the document owner manages shares/links/archive.
- Account-share recipients get viewer/editor rights per request —
  permission is re-read from the database every call, so revocation and
  permission changes take effect immediately.
- Link access resolves ``token → sha256 hash → row``; unknown, revoked
  and expired tokens all produce the same ``share_unavailable`` error —
  no existence oracle.
- Saves are optimistic-concurrency: the client sends ``base_version``;
  a mismatch returns a structured conflict instead of overwriting.

No plaintext tokens or passwords are ever stored or returned twice.
"""

from __future__ import annotations

import hashlib
import json
import re
import secrets
import uuid
from datetime import datetime, timedelta, timezone
from typing import Any

from sqlalchemy import func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.config import get_settings
from models import (
    AccountStatus, DocumentEvent, DocumentEventType, DocumentShare,
    DocumentType, DocumentVersion, DocumentStatus, SharedDocument,
    ShareLink, SharePermission, SUPPORTED_TYPES, User,
)
from security import passwords as pw
from services import share_storage
from services.share_storage import StorageError

UTC = timezone.utc

_OK = "ok"


class ShareError(Exception):
    def __init__(self, code: str, message: str = ""):
        super().__init__(message or code)
        self.code = code
        self.message = message or code


def _utcnow() -> datetime:
    return datetime.now(UTC)


def _aware(dt: datetime | None) -> datetime | None:
    if dt is not None and dt.tzinfo is None:
        return dt.replace(tzinfo=UTC)
    return dt


def hash_token(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def _event(db: Session, document_id: str, action: str,
           actor_user_id: str | None = None,
           share_link_id: str | None = None,
           detail: dict | None = None) -> None:
    db.add(DocumentEvent(
        document_id=document_id, action=action,
        actor_user_id=actor_user_id, share_link_id=share_link_id,
        detail=detail))


# ---------------------------------------------------------------------------
# Content validation (whiteboard .mwb)
# ---------------------------------------------------------------------------

def validate_content(doc_type: str, content: bytes) -> dict[str, Any]:
    """Validate uploaded document bytes for the declared type.

    Returns parsed metadata ``{size, pages}`` for whiteboard. Raises
    ShareError with a stable code on any violation. MIME types supplied
    by clients are never trusted — content is inspected directly.
    """
    settings = get_settings()
    if len(content) > settings.share_max_bytes:
        raise ShareError("file_too_large",
                         f"Document exceeds {settings.share_max_bytes} bytes.")
    if doc_type != DocumentType.WHITEBOARD.value:
        raise ShareError("unsupported_type",
                         f"Document type '{doc_type}' is not supported.")
    try:
        text = content.decode("utf-8")
    except UnicodeDecodeError:
        raise ShareError("invalid_content",
                         "Document is not valid UTF-8 JSON.") from None
    try:
        data = json.loads(text)
    except json.JSONDecodeError:
        raise ShareError("invalid_content",
                         "Document is not valid JSON.") from None
    if not isinstance(data, dict):
        raise ShareError("invalid_content", "Document root must be an object.")
    if data.get("format") != SUPPORTED_TYPES[doc_type]:
        raise ShareError("invalid_content",
                         "Not a MarwanaOS Whiteboard document.")
    if not isinstance(data.get("pages"), list):
        raise ShareError("invalid_content", "Missing 'pages' array.")
    version = data.get("version")
    if not isinstance(version, int) or version < 1:
        raise ShareError("invalid_content", "Missing document version.")
    return {"size": len(content), "pages": len(data["pages"])}


# ---------------------------------------------------------------------------
# Documents — owner operations
# ---------------------------------------------------------------------------

def _storage_key(doc_id: str, version_no: int) -> str:
    return f"{doc_id}/v{version_no}.mwb"


def create_document(db: Session, owner: User, *, doc_type: str,
                    filename: str, display_name: str,
                    content: bytes,
                    publish_mode: str | None = None,
                    client_token: str | None = None) -> SharedDocument:
    if doc_type not in SUPPORTED_TYPES:
        raise ShareError("unsupported_type")
    if publish_mode is not None and publish_mode not in ("snapshot", "live"):
        raise ShareError("invalid_content",
                         "publish_mode must be 'snapshot' or 'live'.")
    if client_token is not None and not (
            1 <= len(client_token) <= 128
            and all(c.isalnum() or c in "-_" for c in client_token)):
        raise ShareError("invalid_content",
                         "client_token has an invalid format.")
    # WP-SHARE-07: idempotente replay — dezelfde client_token van dezelfde
    # owner levert het bestaande document op (retry na onzekere fout).
    if client_token:
        existing = db.execute(
            select(SharedDocument).where(
                SharedDocument.client_token == client_token,
                SharedDocument.owner_user_id == owner.id,
            )
        ).scalar_one_or_none()
        if existing is not None:
            return existing
    meta = validate_content(doc_type, content)
    doc = SharedDocument(
        id=uuid.uuid4().hex, owner_user_id=owner.id, doc_type=doc_type,
        filename=(filename or "document.mwb")[:255],
        display_name=(display_name or filename or "Whiteboard")[:200],
        mime_type="application/json",
        size_bytes=meta["size"], current_version=1,
        publish_mode=publish_mode,
        client_token=client_token)
    db.add(doc)
    try:
        db.flush()
    except IntegrityError:
        # Verliesrace: een concurrent verzoek met dezelfde
        # client_token won. Rol terug en lever het winnende doc.
        db.rollback()
        if client_token:
            winner = db.execute(
                select(SharedDocument).where(
                    SharedDocument.client_token == client_token,
                    SharedDocument.owner_user_id == owner.id,
                )
            ).scalar_one_or_none()
            if winner is not None:
                return winner
        raise
    key = _storage_key(doc.id, 1)
    try:
        share_storage.get_storage().put(key, content)
    except StorageError as e:
        db.rollback()
        raise ShareError("storage_error", str(e)) from e
    db.add(DocumentVersion(
        document_id=doc.id, version_no=1, storage_key=key,
        size_bytes=meta["size"], created_by=f"owner:{owner.id}"))
    _event(db, doc.id, DocumentEventType.DOCUMENT_CREATED, owner.id,
           detail={"doc_type": doc_type, "size": meta["size"]})
    return doc


def list_own(db: Session, user: User) -> list[SharedDocument]:
    return db.execute(
        select(SharedDocument)
        .where(SharedDocument.owner_user_id == user.id,
               SharedDocument.status == DocumentStatus.ACTIVE.value)
        .order_by(SharedDocument.updated_at.desc())
    ).scalars().all()


def list_shared_with_me(db: Session, user: User) -> list[dict]:
    """Documents shared to this account (active shares only)."""
    rows = db.execute(
        select(SharedDocument, DocumentShare)
        .join(DocumentShare,
              DocumentShare.document_id == SharedDocument.id)
        .where(DocumentShare.recipient_user_id == user.id,
               DocumentShare.revoked_at.is_(None),
               SharedDocument.status == DocumentStatus.ACTIVE.value,
               SharedDocument.owner_user_id != user.id)
        .order_by(SharedDocument.updated_at.desc())
    ).all()
    return [{"document": d, "permission": s.permission,
             "share_id": s.id, "owner_user_id": d.owner_user_id}
            for d, s in rows]


def get_document(db: Session, doc_id: str) -> SharedDocument | None:
    return db.get(SharedDocument, doc_id)


def _share_for(db: Session, doc_id: str, user_id: str
               ) -> DocumentShare | None:
    return db.execute(
        select(DocumentShare).where(
            DocumentShare.document_id == doc_id,
            DocumentShare.recipient_user_id == user_id,
            DocumentShare.revoked_at.is_(None))
    ).scalar_one_or_none()


def effective_permission(db: Session, doc: SharedDocument,
                         user: User) -> str | None:
    """'owner' | 'editor' | 'viewer' | None — read fresh every call."""
    if doc.owner_user_id == user.id:
        return "owner"
    share = _share_for(db, doc.id, user.id)
    if share is None:
        return None
    return share.permission


def require_access(db: Session, doc: SharedDocument, user: User,
                   minimum: str = "viewer") -> str:
    """Raise ShareError unless the user holds at least ``minimum``."""
    perm = effective_permission(db, doc, user)
    if perm is None:
        _event(db, doc.id, DocumentEventType.ACCESS_DENIED, user.id,
               detail={"needed": minimum})
        db.flush()
        raise ShareError("not_found", "Document not found.")
    rank = {"viewer": 1, "editor": 2, "owner": 3}
    if rank[perm] < rank[minimum]:
        _event(db, doc.id, DocumentEventType.ACCESS_DENIED, user.id,
               detail={"needed": minimum, "had": perm})
        db.flush()
        raise ShareError("forbidden", "Insufficient permission.")
    return perm


def document_meta(db: Session, doc: SharedDocument,
                  permission: str) -> dict[str, Any]:
    shares = db.execute(
        select(func.count()).select_from(DocumentShare)
        .where(DocumentShare.document_id == doc.id,
               DocumentShare.revoked_at.is_(None))
    ).scalar_one()
    links = db.execute(
        select(func.count()).select_from(ShareLink)
        .where(ShareLink.document_id == doc.id,
               ShareLink.revoked_at.is_(None))
    ).scalar_one()
    return {
        "id": doc.id, "doc_type": doc.doc_type,
        "filename": doc.filename, "display_name": doc.display_name,
        "mime_type": doc.mime_type, "size_bytes": doc.size_bytes,
        "current_version": doc.current_version,
        "status": doc.status, "publish_mode": doc.publish_mode,
        "owner_user_id": doc.owner_user_id,
        "permission": permission,
        "shared_account_count": shares, "active_link_count": links,
        "created_at": doc.created_at, "updated_at": doc.updated_at,
    }


def _collab_for(db: Session, doc: SharedDocument):
    """Return the active collaboration document for a whiteboard, if any.

    Phase I: once a whiteboard is collaboration-managed, the collab
    snapshot store is canonical and Share's own content blob is frozen
    at the pre-collaboration seed. Reads serve the live collab state;
    whole-document Share saves are rejected (ops are the write path).
    """
    from models.collab import CollabDocument
    return db.execute(
        select(CollabDocument).where(
            CollabDocument.resource_type == "whiteboard",
            CollabDocument.resource_id == doc.id,
            CollabDocument.status == "active")
    ).scalar_one_or_none()


def read_content(db: Session, doc: SharedDocument) -> tuple[bytes, int]:
    """Return (content, version) for the current version."""
    cdoc = _collab_for(db, doc)
    if cdoc is not None:
        from services import collab_state
        return (collab_state.state_bytes(db, cdoc),
                cdoc.current_revision)
    version = db.execute(
        select(DocumentVersion)
        .where(DocumentVersion.document_id == doc.id,
               DocumentVersion.version_no == doc.current_version)
    ).scalar_one_or_none()
    if version is None:
        raise ShareError("storage_error", "Document version missing.")
    try:
        return share_storage.get_storage().get(version.storage_key), \
            doc.current_version
    except StorageError as e:
        raise ShareError("storage_error", str(e)) from e


class SaveConflict(ShareError):
    def __init__(self, current_version: int):
        super().__init__("version_conflict",
                         "Document was modified by someone else.")
        self.current_version = current_version


def _save_via_collab(db: Session, doc: SharedDocument,
                     cdoc: Any, content: bytes, *,
                     base_version: int, actor: str):
    """Whole-doc save voor een collaboration-managed whiteboard.

    Ops zijn het live pad, maar zonder sessie was Opslaan structureel
    onmogelijk (409 collaboration_managed). Deze route doet wat
    collab_service.restore_version doet: canonieke state wordt de
    nieuwe collab-state (snapshot + revision-bump + marker-op voor
    catch-up clients + prune), zodat ops-based clients daarna gewoon
    verder werken. Concurrentie loopt op cdoc.current_revision —
    dezelfde waarde die read_content als share-version rapporteert.
    """
    from models.collab import CollabOperation, CollabSnapshotKind
    from services import collab_state

    validate_content(doc.doc_type, content)  # size/format-gate
    try:
        state = json.loads(content.decode("utf-8"))
    except Exception:
        raise ShareError("invalid_content",
                         "Document is not valid JSON.") from None
    if not isinstance(state, dict) \
            or not isinstance(state.get("pages"), list):
        raise ShareError("invalid_content",
                         "Not a valid whiteboard document.")
    if base_version != cdoc.current_revision:
        _event(db, doc.id, DocumentEventType.SAVE_CONFLICT,
               detail={"base": base_version,
                       "current": cdoc.current_revision})
        db.flush()
        raise SaveConflict(cdoc.current_revision)
    cdoc.current_revision += 1
    rev = cdoc.current_revision
    collab_state._cache[cdoc.id] = {"state": state, "revision": rev}  # noqa: SLF001
    db.add(CollabOperation(
        document_id=cdoc.id, seq=rev,
        client_op_id=f"share-save-{uuid.uuid4().hex[:20]}",
        actor_user_id=None, actor_label=actor,
        op_type="wb.doc.replace", payload={"state": state},
        base_revision=None))
    collab_state.write_snapshot(
        db, cdoc, CollabSnapshotKind.AUTO.value, None)
    collab_state.prune_old_ops(db, cdoc)
    _event(db, doc.id, DocumentEventType.DOCUMENT_UPDATED,
           detail={"version": rev, "actor": actor, "via": "collab"})
    # Live sessies krijgen de replace als op-event → clients replacen
    # hun state (collab.js/collabguest.js behandelen wb.doc.replace).
    try:
        from services import collab_service as _cs
        _cs.emit_ops(db, cdoc.id, rev, [{
            "seq": rev, "op_type": "wb.doc.replace",
            "payload": {"state": state}, "actor_label": actor}])
    except Exception:
        pass  # emit is best-effort; de state is al persistent
    from types import SimpleNamespace
    return SimpleNamespace(version_no=rev, size_bytes=len(content))


def save_content(db: Session, doc: SharedDocument, content: bytes, *,
                 base_version: int, actor: str) -> DocumentVersion:
    """Optimistic-concurrency save. Raises SaveConflict on stale base."""
    # WP-SHARE-02C: een momentopname is per definitie onveranderlijk —
    # de link moet altijd dezelfde versie blijven tonen. Live-publicaties
    # (en legacy docs zonder modus) mogen wel nieuwe versies krijgen.
    if doc.publish_mode == "snapshot":
        raise ShareError(
            "snapshot_immutable",
            "Snapshot publications are immutable; publish a new "
            "snapshot for a new version.")
    cdoc = _collab_for(db, doc)
    if cdoc is not None:
        return _save_via_collab(db, doc, cdoc, content,
                                base_version=base_version, actor=actor)
    if doc.current_version != base_version:
        _event(db, doc.id, DocumentEventType.SAVE_CONFLICT,
               detail={"base": base_version,
                       "current": doc.current_version})
        db.flush()
        raise SaveConflict(doc.current_version)
    meta = validate_content(doc.doc_type, content)
    new_version = doc.current_version + 1
    key = _storage_key(doc.id, new_version)
    ver = DocumentVersion(
        document_id=doc.id, version_no=new_version, storage_key=key,
        size_bytes=meta["size"], created_by=actor)
    db.add(ver)
    try:
        # Claim the version number first: two concurrent saves can't both
        # take the same (document_id, version_no) — the loser hits the
        # unique constraint and never touches storage, so the winner's
        # blob can't be overwritten by a stale writer.
        doc.current_version = new_version
        doc.size_bytes = meta["size"]
        db.flush()
    except IntegrityError:
        db.rollback()
        raise SaveConflict(doc.current_version) from None
    try:
        share_storage.get_storage().put(key, content)
    except StorageError as e:
        db.rollback()
        raise ShareError("storage_error", str(e)) from e
    _event(db, doc.id, DocumentEventType.DOCUMENT_UPDATED,
           detail={"version": new_version, "actor": actor})
    return ver


def archive_document(db: Session, doc: SharedDocument,
                     user: User) -> SharedDocument:
    if doc.owner_user_id != user.id:
        raise ShareError("forbidden", "Only the owner can archive.")
    doc.status = DocumentStatus.ARCHIVED.value
    _event(db, doc.id, DocumentEventType.DOCUMENT_ARCHIVED, user.id)
    return doc


def list_versions(db: Session, doc: SharedDocument) -> list[DocumentVersion]:
    return db.execute(
        select(DocumentVersion)
        .where(DocumentVersion.document_id == doc.id)
        .order_by(DocumentVersion.version_no.desc())
    ).scalars().all()


# ---------------------------------------------------------------------------
# Account-based sharing
# ---------------------------------------------------------------------------

def _resolve_recipient(db: Session, recipient: str) -> User:
    """Resolve by account UUID, username or email — server-side."""
    recipient = (recipient or "").strip()
    user = None
    if len(recipient) == 36:
        user = db.get(User, recipient)
    if user is None:
        user = db.execute(
            select(User).where(User.username == recipient.lower())
        ).scalar_one_or_none()
    if user is None:
        user = db.execute(
            select(User).where(User.email == recipient.lower())
        ).scalar_one_or_none()
    if user is None:
        raise ShareError("recipient_not_found",
                         "No eligible account matches.")
    if user.status == AccountStatus.DELETED.value:
        raise ShareError("recipient_ineligible",
                         "Account is deleted.")
    if user.status == AccountStatus.SUSPENDED.value:
        # Documented policy: suspended accounts cannot receive new shares
        # and cannot authenticate to use existing ones.
        raise ShareError("recipient_ineligible",
                         "Account is suspended.")
    return user


def list_shares(db: Session, doc: SharedDocument) -> list[dict]:
    rows = db.execute(
        select(DocumentShare, User)
        .join(User, DocumentShare.recipient_user_id == User.id)
        .where(DocumentShare.document_id == doc.id)
        .order_by(DocumentShare.created_at.desc())
    ).all()
    return [{
        "id": s.id, "permission": s.permission,
        "recipient_username": u.username,
        "recipient_user_id": u.id,
        "revoked": s.revoked_at is not None,
        "created_at": s.created_at,
    } for s, u in rows]


def create_share(db: Session, doc: SharedDocument, owner: User, *,
                 recipient: str, permission: str) -> DocumentShare:
    if doc.owner_user_id != owner.id:
        raise ShareError("forbidden", "Only the owner can share.")
    if permission not in (SharePermission.VIEWER.value,
                          SharePermission.EDITOR.value):
        raise ShareError("invalid_permission")
    target = _resolve_recipient(db, recipient)
    if target.id == owner.id:
        raise ShareError("invalid_recipient",
                         "Cannot share with yourself.")

    share = db.execute(
        select(DocumentShare).where(
            DocumentShare.document_id == doc.id,
            DocumentShare.recipient_user_id == target.id)
    ).scalar_one_or_none()
    now = _utcnow()
    granted = False
    if share is None:
        share = DocumentShare(
            id=uuid.uuid4().hex, document_id=doc.id,
            recipient_user_id=target.id, permission=permission,
            created_by_user_id=owner.id)
        db.add(share)
        granted = True
        _event(db, doc.id, DocumentEventType.SHARE_CREATED, owner.id,
               detail={"recipient": target.id, "permission": permission})
    elif share.revoked_at is not None:
        # Re-grant the same row — keeps the unique pair constraint happy
        # and preserves audit history via events.
        share.revoked_at = None
        share.revoked_by_user_id = None
        share.permission = permission
        share.created_by_user_id = owner.id
        share.updated_at = now
        granted = True
        _event(db, doc.id, DocumentEventType.SHARE_CREATED, owner.id,
               detail={"recipient": target.id, "permission": permission,
                       "regrant": True})
    else:
        share.permission = permission
        share.updated_at = now
        _event(db, doc.id,
               DocumentEventType.SHARE_PERMISSION_CHANGED, owner.id,
               detail={"recipient": target.id,
                       "permission": permission})
    db.flush()
    if granted:
        notify_share_granted(db, doc, target, permission)
    return share


def update_share_permission(db: Session, share: DocumentShare,
                            owner: User, permission: str) -> DocumentShare:
    doc = db.get(SharedDocument, share.document_id)
    if doc is None or doc.owner_user_id != owner.id:
        raise ShareError("forbidden", "Only the owner can modify shares.")
    if permission not in (SharePermission.VIEWER.value,
                          SharePermission.EDITOR.value):
        raise ShareError("invalid_permission")
    if share.revoked_at is not None:
        raise ShareError("share_revoked", "Share is revoked.")
    share.permission = permission
    _event(db, doc.id, DocumentEventType.SHARE_PERMISSION_CHANGED,
           owner.id, detail={"recipient": share.recipient_user_id,
                             "permission": permission})
    return share


def revoke_share(db: Session, share: DocumentShare, owner: User) -> None:
    doc = db.get(SharedDocument, share.document_id)
    if doc is None or doc.owner_user_id != owner.id:
        raise ShareError("forbidden", "Only the owner can revoke shares.")
    if share.revoked_at is not None:
        return
    share.revoked_at = _utcnow()
    share.revoked_by_user_id = owner.id
    _event(db, doc.id, DocumentEventType.SHARE_REVOKED, owner.id,
           detail={"recipient": share.recipient_user_id})
    recipient = db.get(User, share.recipient_user_id)
    if recipient is not None:
        notify_share_revoked(db, doc, recipient)


# ---------------------------------------------------------------------------
# Link sharing
# ---------------------------------------------------------------------------

def _link_out(link: ShareLink) -> dict[str, Any]:
    """Public metadata — never includes token_hash or password_hash."""
    return {
        "id": link.id, "permission": link.permission,
        "has_password": link.password_hash is not None,
        "expires_at": link.expires_at, "revoked": link.revoked_at is not None,
        "expired": (_aware(link.expires_at) is not None
                    and _aware(link.expires_at) <= _utcnow()),
        "last_accessed_at": link.last_accessed_at,
        "access_count": link.access_count,
        "gallery_listed": bool(getattr(link, "gallery_listed", False)),
        "gallery_ref": (link.gallery_ref
                        if getattr(link, "gallery_listed", False) else None),
        "created_at": link.created_at,
    }


def list_links(db: Session, doc: SharedDocument) -> list[dict]:
    rows = db.execute(
        select(ShareLink)
        .where(ShareLink.document_id == doc.id)
        .order_by(ShareLink.created_at.desc())
    ).scalars().all()
    return [_link_out(l) for l in rows]


def create_link(db: Session, doc: SharedDocument, owner: User, *,
                permission: str = SharePermission.VIEWER.value,
                password: str | None = None,
                expires_at: datetime | None = None,
                token: str | None = None) -> tuple[ShareLink, str]:
    """Create a link. Returns (row, plaintext_token) — token shown once.

    WP-SHARE-07: ``token`` may be client-generated (≥256 bit entropy,
    base64url). Only its sha256 is stored. Supplying the same token for
    the same document is an idempotent replay — the existing link is
    returned instead of raising on the unique token_hash constraint.
    """
    if doc.owner_user_id != owner.id:
        raise ShareError("forbidden", "Only the owner can create links.")
    if permission not in (SharePermission.VIEWER.value,
                          SharePermission.EDITOR.value):
        raise ShareError("invalid_permission")
    if expires_at is not None and _aware(expires_at) <= _utcnow():
        raise ShareError("invalid_expiry",
                         "Expiration must be in the future.")
    if token is not None:
        if not (43 <= len(token) <= 128
                and re.fullmatch(r"[A-Za-z0-9_-]+", token)):
            raise ShareError(
                "invalid_token",
                "Client tokens must be 43-128 base64url characters.")
        existing = resolve_link(db, token)
        if existing is not None:
            if existing.document_id == doc.id:
                return existing, token
            raise ShareError(
                "token_in_use",
                "This share token is already in use.")
    else:
        token = secrets.token_urlsafe(32)
    link = ShareLink(
        id=uuid.uuid4().hex, document_id=doc.id,
        token_hash=hash_token(token), permission=permission,
        password_hash=(pw.hash_password(password)
                       if password else None),
        created_by_user_id=owner.id, expires_at=_aware(expires_at))
    db.add(link)
    _event(db, doc.id, DocumentEventType.LINK_CREATED, owner.id,
           detail={"permission": permission,
                   "has_password": bool(password),
                   "expires_at": expires_at.isoformat()
                   if expires_at else None})
    db.flush()
    return link, token


def update_link(db: Session, link: ShareLink, owner: User, *,
                permission: str | None = None,
                expires_at: datetime | None = None,
                set_expires: bool = False,
                password: str | None = None,
                clear_password: bool = False,
                gallery_listed: bool | None = None) -> ShareLink:
    doc = db.get(SharedDocument, link.document_id)
    if doc is None or doc.owner_user_id != owner.id:
        raise ShareError("forbidden", "Only the owner can modify links.")
    if link.revoked_at is not None:
        raise ShareError("link_revoked", "Link is revoked.")
    if permission is not None:
        if permission not in (SharePermission.VIEWER.value,
                              SharePermission.EDITOR.value):
            raise ShareError("invalid_permission")
        link.permission = permission
        _event(db, doc.id, DocumentEventType.LINK_PERMISSION_CHANGED,
               owner.id, detail={"link": link.id,
                                 "permission": permission})
    if set_expires:
        if expires_at is not None and _aware(expires_at) <= _utcnow():
            raise ShareError("invalid_expiry")
        link.expires_at = _aware(expires_at)
        _event(db, doc.id, DocumentEventType.LINK_EXPIRED_SET, owner.id,
               detail={"link": link.id,
                       "expires_at": expires_at.isoformat()
                       if expires_at else None})
    if password is not None:
        link.password_hash = pw.hash_password(password)
        _event(db, doc.id, DocumentEventType.LINK_PASSWORD_SET, owner.id,
               detail={"link": link.id})
    if clear_password:
        link.password_hash = None
        _event(db, doc.id, DocumentEventType.LINK_PASSWORD_CLEARED,
               owner.id, detail={"link": link.id})
    if gallery_listed is not None:
        # WP-SHARE-26 (Community): opt-in genereert een aparte plaintext
        # public ref (alleen dan — token_hash-ontwerp blijft intact);
        # opt-out NULL't 'm zodat gedeelde community-URL's direct 404'en.
        if gallery_listed and not link.gallery_ref:
            link.gallery_ref = secrets.token_urlsafe(24)
        link.gallery_listed = bool(gallery_listed)
        if not gallery_listed:
            link.gallery_ref = None
        _event(db, doc.id, DocumentEventType.LINK_GALLERY_CHANGED,
               owner.id, detail={"link": link.id,
                                 "listed": bool(gallery_listed)})
    db.flush()
    return link


def gallery_listing(db: Session, *, limit: int = 24,
                    offset: int = 0) -> dict[str, Any]:
    """WP-SHARE-26 (Community): publieke listing van community-
    geoptimaliseerde share-links. Alleen metadata — content blijft per
    link accessible via de bestaande public-share endpoints
    (gallery_ref is de bearer-ref)."""
    now = _utcnow()
    base = (
        select(ShareLink, SharedDocument, User)
        .join(SharedDocument,
              ShareLink.document_id == SharedDocument.id)
        .join(User, SharedDocument.owner_user_id == User.id)
        .where(
            ShareLink.gallery_listed.is_(True),
            ShareLink.gallery_ref.isnot(None),
            ShareLink.revoked_at.is_(None),
            SharedDocument.status == DocumentStatus.ACTIVE.value,
            or_(ShareLink.expires_at.is_(None),
                ShareLink.expires_at > now),
        )
    )
    total = db.execute(
        select(func.count()).select_from(base.subquery())
    ).scalar_one()
    rows = db.execute(
        base.order_by(ShareLink.created_at.desc())
        .limit(limit).offset(offset)
    ).all()
    items = [{
        "ref": link.gallery_ref,
        "title": doc.display_name,
        "author": (owner.display_name if owner else "") or "",
        "doc_type": doc.doc_type,
        "has_password": link.password_hash is not None,
        "permission": link.permission,
        "created_at": link.created_at,
    } for link, doc, owner in rows]
    return {"items": items, "total": total, "limit": limit,
            "offset": offset}


def revoke_link(db: Session, link: ShareLink, owner: User) -> None:
    doc = db.get(SharedDocument, link.document_id)
    if doc is None or doc.owner_user_id != owner.id:
        raise ShareError("forbidden", "Only the owner can revoke links.")
    if link.revoked_at is not None:
        return
    link.revoked_at = _utcnow()
    _event(db, doc.id, DocumentEventType.LINK_REVOKED, owner.id,
           detail={"link": link.id})


# ---------------------------------------------------------------------------
# Public link resolution — no existence oracle
# ---------------------------------------------------------------------------

def _link_usable(link: ShareLink) -> bool:
    if link.revoked_at is not None:
        return False
    exp = _aware(link.expires_at)
    if exp is not None and exp <= _utcnow():
        return False
    doc_status = None  # caller checks document status
    return True


def resolve_link(db: Session, token: str) -> ShareLink | None:
    """Hash lookup only — returns the row regardless of usability so the
    caller can distinguish 'needs password' from 'unavailable' uniformly.
    Unknown tokens return None."""
    if not token or len(token) > 200:
        return None
    # WP-SHARE-26: gallery_ref is een PLAINTEXT public ref voor
    # community-galerij-links — net als token_hash een bearer-credential,
    # maar alleen existent voor opt-in links. De gewone token-match
    # blijft de primaire; gallery_ref-match dekt /les/<ref>-URLs.
    return db.execute(
        select(ShareLink).where(
            (ShareLink.token_hash == hash_token(token))
            | (ShareLink.gallery_ref == token))
    ).scalar_one_or_none()


def _check_link_access(link: ShareLink, password: str | None) -> None:
    """Raise share_unavailable for revoked/expired; share_password_required
    or share_password_invalid for protected links."""
    if link.revoked_at is not None:
        raise ShareError("share_unavailable")
    exp = _aware(link.expires_at)
    if exp is not None and exp <= _utcnow():
        raise ShareError("share_unavailable")
    if link.password_hash:
        if not password:
            raise ShareError("share_password_required")
        if not pw.verify_password(link.password_hash, password):
            raise ShareError("share_password_invalid")


def link_document(db: Session, token: str,
                  password: str | None = None
                  ) -> tuple[SharedDocument, ShareLink, str]:
    """Resolve token → (document, link, permission).

    Every failure mode that isn't 'wrong password' collapses to
    ``share_unavailable`` so the endpoint cannot be used as an oracle.
    """
    link = resolve_link(db, token)
    if link is None:
        raise ShareError("share_unavailable")
    try:
        _check_link_access(link, password)
    except ShareError as e:
        if e.code in ("share_password_required", "share_password_invalid"):
            raise
        raise ShareError("share_unavailable") from None
    doc = db.get(SharedDocument, link.document_id)
    if doc is None or doc.status != DocumentStatus.ACTIVE.value:
        raise ShareError("share_unavailable")
    link.last_accessed_at = _utcnow()
    link.access_count = (link.access_count or 0) + 1
    db.flush()
    return doc, link, link.permission


def link_meta(db: Session, token: str,
              password: str | None = None) -> dict[str, Any]:
    """Metadata safe to show before content access (post-password)."""
    doc, link, perm = link_document(db, token, password)
    cdoc = _collab_for(db, doc)
    version = cdoc.current_revision if cdoc is not None \
        else doc.current_version
    # WP-SHARE-25: de viewer toont 'Gedeeld door …' — de owner's
    # display_name is de enige autoriteit (werkt ook voor snapshots
    # die zonder metadata.author zijn gepubliceerd).
    owner = db.get(User, doc.owner_user_id)
    return {
        "title": doc.display_name, "doc_type": doc.doc_type,
        "permission": perm, "has_password": link.password_hash is not None,
        "version": version, "size_bytes": doc.size_bytes,
        # WP-SHARE-26: de viewer verbergt bewerkmodus voor immutable
        # snapshots (link_save weigert die toch met snapshot_immutable).
        "publish_mode": doc.publish_mode,
        "author": (owner.display_name if owner else "") or "",
    }


def link_content(db: Session, token: str, password: str | None = None
                 ) -> tuple[bytes, int, str]:
    doc, link, perm = link_document(db, token, password)
    content, version = read_content(db, doc)
    return content, version, perm


def link_save(db: Session, token: str, content: bytes, *,
              base_version: int, password: str | None = None
              ) -> DocumentVersion:
    doc, link, perm = link_document(db, token, password)
    if perm != SharePermission.EDITOR.value:
        _event(db, doc.id, DocumentEventType.ACCESS_DENIED,
               share_link_id=link.id, detail={"needed": "editor"})
        db.flush()
        raise ShareError("forbidden", "Link is view-only.")
    return save_content(db, doc, content, base_version=base_version,
                        actor=f"link:{link.id}")


# ---------------------------------------------------------------------------
# Notifications (Phase D integration)
# ---------------------------------------------------------------------------

def notify_share_granted(db: Session, doc: SharedDocument,
                         recipient: User, permission: str) -> None:
    from services import notification_service as ns
    ns.notify_users(
        db, [recipient.id],
        title=f"Document shared with you: {doc.display_name[:80]}",
        body=(f"{doc.display_name} was shared with you "
              f"({permission} access) via MarwanaOS Share."),
        category="account", priority="normal",
        extra_metadata={"kind": "share", "document_id": doc.id})


def notify_share_revoked(db: Session, doc: SharedDocument,
                         recipient: User) -> None:
    from services import notification_service as ns
    ns.notify_users(
        db, [recipient.id],
        title=f"Document access revoked: {doc.display_name[:80]}",
        body=(f"Your {doc.display_name} share was revoked."),
        category="account", priority="normal",
        extra_metadata={"kind": "share", "document_id": doc.id})
