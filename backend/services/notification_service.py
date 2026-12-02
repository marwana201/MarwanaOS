"""Phase D — notification engine: targeting, resolution, delivery.

Recipient resolution happens entirely server-side. The inbox row is the
delivery record: it is created at publish time (transactional, unique
``(notification_id, user_id)`` constraint makes publication idempotent),
and read/archive state lives on that same row.

Delivery states are persisted so a crashed or restarted worker resumes
where it left off — there is no in-memory queue.

Backoff: ``next_attempt_at = now + min(5 * 2**attempts, 60) minutes``,
max 5 attempts, then the row is marked ``failed`` and never retried again.
A user-side failure can never silently disappear.
"""

from __future__ import annotations

import uuid
from datetime import datetime, timedelta, timezone

from sqlalchemy import delete, func, select, update
from sqlalchemy.dialects.sqlite import insert as sqlite_insert
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from models import (
    AccountStatus, DeliveryStatus, Notification, NotificationCategory,
    NotificationPreference, NotificationRecipient, NotificationStatus,
    TargetingMode, User,
)
UTC = timezone.utc
MAX_ATTEMPTS = 5
BACKOFF_BASE_MINUTES = 5
BACKOFF_CAP_MINUTES = 60
DELIVER_BATCH = 200


def _utcnow() -> datetime:
    return datetime.now(UTC)


def _db_now() -> datetime:
    return _utcnow()


def _as_aware(dt: datetime) -> datetime:
    return dt if dt.tzinfo else dt.replace(tzinfo=UTC)


# ---------------------------------------------------------------------------
# Category / preference rules
# ---------------------------------------------------------------------------

def is_optional_category(category: str) -> bool:
    from models import OPTIONAL_CATEGORIES
    return category in OPTIONAL_CATEGORIES


def category_is_disabled(db: Session, user_id: str, category: str) -> bool:
    """Mandatory categories (system/security/account) always deliver."""
    if not is_optional_category(category):
        return False
    row = db.execute(
        select(NotificationPreference).where(
            NotificationPreference.user_id == user_id,
            NotificationPreference.category == category,
        )
    ).scalar_one_or_none()
    return bool(row and not row.enabled)


def upsert_preference(db: Session, user_id: str, category: str,
                      enabled: bool) -> NotificationPreference:
    row = db.execute(
        select(NotificationPreference).where(
            NotificationPreference.user_id == user_id,
            NotificationPreference.category == category,
        )
    ).scalar_one_or_none()
    if row is None:
        row = NotificationPreference(id=uuid.uuid4().hex,
                                     user_id=user_id,
                                     category=category,
                                     enabled=enabled)
        db.add(row)
        db.flush()
        return row
    row.enabled = enabled
    return row


def get_preferences(db: Session, user_id: str) -> dict[str, bool]:
    rows = db.execute(
        select(NotificationPreference).where(
            NotificationPreference.user_id == user_id)
    ).scalars().all()
    prefs = {c.value: True for c in NotificationCategory}
    for r in rows:
        prefs[r.category] = r.enabled
    prefs["_mandatory"] = [c.value for c in NotificationCategory
                           if not is_optional_category(c.value)]
    return prefs


# ---------------------------------------------------------------------------
# Targeting — server-side recipient resolution
# ---------------------------------------------------------------------------

def resolve_targets(db: Session, mode: str,
                    target_user_ids: list[str] | None = None
                    ) -> dict:
    """Resolve eligible users for a targeting mode.

    Returns ``{eligible_user_ids, excluded, preview}`` where excluded is a
    list of ``{user_id?, reason}`` entries (never leaks private fields).
    """
    active = [AccountStatus.ACTIVE.value]

    if mode == TargetingMode.ALL.value:
        users = db.execute(
            select(User).where(User.status.in_(active))).scalars().all()
        return _resolve_all(users)

    if mode == TargetingMode.SINGLE.value:
        uid = (target_user_ids or [None])[0]
        return _resolve_listed(db, [uid] if uid else [])

    if mode in (TargetingMode.MULTIPLE.value, TargetingMode.EXPLICIT.value):
        return _resolve_listed(db, target_user_ids or [])

    raise ValueError(f"unknown targeting mode: {mode}")


