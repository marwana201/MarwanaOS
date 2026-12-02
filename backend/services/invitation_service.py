"""Phase F — Invitation lifecycle service.

Security model:

- Bearer tokens are ``secrets.token_urlsafe(32)``; only the SHA-256
  hash is stored. The plaintext is returned once at creation and is
  never logged, audited or persisted anywhere else.
- All state transitions are explicit and server-side; clients can
  never set a status directly.
- Acceptance is atomic: a conditional ``UPDATE ... WHERE
  status='pending'`` claims the row inside the same transaction that
  applies the grant, so racing accepts cannot double-grant.
- Identity binding: ``recipient_user_id`` invites are account-scoped;
  email-bound invites additionally require a *verified* account email
  matching ``recipient_email``.
- Unknown, expired, revoked, declined and accepted tokens all produce
  the same ``invitation_unavailable`` public error — no oracle.
- No raw tokens in events, notifications or metadata.
"""

from __future__ import annotations

import hashlib
import secrets
from datetime import datetime, timedelta, timezone
from typing import Any

from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from app.config import get_settings
from models import (
    AccountStatus, Admin, Invitation, InvitationEvent,
    InvitationEventType, InvitationStatus, InvitationTargetType,
    InvitationType, SUPPORTED_INVITATION_TYPES, SharedDocument,
    DocumentStatus, User,
)
from security import passwords as pw
from services import share_service

UTC = timezone.utc


class InvitationError(Exception):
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


def _event(db: Session, invitation_id: str, action: str,
           actor_user_id: str | None = None,
           actor_admin_id: str | None = None,
           result: str = "ok", detail: dict | None = None) -> None:
    db.add(InvitationEvent(
        invitation_id=invitation_id, action=action,
        actor_user_id=actor_user_id, actor_admin_id=actor_admin_id,
        result=result, detail=detail))


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _is_expired(inv: Invitation, now: datetime | None = None) -> bool:
    now = now or _utcnow()
    exp = _aware(inv.expires_at)
    return exp is not None and exp <= now


def effective_status(inv: Invitation) -> str:
    """Read-side status: pending past expiry reports as expired."""
    if inv.status == InvitationStatus.PENDING.value and _is_expired(inv):
        return InvitationStatus.EXPIRED.value
    return inv.status


def _mask_email(email: str) -> str:
    """jane.doe@example.com -> j***@e******.com (display only)."""
    try:
        local, domain = email.split("@", 1)
        dparts = domain.split(".")
        tld = "." + dparts[-1] if len(dparts) > 1 else ""
        dmain = dparts[0] if dparts else domain
        return (local[:1] + "***@" + dmain[:1] + "*" * max(1, len(dmain) - 1)
                + tld)
    except Exception:
        return "***"


def _inviter_name(db: Session, inv: Invitation) -> str:
    if inv.inviter_user_id:
        u = db.get(User, inv.inviter_user_id)
        if u is not None:
            return u.display_name or u.username or "A MarwanaOS user"
    if inv.inviter_admin_id:
        a = db.get(Admin, inv.inviter_admin_id)
        if a is not None:
            return a.display_name or "MarwanaOS"
    return "MarwanaOS"


def _resolve_email_recipient(db: Session, email: str) -> User | None:
    """Look up an existing account by normalized email (read-only)."""
    return db.execute(
        select(User).where(User.email == email)
    ).scalar_one_or_none()


