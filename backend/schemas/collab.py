"""Phase I — MarwanaOS Collaboration: Pydantic schemas."""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel, Field


class CollabDocumentCreate(BaseModel):
    resource_type: str = Field(min_length=1, max_length=24)
    resource_id: str | None = Field(default=None, max_length=64)
    workspace_id: str | None = Field(default=None, max_length=36)
    project_id: str | None = Field(default=None, max_length=36)
    title: str | None = Field(default=None, max_length=200)
    # Note seed content (ignored for whiteboard docs).
    note_blocks: list[dict[str, Any]] | None = None


class CollabOp(BaseModel):
    client_op_id: str = Field(min_length=1, max_length=64)
    type: str = Field(min_length=1, max_length=48)
    payload: dict[str, Any] = Field(default_factory=dict)
    base_revision: int | None = None


class CollabOpsSubmit(BaseModel):
    ops: list[CollabOp] = Field(min_length=1, max_length=50)
    base_revision: int | None = None


class CollabSessionJoin(BaseModel):
    state: str = Field(default="viewing", max_length=16)


class CollabHeartbeat(BaseModel):
    state: str | None = Field(default=None, max_length=16)
    # WP-COLLAB-A: ephemeral cursor {page,x,y,zoom,select,tool} —
    # max ~2KB na sanitizing in de service; nooit gepersisteerd.
    cursor: dict[str, Any] | None = None


class CollabVersionCreate(BaseModel):
    label: str | None = Field(default=None, max_length=120)


# --- WP-COLLAB-D: guest-sessies via publieke share-links -----------------

class GuestJoin(BaseModel):
    name: str = Field(min_length=1, max_length=40)
    state: str = Field(default="editing", max_length=16)


class GuestHeartbeat(BaseModel):
    session_id: str = Field(min_length=1, max_length=64)
    state: str | None = Field(default=None, max_length=16)
    cursor: dict[str, Any] | None = None


class GuestLeave(BaseModel):
    session_id: str = Field(default="", max_length=64)


class GuestOps(BaseModel):
    session_id: str = Field(min_length=1, max_length=64)
    ops: list[CollabOp] = Field(min_length=1, max_length=50)
    base_revision: int | None = None
