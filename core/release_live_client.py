"""Live GitHub publication adapter for MarwanaOS Release Management.

Implements the ``PublicationAdapter`` contract (``core/release_execution``)
against the real GitHub REST API — draft release creation, asset upload,
release publication, and updater-manifest publication via the Contents API.

Security contract (unchanged from R4):
- Construction REQUIRES a ``LiveCapability`` token AND an explicit
  ``authorize_live`` grant — nothing can be built from config/env defaults.
- The token lives in memory only: never logged, never persisted, never
  placed in exception messages.
- Every API path is validated against the canonical endpoint allowlist;
  arbitrary URLs are rejected.
- Ambiguous write outcomes (timeout, 5xx) surface as ``RemoteResultUnknown``
  so the transaction engine reconciles instead of blind-retrying.
"""

from __future__ import annotations

import base64
import json
import urllib.error
import urllib.parse
import urllib.request
from typing import Any, Callable

from core.release_execution import ExecutionMode, LiveCapability
from core.release_publication_client import (
    GITHUB_API_BASE,
    PublicationClientError,
    RemoteResultUnknown,
    validate_api_path,
)

USER_AGENT = "MarwanaOS-ReleaseManager/1.0 (+https://github.com/marwana201/MarwanaOS)"
DEFAULT_TIMEOUT = 60.0          # asset uploads can be large
ASSET_TIMEOUT = 300.0

HttpResponse = Any  # duck-typed: .status .headers .body (bytes)
Transport = Callable[[urllib.request.Request, float], HttpResponse]