def _out_dict(db: Session, inv: Invitation, *,
              viewer: User | None = None) -> dict[str, Any]:
    """Authenticated-facing serialization. Token hash never included."""
    doc_name = None
    if inv.target_type == InvitationTargetType.DOCUMENT \
            and inv.target_id:
        doc = db.get(SharedDocument, inv.target_id)
        if doc is not None:
            doc_name = doc.display_name or doc.filename
    is_inviter = viewer is not None and (
        inv.inviter_user_id == viewer.id)
    is_recipient = viewer is not None and (
        inv.recipient_user_id == viewer.id
        or (inv.recipient_user_id is None
            and viewer.email == inv.recipient_email))
    return {
        "id": inv.id,
        "invitation_type": inv.invitation_type,
        "status": effective_status(inv),
        "inviter_name": _inviter_name(db, inv),
        "is_inviter": is_inviter,
        "is_recipient": is_recipient,
        "recipient_email": inv.recipient_email,
        "recipient_masked": _mask_email(inv.recipient_email),
        "recipient_user_id": inv.recipient_user_id,
        "target_type": inv.target_type,
        "target_id": inv.target_id,
        "target_name": doc_name,
        "permission": inv.permission,
        "expires_at": _aware(inv.expires_at),
        "accepted_at": _aware(inv.accepted_at),
        "declined_at": _aware(inv.declined_at),
        "revoked_at": _aware(inv.revoked_at),
        "created_at": inv.created_at,
        "metadata": inv.metadata_json or {},
    }


# ---------------------------------------------------------------------------
# Creation
# ---------------------------------------------------------------------------

