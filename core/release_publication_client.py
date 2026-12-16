"""Publication adapter boundary for MarwanaOS Release Management (R4B).

Defines the narrow, typed interface for publication operations and the
LIVE adapter boundary. The existing ``core/github_client.py`` GitHubClient
remains strictly GET-only and is NOT modified — write operations live only
behind this separate adapter contract.

LIVE mode requires an explicit ``LiveCapability`` (see
``core/release_execution.py``). No adapter can be constructed from config
defaults, environment variables, or CLI flags. During R4 no live adapter
is instantiated anywhere.
"""

from __future__ import annotations

import re
import urllib.parse
from dataclasses import dataclass, field
from typing import Any

from core.release_execution import ExecutionMode, LiveCapability

GITHUB_API_BASE = "https://api.github.com"
_ALLOWED_API_PREFIX = "/repos/"

# Canonical endpoint shapes — the ONLY paths a live adapter may ever call.
# Every path is validated against these patterns; arbitrary URLs rejected.
_ALLOWED_ENDPOINTS = (
    re.compile(r"^/repos/[^/]+/[^/]+/releases$"),
    re.compile(r"^/repos/[^/]+/[^/]+/releases/\d+$"),
    re.compile(r"^/repos/[^/]+/[^/]+/releases/\d+/assets$"),
    re.compile(r"^/repos/[^/]+/[^/]+/releases/assets/\d+$"),
    re.compile(r"^/repos/[^/]+/[^/]+/releases/tags/[^/]+$"),
    # read-only commit lookup (release source verification)
    re.compile(r"^/repos/[^/]+/[^/]+/commits/[0-9a-fA-F]{7,40}$"),
)


class PublicationClientError(RuntimeError):
    """Raised for adapter misuse or rejected operations."""


class RemoteResultUnknown(PublicationClientError):
    """A remote operation's outcome could not be determined (timeout etc.).

    NOT proof of failure — the remote side effect may have occurred.
    Requires reconciliation before any retry.
    """


@dataclass(frozen=True)
class RemoteRelease:
    """Typed view of a remote release (draft or published)."""

    release_id: str
    tag: str
    target_commitish: str
    name: str
    draft: bool
    published: bool
    html_url: str
    repository: str

    def to_dict(self) -> dict:
        return {
            "release_id": self.release_id,
            "tag": self.tag,
            "target_commitish": self.target_commitish,
            "name": self.name,
            "draft": self.draft,
            "published": self.published,
            "html_url": self.html_url,
            "repository": self.repository,
        }


@dataclass(frozen=True)
class RemoteAsset:
    """Typed view of a remote release asset."""

    asset_id: str
    name: str
    size: int
    content_type: str
    download_url: str
    digest: str = ""  # GitHub 'digest' field when present — NOT trusted alone

    def to_dict(self) -> dict:
        return {
            "asset_id": self.asset_id,
            "name": self.name,
            "size": self.size,
            "content_type": self.content_type,
            "download_url": self.download_url,
            "digest": self.digest,
        }


def validate_api_path(path: str, *, repository: str) -> str:
    """Validate an API path against the canonical allowlist.

    Returns the normalized path. Raises PublicationClientError for any
    path outside the documented release endpoints or for a repository
    mismatch.
    """
    if not path.startswith(_ALLOWED_API_PREFIX):
        raise PublicationClientError(f"API path outside /repos/: {path!r}")
    parsed = urllib.parse.urlparse(path)
    clean = parsed.path
    # repository identity must appear as owner/name in the path
    owner_repo = repository.split("/", 1)
    if len(owner_repo) != 2 or not all(owner_repo):
        raise PublicationClientError(f"Invalid repository identity: {repository!r}")
    expected_prefix = f"/repos/{owner_repo[0]}/{owner_repo[1]}"
    if not clean.startswith(expected_prefix):
        raise PublicationClientError(
            f"API path repository {clean.split('/')[2:4]} != configured {repository}")
    tail = clean[len(expected_prefix):]
    full = tail if tail.startswith("/") else "/" + tail
    candidate = f"{expected_prefix}{full}"
    if not any(p.match(candidate) for p in _ALLOWED_ENDPOINTS):
        raise PublicationClientError(f"API path not in allowlist: {clean!r}")
    return candidate


class LivePublicationAdapter:
    """Boundary for a future real GitHub write adapter.

    R4 ships NO live implementation. This class exists to define the
    contract: construction requires a ``LiveCapability`` token AND an
    explicit ``authorize_live`` callback supplied by a separately
    authorized phase. It performs zero network I/O itself.
    """

    mode = ExecutionMode.LIVE

    def __init__(self, capability: LiveCapability, *, token: str,
                 authorize_live: Any = None):
        if not capability.verify(token):
            raise PublicationClientError(
                "Live adapter requires a valid LiveCapability token.")
        if authorize_live is None or not authorize_live():
            raise PublicationClientError(
                "Live adapter requires an explicit authorize_live() grant.")
        raise PublicationClientError(
            "No live publication adapter is implemented in R4.")
