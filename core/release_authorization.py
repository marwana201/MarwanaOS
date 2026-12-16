"""Authorization policy for MarwanaOS Release Management (R5A).

Explicit, typed permissions — preparation and approval are deliberately
distinct grants. Policy is evaluated against a ``ReleaseIdentity``; an
unverified local identity can exercise development permissions but can
never satisfy production-grade approval requirements.

Two-person approval is NOT imposed: MarwanaOS has a single-user account
model today. The policy layer leaves room for it (``required_approvals``)
but defaults to one verified approver.
"""

from __future__ import annotations

import time
from dataclasses import dataclass, field
from enum import Enum
from typing import Any

from core.release_identity import (
    AssuranceLevel,
    AuthStatus,
    ReleaseIdentity,
)

POLICY_VERSION = "r6-authorization-v1"


class PolicyMode(str, Enum):
    """Explicit runtime policy mode — never inferred from config files.

    DEVELOPMENT: local-unverified approvals allowed (honestly stamped).
    TEST:       same permissions as DEVELOPMENT; exists so test suites can
                pin a mode without touching production semantics.
    PRODUCTION_READINESS: APPROVE/REVOKE require a verified, fresh
                identity; the local-unverified provider is NEVER used as
                a fallback — an unavailable identity provider fails closed.
    """

    DEVELOPMENT = "development"
    TEST = "test"
    PRODUCTION_READINESS = "production-readiness"


class Permission(str, Enum):
    VIEW_RELEASES = "view-releases"
    PREPARE_RELEASE = "prepare-release"        # config + dry-run
    RUN_VALIDATION = "run-validation"          # integrity gates
    APPROVE_RELEASE = "approve-release"        # production-grade approval
    REJECT_RELEASE = "reject-release"
    REVOKE_APPROVAL = "revoke-approval"
    RUN_SIMULATION = "run-simulation"          # R4 simulated execution
    PUBLISH_RELEASE = "publish-release"        # live GitHub + website publication
    INSPECT_RECOVERY = "inspect-recovery"
    MANAGE_RELEASE_CONFIGURATION = "manage-release-configuration"


# Permissions that require a VERIFIED identity (not local-unverified).
_VERIFIED_ONLY = frozenset({
    Permission.APPROVE_RELEASE,
    Permission.REVOKE_APPROVAL,
    Permission.PUBLISH_RELEASE,
})

# Permissions available to any non-missing identity (development scope).
_LOCAL_OK = frozenset({
    Permission.VIEW_RELEASES,
    Permission.PREPARE_RELEASE,
    Permission.RUN_VALIDATION,
    Permission.REJECT_RELEASE,
    Permission.RUN_SIMULATION,
    Permission.INSPECT_RECOVERY,
    Permission.MANAGE_RELEASE_CONFIGURATION,
})


@dataclass(frozen=True)
class AuthorizationDecision:
    allowed: bool
    permission: Permission
    reason: str
    identity_status: str = ""
    assurance: str = ""
    policy_digest: str = ""

    def to_dict(self) -> dict:
        return {
            "allowed": self.allowed,
            "permission": self.permission.value,
            "reason": self.reason,
            "identity_status": self.identity_status,
            "assurance": self.assurance,
            "policy_version": POLICY_VERSION,
            "policy_digest": self.policy_digest,
        }


@dataclass(frozen=True)
class ReleasePolicyConfig:
    """Typed, validated policy configuration (R6A).

    Constructed only via :func:`resolve_policy` — there is no path from a
    release-config file or environment variable to a weaker production
    policy. ``digest`` binds approval records to the exact policy that
    authorized them.
    """

    mode: PolicyMode
    require_verified_approval: bool
    approval_freshness_seconds: float
    required_approvals: int
    policy_version: str = POLICY_VERSION

    def __post_init__(self) -> None:
        if self.mode is PolicyMode.PRODUCTION_READINESS \
                and not self.require_verified_approval:
            raise ValueError(
                "production-readiness mode cannot disable verified approval")
        if self.required_approvals < 1:
            raise ValueError("required_approvals must be >= 1")
        if self.approval_freshness_seconds <= 0:
            raise ValueError("approval_freshness_seconds must be positive")

    @property
    def digest(self) -> str:
        from core.release_candidate import digest_obj
        return digest_obj({
            "policy_version": self.policy_version,
            "mode": self.mode.value,
            "require_verified_approval": self.require_verified_approval,
            "approval_freshness_seconds": self.approval_freshness_seconds,
            "required_approvals": self.required_approvals,
        })

    def to_dict(self) -> dict:
        return {
            "policy_version": self.policy_version,
            "mode": self.mode.value,
            "require_verified_approval": self.require_verified_approval,
            "approval_freshness_seconds": self.approval_freshness_seconds,
            "required_approvals": self.required_approvals,
            "digest": self.digest,
        }

    def to_policy(self) -> "ReleaseAuthorizationPolicy":
        return ReleaseAuthorizationPolicy(
            require_verified_approval=self.require_verified_approval,
            approval_freshness_seconds=self.approval_freshness_seconds,
            required_approvals=self.required_approvals,
            policy_config=self)