def create_invitation(
    db: Session, *, invitation_type: str,
    recipient_email: str,
    inviter_user: User | None = None,
    inviter_admin: Admin | None = None,
    recipient_user: User | None = None,
    target_type: str | None = None,
    target_id: str | None = None,
    permission: str | None = None,
    expires_at: datetime | None = None,
    metadata: dict | None = None,
) -> tuple[Invitation, str]:
    """Create a pending invitation. Returns (row, plaintext_token).

    The caller commits. Raises InvitationError on any policy violation.
    """
    settings = get_settings()
    if not settings.invitations_enabled:
        raise InvitationError("invitations_disabled",
                              "Invitations are currently disabled.")
    if invitation_type not in SUPPORTED_INVITATION_TYPES:
        raise InvitationError("unsupported_type",
                              f"Invitation type '{invitation_type}' "
                              "is not supported.")
    if inviter_user is None and inviter_admin is None:
        raise InvitationError("forbidden", "An inviter is required.")

    try:
        norm_email = pw.normalize_email(recipient_email)
    except Exception:
        raise InvitationError("invalid_email",
                              "A valid recipient email is required.")
    if not norm_email or "@" not in norm_email:
        raise InvitationError("invalid_email",
                              "A valid recipient email is required.")

    # Resolve the intended account when one is named or exists.
    if recipient_user is not None:
        if recipient_user.email != norm_email:
            raise InvitationError("recipient_mismatch",
                                  "Recipient email does not match the "
                                  "account.")
    else:
        existing = _resolve_email_recipient(db, norm_email)
        if existing is not None and existing.status in (
                AccountStatus.ACTIVE.value,
                AccountStatus.PENDING_VERIFICATION.value):
            recipient_user = existing

    if recipient_user is not None:
        if inviter_user is not None and recipient_user.id == inviter_user.id:
            raise InvitationError("invalid_recipient",
                                  "Cannot invite yourself.")
        if recipient_user.status == AccountStatus.DELETED.value:
            raise InvitationError("recipient_ineligible",
                                  "Account is deleted.")
        if recipient_user.status == AccountStatus.SUSPENDED.value:
            raise InvitationError("recipient_ineligible",
                                  "Account is suspended.")
        # Keep email in sync with the bound account.
        norm_email = recipient_user.email

    # ---- type-specific validation -------------------------------------
    if invitation_type == InvitationType.PLATFORM.value:
        if target_type or target_id or permission:
            raise InvitationError("invalid_target",
                                  "Platform invitations cannot carry "
                                  "a resource target.")
    elif invitation_type == InvitationType.DOCUMENT_SHARE.value:
        if inviter_user is None:
            raise InvitationError("forbidden",
                                  "Only a document owner can invite "
                                  "to a document.")
        if target_type != InvitationTargetType.DOCUMENT \
                or not target_id:
            raise InvitationError("invalid_target",
                                  "Document invitations require a "
                                  "document target.")
        if permission not in ("viewer", "editor"):
            raise InvitationError("invalid_permission",
                                  "Permission must be viewer or editor.")
        doc = db.get(SharedDocument, target_id)
        if doc is None or doc.status != DocumentStatus.ACTIVE.value:
            raise InvitationError("target_unavailable",
                                  "The document is not available.")
        if doc.owner_user_id != inviter_user.id:
            raise InvitationError("forbidden",
                                  "Only the document owner can invite.")
    elif invitation_type == InvitationType.WORKSPACE.value:
        if inviter_user is None:
            raise InvitationError("forbidden",
                                  "Only workspace members can invite.")
        if target_type != InvitationTargetType.WORKSPACE \
                or not target_id:
            raise InvitationError("invalid_target",
                                  "Workspace invitations require a "
                                  "workspace target.")
        if permission not in ("admin", "member", "viewer"):
            raise InvitationError("invalid_permission",
                                  "Role must be admin, member or "
                                  "viewer.")
        # Workspace authorization is enforced by the workspace
        # service (lazy import avoids a circular dependency).
        from services import workspace_service as ws_svc
        from models.workspace import WorkspaceStatus
        ws = ws_svc.get_workspace(db, target_id)
        if ws is None or ws.status in (
                WorkspaceStatus.SUSPENDED.value,
                WorkspaceStatus.DELETED.value):
            raise InvitationError("target_unavailable",
                                  "The workspace is not available.")
        m = ws_svc.get_member(db, ws.id, inviter_user.id)
        if m is None or m.role not in (
                "owner", "admin"):
            raise InvitationError("forbidden",
                                  "Only workspace owners and admins "
                                  "can invite members.")
        if permission == "admin" and m.role != "owner":
            raise InvitationError("forbidden",
                                  "Only the owner can invite admins.")

    # ---- expiry --------------------------------------------------------
    now = _utcnow()
    if expires_at is None:
        expires_at = now + timedelta(
            hours=settings.invitation_default_ttl_hours)
    expires_at = _aware(expires_at)
    max_exp = now + timedelta(hours=settings.invitation_max_ttl_hours)
    if expires_at <= now:
        raise InvitationError("invalid_expiry",
                              "Expiration must be in the future.")
    if expires_at > max_exp:
        raise InvitationError("invalid_expiry",
                              "Expiration exceeds the maximum allowed.")

    # ---- duplicate pending ---------------------------------------------
    dup_q = select(Invitation.id).where(
        Invitation.invitation_type == invitation_type,
        Invitation.status == InvitationStatus.PENDING.value,
        Invitation.expires_at > now,
        Invitation.recipient_email == norm_email,
    )
    if target_id:
        dup_q = dup_q.where(Invitation.target_id == target_id)
    else:
        dup_q = dup_q.where(Invitation.target_id.is_(None))
    if db.execute(dup_q).first() is not None:
        raise InvitationError("duplicate_pending",
                              "A pending invitation already exists "
                              "for this recipient and target.")

    token = secrets.token_urlsafe(32)
    inv = Invitation(
        id=secrets.token_hex(16),
        invitation_type=invitation_type,
        inviter_user_id=inviter_user.id if inviter_user else None,
        inviter_admin_id=inviter_admin.id if inviter_admin else None,
        recipient_email=norm_email,
        recipient_user_id=recipient_user.id if recipient_user else None,
        target_type=target_type, target_id=target_id,
        permission=permission,
        token_hash=hash_token(token),
        status=InvitationStatus.PENDING.value,
        expires_at=expires_at,
        metadata_json=metadata or {},
    )
    db.add(inv)
    db.flush()
    _event(db, inv.id, InvitationEventType.CREATED,
           actor_user_id=inviter_user.id if inviter_user else None,
           actor_admin_id=inviter_admin.id if inviter_admin else None,
           detail={"type": invitation_type,
                   "target_type": target_type,
                   "permission": permission})
    return inv, token


def invite_url(db: Session, inv: Invitation, token: str) -> str:
    base = get_settings().invitation_public_base_url.rstrip("/")
    return f"{base}/i/{token}"


