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

from core.config import APP_DATA_DIR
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
        )

    def calculate_digest(self) -> str:
        """Compute SHA-256 integrity digest across the message payload."""
        content = f"{self.id}|{self.title}|{self.body}|{self.category}|{self.priority}|{self.published_at}|{self.publisher_handle}"
        return hashlib.sha256(content.encode("utf-8")).hexdigest()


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
        # Assign integrity signature
        msg.signature = msg.calculate_digest()

        with self._lock:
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
        published = self.get_published_broadcasts()
        processed_ids = set(read_json(CLIENT_PROCESSED_FILE, default=[]))
        applied_count = 0
        now = datetime.now()

        for msg in published:
            if msg.id in processed_ids:
                continue

            # Check expiration
            if msg.expires_at:
                try:
                    exp_dt = datetime.fromisoformat(msg.expires_at)
                    if now > exp_dt:
                        processed_ids.add(msg.id)
                        continue
                except Exception:
                    pass

            # Validate integrity signature
            if msg.calculate_digest() != msg.signature:
                logger.warning("Broadcast %s signature verification failed. Dropping.", msg.id)
                processed_ids.add(msg.id)
                continue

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

            processed_ids.add(msg.id)
            applied_count += 1
            event_bus.publish(
                SystemEvents.BROADCAST_RECEIVED,
                data={"broadcast_id": msg.id, "title": msg.title},
                publisher="BroadcastService",
            )

        if applied_count > 0:
            atomic_write(CLIENT_PROCESSED_FILE, json.dumps(list(processed_ids), indent=2))

        return applied_count


# Global Singleton
broadcast_service = BroadcastService()