def resolve_policy(mode: "PolicyMode | str | None" = None,
                   **overrides: Any) -> ReleasePolicyConfig:
    """Build a validated policy config. ``mode`` defaults to DEVELOPMENT.

    PRODUCTION_READINESS forces ``require_verified_approval=True`` —
    overrides cannot weaken it (``__post_init__`` rejects the combination).
    """
    if mode is None:
        mode = PolicyMode.DEVELOPMENT
    if isinstance(mode, str):
        mode = PolicyMode(mode)
    require_verified = overrides.pop("require_verified_approval",
                                     mode is PolicyMode.PRODUCTION_READINESS)
    freshness = float(overrides.pop("approval_freshness_seconds", 900.0))
    required = int(overrides.pop("required_approvals", 1))
    if overrides:
        raise ValueError(f"unknown policy overrides: {sorted(overrides)}")
    return ReleasePolicyConfig(
        mode=mode,
        require_verified_approval=bool(require_verified),
        approval_freshness_seconds=freshness,
        required_approvals=required)


@dataclass
class ReleaseAuthorizationPolicy:
    """Evaluates permissions for identities.

    ``require_verified_approval``: when True, APPROVE/REVOKE require a
    verified (authenticated, optionally fresh) identity — production mode.
    When False (development default), approvals are still recorded but
    stamped with the honest ``local-unverified`` assurance.

    ``policy_config`` (R6A) binds decisions to a typed, digested policy —
    recorded into approval records for audit.
    """

    require_verified_approval: bool = False
    approval_freshness_seconds: float = 900.0   # 15 min re-auth window
    required_approvals: int = 1                  # two-person rule ready
    policy_config: ReleasePolicyConfig | None = None

    def check(self, identity: ReleaseIdentity,
              permission: Permission) -> AuthorizationDecision:
        pd = self.policy_config.digest if self.policy_config else ""

        def _dec(allowed: bool, reason: str) -> AuthorizationDecision:
            return AuthorizationDecision(
                allowed, permission, reason,
                identity.status.value, identity.assurance.value,
                policy_digest=pd)

        if identity.status is AuthStatus.MISSING or not identity.subject_id:
            return _dec(False,
                        "no identity — sign in or use a local development identity")

        # verified-only permissions
        if permission in _VERIFIED_ONLY and self.require_verified_approval:
            ok = identity.is_usable_for_approval(
                require_verified=True,
                freshness_seconds=self.approval_freshness_seconds)
            if not ok:
                return _dec(False,
                            f"permission {permission.value} requires a verified, "
                            f"fresh identity (status={identity.status.value}, "
                            f"assurance={identity.assurance.value})")
            return _dec(True, "verified identity authorized")

        # development-scoped permissions
        if permission in _LOCAL_OK or permission in _VERIFIED_ONLY:
            if permission in _VERIFIED_ONLY and not self.require_verified_approval:
                return _dec(True,
                            "development mode: approval allowed with unverified "
                            "identity (recorded honestly as local-unverified)")
            return _dec(True, "identity authorized for development scope")

        return _dec(False, "unknown permission")

    def can_approve(self, identity: ReleaseIdentity) -> AuthorizationDecision:
        return self.check(identity, Permission.APPROVE_RELEASE)

    def authorization_binding(self, permission: Permission) -> dict:
        """Secret-free policy context recorded into approval records."""
        return {
            "permission": permission.value,
            "policy_version": POLICY_VERSION,
            "policy_digest": (self.policy_config.digest
                              if self.policy_config else ""),
            "mode": (self.policy_config.mode.value
                     if self.policy_config else "unconfigured"),
            "require_verified_approval": self.require_verified_approval,
        }


def default_policy() -> ReleaseAuthorizationPolicy:
    """Development default: verified approval NOT required.

    PRODUCTION_READINESS is never the silent default — it must be
    requested explicitly via ``resolve_policy(PolicyMode.PRODUCTION_READINESS)``.
    """
    return resolve_policy(PolicyMode.DEVELOPMENT).to_policy()


def production_readiness_policy(**overrides: Any) -> ReleaseAuthorizationPolicy:
    """Verified-approval-enforced policy for production-readiness review."""
    return resolve_policy(PolicyMode.PRODUCTION_READINESS, **overrides).to_policy()