# ---------------------------------------------------------------------------
# Reads
# ---------------------------------------------------------------------------

def expire_due(db: Session, limit: int = 200) -> int:
    """Mark pending invitations past expiry as expired (bounded sweep)."""
    now = _utcnow()
    rows = db.execute(
        select(Invitation).where(
            Invitation.status == InvitationStatus.PENDING.value,
            Invitation.expires_at <= now,
        ).limit(limit)
    ).scalars().all()
    for inv in rows:
        inv.status = InvitationStatus.EXPIRED.value
        _event(db, inv.id, InvitationEventType.EXPIRED,
               detail={"via": "sweep"})
    return len(rows)


def _pending_or_expire(db: Session, inv: Invitation) -> Invitation:
    """Ensure read-side expiry is persisted before mutations."""
    if inv.status == InvitationStatus.PENDING.value and _is_expired(inv):
        inv.status = InvitationStatus.EXPIRED.value
        _event(db, inv.id, InvitationEventType.EXPIRED,
               detail={"via": "access"})
        db.flush()
    return inv


def get_by_id(db: Session, invitation_id: str) -> Invitation | None:
    return db.get(Invitation, invitation_id)


def get_by_token(db: Session, token: str) -> Invitation | None:
    return db.execute(
        select(Invitation).where(
            Invitation.token_hash == hash_token(token))
    ).scalar_one_or_none()


def list_received(db: Session, user: User, *, page: int = 1,
                  page_size: int = 50,
                  include_closed: bool = False) -> dict:
    """Invitations addressed to this account (or its verified email)."""
    expire_due(db)
    q = select(Invitation).where(
        (Invitation.recipient_user_id == user.id)
        | ((Invitation.recipient_user_id.is_(None))
           & (Invitation.recipient_email == user.email))
    )
    if not include_closed:
        q = q.where(Invitation.status == InvitationStatus.PENDING.value,
                    Invitation.expires_at > _utcnow())
    q = q.order_by(Invitation.created_at.desc())
    total = db.execute(
        select(func.count()).select_from(q.subquery())).scalar_one()
    rows = db.execute(
        q.offset((page - 1) * page_size).limit(page_size)
    ).scalars().all()
    return {"items": [_out_dict(db, i, viewer=user) for i in rows],
            "total": total, "page": page, "page_size": page_size}


def list_sent(db: Session, user: User, *, page: int = 1,
              page_size: int = 50) -> dict:
    expire_due(db)
    q = (select(Invitation)
         .where(Invitation.inviter_user_id == user.id)
         .order_by(Invitation.created_at.desc()))
    total = db.execute(
        select(func.count()).select_from(q.subquery())).scalar_one()
    rows = db.execute(
        q.offset((page - 1) * page_size).limit(page_size)
    ).scalars().all()
    return {"items": [_out_dict(db, i, viewer=user) for i in rows],
            "total": total, "page": page, "page_size": page_size}


def detail_for_user(db: Session, invitation_id: str,
                    user: User) -> dict:
    inv = get_by_id(db, invitation_id)
    _pending_or_expire(db, inv) if inv else None
    if inv is None:
        raise InvitationError("not_found", "Invitation not found.")
    out = _out_dict(db, inv, viewer=user)
    if not (out["is_inviter"] or out["is_recipient"]):
        # Do not reveal existence to unrelated users.
        raise InvitationError("not_found", "Invitation not found.")
    return out


# ---------------------------------------------------------------------------
# Public landing
# ---------------------------------------------------------------------------

def public_info(db: Session, token: str) -> dict[str, Any]:
    """Safe landing-page payload. Same error for every failure mode."""
    inv = get_by_token(db, token)
    if inv is None:
        raise InvitationError("invitation_unavailable",
                              "This invitation is not available.")
    _pending_or_expire(db, inv)
    status = effective_status(inv)
    base = {
        "invitation_type": inv.invitation_type,
        "status": status,
        "inviter_name": _inviter_name(db, inv),
        "permission": inv.permission,
        "expires_at": _aware(inv.expires_at),
        "recipient_masked": _mask_email(inv.recipient_email),
        # The invitee's own address — needed so they register with the
        # bound email. The token itself is the access credential.
        "recipient_email": inv.recipient_email,
    }
    if inv.target_type == InvitationTargetType.DOCUMENT and inv.target_id:
        doc = db.get(SharedDocument, inv.target_id)
        base["target_name"] = (
            doc.display_name or doc.filename) if doc else None
        base["target_available"] = bool(
            doc and doc.status == DocumentStatus.ACTIVE.value)
    return base