def _resolve_all(users: list[User]) -> dict:
    excluded = []
    eligible = []
    for u in users:
        reason = _exclusion_reason(u)
        if reason:
            excluded.append({"user_id": u.id, "reason": reason})
        else:
            eligible.append(u.id)
    return {"eligible_user_ids": eligible, "excluded": excluded,
            "preview": _preview(mode=TargetingMode.ALL.value,
                                eligible=eligible, excluded=excluded)}


def _resolve_listed(db: Session, ids: list[str]) -> dict:
    # De-dup while preserving order; reject unknown ids explicitly.
    seen: dict[str, None] = {}
    for uid in ids:
        seen.setdefault(uid)
    unique_ids = list(seen)
    eligible, excluded = [], []
    mode = (TargetingMode.SINGLE.value if len(unique_ids) == 1
            and ids and len(ids) == len(unique_ids)
            else TargetingMode.MULTIPLE.value)

    users = db.execute(
        select(User).where(User.id.in_(unique_ids))).scalars().all()
    by_id = {u.id: u for u in users}
    for uid in unique_ids:
        u = by_id.get(uid)
        if u is None:
            excluded.append({"user_id": uid, "reason": "unknown_account"})
            continue
        reason = _exclusion_reason(u)
        if reason:
            excluded.append({"user_id": uid, "reason": reason})
        else:
            eligible.append(uid)
    return {"eligible_user_ids": eligible, "excluded": excluded,
            "preview": _preview(mode=mode, eligible=eligible,
                                excluded=excluded)}


def _exclusion_reason(u: User) -> str | None:
    if u.status == AccountStatus.DELETED.value:
        return "deleted_account"
    if u.status == AccountStatus.SUSPENDED.value:
        # Documented policy: suspended accounts are excluded at publish time;
        # they do not receive queued notifications either.
        return "suspended_account"
    if not u.profile_completed:
        return "incomplete_profile"
    return None


def _preview(mode: str, eligible: list[str],
             excluded: list[dict]) -> dict:
    reasons: dict[str, int] = {}
    for e in excluded:
        reasons[e["reason"]] = reasons.get(e["reason"], 0) + 1
    return {
        "targeting_mode": mode,
        "eligible_count": len(eligible),
        "excluded_count": len(excluded),
        "exclusion_reasons": reasons,
    }


# ---------------------------------------------------------------------------
# Publication
# ---------------------------------------------------------------------------

def create_draft(db: Session, *, admin_id: str, title: str, body: str,
                 category: str, priority: str,
                 targeting_mode: str = TargetingMode.ALL.value,
                 target_user_ids: list[str] | None = None,
                 expires_at: datetime | None = None,
                 scheduled_at: datetime | None = None,
                 metadata: dict | None = None) -> Notification:
    n = Notification(
        id=uuid.uuid4().hex,
        title=title, body=body, category=category, priority=priority,
        status=NotificationStatus.DRAFT.value,
        targeting_mode=targeting_mode,
        target_user_ids=target_user_ids,
        created_by_admin_id=admin_id,
        expires_at=expires_at, scheduled_at=scheduled_at,
        metadata=metadata or {},
    )
    db.add(n)
    db.flush()
    return n


def update_draft(db: Session, n: Notification, *, title=None, body=None,
                 category=None, priority=None, targeting_mode=None,
                 target_user_ids=None, expires_at=None, scheduled_at=None,
                 metadata=None) -> Notification:
    if n.status != NotificationStatus.DRAFT.value:
        raise ValueError("only drafts can be edited")
    for k, v in dict(title=title, body=body, category=category,
                     priority=priority, targeting_mode=targeting_mode,
                     target_user_ids=target_user_ids, expires_at=expires_at,
                     scheduled_at=scheduled_at, metadata=metadata).items():
        if v is not None:
            setattr(n, k, v)
    return n