class _HttpResponse:
    __slots__ = ("status", "headers", "body")

    def __init__(self, status: int, headers: dict, body: bytes):
        self.status = status
        self.headers = headers
        self.body = body

    def json(self) -> Any:
        try:
            return json.loads(self.body.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise PublicationClientError("GitHub returned a non-JSON body.") from exc


def urllib_transport(request: urllib.request.Request, timeout: float) -> _HttpResponse:
    """Default transport. HTTPError is surfaced as a response (status+body)."""
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            return _HttpResponse(
                status=getattr(response, "status", response.getcode()),
                headers={k.lower(): v for k, v in response.headers.items()},
                body=response.read(),
            )
    except urllib.error.HTTPError as exc:
        return _HttpResponse(
            status=exc.code,
            headers={k.lower(): v for k, v in (exc.headers or {}).items()},
            body=exc.read() if exc.fp else b"",
        )
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        raise RemoteResultUnknown(
            f"network failure during GitHub request: {exc.__class__.__name__}") from exc


class GitHubReleaseWriteClient:
    """Live ``PublicationAdapter`` for the GitHub Releases + Contents APIs.

    ``capability``/``token``/``authorize_live`` mirror the R4 boundary:
    all three must be supplied by a separately authorized caller (the
    Release Manager service, after owner confirmation). ``transport`` and
    ``sleep`` are injectable for tests — no test ever touches the network.
    """

    mode = ExecutionMode.LIVE

    def __init__(
        self,
        repository: str,
        *,
        capability: LiveCapability,
        token: str,
        authorize_live: Callable[[], bool],
        base_url: str = GITHUB_API_BASE,
        timeout: float = DEFAULT_TIMEOUT,
        transport: Transport | None = None,
    ):
        if not capability.verify(token):
            raise PublicationClientError(
                "live adapter requires a valid LiveCapability token")
        try:
            granted = bool(authorize_live())
        except Exception:
            granted = False
        if not granted:
            raise PublicationClientError(
                "live adapter requires an explicit authorize_live() grant")
        owner_repo = repository.split("/", 1)
        if len(owner_repo) != 2 or not all(owner_repo):
            raise PublicationClientError(f"invalid repository: {repository!r}")
        self._repository = repository
        self._owner, self._repo = owner_repo
        self._token = token
        self._base = base_url.rstrip("/")
        self._timeout = timeout
        self._transport = transport or urllib_transport
        self._default_branch = "main"

    # ------------------------------------------------------------- http --
    def _headers(self, *, write: bool = False,
                 content_type: str | None = None) -> dict[str, str]:
        headers = {
            "Accept": "application/vnd.github+json",
            "X-GitHub-Api-Version": "2022-11-28",
            "User-Agent": USER_AGENT,
            "Authorization": f"Bearer {self._token}",
        }
        if content_type:
            headers["Content-Type"] = content_type
        return headers

    def _url(self, path: str, params: dict[str, str] | None = None) -> str:
        url = f"{self._base}{path}"
        if params:
            url += "?" + urllib.parse.urlencode(params)
        return url

    def _request(self, method: str, path: str, *,
                 params: dict[str, str] | None = None,
                 payload: dict | None = None,
                 raw: bytes | None = None,
                 content_type: str | None = None,
                 timeout: float | None = None) -> Any:
        """One HTTP call. ``path`` must pass the release-endpoint allowlist
        or be an explicitly validated contents path."""
        if not (path.startswith("/repos/") or path.startswith("/")):
            raise PublicationClientError(f"bad API path: {path!r}")
        # allowlist validation for release endpoints; contents path allowed
        # only for the canonical manifest file on the default branch.
        if "/contents/" in path:
            expected = (f"/repos/{self._owner}/{self._repo}"
                        f"/contents/updater_manifest.json")
            if path.split("?", 1)[0] != expected:
                raise PublicationClientError(
                    f"contents path outside manifest scope: {path!r}")
        else:
            validate_api_path(path, repository=self._repository)

        data = raw if raw is not None else (
            json.dumps(payload).encode("utf-8") if payload is not None else None)
        headers = self._headers(write=payload is not None or raw is not None,
                                content_type=content_type or
                                ("application/json" if payload is not None else None))
        request = urllib.request.Request(
            self._url(path, params), data=data, headers=headers, method=method)
        try:
            response = self._transport(request, timeout or self._timeout)
        except RemoteResultUnknown:
            raise
        except PublicationClientError:
            raise
        except Exception as exc:  # transport raised something unexpected
            raise RemoteResultUnknown(
                f"transport failure: {exc.__class__.__name__}") from exc

        status = response.status
        if 200 <= status < 300:
            if not response.body:
                return None
            try:
                return response.json()
            except PublicationClientError:
                return {"_raw": response.body.decode("utf-8", "replace")}
        # error mapping — never include token material
        lowered = {k.lower(): v for k, v in (response.headers or {}).items()}
        detail = f"GitHub API {status} for {method} {path.split('?')[0]}"
        if method in ("POST", "PATCH", "PUT") and status >= 500:
            raise RemoteResultUnknown(f"{detail}: server error — outcome unknown")
        if method in ("POST", "PATCH", "PUT") and status in (408, 429):
            raise RemoteResultUnknown(f"{detail}: transient — outcome unknown")
        if status == 401:
            raise PublicationClientError(f"{detail}: authentication failed", )
        if status == 403:
            raise PublicationClientError(f"{detail}: permission denied")
        if status == 404:
            raise PublicationClientError(f"{detail}: not found")
        if status == 422:
            raise PublicationClientError(f"{detail}: rejected")
        if 500 <= status < 600:
            raise PublicationClientError(f"{detail}: server error")
        raise PublicationClientError(f"{detail}: unexpected status {status}")

    # ------------------------------------------------------- releases ----
    def _release_path(self, release_id: str) -> str:
        if not str(release_id).isdigit():
            raise PublicationClientError(f"invalid release id: {release_id!r}")
        return f"/repos/{self._owner}/{self._repo}/releases/{release_id}"

    @staticmethod
    def _remote_release(data: dict) -> dict:
        assets = data.get("assets") or []
        return {
            "release_id": str(data.get("id", "")),
            "tag": str(data.get("tag_name", "")),
            "target_commitish": str(data.get("target_commitish", "")),
            "name": str(data.get("name", "")),
            "draft": bool(data.get("draft")),
            "published": bool(data.get("published_at")),
            "prerelease": bool(data.get("prerelease")),
            "html_url": str(data.get("html_url", "")),
            "repository": "",
            "assets": [
                {"asset_id": str(a.get("id", "")), "name": str(a.get("name", "")),
                 "size": int(a.get("size") or 0),
                 "content_type": str(a.get("content_type", "")),
                 "download_url": str(a.get("browser_download_url", "")),
                 "digest": str(a.get("digest", ""))}
                for a in assets if isinstance(a, dict)
            ],
        }

    def create_draft_release(self, request: dict) -> dict:
        payload = {
            "tag_name": request.get("tag"),
            "target_commitish": request.get("target_commitish"),
            "name": request.get("name"),
            "body": request.get("body", ""),
            "draft": True,
            "prerelease": False,
        }
        payload = {k: v for k, v in payload.items() if v is not None}
        data = self._request("POST",
                             f"/repos/{self._owner}/{self._repo}/releases",
                             payload=payload)
        remote = self._remote_release(data or {})
        remote["repository"] = self._repository
        return remote

    def inspect_release_by_tag(self, tag: str) -> dict | None:
        """Reconciliation helper used by the transaction engine."""
        try:
            data = self._request(
                "GET",
                f"/repos/{self._owner}/{self._repo}/releases/tags/"
                + urllib.parse.quote(str(tag), safe=""))
        except PublicationClientError:
            return None
        if not data:
            return None
        remote = self._remote_release(data)
        remote["repository"] = self._repository
        return remote

    def get_release(self, release_id: str) -> dict:
        data = self._request("GET", self._release_path(release_id))
        remote = self._remote_release(data or {})
        remote["repository"] = self._repository
        return remote

    def list_assets(self, release_id: str) -> list[dict]:
        data = self._request(
            "GET", f"{self._release_path(release_id)}/assets",
            params={"per_page": "100"})
        if not isinstance(data, list):
            return []
        return [
            {"asset_id": str(a.get("id", "")), "name": str(a.get("name", "")),
             "size": int(a.get("size") or 0),
             "content_type": str(a.get("content_type", "")),
             "download_url": str(a.get("browser_download_url", "")),
             "digest": str(a.get("digest", ""))}
            for a in data if isinstance(a, dict)
        ]

    def upload_asset(self, release_id: str, asset: dict) -> dict:
        name = str(asset.get("name", ""))
        content = asset.get("content")
        if not name or content is None:
            raise PublicationClientError("upload_asset requires name+content")
        if not isinstance(content, (bytes, bytearray)):
            content = bytes(content)
        data = self._request(
            "POST", f"{self._release_path(release_id)}/assets",
            params={"name": name},
            raw=bytes(content),
            content_type=str(asset.get("content_type")
                             or "application/octet-stream"),
            timeout=ASSET_TIMEOUT)
        return {
            "asset_id": str((data or {}).get("id", "")),
            "name": name,
            "size": int((data or {}).get("size") or len(content)),
            "state": "uploaded",
        }

    def download_asset(self, asset: dict) -> bytes:
        """Download an asset's bytes for verification (GET, read-only)."""
        asset_id = str(asset.get("asset_id", ""))
        if not asset_id.isdigit():
            raise PublicationClientError(f"invalid asset id: {asset_id!r}")
        # contents-style GET on the asset endpoint returns the binary body.
        path = (f"/repos/{self._owner}/{self._repo}/releases/assets/"
                f"{asset_id}")
        # validate_api_path allowlist covers releases/assets/<id>
        validate_api_path(path, repository=self._repository)
        request = urllib.request.Request(
            self._url(path),
            headers={**self._headers(),
                     "Accept": "application/octet-stream"},
            method="GET")
        try:
            response = self._transport(request, self._timeout)
        except Exception as exc:
            raise PublicationClientError(
                f"asset download failed: {exc.__class__.__name__}") from exc
        if not (200 <= response.status < 300):
            raise PublicationClientError(
                f"asset download status {response.status}")
        return response.body

    def publish_release(self, release_id: str) -> dict:
        data = self._request("PATCH", self._release_path(release_id),
                             payload={"draft": False, "prerelease": False})
        remote = self._remote_release(data or {})
        remote["repository"] = self._repository
        return remote

    # --------------------------------------------------------- manifest --
    def _contents_path(self) -> str:
        return (f"/repos/{self._owner}/{self._repo}"
                f"/contents/updater_manifest.json")

    def _contents_get(self) -> dict | None:
        try:
            data = self._request("GET", self._contents_path(),
                                 params={"ref": self._default_branch})
        except PublicationClientError:
            return None
        return data if isinstance(data, dict) else None

    def get_manifest(self) -> dict | None:
        """Fetch the live ``updater_manifest.json`` from the default branch."""
        data = self._contents_get()
        if not data:
            return None
        content = data.get("content")
        if not content:
            return None
        try:
            raw = base64.b64decode(content).decode("utf-8")
            parsed = json.loads(raw)
        except Exception:
            return None
        return parsed if isinstance(parsed, dict) else None

    def publish_manifest(self, manifest: dict) -> dict:
        """Commit ``updater_manifest.json`` to the default branch.

        Idempotent: when the remote file already equals the signed manifest,
        no write occurs. Uses the Contents API (create-or-update via sha).
        """
        body = json.dumps(manifest, indent=2, ensure_ascii=False) + "\n"
        existing = self._contents_get()
        existing_content = ""
        if existing and existing.get("content"):
            try:
                existing_content = base64.b64decode(
                    existing["content"]).decode("utf-8")
            except Exception:
                existing_content = ""
        if existing_content == body:
            return {"url": self._manifest_url(), "unchanged": True}
        payload: dict[str, Any] = {
            "message": f"release: publish updater manifest v{manifest.get('version')}",
            "content": base64.b64encode(body.encode("utf-8")).decode("ascii"),
            "branch": self._default_branch,
        }
        if existing and existing.get("sha"):
            payload["sha"] = existing["sha"]
        data = self._request("PUT", self._contents_path(), payload=payload)
        return {"url": self._manifest_url(),
                "commit": str((data or {}).get("commit", {}).get("sha", ""))[:12]}

    def _manifest_url(self) -> str:
        return (f"https://raw.githubusercontent.com/{self._owner}/{self._repo}"
                f"/{self._default_branch}/updater_manifest.json")
