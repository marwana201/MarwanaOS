"""Email abstraction for Phase B.

No provider is selected yet. ``DevOutboxEmailService`` writes generated
messages to an in-memory + optional on-disk outbox so local development
can inspect verification/reset links. It NEVER claims an email was sent.
A real provider implements the same ``EmailService`` interface later.
"""

from __future__ import annotations

import json
import threading
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Protocol

from app.config import get_settings


@dataclass
class OutboundMessage:
    to: str
    subject: str
    kind: str            # verify_email | password_reset
    payload: dict        # contains the token ONLY in dev contexts
    created_at: str = field(
        default_factory=lambda: datetime.now(timezone.utc).isoformat()
    )


class EmailService(Protocol):
    def send_verification(self, to: str, token: str, display_name: str) -> None: ...
    def send_password_reset(self, to: str, token: str, display_name: str) -> None: ...
    def send_email_change(self, to: str, token: str, display_name: str) -> None: ...
    def send_invitation(self, to: str, invitation_id: str,
                        inviter_name: str) -> None: ...


class DevOutboxEmailService:
    """Development-only outbox. Records messages; sends nothing."""

    def __init__(self, outbox_file: Path | None = None) -> None:
        self._messages: list[OutboundMessage] = []
        self._lock = threading.Lock()
        self._outbox_file = outbox_file

    def _record(self, msg: OutboundMessage) -> None:
        with self._lock:
            self._messages.append(msg)
            if self._outbox_file is not None:
                try:
                    self._outbox_file.parent.mkdir(parents=True, exist_ok=True)
                    with open(self._outbox_file, "a", encoding="utf-8") as fh:
                        fh.write(json.dumps({
                            "to": msg.to, "subject": msg.subject,
                            "kind": msg.kind, "payload": msg.payload,
                            "created_at": msg.created_at,
                        }) + "\n")
                except OSError:
                    pass

    def send_verification(self, to: str, token: str, display_name: str) -> None:
        self._record(OutboundMessage(
            to=to,
            subject="MarwanaOS — verify your email",
            kind="verify_email",
            payload={"token": token, "display_name": display_name},
        ))

    def send_password_reset(self, to: str, token: str, display_name: str) -> None:
        self._record(OutboundMessage(
            to=to,
            subject="MarwanaOS — password reset",
            kind="password_reset",
            payload={"token": token, "display_name": display_name},
        ))

    def send_email_change(self, to: str, token: str, display_name: str) -> None:
        self._record(OutboundMessage(
            to=to,
            subject="MarwanaOS — confirm email change",
            kind="change_email",
            payload={"token": token, "display_name": display_name},
        ))

    def send_invitation(self, to: str, invitation_id: str,
                        inviter_name: str) -> None:
        # Dev event only — deliberately NO token/link in the payload or
        # the persistent outbox file. The plaintext token is returned
        # once in the invitation-create API response; production email
        # delivery would inject the link at send time instead.
        self._record(OutboundMessage(
            to=to,
            subject="MarwanaOS — invitation",
            kind="invitation",
            payload={"invitation_id": invitation_id,
                     "inviter_name": inviter_name},
        ))

    def outbox(self) -> list[OutboundMessage]:
        with self._lock:
            return list(self._messages)

    def clear(self) -> None:
        with self._lock:
            self._messages.clear()


_settings = get_settings()
_outbox_path = Path(_settings.dev_outbox_path) if _settings.dev_outbox_path else None
email_service: EmailService = DevOutboxEmailService(_outbox_path)