def preview_recipients(db: Session, n: Notification) -> dict:
    resolved = resolve_targets(db, n.targeting_mode, n.target_user_ids)
    return resolved["preview"]


def publish(db: Session, n: Notification, *, admin_id: str) -> dict:
    """Transaction-safe publish.

    - resolves recipients at publish time (fresh, never client-trusted)
    - respects optional-category preferences (skipped recipients count as
      ``skipped_preference`` — they are not inbox entries)
    - scheduled notifications publish later via ``process_scheduled``
    - idempotent: ``(notification_id, user_id)`` uniqueness + ``ON CONFLICT
      DO NOTHING`` means re-running publish cannot duplicate recipients.
    """
    if n.status not in (NotificationStatus.DRAFT.value,
                        NotificationStatus.SCHEDULED.value):
        raise ValueError(f"cannot publish notification in {n.status}")

    resolved = resolve_targets(db, n.targeting_mode, n.target_user_ids)
    eligible = resolved["eligible_user_ids"]

    if n.scheduled_at and _as_aware(n.scheduled_at) > _utcnow():
        n.status = NotificationStatus.SCHEDULED.value
        db.flush()
        return {"status": n.status, "recipient_count": 0,
                "skipped_preference": 0, "excluded": resolved["excluded"],
                "preview": resolved["preview"]}

    now = _utcnow()
    skipped = 0
    inserted = 0
    delivered_ids: list[str] = []
    for uid in eligible:
        if category_is_disabled(db, uid, n.category):
            skipped += 1
            continue
        ok = _insert_recipient(db, n.id, uid, now)
        if ok:
            inserted += 1
            delivered_ids.append(uid)

    n.status = NotificationStatus.PUBLISHED.value
    n.published_at = now
    n.scheduled_at = None
    db.flush()
    return {"status": n.status, "recipient_count": inserted,
            "skipped_preference": skipped, "delivered_user_ids": delivered_ids,
            "excluded": resolved["excluded"], "preview": resolved["preview"]}


def process_scheduled(db: Session, *, now: datetime | None = None) -> int:
    """Publish any scheduled notifications whose time has arrived."""
    now = now or _utcnow()
    rows = db.execute(
        select(Notification).where(
            Notification.status == NotificationStatus.SCHEDULED.value,
            Notification.scheduled_at <= now,
        )
    ).scalars().all()
    count = 0
    from services import notification_events as events
    for n in rows:
        try:
            result = publish(db, n, admin_id=n.created_by_admin_id or "system")
            for uid in result.get("delivered_user_ids", []):
                events.ping_user(uid, n.id)
            count += 1
        except Exception:
            db.rollback()
    return count


def _insert_recipient(db: Session, notification_id: str, user_id: str,
                      now: datetime) -> bool:
    """Idempotent recipient insert — safe under concurrency on SQLite+PG."""
    bind = db.get_bind()
    dialect = bind.dialect.name
    vals = dict(id=uuid.uuid4().hex, notification_id=notification_id,
                user_id=user_id, delivery_status=DeliveryStatus.DELIVERED.value,
                delivered_at=now, created_at=now)
    try:
        if dialect == "postgresql":
            stmt = (pg_insert(NotificationRecipient)
                    .values(**vals)
                    .on_conflict_do_nothing(
                        index_elements=["notification_id", "user_id"]))
        else:
            stmt = (sqlite_insert(NotificationRecipient)
                    .values(**vals)
                    .on_conflict_do_nothing(
                        index_elements=["notification_id", "user_id"]))
        db.execute(stmt)
        db.flush()
        return True
    except IntegrityError:
        db.rollback()
        return False


