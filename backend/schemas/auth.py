"""Auth request/response schemas."""

from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, EmailStr, Field


class RegisterRequest(BaseModel):
    email: EmailStr
    password: str = Field(min_length=1, max_length=128)
    username: str = Field(min_length=1, max_length=64)
    display_name: str = Field(min_length=1, max_length=80)
    age: int = Field(ge=1, le=120)
    # Phase F — optional invitation token. When open registration is
    # disabled, a *valid pending platform invitation* bound to this
    # email is the only way through; it never grants admin rights and
    # is consumed later via the accept flow after email verification.
    invitation_token: str | None = Field(default=None, max_length=200)


class LoginRequest(BaseModel):
    email: EmailStr
    password: str = Field(min_length=1, max_length=128)


class RefreshRequest(BaseModel):
    refresh_token: str = Field(min_length=10, max_length=256)


class PasswordChangeRequest(BaseModel):
    current_password: str = Field(min_length=1, max_length=128)
    new_password: str = Field(min_length=1, max_length=128)


class TokenPair(BaseModel):
    access_token: str
    refresh_token: str
    token_type: str = "bearer"
    expires_in: int


class UserProfile(BaseModel):
    id: str
    email: str
    username: str | None = None
    display_name: str
    status: str
    email_verified: bool
    profile_completed: bool = False
    created_at: datetime
    last_login_at: datetime | None = None


class OwnProfile(BaseModel):
    """Full self-view — includes private fields (age) visible ONLY to
    the account owner via authenticated endpoints."""
    id: str
    email: str
    username: str | None = None
    display_name: str
    age: int | None = None
    age_confirmed_at: datetime | None = None
    status: str
    email_verified: bool
    pending_email: str | None = None
    organization: str | None = None
    discoverable: bool = True
    profile_completed: bool = False
    created_at: datetime
    last_login_at: datetime | None = None


class ProfileUpdateRequest(BaseModel):
    """Partial profile update — every provided field is validated."""
    username: str | None = Field(default=None, min_length=1, max_length=64)
    display_name: str | None = Field(default=None, min_length=1,
                                      max_length=80)
    age: int | None = Field(default=None, ge=1, le=120)
    organization: str | None = Field(default=None, max_length=120)
    discoverable: bool | None = None


class UsernameCheckResponse(BaseModel):
    available: bool
    reason: str = "ok"


class EmailChangeRequest(BaseModel):
    new_email: EmailStr


class SessionInfo(BaseModel):
    id: str
    created_at: datetime
    expires_at: datetime
    last_activity_at: datetime
    ip_address: str | None = None
    user_agent: str | None = None
    active: bool = False
    current: bool = False


class EmailRequest(BaseModel):
    email: EmailStr


class TokenRequest(BaseModel):
    token: str = Field(min_length=10, max_length=256)


class PasswordResetConfirmRequest(BaseModel):
    token: str = Field(min_length=10, max_length=256)
    new_password: str = Field(min_length=1, max_length=128)