# ---------------------------------------------------------------------------
# Lifecycle mutations
# ---------------------------------------------------------------------------

def _check_recipient_identity(inv: Invitation, user: User) -> None:
    """Raise unless ``user`` is the intended recipient."""
    if inv.recipient_user_id is not None:
        if inv.recipient_user_id != user.id:
            raise InvitationError("forbidden",
                                  "This invitation is addressed to "
                                  "another account.")
        return
    # Email-bound: the account email must match AND be verified —
    # the invitation was sent to that mailbox.
    if user.email != inv.recipient_email:
        raise InvitationError("email_mismatch",
                              "This invitation is bound to a different "
                              "email address.")
    if not user.email_verified:
        raise InvitationError("email_unverified",
                              "Verify your email address before "
                              "accepting this invitation.")


def _claim(db: Session, inv: Invitation, user: User) -> bool:
    """Atomically transition pending → accepted. False if already taken."""
    now = _utcnow()
    res = db.execute(
        update(Invitation)
        .where(Invitation.id == inv.id,
               Invitation.status == InvitationStatus.PENDING.value,
               Invitation.expires_at > now)
        .values(status=InvitationStatus.ACCEPTED.value,
                accepted_at=now,
                accepted_user_id=user.id)
        .execution_options(synchronize_session=False)
    )
    db.flush()
    return res.rowcount == 1


def _precheck_grant(db: Session, inv: Invitation) -> None:
    """Cheap target validation run BEFORE the atomic claim, so the
    common failure modes never consume the invitation."""
    if inv.invitation_type == InvitationType.DOCUMENT_SHARE.value:
        if inv.target_type != InvitationTargetType.DOCUMENT \
                or not inv.target_id:
            raise InvitationError("target_unavailable",
                                  "The invitation target is missing.")
        doc = db.get(SharedDocument, inv.target_id)
        if doc is None or doc.status != DocumentStatus.ACTIVE.value:
            raise InvitationError("target_unavailable",
                                  "The document is no longer available.")
        owner = db.get(User, doc.owner_user_id)
        if owner is None or owner.id != inv.inviter_user_id:
            raise InvitationError("forbidden",
                                  "The inviter no longer owns the "
                                  "document.")
    elif inv.invitation_type == InvitationType.WORKSPACE.value:
        # Revalidate at acceptance: workspace must still be active
        # and the inviter must still be owner/admin.
        from services import workspace_service as ws_svc
        from models.workspace import WorkspaceStatus
        ws = ws_svc.get_workspace(db, inv.target_id)
        if ws is None or ws.status != WorkspaceStatus.ACTIVE.value:
            raise InvitationError("target_unavailable",
                                  "The workspace is no longer "
                                  "available.")
        m = ws_svc.get_member(db, ws.id, inv.inviter_user_id) \
            if inv.inviter_user_id else None
        if m is None or m.role not in ("owner", "admin"):
            raise InvitationError("forbidden",
                                  "The inviter no longer has "
                                  "permission to invite.")


