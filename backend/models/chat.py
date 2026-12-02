"""Phase G — MarwanaOS Chat: conversations, members, messages.

Design notes
------------
* ``Conversation.direct_key`` is the canonical ``"uidA:uidB"`` pair for
  direct conversations; the unique constraint makes DM creation
  idempotent. ``NULL`` for groups (SQL unique constraints permit
  multiple NULLs on both SQLite and PostgreSQL).
* ``Conversation.seq_counter`` is incremented under a row lock on
  every send, giving each message a stable per-conversation ordering
  cursor that survives identical timestamps and client clock skew.
* ``ConversationMember`` is the single membership/read-state row:
  role, join/leave timestamps, read cursor (``last_read_seq``),
  notification preference, mute/archive/pin flags. One row per
  (conversation, user) — re-joining updates the same row.
* ``joined_seq`` records the conversation sequence at join time.
  Group members only see messages with ``seq > joined_seq`` — a clear,
  predictable history policy (documented in PHASE_G).
* ``ChatMessage`` is soft-deleted (``deleted_at`` + ``deleted_by``);
  content is retained for audit but never serialized once deleted.
  ``client_key`` + ``(conversation_id, sender_user_id)`` gives
  idempotent sends.
* ``MessageReaction`` uniqueness on (message, user, emoji) makes
  add/remove race-safe.
* ``ChatBlock`` / ``ChatReport`` are the safety foundation; reports
  carry metadata only — never message bodies.
* ``ChatEvent`` is the chat audit trail for membership/administrative
  actions; message content is never written here.
"""

from __future__ import annotations

import enum
from datetime import datetime

from sqlalchemy import (
    JSON, Boolean, CheckConstraint, DateTime, ForeignKey, Integer,
    String, Text, UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column

from models.base import Base, TimestampMixin, new_uuid, utcnow


class ConversationType(str, enum.Enum):
    DIRECT = "direct"
    GROUP = "group"


class ConversationStatus(str, enum.Enum):
    ACTIVE = "active"
    CLOSED = "closed"   # owner closed the group; read-only


class MemberRole(str, enum.Enum):
    OWNER = "owner"
    ADMIN = "admin"
    MEMBER = "member"


class MemberStatus(str, enum.Enum):
    ACTIVE = "active"
    LEFT = "left"
    REMOVED = "removed"


class MessageType(str, enum.Enum):
    TEXT = "text"
    SYSTEM = "system"


class NotifyPref(str, enum.Enum):
    ALL = "all"
    NONE = "none"


class ReportTargetType(str, enum.Enum):
    USER = "user"
    MESSAGE = "message"
    GROUP = "group"


class ReportStatus(str, enum.Enum):
    OPEN = "open"
    RESOLVED = "resolved"
    DISMISSED = "dismissed"


class ChatEventType:
    MEMBER_ADDED = "member_added"
    MEMBER_REMOVED = "member_removed"
    MEMBER_LEFT = "member_left"
    ROLE_CHANGED = "role_changed"
    OWNERSHIP_TRANSFERRED = "ownership_transferred"
    GROUP_RENAMED = "group_renamed"
    GROUP_CLOSED = "group_closed"
    MESSAGE_DELETED_BY_MOD = "message_deleted_by_mod"
    REPORT_RESOLVED = "report_resolved"


class Conversation(TimestampMixin, Base):
    __tablename__ = "chat_conversations"

    id: Mapped[str] = mapped_column(
        String(36), primary_key=True, default=new_uuid)
    conv_type: Mapped[str] = mapped_column(String(16), nullable=False)
    title: Mapped[str | None] = mapped_column(String(200), nullable=True)
    status: Mapped[str] = mapped_column(
        String(16), nullable=False, default=ConversationStatus.ACTIVE.value)
    created_by_user_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="CASCADE"),
        index=True, nullable=False)
    direct_key: Mapped[str | None] = mapped_column(
        String(80), nullable=True, unique=True, index=True)
    last_message_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    last_message_seq: Mapped[int] = mapped_column(
        Integer, nullable=False, default=0)
    last_message_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True)
    seq_counter: Mapped[int] = mapped_column(
        Integer, nullable=False, default=0)
    # Phase H: optional workspace/project linkage. When set, chat
    # authorization additionally requires an active workspace
    # membership (enforced in chat_service.require_member).
    workspace_id: Mapped[str | None] = mapped_column(
        String(36), nullable=True, index=True)
    project_id: Mapped[str | None] = mapped_column(
        String(36), nullable=True, index=True)
    metadata_json: Mapped[dict] = mapped_column(JSON, default=dict)

    __table_args__ = (
        CheckConstraint(
            "conv_type IN ('direct','group')", name="ck_chat_conv_type"),
        CheckConstraint(
            "status IN ('active','closed')", name="ck_chat_conv_status"),
    )


