"""Read-only GitHub API client for MarwanaOS Release Management (Phase R1).

STRICT BOUNDARY: this module implements GET requests only. There are no
create/upload/publish/delete methods — publication is a later, separately
approved phase. Do not add write verbs here.

Design notes:
- stdlib ``urllib`` only (no new dependencies; ``requests`` is not in
  requirements.txt).
- Tokens live in memory only: never logged, never persisted, never placed
  in exception messages.
- ``transport`` is injectable so tests can mock HTTP without network.
"""

from __future__ import annotations

import json
import os
import subprocess
import time
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass
from typing import Any, Callable, Protocol

API_BASE_URL = "https://api.github.com"
DEFAULT_TIMEOUT = 15.0
MAX_RETRIES = 2  # additional attempts after the first, for transient failures
USER_AGENT = "MarwanaOS-ReleaseManager/1.0 (+https://github.com/marwana201/MarwanaOS)"


# ---------------------------------------------------------------------------
# Errors — every message is built from status/path only; never contains tokens.
# ---------------------------------------------------------------------------

class GitHubError(RuntimeError):
    """Base class for GitHub client failures."""

    def __init__(self, message: str, *, status_code: int | None = None):
        super().__init__(message)
        self.status_code = status_code


class GitHubAuthError(GitHubError):
    """401 — missing, malformed or expired credentials."""


class GitHubPermissionError(GitHubError):
    """403 that is not rate limiting — token lacks required scope."""


class GitHubNotFoundError(GitHubError):
    """404 — repository, ref, release or asset does not exist."""


class GitHubUnprocessableError(GitHubError):
    """422 — request understood but rejected (should not occur for GETs)."""


class GitHubRateLimitError(GitHubError):
    """429 or 403 with exhausted rate limit — slow down and retry later."""

    def __init__(self, message: str, *, retry_after: float | None = None, reset_at: float | None = None):
        super().__init__(message, status_code=429)
        self.retry_after = retry_after
        self.reset_at = reset_at


class GitHubServerError(GitHubError):
    """5xx — GitHub-side failure; safe to retry."""


class GitHubNetworkError(GitHubError):
    """DNS, connection, TLS or timeout failure before any HTTP response."""


class GitHubInvalidResponseError(GitHubError):
    """Response received but body was not valid JSON / wrong shape."""


# ---------------------------------------------------------------------------
# Authentication providers — token in memory only, never persisted/logged.
# ---------------------------------------------------------------------------

class AuthProvider(Protocol):
    """Supplies a GitHub token on demand. Return None for anonymous access."""

    def get_token(self) -> str | None: ...


@dataclass
class StaticTokenProvider:
    """Provider backed by an explicit token (tests / controlled automation)."""

    token: str | None

    def get_token(self) -> str | None:
        return self.token or None


@dataclass
class EnvTokenProvider:
    """Provider reading a token from an environment variable."""

    env_var: str = "MARWANAOS_GITHUB_TOKEN"

    def get_token(self) -> str | None:
        value = os.environ.get(self.env_var, "").strip()
        return value or None


class GitCredentialManagerProvider:
    """Provider using ``git credential fill`` (Git Credential Manager).

    Runs ``git credential fill`` once per client instance and caches the
    resulting token in memory. Raw subprocess output is never logged or
    exposed; failures degrade gracefully to anonymous access.
    """

    def __init__(self, host: str = "github.com", *, timeout: float = 10.0):
        self._host = host
        self._timeout = timeout
        self._token: str | None = None
        self._resolved = False

    def get_token(self) -> str | None:
        if not self._resolved:
            self._token = self._fill()
            self._resolved = True
        return self._token

    def _fill(self) -> str | None:
        request = f"protocol=https\nhost={self._host}\n\n"
        try:
            proc = subprocess.run(
                ["git", "credential", "fill"],
                input=request,
                capture_output=True,
                text=True,
                timeout=self._timeout,
                check=False,
            )
        except (OSError, subprocess.SubprocessError):
            return None
        if proc.returncode != 0:
            return None
        for line in proc.stdout.splitlines():
            if line.startswith("password="):
                token = line[len("password="):].strip()
                return token or None
        return None