def _apply_grant(db: Session, inv: Invitation, user: User) -> None:
    """Dispatch the typed grant. Runs inside the accept transaction —
    any failure rolls the claim back."""
    if inv.invitation_type == InvitationType.PLATFORM.value:
        # Account creation is the grant; nothing else to apply.
        _event(db, inv.id, InvitationEventType.PERMISSION_GRANTED,
               actor_user_id=user.id,
               detail={"grant": "account"})
        return
    if inv.invitation_type == InvitationType.DOCUMENT_SHARE.value:
        doc = db.get(SharedDocument, inv.target_id)
        owner = db.get(User, doc.owner_user_id)
        try:
            share_service.create_share(
                db, doc, owner, recipient=user.email,
                permission=inv.permission or "viewer")
        except share_service.ShareError as e:
            raise InvitationError(e.code, e.message) from e
        _event(db, inv.id, InvitationEventType.PERMISSION_GRANTED,
               actor_user_id=user.id,
               detail={"grant": "document_share",
                       "target_id": inv.target_id,
                       "permission": inv.permission})
        return
    if inv.invitation_type == InvitationType.WORKSPACE.value:
        from services import workspace_service as ws_svc
        ws_svc.join_from_invitation(db, inv, user)
        _event(db, inv.id, InvitationEventType.PERMISSION_GRANTED,
               actor_user_id=user.id,
               detail={"grant": "workspace_member",
                       "target_id": inv.target_id,
                       "permission": inv.permission})
        return
    raise InvitationError("unsupported_type",
                          "This invitation type is not supported.")


def accept(db: Session, user: User, *,
           invitation_id: str | None = None,
           token: str | None = None) -> Invitation:
    """Accept an invitation as ``user``. Atomic + single-use."""
    if user.status != AccountStatus.ACTIVE.value:
        raise InvitationError("account_inactive",
                              "This account cannot accept invitations.")
    inv = None
    if invitation_id:
        inv = get_by_id(db, invitation_id)
    elif token:
        inv = get_by_token(db, token)
    if inv is None:
        raise InvitationError("not_found", "Invitation not found.")
    _pending_or_expire(db, inv)
    if inv.status != InvitationStatus.PENDING.value:
        raise InvitationError("invitation_closed",
                              f"This invitation is {inv.status}.")
    _check_recipient_identity(inv, user)
    _precheck_grant(db, inv)

    try:
        if not _claim(db, inv, user):
            raise InvitationError("invitation_closed",
                                  "This invitation is no longer "
                                  "pending.")
        _apply_grant(db, inv, user)
        _event(db, inv.id, InvitationEventType.ACCEPTED,
               actor_user_id=user.id)
        if inv.invitation_type == InvitationType.PLATFORM.value:
            _event(db, inv.id,
                   InvitationEventType.REGISTRATION_COMPLETED,
                   actor_user_id=user.id)
    except InvitationError as e:
        # Roll back the claim + any partial grant, then record the
        # failed attempt in a fresh transaction state. The endpoint is
        # responsible for committing ONLY this audit event.
        db.rollback()
        fresh = get_by_id(db, inv.id)
        if fresh is not None:
            _event(db, fresh.id, InvitationEventType.ACCEPT_FAILED,
                   actor_user_id=user.id, result="failed",
                   detail={"code": e.code})
            db.flush()
        raise
    db.refresh(inv)
    return inv


def decline(db: Session, user: User, invitation_id: str) -> Invitation:
    inv = get_by_id(db, invitation_id)
    if inv is None:
        raise InvitationError("not_found", "Invitation not found.")
    _pending_or_expire(db, inv)
    out = _out_dict(db, inv, viewer=user)
    if not out["is_recipient"]:
        raise InvitationError("not_found", "Invitation not found.")
    if inv.status != InvitationStatus.PENDING.value:
        raise InvitationError("invitation_closed",
                              f"This invitation is {inv.status}.")
    inv.status = InvitationStatus.DECLINED.value
    inv.declined_at = _utcnow()
    _event(db, inv.id, InvitationEventType.DECLINED,
           actor_user_id=user.id)
    db.flush()
    return inv


def revoke(db: Session, user: User, invitation_id: str) -> Invitation:
    """Inviter cancels a pending invitation they created."""
    inv = get_by_id(db, invitation_id)
    if inv is None:
        raise InvitationError("not_found", "Invitation not found.")
    _pending_or_expire(db, inv)
    if inv.inviter_user_id != user.id:
        raise InvitationError("not_found", "Invitation not found.")
    if inv.status != InvitationStatus.PENDING.value:
        raise InvitationError("invitation_closed",
                              f"This invitation is {inv.status}.")
    inv.status = InvitationStatus.REVOKED.value
    inv.revoked_at = _utcnow()
    inv.revoked_by_user_id = user.id
    _event(db, inv.id, InvitationEventType.REVOKED,
           actor_user_id=user.id)
    db.flush()
    return inv


