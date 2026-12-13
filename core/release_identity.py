"""Verified approver identity for MarwanaOS Release Management (R5A).

Typed identity model + narrow provider interface. Reuses the existing
Connected account session when available; falls back to an explicitly
labeled ``local-unverified`` identity for development. Never invents an
authenticated identity, never exposes tokens, never uses display names
as unique identifiers.
"""

from __future__ import annotations

import time
from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Protocol

IDENTITY_SCHEMA_VERSION = 1


class AuthStatus(str, Enum):
    VERIFIED = "verified"            # authenticated session, fresh
    STALE = "stale"                  # authenticated but outside freshness window
    UNVERIFIED = "unverified"        # local-unverified dev identity
    MISSING = "missing"              # no identity at all
    EXPIRED = "expired"              # credentials expired/revoked


class AssuranceLevel(str, Enum):
    NONE = "none"
    LOCAL = "local"                  # local-unverified
    SESSION = "session"              # authenticated app session
    FRESH_SESSION = "fresh-session"  # authenticated within freshness window


@dataclass(frozen=True)
class ReleaseIdentity:
    """Typed identity presented to the approval layer."""

    subject_id: str                  # stable unique id — NEVER a display name
    display_name: str
    provider: str                    # e.g. "connected-account", "local"
    status: AuthStatus
    assurance: AssuranceLevel
    verified_at: float = 0.0         # epoch seconds of last verification
    session_ref: str = ""            # opaque reference — never a token
    schema_version: int = IDENTITY_SCHEMA_VERSION

    def is_usable_for_approval(self, *, require_verified: bool,
                               freshness_seconds: float = 0.0) -> bool:
        """Whether this identity may back an approval decision."""
        if require_verified:
            if self.status not in (AuthStatus.VERIFIED, AuthStatus.STALE):
                return False
            if self.assurance is AssuranceLevel.NONE:
                return False
            if freshness_seconds > 0:
                age = time.time() - self.verified_at
                if age > freshness_seconds or self.status is AuthStatus.STALE:
                    return False
            return True
        # development mode: any non-missing identity with a subject id
        return bool(self.subject_id) and self.status is not AuthStatus.MISSING

    def approval_binding(self) -> dict:
        """Fields bound into an approval record — no secrets, no tokens."""
        return {
            "subject_id": self.subject_id,
            "provider": self.provider,
            "auth_status": self.status.value,
            "assurance": self.assurance.value,
            "verified_at": self.verified_at,
            "identity_schema_version": self.schema_version,
        }

    def to_dict(self) -> dict:
        return {
            "identity_schema_version": self.schema_version,
            "subject_id": self.subject_id,
            "display_name": self.display_name,
            "provider": self.provider,
            "status": self.status.value,
            "assurance": self.assurance.value,
            "verified_at": self.verified_at,
            "session_ref": self.session_ref,
        }


class MissingIdentity(ReleaseIdentity):
    pass


def missing_identity() -> ReleaseIdentity:
    return ReleaseIdentity(subject_id="", display_name="", provider="none",
                           status=AuthStatus.MISSING,
                           assurance=AssuranceLevel.NONE)


def local_unverified_identity(subject: str = "local-operator") -> ReleaseIdentity:
    """Development identity — explicitly NOT authenticated."""
    return ReleaseIdentity(
        subject_id=f"local:{subject}",
        display_name=subject,
        provider="local-unverified",
        status=AuthStatus.UNVERIFIED,
        assurance=AssuranceLevel.LOCAL,
        verified_at=time.time(),
    )


class IdentityProvider(Protocol):
    """Narrow interface — implementations never expose tokens/passwords."""

    name: str

    def get_current_identity(self) -> ReleaseIdentity: ...
    def get_identity_status(self) -> dict: ...
    def require_verified_identity(self, *, freshness_seconds: float = 0.0
                                  ) -> ReleaseIdentity: ...