# ---------------------------------------------------------------------------
# Retract / cancel
# ---------------------------------------------------------------------------

def retract(db: Session, n: Notification, *, reason: str | None = None,
            admin_id: str | None = None) -> Notification:
    """Soft-retract: published inbox rows stay (marked retracted via
    notification status) but new deliveries stop. Never deletes history."""
    if n.status == NotificationStatus.DRAFT.value:
        n.status = NotificationStatus.CANCELLED.value
    else:
        n.status = NotificationStatus.RETRACTED.value
        n.retracted_at = _utcnow()
        n.retract_reason = reason
    db.flush()
    return n


# ---------------------------------------------------------------------------
# Delivery worker — resumes persisted pending work
# ---------------------------------------------------------------------------

def process_pending(db: Session, *, now: datetime | None = None,
                    limit: int = DELIVER_BATCH) -> int:
    """Process recipients with pending/failed-retry delivery.

    Returns number of rows transitioned. The inbox row *is* the delivery
    record, so 'processing' means ensuring delivered_at/next_attempt_at
    state is consistent — idempotent and crash-safe by construction.
    """
    now = now or _utcnow()
    # Notifications expired or retracted stop delivering to new recipients.
    rows = db.execute(
        select(NotificationRecipient)
        .join(Notification,
              NotificationRecipient.notification_id == Notification.id)
        .where(
            NotificationRecipient.delivery_status.in_(
                [DeliveryStatus.PENDING.value,
                 DeliveryStatus.FAILED.value]),
            NotificationRecipient.next_attempt_at.isnot(None),
            NotificationRecipient.next_attempt_at <= now,
            Notification.status == NotificationStatus.PUBLISHED.value,
        )
        .limit(limit)
    ).scalars().all()

    processed = 0
    for r in rows:
        if r.attempt_count >= MAX_ATTEMPTS:
            r.delivery_status = DeliveryStatus.FAILED.value
            r.next_attempt_at = None
            db.flush()
            processed += 1
            continue
        # Successful "delivery" = inbox row persisted with delivered_at.
        r.delivery_status = DeliveryStatus.DELIVERED.value
        r.delivered_at = r.delivered_at or now
        r.attempt_count += 1
        r.next_attempt_at = None
        db.flush()
        processed += 1
    return processed


def mark_failed(db: Session, recipient_id: str, *, error_code: str,
                now: datetime | None = None) -> None:
    """Record a failed attempt with bounded exponential backoff."""
    now = now or _utcnow()
    r = db.get(NotificationRecipient, recipient_id)
    if r is None:
        return
    r.attempt_count += 1
    r.last_attempt_at = now
    r.last_error_code = error_code[:64]
    if r.attempt_count >= MAX_ATTEMPTS:
        r.delivery_status = DeliveryStatus.FAILED.value
        r.next_attempt_at = None
    else:
        backoff = min(BACKOFF_BASE_MINUTES * (2 ** (r.attempt_count - 1)),
                      BACKOFF_CAP_MINUTES)
        r.next_attempt_at = now + timedelta(minutes=backoff)
        r.delivery_status = DeliveryStatus.PENDING.value
    db.flush()


# ---------------------------------------------------------------------------
# Inbox queries (user side)
# ---------------------------------------------------------------------------

def inbox_query(db: Session, user_id: str, *, unread_only: bool = False,
                archived: bool = False, category: str | None = None,
                status_filter: str | None = None, search: str | None = None):
    q = (select(NotificationRecipient, Notification)
         .join(Notification,
               NotificationRecipient.notification_id == Notification.id)
         .where(NotificationRecipient.user_id == user_id))
    if archived:
        q = q.where(NotificationRecipient.archived_at.isnot(None))
    else:
        q = q.where(NotificationRecipient.archived_at.is_(None))
        if unread_only:
            q = q.where(NotificationRecipient.read_at.is_(None))
    if category:
        q = q.where(Notification.category == category)
    if status_filter == "read":
        q = q.where(NotificationRecipient.read_at.isnot(None))
    elif status_filter == "unread":
        q = q.where(NotificationRecipient.read_at.is_(None))
    if search:
        like = f"%{search}%"
        q = q.where((Notification.title.ilike(like))
                    | (Notification.body.ilike(like)))
    return q.order_by(Notification.created_at.desc())


