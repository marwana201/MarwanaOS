"""Shared API response envelope and error format.

Every endpoint returns either a domain payload or::

    {"error": {"code": "...", "message": "...", "details": {...}?}}

Codes are stable machine-readable strings — clients must switch on
``code``, never on ``message`` text.
"""

from __future__ import annotations

from typing import Any, Generic, TypeVar

from pydantic import BaseModel, Field

T = TypeVar("T")


class ApiError(BaseModel):
    code: str
    message: str
    details: dict[str, Any] | None = None


class ErrorResponse(BaseModel):
    error: ApiError


class OkResponse(BaseModel):
    ok: bool = True
    detail: str | None = None


class PageMeta(BaseModel):
    total: int = 0
    limit: int = Field(default=50, ge=1, le=200)
    offset: int = Field(default=0, ge=0)
