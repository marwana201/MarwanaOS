"""Pydantic schemas for the Phase G chat API."""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, Field


class DirectCreate(BaseModel):
    user: str = Field(min_length=1, max_length=320)


class GroupCreate(BaseModel):
    title: str = Field(min_length=1, max_length=200)
    member_ids: list[str] = Field(default_factory=list,
                                  max_length=100)


class ConversationPatch(BaseModel):
    title: str | None = Field(default=None, min_length=1, max_length=200)


class PrefsUpdate(BaseModel):
    pinned: bool | None = None
    archived: bool | None = None
    muted: bool | None = None
    notify_pref: Literal["all", "none"] | None = None


class ReadUpdate(BaseModel):
    up_to_seq: int | None = Field(default=None, ge=0)


class MemberAdd(BaseModel):
    user_id: str = Field(min_length=1, max_length=36)


class RoleUpdate(BaseModel):
    role: Literal["admin", "member"]


class TransferOwnership(BaseModel):
    user_id: str = Field(min_length=1, max_length=36)


class MessageSend(BaseModel):
    content: str = Field(min_length=1, max_length=50000)
    client_key: str | None = Field(default=None, max_length=80)
    reply_to_id: str | None = Field(default=None, max_length=36)
    # Client-asserted AI marker: the desktop AI bridge sets this after
    # generating a response locally. Cosmetic only — the server stores
    # it as metadata; it grants no privileges.
    ai_response: bool = False
    ai_model: str | None = Field(default=None, max_length=120)
    # Optional Connected resource reference (WP-Connected-1): lets a
    # message carry a Share document card. Cosmetic only — access is
    # still enforced by the Share service on every fetch; the field
    # grants no privileges and is never trusted for authorization.
    share_ref: dict[str, Any] | None = Field(default=None)


class MessageEdit(BaseModel):
    content: str = Field(min_length=1, max_length=50000)


class ReactionIn(BaseModel):
    emoji: str = Field(min_length=1, max_length=16)


class BlockCreate(BaseModel):
    user_id: str = Field(min_length=1, max_length=36)


class ReportCreate(BaseModel):
    target_type: Literal["user", "message", "group"]
    target_id: str = Field(min_length=1, max_length=80)
    reason: Literal["harassment", "spam", "inappropriate",
                    "impersonation", "other"]
    details: str | None = Field(default=None, max_length=2000)


class ChatSettingsUpdate(BaseModel):
    show_presence: bool | None = None
