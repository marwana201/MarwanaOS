"""Credential management abstraction for future GitHub authorization (R5A).

Memory-only credential handling: tokens are acquired on demand, held in
memory for the single operation, and never persisted to JSON, workflow
state, audit records, logs, or UI. All error paths are redacted.

The existing GET-only ``GitHubClient`` already uses
``GitCredentialManagerProvider`` for read access — this module defines
the *write-capability* credential contract for a future live adapter and
documents the minimum permission scopes. No production credential is
ever requested or used during R5.
"""

from __future__ import annotations

import enum
from dataclasses import dataclass
from typing import Any, Protocol

CREDENTIAL_SCHEMA_VERSION = 1


class CredentialScope(str, enum.Enum):
    """Minimum GitHub permissions a future publisher would need.

    Kept deliberately granular — a future live adapter must request only
    the scope its operation requires, never a blanket token.
    """
    READ_METADATA = "read:repository-metadata"      # GET releases/refs
    UPLOAD_ASSETS = "write:release-assets"          # upload release assets
    PUBLISH_RELEASE = "write:release-publish"       # draft -> published
    MANIFEST_WRITE = "write:manifest-location"      # publish signed manifest


REQUIRED_SCOPES_FOR_PUBLICATION = (
    CredentialScope.UPLOAD_ASSETS,
    CredentialScope.PUBLISH_RELEASE,
    CredentialScope.MANIFEST_WRITE,
)


class CredentialError(RuntimeError):
    """Credential acquisition/validation failure — always redacted."""

    def __init__(self, kind: str, detail: str = ""):
        # detail must never contain token material; callers pass safe text
        super().__init__(f"credential {kind}" + (f": {detail}" if detail else ""))
        self.kind = kind


@dataclass(frozen=True)
class CredentialGrant:
    """In-memory credential handle for ONE operation.

    ``token`` is exposed only via ``use()`` context and is never logged,
    serialized, or stored. The object deliberately has no ``to_dict``.
    """

    scope: CredentialScope
    token: str
    expires_at: float = 0.0
    provider: str = ""

    def __repr__(self) -> str:  # never leak the token
        return f"CredentialGrant(scope={self.scope.value}, provider={self.provider!r})"

    def expired(self, skew: float = 30.0) -> bool:
        import time
        return bool(self.expires_at) and time.time() > (self.expires_at - skew)

    def use(self) -> str:
        """Return the token for the duration of one operation."""
        if self.expired():
            raise CredentialError("expired", "credential expired before use")
        if not self.token:
            raise CredentialError("missing", "empty credential")
        return self.token


class CredentialProvider(Protocol):
    """Narrow provider contract — implementations never persist secrets."""

    name: str

    def acquire(self, scope: CredentialScope) -> CredentialGrant | None: ...
    def status(self) -> dict: ...


class GitCredentialManagerWriteProvider:
    """Boundary for a future write-scoped GCM credential provider.

    R5 does NOT implement acquisition: GitHub fine-grained tokens for
    release writes are not available through the read-only GCM flow used
    by ``GitHubClient``. This class defines the contract and honestly
    reports unavailability — a real implementation is deferred to the
    separately authorized live phase.
    """

    name = "git-credential-manager(write-deferred)"

    def acquire(self, scope: CredentialScope) -> CredentialGrant | None:
        return None  # not implemented — no write credential exists in R5

    def status(self) -> dict:
        return {
            "provider": self.name,
            "available": False,
            "reason": "write-scoped GitHub credentials are not configured; "
                      "live publication remains disabled",
            "scopes_documented": [s.value for s in CredentialScope],
        }


class MemoryCredentialProvider:
    """Test provider — holds a fake token in memory only."""

    name = "memory-test"

    def __init__(self, token: str = "test-token", *, expires_in: float = 3600.0):
        import time
        self._token = token
        self._expires_at = time.time() + expires_in

    def acquire(self, scope: CredentialScope) -> CredentialGrant | None:
        if not self._token:
            return None
        return CredentialGrant(scope=scope, token=self._token,
                               expires_at=self._expires_at,
                               provider=self.name)

    def status(self) -> dict:
        return {"provider": self.name, "available": bool(self._token)}


class InsufficientScopeError(CredentialError):
    """A required credential scope could not be granted."""