def get_recipient(db: Session, notification_id: str,
                  user_id: str) -> NotificationRecipient | None:
    return db.execute(
        select(NotificationRecipient).where(
            NotificationRecipient.notification_id == notification_id,
            NotificationRecipient.user_id == user_id,
        )
    ).scalar_one_or_none()


def unread_count(db: Session, user_id: str) -> int:
    return db.execute(
        select(func.count())
        .select_from(NotificationRecipient)
        .join(Notification,
              NotificationRecipient.notification_id == Notification.id)
        .where(NotificationRecipient.user_id == user_id,
               NotificationRecipient.read_at.is_(None),
               NotificationRecipient.archived_at.is_(None),
               Notification.status == NotificationStatus.PUBLISHED.value)
    ).scalar_one()


def notify_users(db: Session, user_ids: list[str], *, title: str,
                 body: str, category: str,
                 priority: str = "normal",
                 extra_metadata: dict | None = None
                 ) -> Notification | None:
    """Direct user-to-user/system notification (Phase E share notices).

    Creates an already-published notification plus delivered recipient
    rows inside the caller's transaction. Honors optional-category
    preferences; mandatory categories always deliver. Idempotent per
    (notification, user) via the unique constraint.
    """
    if not user_ids:
        return None
    n = Notification(
        id=uuid.uuid4().hex, title=title[:200], body=body[:8000],
        category=category, priority=priority,
        status=NotificationStatus.PUBLISHED.value,
        targeting_mode=TargetingMode.MULTIPLE.value,
        target_user_ids=list(user_ids),
        published_at=_utcnow(),
        metadata_json={"origin": "direct", **(extra_metadata or {})})
    db.add(n)
    db.flush()
    now = _utcnow()
    for uid in dict.fromkeys(user_ids):
        if category_is_disabled(db, uid, category):
            continue
        _insert_recipient(db, n.id, uid, now)
    return n


# ---------------------------------------------------------------------------
# Stats (admin side)
# ---------------------------------------------------------------------------

def notification_stats(db: Session, notification_id: str) -> dict:
    total = db.execute(
        select(func.count()).select_from(NotificationRecipient)
        .where(NotificationRecipient.notification_id == notification_id)
    ).scalar_one()
    delivered = db.execute(
        select(func.count()).select_from(NotificationRecipient)
        .where(NotificationRecipient.notification_id == notification_id,
               NotificationRecipient.delivery_status
               == DeliveryStatus.DELIVERED.value)
    ).scalar_one()
    pending = db.execute(
        select(func.count()).select_from(NotificationRecipient)
        .where(NotificationRecipient.notification_id == notification_id,
               NotificationRecipient.delivery_status
               == DeliveryStatus.PENDING.value)
    ).scalar_one()
    failed = db.execute(
        select(func.count()).select_from(NotificationRecipient)
        .where(NotificationRecipient.notification_id == notification_id,
               NotificationRecipient.delivery_status
               == DeliveryStatus.FAILED.value)
    ).scalar_one()
    read = db.execute(
        select(func.count()).select_from(NotificationRecipient)
        .where(NotificationRecipient.notification_id == notification_id,
               NotificationRecipient.read_at.isnot(None))
    ).scalar_one()
    archived = db.execute(
        select(func.count()).select_from(NotificationRecipient)
        .where(NotificationRecipient.notification_id == notification_id,
               NotificationRecipient.archived_at.isnot(None))
    ).scalar_one()
    return {"total_recipients": total, "delivered": delivered,
            "pending": pending, "failed": failed,
            "read": read, "archived": archived}
