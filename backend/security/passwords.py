"""Password hashing (Argon2id), JWT access tokens, opaque token helpers,
and password policy validation.

No plaintext passwords or tokens are ever persisted or logged.
"""

from __future__ import annotations

import hashlib
import re
import secrets
from datetime import datetime, timedelta, timezone
from typing import Any

import jwt
from argon2 import PasswordHasher
from argon2.exceptions import VerifyMismatchError

from app.config import get_settings

# OWASP-recommended Argon2id baseline, tuned via settings.
_hasher = PasswordHasher(
    time_cost=get_settings().argon2_time_cost,
    memory_cost=get_settings().argon2_memory_cost,
    parallelism=get_settings().argon2_parallelism,
    hash_len=32,
    salt_len=16,
)

_MIN_PASSWORD_LEN = 10
_MAX_PASSWORD_LEN = 128
_EMAIL_LOCAL_RE = re.compile(r"^[^@\s]+")


def hash_password(password: str) -> str:
    return _hasher.hash(password)


def verify_password(password_hash: str, password: str) -> bool:
    try:
        return _hasher.verify(password_hash, password)
    except (VerifyMismatchError, Exception):
        return False


def needs_rehash(password_hash: str) -> bool:
    try:
        return _hasher.check_needs_rehash(password_hash)
    except Exception:
        return False


def validate_password_policy(password: str, email: str = "") -> str | None:
    """Return an error string, or None when the password is acceptable."""
    if not isinstance(password, str):
        return "Password must be a string."
    if len(password) < _MIN_PASSWORD_LEN:
        return f"Password must be at least {_MIN_PASSWORD_LEN} characters."
    if len(password) > _MAX_PASSWORD_LEN:
        return f"Password must be at most {_MAX_PASSWORD_LEN} characters."
    if email:
        local = _EMAIL_LOCAL_RE.match(email.strip().lower())
        if local and password.strip().lower() == local.group(0):
            return "Password must not equal your email address."
    return None


def normalize_email(email: str) -> str:
    """Canonical form for storage and lookup: trimmed + lowercased."""
    return str(email).strip().lower()


def generate_opaque_token() -> str:
    """Cryptographically random URL-safe token (refresh/email tokens)."""
    return secrets.token_urlsafe(48)


def hash_token(token: str) -> str:
    """SHA-256 hex digest — the only form tokens are ever stored in."""
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def create_access_token(user_id: str, session_id: str = "") -> str:
    """Short-lived JWT access token. Contains no sensitive claims."""
    settings = get_settings()
    now = datetime.now(timezone.utc)
    payload: dict[str, Any] = {
        "sub": user_id,
        "sid": session_id,
        "type": "access",
        "iat": now,
        "exp": now + timedelta(seconds=settings.access_token_ttl_seconds),
        "jti": secrets.token_hex(8),
    }
    return jwt.encode(payload, settings.jwt_secret, algorithm=settings.jwt_algorithm)


def decode_access_token(token: str) -> dict[str, Any] | None:
    """Return claims for a valid access token, else None."""
    settings = get_settings()
    try:
        claims = jwt.decode(
            token, settings.jwt_secret, algorithms=[settings.jwt_algorithm]
        )
    except jwt.PyJWTError:
        return None
    if claims.get("type") != "access" or not claims.get("sub"):
        return None
    return claims


# ----------------------------------------------------------------------
# Administrator tokens — a DIFFERENT token type. Admin access tokens carry
# ``type: "admin_access"`` and are rejected by ``decode_access_token``
# (which requires ``type == "access"``), and vice versa. The two identity
# systems can never be confused for each other.
# ----------------------------------------------------------------------

def create_admin_access_token(admin_id: str, session_id: str = "") -> str:
    """Short-lived JWT for an administrator session."""
    settings = get_settings()
    now = datetime.now(timezone.utc)
    payload: dict[str, Any] = {
        "sub": admin_id,
        "sid": session_id,
        "type": "admin_access",
        "iat": now,
        "exp": now + timedelta(seconds=settings.access_token_ttl_seconds),
        "jti": secrets.token_hex(8),
    }
    return jwt.encode(payload, settings.jwt_secret,
                      algorithm=settings.jwt_algorithm)


def decode_admin_access_token(token: str) -> dict[str, Any] | None:
    """Return claims for a valid ADMIN access token, else None.

    Rejects normal account tokens (``type == "access"``) — admin endpoints
    must never accept user tokens.
    """
    settings = get_settings()
    try:
        claims = jwt.decode(
            token, settings.jwt_secret, algorithms=[settings.jwt_algorithm]
        )
    except jwt.PyJWTError:
        return None
    if claims.get("type") != "admin_access" or not claims.get("sub"):
        return None
    return claims
