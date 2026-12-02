"""Typed errors for the connected package."""

from __future__ import annotations


class ConnectedError(Exception):
    """Base class for all connected-package failures."""

    def __init__(self, code: str = "error", message: str = ""):
        super().__init__(message or code)
        self.code = code
        self.message = message or code


class OfflineError(ConnectedError):
    """Backend unreachable or timed out. App must keep working locally."""


class AuthError(ConnectedError):
    """Authentication failed (bad credentials, suspended, etc.)."""


class SessionExpiredError(AuthError):
    """Access token invalid/expired and refresh failed."""


class RateLimitedError(ConnectedError):
    """Server-side rate limit hit."""

    def __init__(self, retry_after: int = 60):
        super().__init__("rate_limited", "Too many requests.")
        self.retry_after = retry_after
