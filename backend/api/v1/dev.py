"""Development-only endpoints. Mounted ONLY when MARWANA_DEV_MODE=true.

Exposes the generated (never sent) verification/reset tokens so local
development can complete email flows without a provider. Must never be
enabled outside local development.
"""

from __future__ import annotations

from fastapi import APIRouter

from services.email_service import DevOutboxEmailService, email_service

router = APIRouter(prefix="/dev", tags=["dev"])


@router.get("/outbox")
def outbox() -> dict:
    if not isinstance(email_service, DevOutboxEmailService):
        return {"messages": []}
    return {
        "messages": [
            {
                "to": m.to,
                "subject": m.subject,
                "kind": m.kind,
                "payload": m.payload,   # contains dev tokens — DEV ONLY
                "created_at": m.created_at,
            }
            for m in email_service.outbox()
        ]
    }