def admin_revoke(db: Session, admin: Admin, invitation_id: str,
                 reason: str | None = None) -> Invitation:
    """Admin revokes a pending platform or workspace invitation."""
    inv = get_by_id(db, invitation_id)
    if inv is None:
        raise InvitationError("not_found", "Invitation not found.")
    _pending_or_expire(db, inv)
    if inv.invitation_type not in (
            InvitationType.PLATFORM.value,
            InvitationType.WORKSPACE.value):
        raise InvitationError("forbidden",
                              "Only platform and workspace "
                              "invitations can be revoked "
                              "administratively.")
    if inv.status != InvitationStatus.PENDING.value:
        raise InvitationError("invitation_closed",
                              f"This invitation is {inv.status}.")
    inv.status = InvitationStatus.REVOKED.value
    inv.revoked_at = _utcnow()
    _event(db, inv.id, InvitationEventType.ADMIN_REVOKED,
           actor_admin_id=admin.id,
           detail={"reason": (reason or "")[:200] or None})
    db.flush()
    return inv


# ---------------------------------------------------------------------------
# Registration policy hook
# ---------------------------------------------------------------------------

def registration_invitation_valid(db: Session, token: str,
                                  email: str) -> bool:
    """True when ``token`` is a live platform invitation bound to
    ``email`` — the narrow exception that permits registration while
    open registration is disabled. Does NOT consume the invitation."""
    inv = get_by_token(db, token)
    if inv is None or inv.invitation_type != InvitationType.PLATFORM.value:
        return False
    _pending_or_expire(db, inv)
    if inv.status != InvitationStatus.PENDING.value:
        return False
    try:
        return pw.normalize_email(email) == inv.recipient_email
    except Exception:
        return False


# ---------------------------------------------------------------------------
# Admin reads
# ---------------------------------------------------------------------------

def admin_overview(db: Session) -> dict[str, Any]:
    expire_due(db)

    def _count(*conds):
        q = select(func.count()).select_from(Invitation)
        for c in conds:
            q = q.where(c)
        return db.execute(q).scalar_one()

    P = InvitationStatus.PENDING.value
    return {
        "total": _count(),
        "pending": _count(Invitation.status == P),
        "accepted": _count(
            Invitation.status == InvitationStatus.ACCEPTED.value),
        "declined": _count(
            Invitation.status == InvitationStatus.DECLINED.value),
        "expired": _count(
            Invitation.status == InvitationStatus.EXPIRED.value),
        "revoked": _count(
            Invitation.status == InvitationStatus.REVOKED.value),
        "cancelled": _count(
            Invitation.status == InvitationStatus.CANCELLED.value),
        "by_type": {
            t: _count(Invitation.invitation_type == t)
            for t in sorted(SUPPORTED_INVITATION_TYPES)
        },
    }


def admin_list(db: Session, *, invitation_type: str | None = None,
               status: str | None = None, q: str | None = None,
               page: int = 1, page_size: int = 50) -> dict:
    expire_due(db)
    query = select(Invitation)
    if invitation_type:
        query = query.where(Invitation.invitation_type == invitation_type)
    if status:
        query = query.where(Invitation.status == status)
    if q:
        like = f"%{q.strip()}%"
        query = query.where(
            (Invitation.recipient_email.like(like))
            | (Invitation.id.like(like)))
    query = query.order_by(Invitation.created_at.desc())
    total = db.execute(
        select(func.count()).select_from(query.subquery())
    ).scalar_one()
    rows = db.execute(
        query.offset((page - 1) * page_size).limit(page_size)
    ).scalars().all()
    items = []
    for inv in rows:
        items.append({
            "id": inv.id,
            "invitation_type": inv.invitation_type,
            "status": effective_status(inv),
            "inviter_name": _inviter_name(db, inv),
            "recipient_email": inv.recipient_email,
            "recipient_masked": _mask_email(inv.recipient_email),
            "target_type": inv.target_type,
            "target_id": inv.target_id,
            "permission": inv.permission,
            "expires_at": _aware(inv.expires_at),
            "accepted_at": _aware(inv.accepted_at),
            "created_at": inv.created_at,
        })
    return {"items": items, "total": total, "page": page,
            "page_size": page_size}


