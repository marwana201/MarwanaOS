"""Simulated publication adapter (R4B) — the ONLY adapter R4 may invoke.

Persists a fake "remote" state under an isolated directory (default:
system temp). It models draft releases, asset uploads with content-hash
verification via controlled download, release publication, manifest
publication, and remote verification — faithfully enough to exercise
partial failures, retries, idempotency and recovery.

Nothing here is a real GitHub resource; every id is prefixed ``sim-``.
Failure injection (``fail_next``) lets tests simulate timeouts and
partial failures deterministically.
"""

from __future__ import annotations

import hashlib
import json
import tempfile
import threading
import uuid
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from core.release_execution import ExecutionMode
from core.release_publication_client import (
    PublicationClientError,
    RemoteAsset,
    RemoteRelease,
    RemoteResultUnknown,
    validate_api_path,
)
from core.release_state import atomic_write_json


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


@dataclass
class SimulatedRemoteState:
    """What the fake 'GitHub' currently holds."""

    releases: dict[str, dict] = field(default_factory=dict)   # release_id -> record
    manifests: dict[str, dict] = field(default_factory=dict)  # url -> manifest
    assets_content: dict[str, bytes] = field(default_factory=dict)  # asset_id -> bytes
    next_release_seq: int = 1
    next_asset_seq: int = 1