class CredentialBroker:
    """Scope-enforcing credential boundary for the (future) live phase (R6C).

    Wraps any ``CredentialProvider`` and enforces least-privilege rules:
    every acquisition names exactly one scope, publication requires ALL of
    ``REQUIRED_SCOPES_FOR_PUBLICATION``, and grants stay memory-only.
    With the default write-deferred provider every acquisition returns
    ``None`` — the broker fails closed, never escalates.
    """

    def __init__(self, provider: CredentialProvider | None = None):
        self._provider = provider or default_credential_provider()

    @property
    def provider_name(self) -> str:
        return getattr(self._provider, "name", "unknown")

    def status(self) -> dict:
        """Safe metadata only — never token material."""
        try:
            data = dict(self._provider.status())
        except Exception:
            data = {"provider": self.provider_name, "available": False}
        data["scopes"] = [s.value for s in CredentialScope]
        data["required_for_publication"] = [
            s.value for s in REQUIRED_SCOPES_FOR_PUBLICATION]
        return data

    def acquire(self, scope: CredentialScope) -> CredentialGrant | None:
        """Acquire a single-scope grant or None (unavailable/expired)."""
        if not isinstance(scope, CredentialScope):
            raise CredentialError("scope", "unknown credential scope requested")
        try:
            grant = self._provider.acquire(scope)
        except Exception as exc:
            raise CredentialError("acquire-failed",
                                  exc.__class__.__name__) from None
        if grant is None:
            return None
        if grant.scope is not scope:
            # silent scope escalation is never permitted
            raise InsufficientScopeError(
                "scope", f"provider returned {grant.scope.value}, "
                         f"requested {scope.value}")
        return grant

    def acquire_for_publication(self) -> dict[CredentialScope, CredentialGrant]:
        """Acquire every scope publication requires — all-or-nothing.

        Raises InsufficientScopeError naming the missing scopes. Grants
        are returned for immediate use; nothing is persisted.
        """
        grants: dict[CredentialScope, CredentialGrant] = {}
        missing: list[str] = []
        for scope in REQUIRED_SCOPES_FOR_PUBLICATION:
            grant = self.acquire(scope)
            if grant is None:
                missing.append(scope.value)
            else:
                grants[scope] = grant
        if missing:
            raise InsufficientScopeError(
                "missing-scopes", "unavailable: " + ", ".join(missing))
        return grants


def default_credential_provider() -> CredentialProvider:
    """The only provider available — honestly reports no write creds."""
    return GitCredentialManagerWriteProvider()


# ---------------------------------------------------------------------------
# Live publication credentials (Release Center)
# ---------------------------------------------------------------------------

WRITE_TOKEN_ENV_VARS = ("MARWANAOS_GITHUB_TOKEN", "GITHUB_TOKEN")


class EnvironmentWriteCredentialProvider:
    """Write-scoped GitHub token from the process environment.

    The owner exports a fine-grained PAT (Contents: write +
    Pull requests: write is NOT needed; required: Contents read/write for
    the manifest, and the token must also permit release writes — a
    classic ``repo`` PAT or a fine-grained PAT with
    ``Contents: Read and write`` covers both the Releases and Contents
    APIs used by the live adapter). The token is read on demand, held in
    memory for one operation, and never logged or persisted.
    """

    name = "environment"

    def __init__(self, env_vars: tuple[str, ...] = WRITE_TOKEN_ENV_VARS):
        self._env_vars = env_vars

    def _token(self) -> str | None:
        import os
        for var in self._env_vars:
            value = os.environ.get(var, "").strip()
            if value:
                return value
        return None

    def acquire(self, scope: CredentialScope) -> CredentialGrant | None:
        token = self._token()
        if not token:
            return None
        import time
        return CredentialGrant(scope=scope, token=token,
                               expires_at=time.time() + 3600.0,
                               provider=self.name)

    def status(self) -> dict:
        configured = [v for v in self._env_vars
                      if __import__("os").environ.get(v, "").strip()]
        return {
            "provider": self.name,
            "available": bool(configured),
            "env_vars": list(self._env_vars),
            "configured_vars": configured,
        }


class GitCredentialManagerTokenProvider:
    """Write token via ``git credential fill`` (Git Credential Manager).

    Reuses the same GCM flow as the read-only ``GitHubClient``: if the
    owner stored a PAT for github.com in Windows Credential Manager, it is
    returned here for the publication operation only. Memory-only.
    """

    name = "git-credential-manager"

    def __init__(self, host: str = "github.com", *, timeout: float = 10.0):
        self._host = host
        self._timeout = timeout

    def _fill(self) -> str | None:
        import subprocess
        request = f"protocol=https\nhost={self._host}\n\n"
        try:
            proc = subprocess.run(
                ["git", "credential", "fill"],
                input=request, capture_output=True, text=True,
                timeout=self._timeout, check=False)
        except (OSError, subprocess.SubprocessError):
            return None
        if proc.returncode != 0:
            return None
        for line in proc.stdout.splitlines():
            if line.startswith("password="):
                token = line[len("password="):].strip()
                return token or None
        return None

    def acquire(self, scope: CredentialScope) -> CredentialGrant | None:
        token = self._fill()
        if not token:
            return None
        import time
        return CredentialGrant(scope=scope, token=token,
                               expires_at=time.time() + 3600.0,
                               provider=self.name)

    def status(self) -> dict:
        return {"provider": self.name, "available": True,
                "note": "queries Git Credential Manager on demand"}


class ChainedCredentialProvider:
    """Try providers in order; first grant wins. Never logs tokens."""

    def __init__(self, providers: list[CredentialProvider]):
        self._providers = list(providers)
        self.name = "+".join(getattr(p, "name", "?") for p in self._providers)

    def acquire(self, scope: CredentialScope) -> CredentialGrant | None:
        for provider in self._providers:
            try:
                grant = provider.acquire(scope)
            except Exception:
                continue
            if grant is not None:
                return grant
        return None

    def status(self) -> dict:
        provider_statuses = []
        for p in self._providers:
            try:
                provider_statuses.append(dict(p.status()))
            except Exception:
                provider_statuses.append({"provider": getattr(p, "name", "?"),
                                          "available": False})
        return {
            "provider": self.name,
            "available": any(s.get("available") for s in provider_statuses),
            "providers": provider_statuses,
        }


def publication_credential_provider() -> CredentialProvider:
    """Provider chain for live publication: env PAT first, then GCM."""
    return ChainedCredentialProvider([
        EnvironmentWriteCredentialProvider(),
        GitCredentialManagerTokenProvider(),
    ])