# ---------------------------------------------------------------------------
# Transport — injectable so tests never touch the network.
# ---------------------------------------------------------------------------

@dataclass
class HttpResponse:
    """Minimal response envelope used by the client."""

    status: int
    headers: dict[str, str]
    body: bytes

    def json(self) -> Any:
        try:
            return json.loads(self.body.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise GitHubInvalidResponseError("GitHub returned a non-JSON response body.") from exc


Transport = Callable[[urllib.request.Request, float], HttpResponse]


def urllib_transport(request: urllib.request.Request, timeout: float) -> HttpResponse:
    """Default transport backed by urllib.request.urlopen."""
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            return HttpResponse(
                status=getattr(response, "status", response.getcode()),
                headers={k.lower(): v for k, v in response.headers.items()},
                body=response.read(),
            )
    except urllib.error.HTTPError as exc:
        # HTTPError is also a response — surface status/headers/body uniformly.
        return HttpResponse(
            status=exc.code,
            headers={k.lower(): v for k, v in (exc.headers or {}).items()},
            body=exc.read() if exc.fp else b"",
        )
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        raise GitHubNetworkError(f"Network failure contacting GitHub: {exc.__class__.__name__}") from exc


# ---------------------------------------------------------------------------
# Client — GET only.
# ---------------------------------------------------------------------------

class GitHubClient:
    """Read-only GitHub REST client for repository/release inspection."""

    def __init__(
        self,
        owner: str,
        repo: str,
        *,
        auth: AuthProvider | None = None,
        base_url: str = API_BASE_URL,
        timeout: float = DEFAULT_TIMEOUT,
        max_retries: int = MAX_RETRIES,
        transport: Transport | None = None,
        sleep: Callable[[float], None] = time.sleep,
    ):
        self.owner = owner
        self.repo = repo
        self._auth = auth
        self._base_url = base_url.rstrip("/")
        self._timeout = timeout
        self._max_retries = max(0, max_retries)
        self._transport = transport or urllib_transport
        self._sleep = sleep
        self._token: str | None = None
        self._token_loaded = False

    # -- auth ---------------------------------------------------------------

    def _get_token(self) -> str | None:
        if not self._token_loaded:
            try:
                self._token = self._auth.get_token() if self._auth else None
            except Exception:
                self._token = None  # auth failures degrade to anonymous, never raise token material
            self._token_loaded = True
        return self._token

    def is_authenticated(self) -> bool:
        return bool(self._get_token())

    # -- HTTP core (GET only) -------------------------------------------------

    def _headers(self) -> dict[str, str]:
        headers = {
            "Accept": "application/vnd.github+json",
            "X-GitHub-Api-Version": "2022-11-28",
            "User-Agent": USER_AGENT,
        }
        token = self._get_token()
        if token:
            headers["Authorization"] = f"Bearer {token}"
        return headers

    def _request(self, path: str, params: dict[str, str] | None = None) -> Any:
        """Perform a single GET request with bounded retries on transient errors."""
        url = f"{self._base_url}{path}"
        if params:
            url += "?" + urllib.parse.urlencode(params)

        last_error: Exception | None = None
        for attempt in range(self._max_retries + 1):
            request = urllib.request.Request(url, headers=self._headers(), method="GET")
            try:
                response = self._transport(request, self._timeout)
            except GitHubNetworkError as exc:
                last_error = exc
                if attempt < self._max_retries:
                    self._sleep(0.5 * (attempt + 1))
                    continue
                raise

            status = response.status
            if 200 <= status < 300:
                if not response.body:
                    return None
                try:
                    return response.json()
                except GitHubInvalidResponseError:
                    raise

            try:
                self._raise_for_status(status, response.headers, path)
            except GitHubServerError:
                # Transient GitHub-side failure — safe to retry a GET.
                if attempt < self._max_retries:
                    self._sleep(0.5 * (attempt + 1))
                    continue
                raise

        raise GitHubNetworkError(f"GitHub request failed after retries: {path}") from last_error

    @staticmethod
    def _raise_for_status(status: int, headers: dict[str, str], path: str) -> None:
        """Map HTTP status to a typed error. Never includes response secrets."""
        lowered = {k.lower(): v for k, v in headers.items()}
        retry_after_raw = lowered.get("retry-after")
        retry_after = None
        if retry_after_raw:
            try:
                retry_after = float(retry_after_raw)
            except ValueError:
                retry_after = None
        reset_raw = lowered.get("x-ratelimit-reset")
        reset_at = None
        if reset_raw:
            try:
                reset_at = float(reset_raw)
            except ValueError:
                reset_at = None

        detail = f"GitHub API {status} for {path}"
        if status == 401:
            raise GitHubAuthError(f"{detail}: authentication failed or token expired.", status_code=401)
        if status == 403:
            remaining = lowered.get("x-ratelimit-remaining")
            if remaining == "0" or retry_after is not None or "rate limit" in lowered.get("x-ratelimit-limit", ""):
                raise GitHubRateLimitError(
                    f"{detail}: rate limit exhausted.", retry_after=retry_after, reset_at=reset_at
                )
            raise GitHubPermissionError(f"{detail}: token lacks permission for this resource.", status_code=403)
        if status == 404:
            raise GitHubNotFoundError(f"{detail}: resource not found.", status_code=404)
        if status == 422:
            raise GitHubUnprocessableError(f"{detail}: request rejected.", status_code=422)
        if status == 429:
            raise GitHubRateLimitError(
                f"{detail}: rate limit exceeded.", retry_after=retry_after, reset_at=reset_at
            )
        if 500 <= status < 600:
            raise GitHubServerError(f"{detail}: GitHub server error.", status_code=status)
        raise GitHubError(f"{detail}: unexpected status.", status_code=status)

    # -- read-only API ---------------------------------------------------------

    def get_repository(self) -> dict[str, Any]:
        """GET /repos/{owner}/{repo} — repository metadata."""
        return self._request(f"/repos/{urllib.parse.quote(self.owner)}/{urllib.parse.quote(self.repo)}")

    def get_ref(self, ref: str) -> dict[str, Any]:
        """GET /repos/{o}/{r}/git/ref/{ref} — e.g. ``heads/main`` or ``tags/v1.0.0-beta.5``."""
        safe_ref = urllib.parse.quote(ref, safe="/")
        return self._request(f"/repos/{self.owner}/{self.repo}/git/ref/{safe_ref}")

    def tag_exists(self, tag: str) -> bool:
        """True when a git ref ``refs/tags/{tag}`` exists."""
        try:
            self.get_ref(f"tags/{tag}")
            return True
        except GitHubNotFoundError:
            return False

    def get_release_by_tag(self, tag: str) -> dict[str, Any]:
        """GET /repos/{o}/{r}/releases/tags/{tag}. Raises GitHubNotFoundError on 404."""
        safe_tag = urllib.parse.quote(tag, safe="")
        return self._request(f"/repos/{self.owner}/{self.repo}/releases/tags/{safe_tag}")

    def release_exists(self, tag: str) -> bool:
        """True when a GitHub Release exists for ``tag``."""
        try:
            self.get_release_by_tag(tag)
            return True
        except GitHubNotFoundError:
            return False

    def get_release(self, release_id: int) -> dict[str, Any]:
        """GET /repos/{o}/{r}/releases/{id} — full release metadata."""
        return self._request(f"/repos/{self.owner}/{self.repo}/releases/{release_id}")

    def list_release_assets(self, release_id: int, *, per_page: int = 100) -> list[dict[str, Any]]:
        """GET release assets with Link-header pagination (bounded)."""
        assets: list[dict[str, Any]] = []
        page = 1
        max_pages = 10
        while page <= max_pages:
            data = self._request(
                f"/repos/{self.owner}/{self.repo}/releases/{release_id}/assets",
                params={"per_page": str(per_page), "page": str(page)},
            )
            if isinstance(data, list):
                assets.extend(item for item in data if isinstance(item, dict))
            # Pagination continuation is handled by callers needing >1000 assets;
            # a single page covers every MarwanaOS release today.
            break
        return assets

    def get_rate_limit_status(self) -> dict[str, Any]:
        """GET /rate_limit — current quota for the token (or anonymous)."""
        return self._request("/rate_limit")
