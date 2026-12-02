"""Phase G — MarwanaOS Chat: conversations, membership, groups, safety.

All functions take an open ``Session``; the API layer commits. Every
query is parameterized; authorization is enforced here server-side —
route handlers never trust client-supplied ids beyond the resource
they name.

History policy (documented): a member sees messages with
``seq > member.joined_seq``. Leaving or being removed ends access to
the conversation entirely (``status != 'active'`` → 403/404), so no
history leaks to former members. Direct conversations cannot be left;
they can be archived, muted or ended via blocking.
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Any

from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from app.config import get_settings
from models.chat import (
    ChatBlock, ChatEvent, ChatEventType, ChatMessage, ChatReport,
    Conversation, ConversationMember, ConversationStatus,
    ConversationType, MemberRole, MemberStatus, MessageType,
    NotifyPref, ReportStatus, ReportTargetType,
)
from models.user import AccountStatus, User


class ChatError(Exception):
    def __init__(self, code: str, message: str = ""):
        super().__init__(message or code)
        self.code = code
        self.message = message or code


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


def _aware(dt: datetime | None) -> datetime | None:
    if dt is not None and dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt


def _event(db: Session, *, conversation_id: str | None,
           actor_user_id: str | None, action: str,
           target_user_id: str | None = None,
           detail: dict | None = None) -> None:
    db.add(ChatEvent(
        conversation_id=conversation_id, actor_user_id=actor_user_id,
        action=action, target_user_id=target_user_id,
        detail_json=detail or {}))


# ---------------------------------------------------------------------------
# Membership helpers
# ---------------------------------------------------------------------------

def active_member(db: Session, conversation_id: str,
                  user_id: str) -> ConversationMember | None:
    return db.execute(
        select(ConversationMember).where(
            ConversationMember.conversation_id == conversation_id,
            ConversationMember.user_id == user_id,
            ConversationMember.status == MemberStatus.ACTIVE.value)
    ).scalar_one_or_none()


def require_member(db: Session, conversation: Conversation,
                   user: User) -> ConversationMember:
    m = active_member(db, conversation.id, user.id)
    if m is None:
        raise ChatError("not_member", "You are not a member of this "
                        "conversation.")
    # Phase H: workspace-linked conversations additionally require an
    # active workspace membership — removed workspace members lose
    # chat access even if a stale conversation member row exists.
    if conversation.workspace_id:
        from models.workspace import WorkspaceMember, WsMemberStatus
        ws_m = db.execute(
            select(WorkspaceMember).where(
                WorkspaceMember.workspace_id ==
                conversation.workspace_id,
                WorkspaceMember.user_id == user.id,
                WorkspaceMember.status == WsMemberStatus.ACTIVE.value)
        ).scalar_one_or_none()
        if ws_m is None:
            raise ChatError("not_member",
                            "You are not a member of this "
                            "conversation.")
    return m


def get_conversation(db: Session, conversation_id: str) -> Conversation | None:
    return db.get(Conversation, conversation_id)


def require_conversation(db: Session, conversation_id: str,
                         user: User) -> Conversation:
    conv = db.get(Conversation, conversation_id)
    if conv is None:
        raise ChatError("not_found", "Conversation not found.")
    require_member(db, conv, user)
    return conv


def member_user_ids(db: Session, conversation_id: str) -> list[str]:
    return list(db.execute(
        select(ConversationMember.user_id).where(
            ConversationMember.conversation_id == conversation_id,
            ConversationMember.status == MemberStatus.ACTIVE.value)
    ).scalars().all())


def _is_blocked_between(db: Session, a: str, b: str) -> bool:
    return db.execute(
        select(ChatBlock.id).where(
            ((ChatBlock.blocker_user_id == a)
             & (ChatBlock.blocked_user_id == b))
            | ((ChatBlock.blocker_user_id == b)
               & (ChatBlock.blocked_user_id == a)))
    ).first() is not None


def resolve_user(db: Session, ref: str) -> User | None:
    """Resolve username / email / account id to an active user."""
    from services import share_service as ss
    try:
        u = ss._resolve_recipient(db, ref)
    except Exception:
        return None
    if u is None or u.status != AccountStatus.ACTIVE.value:
        return None
    return u


def _resolve_member_ref(db: Session, ref: str) -> User:
    """Resolve a user reference for member-management calls.

    Accepts account UUID, username or email. Raises ChatError on
    failure so callers get a uniform 400.
    """
    u = resolve_user(db, ref)
    if u is None:
        raise ChatError("invalid_member",
                        "This account is not available.")
    return u


# ---------------------------------------------------------------------------
# Conversation creation
# ---------------------------------------------------------------------------

def _direct_key(a: str, b: str) -> str:
    return ":".join(sorted((a, b)))


def create_direct(db: Session, user: User, other: User) -> Conversation:
    if other.id == user.id:
        raise ChatError("invalid_recipient", "Cannot chat with yourself.")
    if other.status != AccountStatus.ACTIVE.value:
        raise ChatError("recipient_ineligible",
                        "This account is not available.")
    if _is_blocked_between(db, user.id, other.id):
        raise ChatError("blocked", "This conversation is not available.")

    key = _direct_key(user.id, other.id)
    existing = db.execute(
        select(Conversation).where(
            Conversation.conv_type == ConversationType.DIRECT.value,
            Conversation.direct_key == key,
            Conversation.status == ConversationStatus.ACTIVE.value)
    ).scalar_one_or_none()
    if existing is not None:
        return existing

    conv = Conversation(
        conv_type=ConversationType.DIRECT.value, direct_key=key,
        title=None, created_by_user_id=user.id,
        status=ConversationStatus.ACTIVE.value)
    db.add(conv)
    db.flush()
    for uid in (user.id, other.id):
        db.add(ConversationMember(
            conversation_id=conv.id, user_id=uid,
            role=(MemberRole.OWNER.value if uid == user.id
                  else MemberRole.MEMBER.value),
            status=MemberStatus.ACTIVE.value))
    db.flush()
    return conv


def create_group(db: Session, user: User, title: str,
                 member_ids: list[str]) -> Conversation:
    title = (title or "").strip()
    if not title or len(title) > 200:
        raise ChatError("invalid_title",
                        "Group name must be 1-200 characters.")
    settings = get_settings()
    wanted = list(dict.fromkeys(member_ids))
    if len(wanted) > settings.chat_group_max_members - 1:
        raise ChatError("too_many_members",
                        "Too many members for one group.")
    others: list[User] = []
    seen = {user.id}
    for uid in wanted:
        if uid in seen:
            continue
        seen.add(uid)
        u = db.get(User, uid)
        if u is None or u.status != AccountStatus.ACTIVE.value:
            raise ChatError("invalid_member",
                            "One of the selected accounts is not "
                            "available.")
        others.append(u)

    conv = Conversation(
        conv_type=ConversationType.GROUP.value, title=title,
        created_by_user_id=user.id,
        status=ConversationStatus.ACTIVE.value)
    db.add(conv)
    db.flush()
    db.add(ConversationMember(
        conversation_id=conv.id, user_id=user.id,
        role=MemberRole.OWNER.value, status=MemberStatus.ACTIVE.value))
    for u in others:
        db.add(ConversationMember(
            conversation_id=conv.id, user_id=u.id,
            role=MemberRole.MEMBER.value,
            status=MemberStatus.ACTIVE.value))
    db.flush()
    _event(db, conversation_id=conv.id, actor_user_id=user.id,
           action="group_created",
           detail={"member_count": len(others) + 1})
    return conv


# ---------------------------------------------------------------------------
# Listing / detail
# ---------------------------------------------------------------------------

def _other_member(db: Session, conv: Conversation,
                  viewer_id: str) -> User | None:
    if conv.conv_type != ConversationType.DIRECT.value:
        return None
    other_id = next(
        (m.user_id for m in
         db.execute(select(ConversationMember).where(
             ConversationMember.conversation_id == conv.id,
             ConversationMember.status == MemberStatus.ACTIVE.value))
         .scalars().all() if m.user_id != viewer_id), None)
    return db.get(User, other_id) if other_id else None


def _public_user(u: User | None) -> dict | None:
    if u is None:
        return None
    return {"id": u.id, "username": u.username,
            "display_name": u.display_name}


def unread_counts(db: Session, user_id: str) -> dict[str, int]:
    """One grouped query: unread non-deleted messages per conversation."""
    rows = db.execute(
        select(ChatMessage.conversation_id, func.count())
        .join(ConversationMember,
              (ConversationMember.conversation_id
               == ChatMessage.conversation_id)
              & (ConversationMember.user_id == user_id)
              & (ConversationMember.status == MemberStatus.ACTIVE.value))
        .where(ChatMessage.seq > ConversationMember.last_read_seq,
               ChatMessage.sender_user_id != user_id,
               ChatMessage.deleted_at.is_(None))
        .group_by(ChatMessage.conversation_id)
    ).all()
    return {cid: int(n) for cid, n in rows}


def list_conversations(db: Session, user: User) -> list[dict]:
    memberships = db.execute(
        select(ConversationMember, Conversation)
        .join(Conversation,
              Conversation.id == ConversationMember.conversation_id)
        .where(ConversationMember.user_id == user.id,
               ConversationMember.status == MemberStatus.ACTIVE.value,
               Conversation.status == ConversationStatus.ACTIVE.value)
    ).all()
    unreads = unread_counts(db, user.id)
    out: list[dict] = []
    for m, conv in memberships:
        other = _other_member(db, conv, user.id)
        last_msg = None
        if conv.last_message_id:
            lm = db.get(ChatMessage, conv.last_message_id)
            if lm is not None and lm.deleted_at is None:
                last_msg = {"id": lm.id, "sender_id": lm.sender_user_id,
                            "preview": lm.content[:140],
                            "created_at": lm.created_at.isoformat(),
                            "seq": lm.seq}
        muted = (m.muted_until is not None
                 and _aware(m.muted_until) > _utcnow())
        out.append({
            "id": conv.id,
            "type": conv.conv_type,
            "title": conv.title,
            "status": conv.status,
            "other_user": _public_user(other),
            "member_count": _member_count(db, conv.id)
            if conv.conv_type == ConversationType.GROUP.value else 2,
            "my_role": m.role,
            "unread": unreads.get(conv.id, 0),
            "pinned": bool(m.pinned),
            "muted": muted,
            "archived": m.archived_at is not None,
            "notify_pref": m.notify_pref,
            "last_message": last_msg,
            "last_message_at": (conv.last_message_at.isoformat()
                                if conv.last_message_at else None),
            "created_at": conv.created_at.isoformat(),
        })
    # Most recent activity first (ISO strings sort chronologically),
    # then a stable pinned-first pass.
    out.sort(key=lambda c: c["last_message_at"] or c["created_at"],
             reverse=True)
    out.sort(key=lambda c: 0 if c["pinned"] else 1)
    return out


def _member_count(db: Session, conversation_id: str) -> int:
    return int(db.execute(
        select(func.count()).select_from(ConversationMember).where(
            ConversationMember.conversation_id == conversation_id,
            ConversationMember.status == MemberStatus.ACTIVE.value)
    ).scalar_one())


def conversation_detail(db: Session, conv: Conversation,
                        user: User) -> dict:
    me = require_member(db, conv, user)
    members = db.execute(
        select(ConversationMember, User)
        .join(User, User.id == ConversationMember.user_id)
        .where(ConversationMember.conversation_id == conv.id,
               ConversationMember.status == MemberStatus.ACTIVE.value)
        .order_by(ConversationMember.joined_at)
    ).all()
    other = _other_member(db, conv, user.id)
    return {
        "id": conv.id,
        "type": conv.conv_type,
        "title": conv.title,
        "status": conv.status,
        "created_by": conv.created_by_user_id,
        "other_user": _public_user(other),
        "my_role": me.role,
        "my_member_id": me.id,
        "members": [{
            "user_id": u.id, "username": u.username,
            "display_name": u.display_name, "role": m.role,
            "joined_at": m.joined_at.isoformat(),
        } for m, u in members],
        "member_count": len(members),
        "pinned": bool(me.pinned),
        "muted": (me.muted_until is not None
                  and _aware(me.muted_until) > _utcnow()),
        "archived": me.archived_at is not None,
        "notify_pref": me.notify_pref,
        "last_read_seq": me.last_read_seq,
        "created_at": conv.created_at.isoformat(),
    }


# ---------------------------------------------------------------------------
# Group management
# ---------------------------------------------------------------------------

def _require_role(member: ConversationMember, *roles: str) -> None:
    if member.role not in roles:
        raise ChatError("forbidden",
                        "You do not have permission for this action.")


def _require_group(conv: Conversation) -> None:
    if conv.conv_type != ConversationType.GROUP.value:
        raise ChatError("not_group", "This is not a group conversation.")
    if conv.status != ConversationStatus.ACTIVE.value:
        raise ChatError("closed", "This conversation is closed.")


def rename_group(db: Session, conv: Conversation, user: User,
                 title: str) -> Conversation:
    _require_group(conv)
    me = require_member(db, conv, user)
    _require_role(me, MemberRole.OWNER.value, MemberRole.ADMIN.value)
    title = (title or "").strip()
    if not title or len(title) > 200:
        raise ChatError("invalid_title",
                        "Group name must be 1-200 characters.")
    conv.title = title
    _event(db, conversation_id=conv.id, actor_user_id=user.id,
           action=ChatEventType.GROUP_RENAMED)
    return conv


def add_member(db: Session, conv: Conversation, actor: User,
               target_ref: str) -> ConversationMember:
    _require_group(conv)
    me = require_member(db, conv, actor)
    _require_role(me, MemberRole.OWNER.value, MemberRole.ADMIN.value)
    target_user_id = _resolve_member_ref(db, target_ref).id
    existing = db.execute(
        select(ConversationMember).where(
            ConversationMember.conversation_id == conv.id,
            ConversationMember.user_id == target_user_id)
    ).scalar_one_or_none()
    if existing is not None:
        if existing.status == MemberStatus.ACTIVE.value:
            raise ChatError("already_member", "Already a member.")
        # Rejoin: reset membership, keep history cutoff at rejoin.
        existing.status = MemberStatus.ACTIVE.value
        existing.left_at = None
        existing.joined_at = _utcnow()
        existing.joined_seq = conv.seq_counter
        existing.role = MemberRole.MEMBER.value
        return existing
    target = db.get(User, target_user_id)
    if target is None:
        raise ChatError("invalid_member",
                        "This account is not available.")
    # Lock the conversation row so joined_seq is consistent with sends.
    db.execute(
        update(Conversation)
        .where(Conversation.id == conv.id)
        .values(updated_at=_utcnow()))
    db.refresh(conv)
    m = ConversationMember(
        conversation_id=conv.id, user_id=target_user_id,
        role=MemberRole.MEMBER.value, status=MemberStatus.ACTIVE.value,
        joined_seq=conv.seq_counter)
    db.add(m)
    db.flush()
    _event(db, conversation_id=conv.id, actor_user_id=actor.id,
           action=ChatEventType.MEMBER_ADDED,
           target_user_id=target_user_id)
    return m


def remove_member(db: Session, conv: Conversation, actor: User,
                  target_ref: str) -> None:
    _require_group(conv)
    me = require_member(db, conv, actor)
    target_user_id = _resolve_member_ref(db, target_ref).id
    target = db.execute(
        select(ConversationMember).where(
            ConversationMember.conversation_id == conv.id,
            ConversationMember.user_id == target_user_id,
            ConversationMember.status == MemberStatus.ACTIVE.value)
    ).scalar_one_or_none()
    if target is None:
        raise ChatError("not_member", "Not an active member.")
    if target.role == MemberRole.OWNER.value:
        raise ChatError("cannot_remove_owner",
                        "The owner cannot be removed; transfer "
                        "ownership first.")
    if actor.id == target_user_id:
        raise ChatError("use_leave", "Use leave to remove yourself.")
    # Admins may only remove plain members; owner may remove anyone
    # except themselves-as-owner (handled above).
    if me.role == MemberRole.ADMIN.value and \
            target.role != MemberRole.MEMBER.value:
        raise ChatError("forbidden",
                        "Admins can only remove members.")
    if me.role == MemberRole.MEMBER.value:
        raise ChatError("forbidden", "Members cannot remove others.")
    target.status = MemberStatus.REMOVED.value
    target.left_at = _utcnow()
    _event(db, conversation_id=conv.id, actor_user_id=actor.id,
           action=ChatEventType.MEMBER_REMOVED,
           target_user_id=target_user_id)


def leave_group(db: Session, conv: Conversation, user: User) -> None:
    _require_group(conv)
    me = require_member(db, conv, user)
    active_owners = db.execute(
        select(func.count()).select_from(ConversationMember).where(
            ConversationMember.conversation_id == conv.id,
            ConversationMember.status == MemberStatus.ACTIVE.value,
            ConversationMember.role == MemberRole.OWNER.value)
    ).scalar_one()
    if me.role == MemberRole.OWNER.value and active_owners <= 1 \
            and _member_count(db, conv.id) > 1:
        raise ChatError("must_transfer",
                        "Transfer ownership or remove all members "
                        "before leaving.")
    me.status = MemberStatus.LEFT.value
    me.left_at = _utcnow()
    _event(db, conversation_id=conv.id, actor_user_id=user.id,
           action=ChatEventType.MEMBER_LEFT)
    # Sole remaining member leaving closes the group.
    if _member_count(db, conv.id) == 0 or (
            me.role == MemberRole.OWNER.value
            and _member_count(db, conv.id) == 1):
        remaining = db.execute(
            select(ConversationMember).where(
                ConversationMember.conversation_id == conv.id,
                ConversationMember.status == MemberStatus.ACTIVE.value)
        ).scalars().all()
        if not remaining:
            conv.status = ConversationStatus.CLOSED.value
            _event(db, conversation_id=conv.id, actor_user_id=user.id,
                   action=ChatEventType.GROUP_CLOSED)


def transfer_ownership(db: Session, conv: Conversation, actor: User,
                       target_ref: str) -> None:
    _require_group(conv)
    me = require_member(db, conv, actor)
    _require_role(me, MemberRole.OWNER.value)
    target_user_id = _resolve_member_ref(db, target_ref).id
    if target_user_id == actor.id:
        raise ChatError("invalid_target", "Already the owner.")
    target = db.execute(
        select(ConversationMember).where(
            ConversationMember.conversation_id == conv.id,
            ConversationMember.user_id == target_user_id,
            ConversationMember.status == MemberStatus.ACTIVE.value)
    ).scalar_one_or_none()
    if target is None:
        raise ChatError("not_member", "Target is not an active member.")
    # Atomic within the caller's transaction: demote self, promote target.
    me.role = MemberRole.ADMIN.value
    target.role = MemberRole.OWNER.value
    conv.created_by_user_id = target_user_id
    _event(db, conversation_id=conv.id, actor_user_id=actor.id,
           action=ChatEventType.OWNERSHIP_TRANSFERRED,
           target_user_id=target_user_id)


def set_member_role(db: Session, conv: Conversation, actor: User,
                    target_ref: str, role: str) -> None:
    _require_group(conv)
    me = require_member(db, conv, actor)
    _require_role(me, MemberRole.OWNER.value)
    target_user_id = _resolve_member_ref(db, target_ref).id
    if role not in (MemberRole.ADMIN.value, MemberRole.MEMBER.value):
        raise ChatError("invalid_role",
                        "Role must be admin or member.")
    target = db.execute(
        select(ConversationMember).where(
            ConversationMember.conversation_id == conv.id,
            ConversationMember.user_id == target_user_id,
            ConversationMember.status == MemberStatus.ACTIVE.value)
    ).scalar_one_or_none()
    if target is None:
        raise ChatError("not_member", "Target is not an active member.")
    if target.role == MemberRole.OWNER.value:
        raise ChatError("cannot_change_owner",
                        "Use ownership transfer for the owner.")
    target.role = role
    _event(db, conversation_id=conv.id, actor_user_id=actor.id,
           action=ChatEventType.ROLE_CHANGED,
           target_user_id=target_user_id, detail={"role": role})


def close_group(db: Session, conv: Conversation, user: User) -> None:
    _require_group(conv)
    me = require_member(db, conv, user)
    _require_role(me, MemberRole.OWNER.value)
    conv.status = ConversationStatus.CLOSED.value
    _event(db, conversation_id=conv.id, actor_user_id=user.id,
           action=ChatEventType.GROUP_CLOSED)


# ---------------------------------------------------------------------------
# Per-member preferences / read state
# ---------------------------------------------------------------------------

def update_prefs(db: Session, conv: Conversation, user: User, *,
                 pinned: bool | None = None,
                 archived: bool | None = None,
                 muted: bool | None = None,
                 notify_pref: str | None = None) -> ConversationMember:
    me = require_member(db, conv, user)
    if conv.conv_type == ConversationType.DIRECT.value and \
            (pinned is not None or archived is not None or muted is not None
             or notify_pref is not None):
        pass  # all prefs are valid for DMs too
    if pinned is not None:
        me.pinned = bool(pinned)
    if archived is not None:
        me.archived_at = _utcnow() if archived else None
    if muted is not None:
        me.muted_until = (_utcnow() + timedelta(hours=8)
                          if muted else None)
    if notify_pref is not None:
        if notify_pref not in (NotifyPref.ALL.value, NotifyPref.NONE.value):
            raise ChatError("invalid_pref", "Invalid notification "
                            "preference.")
        me.notify_pref = notify_pref
    db.flush()
    return me


def mark_read(db: Session, conv: Conversation, user: User,
              up_to_seq: int | None = None) -> dict:
    me = require_member(db, conv, user)
    target = conv.last_message_seq if up_to_seq is None else int(up_to_seq)
    target = max(0, min(target, conv.seq_counter))
    prev = me.last_read_seq
    if target > prev:
        me.last_read_seq = target
        me.last_read_at = _utcnow()
        db.flush()
    return {"conversation_id": conv.id, "last_read_seq": me.last_read_seq,
            "previous_seq": prev, "user_id": user.id}


def mark_unread(db: Session, conv: Conversation, user: User) -> None:
    me = require_member(db, conv, user)
    me.last_read_seq = 0
    me.last_read_at = None
    db.flush()


# ---------------------------------------------------------------------------
# Blocking
# ---------------------------------------------------------------------------

def block_user(db: Session, user: User, target_user_id: str) -> ChatBlock:
    if target_user_id == user.id:
        raise ChatError("invalid_target", "Cannot block yourself.")
    target = db.get(User, target_user_id)
    if target is None:
        raise ChatError("not_found", "Account not found.")
    existing = db.execute(
        select(ChatBlock).where(
            ChatBlock.blocker_user_id == user.id,
            ChatBlock.blocked_user_id == target_user_id)
    ).scalar_one_or_none()
    if existing is not None:
        return existing
    b = ChatBlock(blocker_user_id=user.id, blocked_user_id=target_user_id)
    db.add(b)
    db.flush()
    _event(db, conversation_id=None, actor_user_id=user.id,
           action="user_blocked", target_user_id=target_user_id)
    return b


def unblock_user(db: Session, user: User, target_user_id: str) -> None:
    res = db.execute(
        ChatBlock.__table__.delete().where(
            ChatBlock.blocker_user_id == user.id,
            ChatBlock.blocked_user_id == target_user_id))
    if (res.rowcount or 0) == 0:
        raise ChatError("not_found", "Block not found.")
    db.flush()


def list_blocks(db: Session, user: User) -> list[dict]:
    rows = db.execute(
        select(ChatBlock, User)
        .join(User, User.id == ChatBlock.blocked_user_id)
        .where(ChatBlock.blocker_user_id == user.id)
        .order_by(ChatBlock.created_at.desc())
    ).all()
    return [{"user_id": u.id, "username": u.username,
             "display_name": u.display_name,
             "blocked_at": b.created_at.isoformat()} for b, u in rows]


def is_blocked(db: Session, blocker_id: str, blocked_id: str) -> bool:
    return db.execute(
        select(ChatBlock.id).where(
            ChatBlock.blocker_user_id == blocker_id,
            ChatBlock.blocked_user_id == blocked_id)
    ).first() is not None


# ---------------------------------------------------------------------------
# Reporting
# ---------------------------------------------------------------------------

REPORT_REASONS = {"harassment", "spam", "inappropriate",
                  "impersonation", "other"}


def create_report(db: Session, user: User, *, target_type: str,
                  target_id: str, reason: str,
                  details: str | None) -> ChatReport:
    if target_type not in {t.value for t in ReportTargetType}:
        raise ChatError("invalid_target", "Invalid report target.")
    if reason not in REPORT_REASONS:
        raise ChatError("invalid_reason", "Invalid report reason.")
    r = ChatReport(
        reporter_user_id=user.id, target_type=target_type,
        target_id=target_id[:80], reason=reason,
        details=(details or "")[:2000] or None)
    db.add(r)
    db.flush()
    _event(db, conversation_id=None, actor_user_id=user.id,
           action="report_created",
           detail={"target_type": target_type, "reason": reason})
    return r


def list_my_reports(db: Session, user: User) -> list[dict]:
    rows = db.execute(
        select(ChatReport).where(ChatReport.reporter_user_id == user.id)
        .order_by(ChatReport.created_at.desc()).limit(100)
    ).scalars().all()
    return [{"id": r.id, "target_type": r.target_type,
             "target_id": r.target_id, "reason": r.reason,
             "status": r.status,
             "created_at": r.created_at.isoformat()} for r in rows]


# ---------------------------------------------------------------------------
# Admin views (metadata only — never message content)
# ---------------------------------------------------------------------------

def admin_overview(db: Session) -> dict:
    def _count(model, *conds):
        q = select(func.count()).select_from(model)
        for c in conds:
            q = q.where(c)
        return int(db.execute(q).scalar_one())

    now = _utcnow()
    week = now - timedelta(days=7)
    return {
        "conversations_total": _count(Conversation),
        "conversations_direct": _count(
            Conversation, Conversation.conv_type
            == ConversationType.DIRECT.value),
        "conversations_group": _count(
            Conversation, Conversation.conv_type
            == ConversationType.GROUP.value),
        "memberships_active": _count(
            ConversationMember,
            ConversationMember.status == MemberStatus.ACTIVE.value),
        "messages_total": _count(ChatMessage),
        "messages_last_7d": _count(ChatMessage,
                                   ChatMessage.created_at >= week),
        "messages_today": _count(
            ChatMessage, ChatMessage.created_at >= now.replace(
                hour=0, minute=0, second=0, microsecond=0)),
        "reports_open": _count(ChatReport,
                               ChatReport.status == ReportStatus.OPEN.value),
        "reports_total": _count(ChatReport),
        "blocks_total": _count(ChatBlock),
        "sse_connections": _sse_count(),
    }


def _sse_count() -> int:
    from services import chat_events
    return chat_events.subscriber_count()


def admin_list_reports(db: Session, *, status: str | None = None,
                       page: int = 1, page_size: int = 50) -> dict:
    q = select(ChatReport).order_by(ChatReport.created_at.desc())
    if status:
        q = q.where(ChatReport.status == status)
    total = int(db.execute(
        select(func.count()).select_from(q.subquery())).scalar_one())
    rows = db.execute(
        q.offset((page - 1) * page_size).limit(page_size)).scalars().all()
    # Resolve reporter/target display names without exposing content.
    items = []
    for r in rows:
        reporter = db.get(User, r.reporter_user_id)
        items.append({
            "id": r.id, "target_type": r.target_type,
            "target_id": r.target_id, "reason": r.reason,
            "details": r.details, "status": r.status,
            "reporter": ({"id": reporter.id,
                          "username": reporter.username,
                          "display_name": reporter.display_name}
                         if reporter else None),
            "created_at": r.created_at.isoformat(),
            "resolved_at": (r.resolved_at.isoformat()
                            if r.resolved_at else None),
        })
    return {"items": items, "total": total, "page": page,
            "page_size": page_size}


def admin_resolve_report(db: Session, report_id: str, admin_id: str,
                         status: str) -> ChatReport:
    if status not in (ReportStatus.RESOLVED.value,
                      ReportStatus.DISMISSED.value):
        raise ChatError("invalid_status", "Invalid resolution status.")
    r = db.get(ChatReport, report_id)
    if r is None:
        raise ChatError("not_found", "Report not found.")
    r.status = status
    r.resolved_at = _utcnow()
    r.resolved_by_admin_id = admin_id
    db.flush()
    return r