class ConnectedAccountProvider:
    """Reads the existing Connected account session (read-only).

    Uses ``account_auth.current_session().user`` for a stable subject id.
    Does NOT trigger login, refresh, or any network call — it only
    reflects the already-established session. Tokens never leave the
    session object.
    """

    name = "connected-account"

    def __init__(self, session_getter: Any = None):
        self._session_getter = session_getter

    def _session(self):
        if self._session_getter is not None:
            return self._session_getter()
        try:
            from core.connected.auth import account_auth
            return account_auth.current_session()
        except Exception:
            return None

    @staticmethod
    def _subject_of(user: dict) -> str:
        for key in ("id", "sub", "user_id", "account_id"):
            value = user.get(key)
            if value:
                return str(value)
        return ""

    def get_current_identity(self) -> ReleaseIdentity:
        session = self._session()
        if session is None:
            return missing_identity()
        user = dict(getattr(session, "user", {}) or {})
        subject = self._subject_of(user)
        authenticated = bool(getattr(session, "is_authenticated", False))
        access_valid = bool(getattr(session, "access_valid", lambda: False)())
        if not subject:
            return missing_identity() if not authenticated else ReleaseIdentity(
                subject_id="", display_name=str(user.get("username", "")),
                provider=self.name, status=AuthStatus.MISSING,
                assurance=AssuranceLevel.NONE)
        if not authenticated:
            return ReleaseIdentity(
                subject_id=subject,
                display_name=str(user.get("username") or user.get("display_name") or ""),
                provider=self.name, status=AuthStatus.EXPIRED,
                assurance=AssuranceLevel.NONE)
        now = time.time()
        expires = float(getattr(session, "expires_at", 0.0) or 0.0)
        fresh = access_valid and (expires - now) > 60
        return ReleaseIdentity(
            subject_id=subject,
            display_name=str(user.get("username") or user.get("display_name") or ""),
            provider=self.name,
            status=AuthStatus.VERIFIED if access_valid else AuthStatus.EXPIRED,
            assurance=AssuranceLevel.FRESH_SESSION if fresh else AssuranceLevel.SESSION,
            verified_at=now,
            session_ref="connected-session",  # opaque, no token material
        )

    def get_identity_status(self) -> dict:
        ident = self.get_current_identity()
        return {"provider": self.name, "status": ident.status.value,
                "assurance": ident.assurance.value,
                "subject_present": bool(ident.subject_id),
                "display_name": ident.display_name}

    def require_verified_identity(self, *, freshness_seconds: float = 0.0
                                  ) -> ReleaseIdentity:
        ident = self.get_current_identity()
        if not ident.is_usable_for_approval(require_verified=True,
                                            freshness_seconds=freshness_seconds):
            raise PermissionError(
                f"Release approval requires a verified Connected identity "
                f"(status={ident.status.value}).")
        return ident


class LocalIdentityProvider:
    """Development provider — wraps the local-unverified identity."""

    name = "local"

    def __init__(self, subject: str = "local-operator"):
        self._subject = subject

    def get_current_identity(self) -> ReleaseIdentity:
        return local_unverified_identity(self._subject)

    def get_identity_status(self) -> dict:
        ident = self.get_current_identity()
        return {"provider": self.name, "status": ident.status.value,
                "assurance": ident.assurance.value,
                "subject_present": True,
                "display_name": ident.display_name}

    def require_verified_identity(self, *, freshness_seconds: float = 0.0
                                  ) -> ReleaseIdentity:
        raise PermissionError(
            "Local identity cannot satisfy production-grade approval "
            "requirements — sign in to a Connected account.")


def default_identity_provider() -> IdentityProvider:
    """Prefer Connected; fall back to local-unverified for development."""
    try:
        provider = ConnectedAccountProvider()
        ident = provider.get_current_identity()
        if ident.status is not AuthStatus.MISSING:
            return provider
    except Exception:
        pass
    return LocalIdentityProvider()


def strict_identity_provider(session_getter: Any = None) -> IdentityProvider:
    """Production-readiness provider: Connected ONLY — never local.

    When no Connected session exists this returns the Connected provider
    anyway: it reports ``MISSING``/``EXPIRED`` honestly and every
    verified-only permission fails closed. There is deliberately NO
    fallback to ``local-unverified`` on this path.
    """
    return ConnectedAccountProvider(session_getter=session_getter)


def identity_provider_for_policy(policy: Any,
                                 injected: IdentityProvider | None = None
                                 ) -> IdentityProvider:
    """Select the identity provider for a resolved policy (R6A).

    PRODUCTION_READINESS → strict Connected-only provider (injected test
    providers still honored for tests). DEVELOPMENT/TEST → the standard
    Connected-or-local provider. An injected provider always wins — it is
    the explicit, narrow seam tests and future composition roots use.
    """
    if injected is not None:
        return injected
    mode = getattr(getattr(policy, "policy_config", None), "mode", None)
    mode_value = getattr(mode, "value", mode)
    if mode_value == "production-readiness":
        return strict_identity_provider()
    return default_identity_provider()