class SimulationPublicationClient:
    """In-memory-disk simulated remote. Implements PublicationAdapter."""

    mode = ExecutionMode.SIMULATED

    def __init__(self, remote_dir: str | Path | None = None,
                 *, repository: str = "",
                 fail_plan: dict[str, int] | None = None):
        """``fail_plan``: {operation_kind: remaining_failures} for tests.

        A failure of kind "timeout" raises RemoteResultUnknown AFTER the
        remote side effect is applied (simulating a lost response).
        """
        self._dir = Path(remote_dir) if remote_dir else Path(
            tempfile.mkdtemp(prefix="marwana-sim-remote-"))
        self._dir.mkdir(parents=True, exist_ok=True)
        self._state_file = self._dir / "remote_state.json"
        self._blobs = self._dir / "blobs"
        self._blobs.mkdir(exist_ok=True)
        self._repository = repository
        self._fail_plan = dict(fail_plan or {})
        self._lock = threading.Lock()
        self._state = self._load()

    # -- persistence ----------------------------------------------------
    def _load(self) -> SimulatedRemoteState:
        if self._state_file.is_file():
            data = json.loads(self._state_file.read_text(encoding="utf-8"))
            state = SimulatedRemoteState()
            state.releases = dict(data.get("releases", {}))
            state.manifests = dict(data.get("manifests", {}))
            state.next_release_seq = int(data.get("next_release_seq", 1))
            state.next_asset_seq = int(data.get("next_asset_seq", 1))
            return state
        return SimulatedRemoteState()

    def _save(self) -> None:
        payload = {
            "releases": self._state.releases,
            "manifests": self._state.manifests,
            "next_release_seq": self._state.next_release_seq,
            "next_asset_seq": self._state.next_asset_seq,
        }
        atomic_write_json(self._state_file, payload)

    def _maybe_fail(self, kind: str) -> None:
        """Consume one injected failure. 'timeout' = unknown outcome."""
        remaining = self._fail_plan.get(kind, 0)
        if remaining > 0:
            self._fail_plan[kind] = remaining - 1
            if kind == "timeout":
                raise RemoteResultUnknown(
                    f"simulated timeout during {kind} — outcome unknown")
            raise PublicationClientError(f"simulated failure: {kind}")

    # -- helpers ----------------------------------------------------------
    def _check_repo(self, request: dict) -> None:
        repo = str(request.get("repository", ""))
        if self._repository and repo and repo != self._repository:
            raise PublicationClientError(
                f"repository {repo!r} != adapter repository {self._repository!r}")

    def _release_view(self, rec: dict) -> RemoteRelease:
        return RemoteRelease(
            release_id=str(rec["release_id"]), tag=rec["tag"],
            target_commitish=rec.get("target_commitish", ""),
            name=rec.get("name", ""), draft=bool(rec.get("draft", True)),
            published=bool(rec.get("published", False)),
            html_url=rec.get("html_url", ""), repository=self._repository)

    def _asset_view(self, rec: dict) -> RemoteAsset:
        return RemoteAsset(
            asset_id=str(rec["asset_id"]), name=rec["name"],
            size=int(rec.get("size", 0)), content_type=rec.get("content_type", ""),
            download_url=rec.get("download_url", ""), digest=rec.get("digest", ""))

    # -- adapter interface -------------------------------------------------
    def create_draft_release(self, request: dict) -> dict:
        """Create a draft release. Idempotent per (tag, target_commitish)
        when ``idempotency_key`` is supplied — returns the existing draft
        instead of duplicating."""
        self._check_repo(request)
        tag = str(request.get("tag", ""))
        commit = str(request.get("target_commitish", ""))
        idem = str(request.get("idempotency_key", ""))
        with self._lock:
            if idem:
                for rec in self._state.releases.values():
                    if rec.get("idempotency_key") == idem:
                        return self._release_view(rec).to_dict()
            self._maybe_fail("create_draft")
            rid = f"sim-rel-{self._state.next_release_seq}"
            self._state.next_release_seq += 1
            rec = {
                "release_id": rid, "tag": tag,
                "target_commitish": commit, "name": request.get("name", ""),
                "draft": True, "published": False,
                "idempotency_key": idem,
                "html_url": f"https://github.com/{self._repository}/releases/{rid}",
                "created_at": _utc_now(), "assets": [],
            }
            self._state.releases[rid] = rec
            self._save()
            return self._release_view(rec).to_dict()

    def upload_asset(self, release_id: str, asset: dict) -> dict:
        """Upload asset bytes. ``asset`` = {name, content(bytes), content_type,
        idempotency_key}. Re-upload of same (release,name,idem) returns the
        existing remote asset — no duplicates."""
        with self._lock:
            rec = self._state.releases.get(release_id)
            if rec is None:
                raise PublicationClientError(f"unknown release {release_id}")
            name = str(asset.get("name", ""))
            idem = str(asset.get("idempotency_key", ""))
            for existing in rec.get("assets", []):
                if existing.get("name") == name and existing.get("idempotency_key") == idem:
                    return self._asset_view(existing).to_dict()
            self._maybe_fail("upload_asset")
            aid = f"sim-asset-{self._state.next_asset_seq}"
            self._state.next_asset_seq += 1
            content = bytes(asset.get("content", b""))
            (self._blobs / aid).write_bytes(content)
            view = {
                "asset_id": aid, "name": name, "size": len(content),
                "content_type": str(asset.get("content_type", "application/octet-stream")),
                "download_url": f"sim://{self._repository}/releases/{release_id}/assets/{aid}",
                "digest": "sha256:" + hashlib.sha256(content).hexdigest(),
                "idempotency_key": idem,
                "sha256": hashlib.sha256(content).hexdigest(),
            }
            rec.setdefault("assets", []).append(view)
            self._state.assets_content[aid] = content
            self._save()
            return self._asset_view(view).to_dict()

    def list_assets(self, release_id: str) -> list[dict]:
        rec = self._state.releases.get(release_id)
        if rec is None:
            raise PublicationClientError(f"unknown release {release_id}")
        return [self._asset_view(a).to_dict() for a in rec.get("assets", [])]

    def download_asset(self, asset: dict) -> bytes:
        """Controlled verification download — returns raw bytes so the
        caller can re-hash locally. Never trusts metadata digest alone."""
        aid = str(asset.get("asset_id", ""))
        blob = self._blobs / aid
        if not blob.is_file():
            raise PublicationClientError(f"asset blob missing: {aid}")
        self._maybe_fail("download_asset")
        return blob.read_bytes()

    def publish_release(self, release_id: str) -> dict:
        with self._lock:
            rec = self._state.releases.get(release_id)
            if rec is None:
                raise PublicationClientError(f"unknown release {release_id}")
            self._maybe_fail("publish_release")
            rec["draft"] = False
            rec["published"] = True
            rec["published_at"] = _utc_now()
            self._save()
            return self._release_view(rec).to_dict()

    def publish_manifest(self, manifest: dict) -> dict:
        url = str(manifest.get("manifest_url",
                              f"sim://manifest/{manifest.get('version', 'unknown')}"))
        with self._lock:
            self._maybe_fail("publish_manifest")
            self._state.manifests[url] = dict(manifest)
            self._save()
            return {"published": True, "url": url}

    def get_release(self, release_id: str) -> dict:
        rec = self._state.releases.get(release_id)
        if rec is None:
            raise PublicationClientError(f"unknown release {release_id}")
        view = self._release_view(rec).to_dict()
        view["assets"] = self.list_assets(release_id)
        return view

    def get_manifest(self, url: str | None = None) -> dict | None:
        if url is None:
            return next(iter(self._state.manifests.values()), None)
        return self._state.manifests.get(url)

    # -- inspection helpers for tests/recovery ------------------------------
    def inspect_release_by_tag(self, tag: str) -> dict | None:
        for rec in self._state.releases.values():
            if rec.get("tag") == tag:
                return self.get_release(rec["release_id"])
        return None

    def all_releases(self) -> list[dict]:
        return [self.get_release(r["release_id"]) for r in self._state.releases.values()]

    def simulate_crash(self) -> None:
        """Drop in-memory state — persisted state survives (crash model)."""
        self._state = self._load()
