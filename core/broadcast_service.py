"""Broadcast Distribution System for MarwanaOS.
Allows the authenticated Owner to publish signed official announcements,
maintenance notices, and system alerts to all client installations.
Clients safely fetch broadcasts over HTTPS / local sync and display them via NotificationService.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from datetime import datetime, timedelta
import enum
import hashlib
import hmac
import json
from pathlib import Path
import threading
from typing import Any
import uuid

from core import broadcast_keys
from core.config import APP_DATA_DIR
from core.data_lock import data_lock
from core.event_bus import event_bus
from core.event_catalog import SystemEvents
from core.logger import get_logger
from core.notification_service import (
    NotificationCategory,
    NotificationPriority,
    notification_service,
)
from core.owner_auth import owner_auth_service
from core.storage import atomic_write, read_json

logger = get_logger("BroadcastService")

BROADCAST_STORE = APP_DATA_DIR / "broadcasts" / "published_broadcasts.json"
CLIENT_PROCESSED_FILE = APP_DATA_DIR / "broadcasts" / "client_processed.json"
DRAFT_STORE = APP_DATA_DIR / "broadcasts" / "broadcast_drafts.json"


class BroadcastCategory(enum.Enum):
    ANNOUNCEMENT = "announcement"
    IMPORTANT = "important"
    MAINTENANCE = "maintenance"
    UPDATE = "update"
    SECURITY = "security"
    INFORMATION = "information"


@dataclass
class BroadcastMessage:
    id: str
    title: str
    body: str
    category: str
    priority: str
    published_at: str
    publisher_handle: str
    expires_at: str | None = None
    target_version: str | None = None
    signature: str = ""
    signature_alg: str = ""          # "ed25519" for real signatures
    key_id: str = ""                 # fingerprint of the signing public key
    signing_pubkey: str = ""         # base64url raw ed25519 public key
    status: str = "published"          # published | retracted
    retracted_at: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> BroadcastMessage:
        return cls(
            id=str(data.get("id", uuid.uuid4().hex[:12])),
            title=str(data.get("title", "")),
            body=str(data.get("body", "")),
            category=str(data.get("category", BroadcastCategory.ANNOUNCEMENT.value)),
            priority=str(data.get("priority", "normal")),
            published_at=str(data.get("published_at", datetime.now().isoformat())),
            publisher_handle=str(data.get("publisher_handle", "Owner")),
            expires_at=data.get("expires_at"),
            target_version=data.get("target_version"),
            signature=str(data.get("signature", "")),
            signature_alg=str(data.get("signature_alg", "")),
            key_id=str(data.get("key_id", "")),
            signing_pubkey=str(data.get("signing_pubkey", "")),
            status=str(data.get("status", "published")),
            retracted_at=data.get("retracted_at"),
        )

    def calculate_digest(self) -> str:
        """Compute SHA-256 integrity digest across the message payload."""
        content = f"{self.id}|{self.title}|{self.body}|{self.category}|{self.priority}|{self.published_at}|{self.publisher_handle}"
        return hashlib.sha256(content.encode("utf-8")).hexdigest()


@dataclass
class BroadcastDraft:
    """Unpublished broadcast concept stored locally by the owner."""

    id: str
    title: str
    body: str
    category: str = BroadcastCategory.ANNOUNCEMENT.value
    priority: str = "normal"
    expires_days: int | None = 14
    target_version: str | None = None
    updated_at: str = ""

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "BroadcastDraft":
        return cls(
            id=str(data.get("id", "")),
            title=str(data.get("title", "")),
            body=str(data.get("body", "")),
            category=str(data.get("category", BroadcastCategory.ANNOUNCEMENT.value)),
            priority=str(data.get("priority", "normal")),
            expires_days=data.get("expires_days", 14),
            target_version=data.get("target_version"),
            updated_at=str(data.get("updated_at", "")),
        )


class BroadcastService:
    """Manages publishing and client-side consumption of official system broadcasts."""

    _instance: BroadcastService | None = None
    _lock = threading.RLock()

    def __new__(cls) -> BroadcastService:
        with cls._lock:
            if cls._instance is None:
                cls._instance = super().__new__(cls)
                cls._instance._initialized = False
            return cls._instance

    def __init__(self) -> None:
        if getattr(self, "_initialized", False):
            return
        self._initialized = True
        self._lock = threading.RLock()
        BROADCAST_STORE.parent.mkdir(parents=True, exist_ok=True)

    def publish_broadcast(
        self,
        token: str,
        title: str,
        body: str,
        category: str = BroadcastCategory.ANNOUNCEMENT.value,
        priority: str = "normal",
        expires_days: int | None = 14,
        target_version: str | None = None,
    ) -> tuple[BroadcastMessage | None, str]:
        """Publish an official broadcast. Enforces Owner session authorization."""
        if not owner_auth_service.verify_session(token):
            return None, "Unauthorized: Valid owner session token required."

        title = str(title).strip()
        body = str(body).strip()
        if not title or not body:
            return None, "Title and message body are required."
        if len(title) > 120:
            return None, "Title exceeds maximum length of 120 characters."
        if len(body) > 2000:
            return None, "Message body exceeds maximum length of 2000 characters."

        now = datetime.now()
        expires_at = (now + timedelta(days=expires_days)).isoformat() if expires_days else None
        msg_id = f"bc_{uuid.uuid4().hex[:10]}"

        owner_handle = owner_auth_service.get_owner_handle() or "Owner"

        msg = BroadcastMessage(
            id=msg_id,
            title=title,
            body=body,
            category=category,
            priority=priority,
            published_at=now.isoformat(),
            publisher_handle=owner_handle,
            expires_at=expires_at,
            target_version=target_version,
        )
        # Sign with the owner's ed25519 key. If no key is available the
        # broadcast stays unsigned and clients will (correctly) reject it.
        signed = broadcast_keys.sign_message(msg.to_dict())
        msg = BroadcastMessage.from_dict(signed)
        if not msg.signature_alg:
            logger.warning(
                "Broadcast '%s' published WITHOUT signature — clients will drop it.",
                msg.title,
            )

        with self._lock, data_lock():
            existing = read_json(BROADCAST_STORE, default=[])
            if not isinstance(existing, list):
                existing = []
            existing.insert(0, msg.to_dict())
            # Retain up to 100 historical broadcasts
            if len(existing) > 100:
                existing = existing[:100]
            atomic_write(BROADCAST_STORE, json.dumps(existing, indent=2))

        logger.info("Owner published broadcast '%s' [%s]", msg.title, msg.id)
        event_bus.publish(
            SystemEvents.BROADCAST_PUBLISHED,
            data={"broadcast": msg.to_dict()},
            publisher="BroadcastService",
        )
        return msg, "Broadcast published successfully."

    # ------------------------------------------------------------------
    # Phase A: Drafts, preview support and retraction (local only)
    # ------------------------------------------------------------------

    def _load_drafts(self) -> list[dict[str, Any]]:
        data = read_json(DRAFT_STORE, default=[])
        return data if isinstance(data, list) else []

    def _save_drafts(self, drafts: list[dict[str, Any]]) -> None:
        atomic_write(DRAFT_STORE, json.dumps(drafts[:100], indent=2))

    @staticmethod
    def _validate_fields(
        title: str, body: str
    ) -> str | None:
        """Shared field validation for publish and draft save."""
        title = str(title).strip()
        body = str(body).strip()
        if not title or not body:
            return "Title and message body are required."
        if len(title) > 120:
            return "Title exceeds maximum length of 120 characters."
        if len(body) > 2000:
            return "Message body exceeds maximum length of 2000 characters."
        return None

    def save_draft(
        self,
        token: str,
        title: str,
        body: str,
        category: str = BroadcastCategory.ANNOUNCEMENT.value,
        priority: str = "normal",
        expires_days: int | None = 14,
        target_version: str | None = None,
        draft_id: str | None = None,
    ) -> tuple[BroadcastDraft | None, str]:
        """Create or update a broadcast draft. Requires owner session."""
        if not owner_auth_service.verify_session(token):
            return None, "Unauthorized: Valid owner session token required."

        err = self._validate_fields(title, body)
        if err:
            return None, err

        now = datetime.now().isoformat()
        with self._lock, data_lock():
            drafts = self._load_drafts()
            draft: BroadcastDraft | None = None
            if draft_id:
                for i, item in enumerate(drafts):
                    if isinstance(item, dict) and item.get("id") == draft_id:
                        try:
                            draft = BroadcastDraft.from_dict(item)
                        except Exception:
                            draft = None
                        if draft is not None:
                            drafts[i] = draft.to_dict()
                        break
            if draft is None:
                draft = BroadcastDraft(
                    id=f"bd_{uuid.uuid4().hex[:10]}",
                    title=str(title).strip(),
                    body=str(body).strip(),
                    category=category,
                    priority=priority,
                    expires_days=expires_days,
                    target_version=target_version,
                    updated_at=now,
                )
                drafts.insert(0, draft.to_dict())
            else:
                draft.title = str(title).strip()
                draft.body = str(body).strip()
                draft.category = category
                draft.priority = priority
                draft.expires_days = expires_days
                draft.target_version = target_version
                draft.updated_at = now
                # replace the dict we stored above
                for i, item in enumerate(drafts):
                    if isinstance(item, dict) and item.get("id") == draft.id:
                        drafts[i] = draft.to_dict()
                        break
            self._save_drafts(drafts)

        logger.info("Broadcast draft '%s' saved.", draft.id)
        return draft, "Draft saved."

    def list_drafts(self, token: str) -> list[BroadcastDraft]:
        """Return stored broadcast drafts (owner session required)."""
        if not owner_auth_service.verify_session(token):
            return []
        with self._lock:
            results = []
            for item in self._load_drafts():
                try:
                    results.append(BroadcastDraft.from_dict(item))
                except Exception:
                    continue
            return results

    def delete_draft(self, token: str, draft_id: str) -> tuple[bool, str]:
        """Delete a broadcast draft. Requires owner session."""
        if not owner_auth_service.verify_session(token):
            return False, "Unauthorized: Valid owner session token required."
        with self._lock, data_lock():
            drafts = self._load_drafts()
            kept = [
                d for d in drafts
                if not (isinstance(d, dict) and d.get("id") == draft_id)
            ]
            if len(kept) == len(drafts):
                return False, "Draft not found."
            self._save_drafts(kept)
        return True, "Draft deleted."

    def publish_draft(
        self, token: str, draft_id: str
    ) -> tuple[BroadcastMessage | None, str]:
        """Publish a stored draft, then remove it. Requires owner session."""
        if not owner_auth_service.verify_session(token):
            return None, "Unauthorized: Valid owner session token required."
        draft = None
        with self._lock:
            for item in self._load_drafts():
                if isinstance(item, dict) and item.get("id") == draft_id:
                    try:
                        draft = BroadcastDraft.from_dict(item)
                    except Exception:
                        draft = None
                    break
        if draft is None:
            return None, "Draft not found."

        # Publish first; only consume the draft on success so a failed
        # publish (e.g. expired session) never loses the draft content.
        msg, err = self.publish_broadcast(
            token=token,
            title=draft.title,
            body=draft.body,
            category=draft.category,
            priority=draft.priority,
            expires_days=draft.expires_days,
            target_version=draft.target_version,
        )
        if msg is None:
            return None, err

        with self._lock, data_lock():
            self._save_drafts([
                d for d in self._load_drafts()
                if not (isinstance(d, dict) and d.get("id") == draft_id)
            ])
        return msg, err

    def retract_broadcast(
        self, token: str, broadcast_id: str
    ) -> tuple[BroadcastMessage | None, str]:
        """Retract a published broadcast. Requires owner session.

        The message stays in history with status='retracted' and a
        retracted_at timestamp. Clients that honor the status field will
        not surface it as an active broadcast. NOTE: the remote GitHub
        feed carries the same status field, but older clients ignore it —
        retraction is best-effort for legacy installs.
        """
        if not owner_auth_service.verify_session(token):
            return None, "Unauthorized: Valid owner session token required."

        with self._lock, data_lock():
            data = read_json(BROADCAST_STORE, default=[])
            if not isinstance(data, list):
                return None, "Broadcast store unavailable."
            found = None
            for item in data:
                if isinstance(item, dict) and item.get("id") == broadcast_id:
                    found = item
                    break
            if found is None:
                return None, "Broadcast not found."
            if found.get("status") == "retracted":
                return BroadcastMessage.from_dict(found), "Broadcast already retracted."

            found["status"] = "retracted"
            found["retracted_at"] = datetime.now().isoformat()
            # The signature covers status/retracted_at, so re-sign.
            broadcast_keys.resign_if_signed(found)
            atomic_write(BROADCAST_STORE, json.dumps(data, indent=2))

        msg = BroadcastMessage.from_dict(found)
        logger.info("Owner retracted broadcast '%s' [%s]", msg.title, msg.id)
        event_bus.publish(
            SystemEvents.BROADCAST_PUBLISHED,
            data={"broadcast": msg.to_dict(), "retracted": True},
            publisher="BroadcastService",
        )
        return msg, "Broadcast retracted."

    def get_published_broadcasts(self) -> list[BroadcastMessage]:
        """Return all published broadcasts available in the store."""
        with self._lock:
            data = read_json(BROADCAST_STORE, default=[])
            if not isinstance(data, list):
                return []
            results = []
            for item in data:
                try:
                    results.append(BroadcastMessage.from_dict(item))
                except Exception:
                    continue
            return results

    def fetch_and_apply_new_broadcasts(self) -> int:
        """Client routine: Scans available broadcasts, filters unread/unprocessed ones,
        validates signatures and expiry, and feeds them into NotificationService.
        """
        # MS-06d.2: serialize fetchers in-process via self._lock, but never
        # hold the OS data_lock while dispatching notifications — holding
        # data_lock -> service locks inverted the canonical
        # service-lock -> data_lock order and could produce bounded
        # DataLockTimeouts (MS06D1A finding F1).
        with self._lock:
            return self._fetch_and_apply_locked()

    def _fetch_and_apply_locked(self) -> int:
        # Phase 1 — locked read + validation (no notification dispatch).
        with data_lock():
            published = self.get_published_broadcasts()
            processed_ids = set(read_json(CLIENT_PROCESSED_FILE, default=[]))
            now = datetime.now()
            pending: list[BroadcastMessage] = []
            skips: set[str] = set()

            for msg in published:
                if msg.id in processed_ids:
                    continue

                # Retracted broadcasts must never surface as active notifications
                if getattr(msg, "status", "published") == "retracted":
                    skips.add(msg.id)
                    continue

                # Check expiration
                if msg.expires_at:
                    try:
                        exp_dt = datetime.fromisoformat(msg.expires_at)
                        if now > exp_dt:
                            skips.add(msg.id)
                            continue
                    except Exception:
                        pass

                # Verify the ed25519 signature against the trusted key store.
                # Legacy SHA-256 "digest" signatures are forgeable and rejected.
                ok, reason = broadcast_keys.verify_message(msg.to_dict())
                if not ok:
                    logger.warning(
                        "Broadcast %s rejected: %s. Dropping.", msg.id, reason)
                    skips.add(msg.id)
                    continue

                pending.append(msg)

            # Persist skips (retracted/expired/rejected) immediately so a
            # crash cannot resurrect them. Merge — never drop ids written
            # by another process since our read.
            if skips:
                stored = set(read_json(CLIENT_PROCESSED_FILE, default=[]))
                stored |= skips
                atomic_write(CLIENT_PROCESSED_FILE,
                             json.dumps(list(stored), indent=2))

        # Phase 2 — dispatch notifications WITHOUT the OS lock.
        # self._lock remains held, keeping in-process fetchers serialized.
        applied_ids: list[str] = []
        for msg in pending:
            # Map broadcast priority to NotificationPriority
            p_map = {
                "low": NotificationPriority.LOW,
                "normal": NotificationPriority.NORMAL,
                "high": NotificationPriority.HIGH,
                "critical": NotificationPriority.CRITICAL,
            }
            p = p_map.get(msg.priority.lower(), NotificationPriority.NORMAL)

            # Dispatch into NotificationService
            notification_service.notify(
                title=f"📢 {msg.title}",
                message=msg.body,
                source_app=f"MarwanaOS {msg.category.capitalize()}",
                priority=p,
                category=NotificationCategory.SYSTEM,
                persistent=True,
            )

            applied_ids.append(msg.id)
            event_bus.publish(
                SystemEvents.BROADCAST_RECEIVED,
                data={"broadcast_id": msg.id, "title": msg.title},
                publisher="BroadcastService",
            )

        # Phase 3 — locked merge-write: mark dispatched ids processed.
        # Re-read under the lock so ids added by another writer between
        # phases are preserved.
        if applied_ids:
            with data_lock():
                stored = set(read_json(CLIENT_PROCESSED_FILE, default=[]))
                stored.update(applied_ids)
                atomic_write(CLIENT_PROCESSED_FILE,
                             json.dumps(list(stored), indent=2))

        return len(applied_ids)


# Global Singleton
broadcast_service = BroadcastService()
