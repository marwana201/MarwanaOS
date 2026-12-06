"""Phase G — MarwanaOS Chat: message lifecycle, reactions, history, search.

Send path locks the conversation row (``SELECT ... FOR UPDATE`` on
PostgreSQL; a no-op but harmless on SQLite where writes serialise) so
``seq_counter`` assignment and ``last_message_*`` updates are atomic
per conversation. Idempotent sends are enforced by the
``(conversation_id, sender_user_id, client_key)`` unique constraint —
a duplicate returns the already-persisted message.

Serialization is batched: one page of messages triggers one user
lookup map, one reaction aggregate and one parent-message lookup —
never per-message queries.
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Any

from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from app.config import get_settings
from models.chat import (
    ChatMessage, Conversation, ConversationMember, ConversationStatus,
    ConversationType, MemberRole, MemberStatus, MessageReaction,
    MessageType,
)
from models.user import User
from services import chat_service as cs


# ---------------------------------------------------------------------------
# Serialization
# ---------------------------------------------------------------------------

def _user_brief(u: User | None) -> dict | None:
    if u is None:
        return None
    return {"id": u.id, "username": u.username,
            "display_name": u.display_name}


def serialize_message(db: Session, msg: ChatMessage, *,
                      viewer: User, conv: Conversation,
                      users: dict[str, User] | None = None,
                      reactions: dict[str, list] | None = None,
                      parents: dict[str, ChatMessage] | None = None,
                      member_last_read: dict[str, int] | None = None
                      ) -> dict:
    deleted = msg.deleted_at is not None
    sender = (users or {}).get(msg.sender_user_id) or db.get(
        User, msg.sender_user_id)
    out = {
        "id": msg.id,
        "conversation_id": msg.conversation_id,
        "seq": msg.seq,
        "type": msg.msg_type,
        "sender": _user_brief(sender),
        "content": "" if deleted else msg.content,
        "deleted": deleted,
        "edited": msg.edited_at is not None,
        "edited_at": msg.edited_at.isoformat() if msg.edited_at else None,
        "client_key": msg.client_key,
        "created_at": msg.created_at.isoformat(),
        "reply_to": None,
        "reactions": [],
        "ai": bool((msg.metadata_json or {}).get("ai")),
        "ai_model": (msg.metadata_json or {}).get("ai_model"),
        "share_ref": (msg.metadata_json or {}).get("share_ref"),
    }
    if msg.reply_to_id:
        parent = (parents or {}).get(msg.reply_to_id)
        if parent is None:
            parent = db.get(ChatMessage, msg.reply_to_id)
        if parent is not None:
            p_sender = (users or {}).get(parent.sender_user_id) or db.get(
                User, parent.sender_user_id)
            out["reply_to"] = {
                "id": parent.id, "seq": parent.seq,
                "sender": _user_brief(p_sender),
                "content": ("" if parent.deleted_at is not None
                            else parent.content[:200]),
                "deleted": parent.deleted_at is not None,
            }
    if reactions is not None and msg.id in reactions:
        out["reactions"] = reactions[msg.id]
    # Read receipt: for direct convos expose the peer's cursor; for
    # groups expose how many active members have read past this seq.
    if conv.conv_type == ConversationType.DIRECT.value:
        other_id = next(
            (uid for uid in cs.member_user_ids(db, conv.id)
             if uid != viewer.id), None)
        if other_id and member_last_read is not None:
            out["read_by_peer"] = (
                member_last_read.get(other_id, 0) >= msg.seq)
        elif other_id:
            mm = cs.active_member(db, conv.id, other_id)
            out["read_by_peer"] = bool(
                mm and mm.last_read_seq >= msg.seq)
    else:
        mlr = member_last_read or {}
        if mlr:
            total = len(mlr)
            read = sum(1 for uid, seq in mlr.items()
                       if seq >= msg.seq and uid != viewer.id)
            out["read_count"] = read
            out["read_total"] = total - 1 if viewer.id in mlr else total
    return out


def serialize_page(db: Session, conv: Conversation, viewer: User,
                   messages: list[ChatMessage]) -> list[dict]:
    if not messages:
        return []
    user_ids = {m.sender_user_id for m in messages}
    user_ids |= {m.deleted_by_user_id for m in messages
                 if m.deleted_by_user_id}
    parent_ids = {m.reply_to_id for m in messages if m.reply_to_id}
    parents: dict[str, ChatMessage] = {}
    if parent_ids:
        for p in db.execute(select(ChatMessage).where(
                ChatMessage.id.in_(parent_ids))).scalars().all():
            parents[p.id] = p
            user_ids.add(p.sender_user_id)
    users = {u.id: u for u in db.execute(
        select(User).where(User.id.in_(user_ids))).scalars().all()} \
        if user_ids else {}

    # Reactions aggregate for the page.
    reactions: dict[str, list] = {m.id: [] for m in messages}
    if messages:
        rows = db.execute(
            select(MessageReaction, User)
            .join(User, User.id == MessageReaction.user_id)
            .where(MessageReaction.message_id.in_(
                [m.id for m in messages]))
            .order_by(MessageReaction.created_at)
        ).all()
        for r, u in rows:
            reactions[r.message_id].append({
                "emoji": r.emoji, "user_id": u.id,
                "username": u.username})

    member_last_read = {
        uid: seq for uid, seq in db.execute(
            select(ConversationMember.user_id,
                   ConversationMember.last_read_seq).where(
                ConversationMember.conversation_id == conv.id,
                ConversationMember.status == MemberStatus.ACTIVE.value)
        ).all()}

    return [serialize_message(
        db, m, viewer=viewer, conv=conv, users=users,
        reactions=reactions, parents=parents,
        member_last_read=member_last_read) for m in messages]


# ---------------------------------------------------------------------------
# Sending
# ---------------------------------------------------------------------------

def _check_can_send(db: Session, conv: Conversation, user: User) -> None:
    if conv.status != ConversationStatus.ACTIVE.value:
        raise cs.ChatError("closed", "This conversation is closed.")
    me = cs.active_member(db, conv.id, user.id)
    if me is None:
        raise cs.ChatError("not_member",
                           "You are not a member of this conversation.")
    if conv.conv_type == ConversationType.DIRECT.value:
        other_id = next(
            (uid for uid in cs.member_user_ids(db, conv.id)
             if uid != user.id), None)
        if other_id and (cs.is_blocked(db, user.id, other_id)
                         or cs.is_blocked(db, other_id, user.id)):
            raise cs.ChatError("blocked",
                               "Messages cannot be sent in this "
                               "conversation.")


def send_message(db: Session, conv: Conversation, user: User, *,
                 content: str, client_key: str | None = None,
                 reply_to_id: str | None = None,
                 ai_response: bool = False,
                 ai_model: str | None = None,
                 share_ref: dict | None = None
                 ) -> tuple[ChatMessage, bool]:
    """Returns (message, created). ``created=False`` means an
    idempotent replay of an earlier send with the same client_key."""
    settings = get_settings()
    _check_can_send(db, conv, user)
    content = (content or "").strip("\n")
    if not content.strip():
        raise cs.ChatError("empty_message", "Message cannot be empty.")
    if len(content) > settings.chat_max_message_chars:
        raise cs.ChatError("too_long",
                           f"Message exceeds "
                           f"{settings.chat_max_message_chars} characters.")
    if reply_to_id:
        parent = db.get(ChatMessage, reply_to_id)
        if parent is None or parent.conversation_id != conv.id:
            raise cs.ChatError("invalid_reply",
                               "Reply target is not in this "
                               "conversation.")

    # Idempotent replay: same client_key from same sender returns the
    # already-persisted message instead of duplicating.
    if client_key:
        existing = db.execute(
            select(ChatMessage).where(
                ChatMessage.conversation_id == conv.id,
                ChatMessage.sender_user_id == user.id,
                ChatMessage.client_key == client_key)
        ).scalar_one_or_none()
        if existing is not None:
            return existing, False

    # Lock the conversation row so seq assignment is atomic per conv.
    locked = db.execute(
        select(Conversation).where(Conversation.id == conv.id)
        .with_for_update()
    ).scalar_one()
    seq = locked.seq_counter + 1
    locked.seq_counter = seq
    now = datetime.now(timezone.utc)
    metadata = {}
    if ai_response:
        # Cosmetic AI marker (client-asserted — see MessageSend).
        metadata = {"ai": True,
                    "ai_model": (ai_model or "")[:120] or None,
                    "ai_provider": "marwana-local"}
    if share_ref:
        # Connected resource card (WP-Connected-1): store only the
        # whitelisted fields — never arbitrary client metadata. Access
        # is still enforced by the Share service on every fetch.
        doc_id = str(share_ref.get("doc_id") or "")[:64]
        if doc_id:
            metadata["share_ref"] = {
                "doc_id": doc_id,
                "title": str(share_ref.get("title") or "")[:200],
                "doc_type": str(share_ref.get("doc_type") or "")[:40],
            }
    msg = ChatMessage(
        conversation_id=conv.id, seq=seq, sender_user_id=user.id,
        msg_type=MessageType.TEXT.value, content=content,
        client_key=client_key or None, reply_to_id=reply_to_id,
        metadata_json=metadata)
    db.add(msg)
    db.flush()
    locked.last_message_id = msg.id
    locked.last_message_seq = seq
    locked.last_message_at = now
    # NOTE: the sender's read cursor is intentionally NOT advanced here —
    # unread counts already exclude the sender's own messages, and
    # advancing the cursor would wrongly mark the peer's earlier
    # messages as read. Clients mark read explicitly via /read.
    db.flush()
    return msg, True


def post_system_message(db: Session, conv: Conversation, *,
                        content: str) -> ChatMessage:
    """Internal system line (e.g. membership notices). seq-allocated."""
    locked = db.execute(
        select(Conversation).where(Conversation.id == conv.id)
        .with_for_update()).scalar_one()
    seq = locked.seq_counter + 1
    locked.seq_counter = seq
    msg = ChatMessage(
        conversation_id=conv.id, seq=seq,
        sender_user_id=conv.created_by_user_id,
        msg_type=MessageType.SYSTEM.value, content=content[:500])
    db.add(msg)
    db.flush()
    locked.last_message_id = msg.id
    locked.last_message_seq = seq
    locked.last_message_at = datetime.now(timezone.utc)
    db.flush()
    return msg


# ---------------------------------------------------------------------------
# Editing / deletion
# ---------------------------------------------------------------------------

def edit_message(db: Session, conv: Conversation, user: User,
                 message_id: str, content: str) -> ChatMessage:
    msg = db.get(ChatMessage, message_id)
    if msg is None or msg.conversation_id != conv.id:
        raise cs.ChatError("not_found", "Message not found.")
    if msg.deleted_at is not None:
        raise cs.ChatError("deleted", "Message was deleted.")
    if msg.msg_type != MessageType.TEXT.value:
        raise cs.ChatError("not_editable", "System messages cannot "
                           "be edited.")
    if msg.sender_user_id != user.id:
        raise cs.ChatError("forbidden",
                           "You can only edit your own messages.")
    settings = get_settings()
    window = timedelta(minutes=settings.chat_edit_window_minutes)
    if datetime.now(timezone.utc) - _aware(msg.created_at) > window:
        raise cs.ChatError("edit_expired",
                           "The edit window has passed.")
    content = (content or "").strip("\n")
    if not content.strip():
        raise cs.ChatError("empty_message",
                           "Message cannot be empty.")
    if len(content) > settings.chat_max_message_chars:
        raise cs.ChatError("too_long", "Message too long.")
    msg.content = content
    msg.edited_at = datetime.now(timezone.utc)
    db.flush()
    return msg


def delete_message(db: Session, conv: Conversation, user: User,
                   message_id: str) -> ChatMessage:
    msg = db.get(ChatMessage, message_id)
    if msg is None or msg.conversation_id != conv.id:
        raise cs.ChatError("not_found", "Message not found.")
    if msg.deleted_at is not None:
        raise cs.ChatError("deleted", "Message was already deleted.")
    me = cs.active_member(db, conv.id, user.id)
    is_mod = me is not None and conv.conv_type == \
        ConversationType.GROUP.value and me.role in (
            MemberRole.OWNER.value, MemberRole.ADMIN.value)
    if msg.sender_user_id != user.id and not is_mod:
        raise cs.ChatError("forbidden",
                           "You can only delete your own messages.")
    msg.deleted_at = datetime.now(timezone.utc)
    msg.deleted_by_user_id = user.id
    if is_mod and msg.sender_user_id != user.id:
        cs._event(db, conversation_id=conv.id, actor_user_id=user.id,
                  action="message_deleted_by_mod",
                  detail={"message_id": msg.id})
    db.flush()
    return msg


def _aware(dt: datetime) -> datetime:
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)


# ---------------------------------------------------------------------------
# History / search
# ---------------------------------------------------------------------------

def list_history(db: Session, conv: Conversation, user: User, *,
                 before_seq: int | None = None,
                 limit: int = 50) -> dict:
    cs.require_member(db, conv, user)
    me = cs.active_member(db, conv.id, user.id)
    limit = max(1, min(limit, 100))
    # Deleted messages are included as tombstones so clients render
    # placeholders consistently; content is stripped at serialization.
    q = select(ChatMessage).where(
        ChatMessage.conversation_id == conv.id,
        ChatMessage.seq > me.joined_seq)
    if before_seq is not None:
        q = q.where(ChatMessage.seq < int(before_seq))
    rows = db.execute(
        q.order_by(ChatMessage.seq.desc()).limit(limit + 1)
    ).scalars().all()
    has_more = len(rows) > limit
    page = list(reversed(rows[:limit]))
    return {
        "items": serialize_page(db, conv, user, page),
        "next_cursor": (str(page[0].seq) if has_more and page else None),
        "has_more": has_more,
    }


def search_messages(db: Session, user: User, *, q: str,
                    conversation_id: str | None = None,
                    limit: int = 50) -> dict:
    settings = get_settings()
    q = (q or "").strip()
    if len(q) < 2 or len(q) > 200:
        raise cs.ChatError("invalid_query",
                           "Search query must be 2-200 characters.")
    limit = max(1, min(limit, 50))
    # Only conversations where the user is an active member.
    member_convs = select(ConversationMember.conversation_id).where(
        ConversationMember.user_id == user.id,
        ConversationMember.status == MemberStatus.ACTIVE.value)
    base = (select(ChatMessage, Conversation)
            .join(Conversation,
                  Conversation.id == ChatMessage.conversation_id)
            .where(ChatMessage.conversation_id.in_(member_convs),
                   ChatMessage.deleted_at.is_(None),
                   ChatMessage.content.ilike(f"%{_escape_like(q)}%",
                                             escape="\\"))
            .order_by(ChatMessage.created_at.desc())
            .limit(limit))
    if conversation_id:
        conv = cs.require_conversation(db, conversation_id, user)
        base = base.where(ChatMessage.conversation_id == conv.id)
    rows = db.execute(base).all()
    items = []
    for msg, conv in rows:
        items.append({
            "id": msg.id, "seq": msg.seq,
            "conversation_id": conv.id,
            "conversation_title": conv.title,
            "conversation_type": conv.conv_type,
            "sender": _user_brief(db.get(User, msg.sender_user_id)),
            "snippet": _snippet(msg.content, q),
            "created_at": msg.created_at.isoformat(),
        })
    return {"items": items, "query": q}


def _escape_like(s: str) -> str:
    return s.replace("\\", "\\\\").replace("%", "\\%").replace(
        "_", "\\_")


def _snippet(content: str, q: str, width: int = 120) -> str:
    idx = content.lower().find(q.lower())
    if idx < 0:
        return content[:width]
    start = max(0, idx - 40)
    return ("…" if start else "") + content[start:start + width] + \
        ("…" if start + width < len(content) else "")


# ---------------------------------------------------------------------------
# Reactions
# ---------------------------------------------------------------------------

REACTION_MAX_LEN = 16


def add_reaction(db: Session, conv: Conversation, user: User,
                 message_id: str, emoji: str) -> dict:
    cs.require_member(db, conv, user)
    msg = db.get(ChatMessage, message_id)
    if msg is None or msg.conversation_id != conv.id:
        raise cs.ChatError("not_found", "Message not found.")
    if msg.deleted_at is not None:
        raise cs.ChatError("deleted", "Message was deleted.")
    emoji = (emoji or "").strip()
    if not emoji or len(emoji) > REACTION_MAX_LEN:
        raise cs.ChatError("invalid_reaction",
                           "Invalid reaction value.")
    existing = db.execute(
        select(MessageReaction).where(
            MessageReaction.message_id == message_id,
            MessageReaction.user_id == user.id,
            MessageReaction.emoji == emoji)
    ).scalar_one_or_none()
    if existing is None:
        db.add(MessageReaction(message_id=message_id,
                               user_id=user.id, emoji=emoji))
        db.flush()
    return reaction_summary(db, message_id)


def remove_reaction(db: Session, conv: Conversation, user: User,
                    message_id: str, emoji: str) -> dict:
    cs.require_member(db, conv, user)
    res = db.execute(
        MessageReaction.__table__.delete().where(
            MessageReaction.message_id == message_id,
            MessageReaction.user_id == user.id,
            MessageReaction.emoji == (emoji or "").strip()))
    if (res.rowcount or 0) == 0:
        raise cs.ChatError("not_found", "Reaction not found.")
    db.flush()
    return reaction_summary(db, message_id)


def reaction_summary(db: Session, message_id: str) -> dict:
    rows = db.execute(
        select(MessageReaction, User)
        .join(User, User.id == MessageReaction.user_id)
        .where(MessageReaction.message_id == message_id)
        .order_by(MessageReaction.created_at)
    ).all()
    by_emoji: dict[str, list] = {}
    for r, u in rows:
        by_emoji.setdefault(r.emoji, []).append(
            {"user_id": u.id, "username": u.username})
    return {"message_id": message_id,
            "reactions": [{"emoji": e, "count": len(us), "users": us}
                          for e, us in by_emoji.items()]}