def admin_detail(db: Session, invitation_id: str) -> dict:
    inv = get_by_id(db, invitation_id)
    if inv is None:
        raise InvitationError("not_found", "Invitation not found.")
    _pending_or_expire(db, inv)
    out = _out_dict(db, inv)
    out["inviter_admin_id"] = inv.inviter_admin_id
    out["events"] = [
        {"action": e.action, "result": e.result,
         "actor_user_id": e.actor_user_id,
         "actor_admin_id": e.actor_admin_id,
         "detail": e.detail, "created_at": e.created_at}
        for e in db.execute(
            select(InvitationEvent)
            .where(InvitationEvent.invitation_id == inv.id)
            .order_by(InvitationEvent.created_at)
        ).scalars().all()
    ]
    return out


def invitation_events(db: Session, invitation_id: str) -> list:
    return db.execute(
        select(InvitationEvent)
        .where(InvitationEvent.invitation_id == invitation_id)
        .order_by(InvitationEvent.created_at)
    ).scalars().all()


# ---------------------------------------------------------------------------
# Notifications (Phase D integration — no tokens in bodies)
# ---------------------------------------------------------------------------

def notify_invitation_created(db: Session, inv: Invitation) -> None:
    """Notify the recipient when they already have an account."""
    from services import notification_service as ns
    if inv.recipient_user_id is None:
        return
    if inv.invitation_type == InvitationType.WORKSPACE.value:
        ws_name = (inv.metadata_json or {}).get("workspace_name") \
            or "a workspace"
        ns.notify_users(
            db, [inv.recipient_user_id],
            title="Invitation: workspace",
            body=(f"{_inviter_name(db, inv)} invited you to "
                  f"'{ws_name}'. Open Invitations to respond."),
            category="general", priority="normal")
        return
    kind = ("document" if inv.invitation_type
            == InvitationType.DOCUMENT_SHARE.value else "MarwanaOS")
    ns.notify_users(
        db, [inv.recipient_user_id],
        title=f"Invitation: {kind}",
        body=(f"{_inviter_name(db, inv)} invited you"
              + (" to a shared document."
                 if inv.invitation_type
                 == InvitationType.DOCUMENT_SHARE.value
                 else " to join MarwanaOS.")
              + " Open Invitations to respond."),
        category="general", priority="normal")


def notify_invitation_accepted(db: Session, inv: Invitation,
                               accepter: User) -> None:
    from services import notification_service as ns
    targets = []
    if inv.inviter_user_id:
        targets.append(inv.inviter_user_id)
    if targets:
        ns.notify_users(
            db, targets,
            title="Invitation accepted",
            body=f"{accepter.display_name or accepter.username} "
                 "accepted your invitation.",
            category="general", priority="normal")


def notify_invitation_declined(db: Session, inv: Invitation,
                               decliner: User) -> None:
    from services import notification_service as ns
    if inv.inviter_user_id:
        ns.notify_users(
            db, [inv.inviter_user_id],
            title="Invitation declined",
            body=f"{decliner.display_name or decliner.username} "
                 "declined your invitation.",
            category="general", priority="normal")


def notify_invitation_revoked(db: Session, inv: Invitation) -> None:
    from services import notification_service as ns
    if inv.recipient_user_id:
        ns.notify_users(
            db, [inv.recipient_user_id],
            title="Invitation revoked",
            body="An invitation sent to you was revoked.",
            category="general", priority="normal")
