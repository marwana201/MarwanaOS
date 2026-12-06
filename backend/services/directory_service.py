"""Colleague directory — org-aware, privacy-first discovery (WP-Connected-3).

Returns ONLY users who:
  - share the caller's self-declared organization (normalized match),
  - have discoverable != False in metadata_json (opt-out respected),
  - are active (not pending/deleted).

Exposes id/username/display_name ONLY — never email or private fields.
Self-declared org grants NO access; conversation/share/workspace
permissions remain the authorization authorities.
"""

from sqlalchemy import select

from models.user import AccountStatus, User
from services import profile_service


def list_colleagues(db, caller: User, q: str | None = None,
                    limit: int = 50) -> list[dict]:
    caller_org = profile_service.normalize_organization(
        profile_service.organization_of(caller))
    if not caller_org:
        return []  # no org selected -> nothing to discover
    rows = db.execute(
        select(User).where(User.id != caller.id)
    ).scalars().all()
    needle = (q or "").strip().lower()
    out = []
    for u in rows:
        if u.status != AccountStatus.ACTIVE.value:
            continue
        meta = u.metadata_json or {}
        if meta.get("discoverable", True) is False:
            continue
        u_org = profile_service.normalize_organization(
            meta.get("organization"))
        if u_org != caller_org:
            continue
        name = (u.display_name or "").lower()
        handle = (u.username or "").lower()
        if needle and needle not in name and needle not in handle:
            continue
        out.append({
            "id": u.id,
            "username": u.username,
            "display_name": u.display_name,
            "same_organization": True,
        })
        if len(out) >= min(limit, 50):
            break
    out.sort(key=lambda r: (r["display_name"] or "").lower())
    return out