class ConversationMember(TimestampMixin, Base):
    __tablename__ = "chat_conversation_members"

    id: Mapped[str] = mapped_column(
        String(36), primary_key=True, default=new_uuid)
    conversation_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("chat_conversations.id",
                               ondelete="CASCADE"),
        index=True, nullable=False)
    user_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="CASCADE"),
        index=True, nullable=False)
    role: Mapped[str] = mapped_column(
        String(16), nullable=False, default=MemberRole.MEMBER.value)
    status: Mapped[str] = mapped_column(
        String(16), nullable=False, default=MemberStatus.ACTIVE.value)
    joined_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, nullable=False)
    joined_seq: Mapped[int] = mapped_column(
        Integer, nullable=False, default=0)
    left_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True)
    last_read_seq: Mapped[int] = mapped_column(
        Integer, nullable=False, default=0)
    last_read_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True)
    notify_pref: Mapped[str] = mapped_column(
        String(16), nullable=False, default=NotifyPref.ALL.value)
    muted_until: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True)
    archived_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True)
    pinned: Mapped[bool] = mapped_column(Boolean, default=False)

    __table_args__ = (
        UniqueConstraint("conversation_id", "user_id",
                         name="uq_chat_member_conv_user"),
        CheckConstraint(
            "role IN ('owner','admin','member')", name="ck_chat_role"),
        CheckConstraint(
            "status IN ('active','left','removed')",
            name="ck_chat_member_status"),
        CheckConstraint(
            "notify_pref IN ('all','none')", name="ck_chat_notify_pref"),
    )


class ChatMessage(TimestampMixin, Base):
    __tablename__ = "chat_messages"

    id: Mapped[str] = mapped_column(
        String(36), primary_key=True, default=new_uuid)
    conversation_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("chat_conversations.id",
                               ondelete="CASCADE"),
        index=True, nullable=False)
    seq: Mapped[int] = mapped_column(Integer, nullable=False)
    sender_user_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="CASCADE"),
        index=True, nullable=False)
    msg_type: Mapped[str] = mapped_column(
        String(16), nullable=False, default=MessageType.TEXT.value)
    content: Mapped[str] = mapped_column(Text, nullable=False, default="")
    client_key: Mapped[str | None] = mapped_column(String(80), nullable=True)
    reply_to_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("chat_messages.id", ondelete="SET NULL"),
        nullable=True)
    edited_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True)
    deleted_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True)
    deleted_by_user_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True)
    metadata_json: Mapped[dict] = mapped_column(JSON, default=dict)

    __table_args__ = (
        UniqueConstraint("conversation_id", "seq",
                         name="uq_chat_msg_conv_seq"),
        UniqueConstraint("conversation_id", "sender_user_id",
                         "client_key", name="uq_chat_msg_idem"),
        CheckConstraint(
            "msg_type IN ('text','system')", name="ck_chat_msg_type"),
    )


class MessageReaction(TimestampMixin, Base):
    __tablename__ = "chat_message_reactions"

    id: Mapped[str] = mapped_column(
        String(36), primary_key=True, default=new_uuid)
    message_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("chat_messages.id", ondelete="CASCADE"),
        index=True, nullable=False)
    user_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="CASCADE"),
        index=True, nullable=False)
    emoji: Mapped[str] = mapped_column(String(16), nullable=False)

    __table_args__ = (
        UniqueConstraint("message_id", "user_id", "emoji",
                         name="uq_chat_reaction"),
    )


class ChatBlock(Base):
    __tablename__ = "chat_blocks"

    id: Mapped[str] = mapped_column(
        String(36), primary_key=True, default=new_uuid)
    blocker_user_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="CASCADE"),
        index=True, nullable=False)
    blocked_user_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="CASCADE"),
        index=True, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, nullable=False)

    __table_args__ = (
        UniqueConstraint("blocker_user_id", "blocked_user_id",
                         name="uq_chat_block"),
        CheckConstraint("blocker_user_id != blocked_user_id",
                        name="ck_chat_block_self"),
    )


class ChatReport(TimestampMixin, Base):
    __tablename__ = "chat_reports"

    id: Mapped[str] = mapped_column(
        String(36), primary_key=True, default=new_uuid)
    reporter_user_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="CASCADE"),
        index=True, nullable=False)
    target_type: Mapped[str] = mapped_column(String(16), nullable=False)
    target_id: Mapped[str] = mapped_column(String(80), nullable=False)
    reason: Mapped[str] = mapped_column(String(32), nullable=False)
    details: Mapped[str | None] = mapped_column(Text, nullable=True)
    status: Mapped[str] = mapped_column(
        String(16), nullable=False, default=ReportStatus.OPEN.value)
    resolved_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True)
    resolved_by_admin_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("admins.id", ondelete="SET NULL"),
        nullable=True)

    __table_args__ = (
        CheckConstraint(
            "target_type IN ('user','message','group')",
            name="ck_chat_report_target"),
        CheckConstraint(
            "status IN ('open','resolved','dismissed')",
            name="ck_chat_report_status"),
    )


class ChatEvent(Base):
    """Append-only chat audit trail (membership/admin actions).

    Never stores message content — ``detail_json`` holds ids, roles
    and reason codes only.
    """

    __tablename__ = "chat_events"

    id: Mapped[str] = mapped_column(
        String(36), primary_key=True, default=new_uuid)
    conversation_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("chat_conversations.id",
                               ondelete="CASCADE"),
        index=True, nullable=True)
    actor_user_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True)
    action: Mapped[str] = mapped_column(String(48), nullable=False)
    target_user_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True)
    detail_json: Mapped[dict] = mapped_column(JSON, default=dict)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, nullable=False)
