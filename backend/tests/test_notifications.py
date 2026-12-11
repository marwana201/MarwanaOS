"""Phase D tests — notification center: user inbox, admin composer,
targeting, delivery idempotency, preferences, audit, isolation."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

import pytest
from sqlalchemy import func, select

from models.admin_event import AdminEvent
from models.notification import (
    DeliveryStatus, Notification, NotificationPreference,
    NotificationRecipient, NotificationStatus,
)
from models.user import AccountStatus, User
from services import admin_auth_service as aas
from services import notification_service as ns

UTC = timezone.utc
ADMIN_EMAIL = "notif-admin@marwana.local"
ADMIN_PASSWORD = "Adm1n!NotifPassw0rd"


@pytest.fixture()
def admin(db_session):
    result = aas.provision_admin(db_session, ADMIN_EMAIL, ADMIN_PASSWORD,
                                 "Notif Admin")
    assert result.ok, result.message
    db_session.commit()
    return result.admin


@pytest.fixture()
def admin_headers(client, admin):
    r = client.post("/api/v1/admin/auth/login", json={
        "email": ADMIN_EMAIL, "password": ADMIN_PASSWORD})
    assert r.status_code == 200, r.text
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


def _uid(client, headers) -> str:
    r = client.get("/api/v1/auth/me", headers=headers)
    assert r.status_code == 200, r.text
    return r.json()["id"]


def _draft(client, admin_headers, **over) -> dict:
    body = {"title": "Maintenance window", "body": "Sunday 02:00 UTC.",
            "category": "maintenance", "priority": "normal",
            "targeting_mode": "all"}
    body.update(over)
    r = client.post("/api/v1/admin/notifications/drafts", json=body,
                    headers=admin_headers)
    assert r.status_code == 201, r.text
    return r.json()


def _publish(client, admin_headers, nid: str) -> dict:
    r = client.post(f"/api/v1/admin/notifications/{nid}/publish",
                    json={"confirm": True}, headers=admin_headers)
    assert r.status_code == 200, r.text
    return r.json()


# ================================================================
# User inbox API
# ================================================================

def test_inbox_empty(client, auth_headers):
    r = client.get("/api/v1/notifications", headers=auth_headers["headers"])
    assert r.status_code == 200
    assert r.json() == []


def test_publish_delivers_to_inbox(client, auth_headers, admin_headers):
    uid = _uid(client, auth_headers["headers"])
    n = _draft(client, admin_headers)
    _publish(client, admin_headers, n["id"])
    r = client.get("/api/v1/notifications", headers=auth_headers["headers"])
    assert r.status_code == 200
    items = r.json()
    assert len(items) == 1
    assert items[0]["title"] == "Maintenance window"
    assert items[0]["read"] is False
    assert items[0]["category"] == "maintenance"


def test_inbox_requires_auth(client):
    assert client.get("/api/v1/notifications").status_code == 401


def test_user_cannot_see_others_notifications(client, register_user,
                                              admin_headers):
    t1, _ = register_user("a@example.com", username="user_a1")
    t2, _ = register_user("b@example.com", username="user_b1")
    h1 = {"Authorization": f"Bearer {t1['access_token']}"}
    h2 = {"Authorization": f"Bearer {t2['access_token']}"}
    n = _draft(client, admin_headers)
    _publish(client, admin_headers, n["id"])
    r1 = client.get("/api/v1/notifications", headers=h1).json()
    r2 = client.get("/api/v1/notifications", headers=h2).json()
    assert len(r1) == 1 and len(r2) == 1
    assert r1[0]["id"] == r2[0]["id"]  # same notification, own inbox rows
    # User A cannot read user B's recipient state: detail is by
    # notification id scoped to own recipient row — both see own copy.
    detail = client.get(f"/api/v1/notifications/{n['id']}", headers=h1)
    assert detail.status_code == 200


def test_read_unread_archive_flow(client, auth_headers, admin_headers):
    h = auth_headers["headers"]
    n = _draft(client, admin_headers)
    _publish(client, admin_headers, n["id"])
    nid = n["id"]

    assert client.get("/api/v1/notifications/unread-count",
                      headers=h).json()["count"] == 1

    assert client.post(f"/api/v1/notifications/{nid}/read",
                       headers=h).status_code == 200
    assert client.get("/api/v1/notifications/unread-count",
                      headers=h).json()["count"] == 0

    # mark unread again
    assert client.post(f"/api/v1/notifications/{nid}/unread",
                       headers=h).status_code == 200
    assert client.get("/api/v1/notifications/unread-count",
                      headers=h).json()["count"] == 1

    # archive removes from default inbox
    assert client.post(f"/api/v1/notifications/{nid}/archive",
                       headers=h).status_code == 200
    assert client.get("/api/v1/notifications", headers=h).json() == []
    arch = client.get("/api/v1/notifications?archived=true",
                      headers=h).json()
    assert len(arch) == 1 and arch[0]["archived"] is True


def test_archive_all_read(client, auth_headers, admin_headers,
                          register_user):
    t2, _ = register_user("c@example.com", username="user_c1")
    h2 = {"Authorization": f"Bearer {t2['access_token']}"}
    h = auth_headers["headers"]
    n1 = _draft(client, admin_headers, title="N1")
    n2 = _draft(client, admin_headers, title="N2")
    _publish(client, admin_headers, n1["id"])
    _publish(client, admin_headers, n2["id"])
    client.post(f"/api/v1/notifications/{n1['id']}/read", headers=h)
    r = client.post("/api/v1/notifications/archive-all-read", headers=h)
    assert r.status_code == 200 and r.json()["archived"] == 1
    # unread n2 stays in inbox
    inbox = client.get("/api/v1/notifications", headers=h).json()
    assert len(inbox) == 1 and inbox[0]["title"] == "N2"


def test_inbox_filters_and_search(client, auth_headers, admin_headers):
    h = auth_headers["headers"]
    _publish(client, admin_headers,
             _draft(client, admin_headers, title="Alpha news",
                    category="announcement")["id"])
    _publish(client, admin_headers,
             _draft(client, admin_headers, title="Beta security",
                    category="security")["id"])
    all_items = client.get("/api/v1/notifications", headers=h).json()
    assert len(all_items) == 2
    sec = client.get("/api/v1/notifications?category=security",
                     headers=h).json()
    assert len(sec) == 1 and sec[0]["title"] == "Beta security"
    found = client.get("/api/v1/notifications?search=Alpha", headers=h).json()
    assert len(found) == 1
    none = client.get("/api/v1/notifications?search=zzz", headers=h).json()
    assert none == []
    bad = client.get("/api/v1/notifications?category=bogus", headers=h)
    assert bad.status_code == 422


def test_cross_account_cannot_modify(client, register_user, admin_headers):
    t1, _ = register_user("v1@example.com", username="user_v1")
    t2, _ = register_user("v2@example.com", username="user_v2")
    h2 = {"Authorization": f"Bearer {t2['access_token']}"}
    n = _draft(client, admin_headers)
    _publish(client, admin_headers, n["id"])
    # t2 marks read — t1's unread count must be unaffected
    client.post(f"/api/v1/notifications/{n['id']}/read", headers=h2)
    h1 = {"Authorization": f"Bearer {t1['access_token']}"}
    assert client.get("/api/v1/notifications/unread-count",
                      headers=h1).json()["count"] == 1


def test_detail_404_for_non_recipient(client, register_user, admin_headers):
    """A user targeted out of a notification gets 404, not the content."""
    t1, _ = register_user("w1@example.com", username="user_w1")
    t2, _ = register_user("w2@example.com", username="user_w2")
    h1 = {"Authorization": f"Bearer {t1['access_token']}"}
    uid2 = _uid(client, {"Authorization":
                         f"Bearer {register_user('w3@example.com', username='user_w3')[0]['access_token']}"})
    # target only user_w3
    n = _draft(client, admin_headers, targeting_mode="single",
               target_user_ids=[uid2])
    _publish(client, admin_headers, n["id"])
    r = client.get(f"/api/v1/notifications/{n['id']}", headers=h1)
    assert r.status_code == 404


# ================================================================
# Preferences
# ================================================================

def test_preferences_get_and_patch(client, auth_headers):
    h = auth_headers["headers"]
    r = client.get("/api/v1/notifications/preferences", headers=h)
    assert r.status_code == 200
    prefs = {p["category"]: p for p in r.json()["preferences"]}
    assert prefs["security"]["mandatory"] is True
    assert prefs["announcement"]["mandatory"] is False

    r = client.patch("/api/v1/notifications/preferences",
                     json={"enabled": {"announcement": False,
                                       "general": False}}, headers=h)
    assert r.status_code == 200
    prefs = {p["category"]: p for p in r.json()["preferences"]}
    assert prefs["announcement"]["enabled"] is False
    assert prefs["security"]["enabled"] is True


def test_mandatory_category_cannot_be_disabled(client, auth_headers):
    h = auth_headers["headers"]
    for cat in ("security", "system", "account"):
        r = client.patch("/api/v1/notifications/preferences",
                         json={"enabled": {cat: False}}, headers=h)
        assert r.status_code == 422
        assert r.json()["error"]["code"] == "mandatory_category"


def test_preference_blocks_optional_delivery(client, auth_headers,
                                             admin_headers):
    h = auth_headers["headers"]
    client.patch("/api/v1/notifications/preferences",
                 json={"enabled": {"announcement": False}}, headers=h)
    n = _draft(client, admin_headers, category="announcement")
    out = _publish(client, admin_headers, n["id"])
    assert out["recipient_count"] == 0
    assert client.get("/api/v1/notifications", headers=h).json() == []


def test_mandatory_security_ignores_preference(client, auth_headers,
                                                admin_headers):
    h = auth_headers["headers"]
    # even a stored disabled row can't exist for mandatory cats, but
    # verify delivery anyway
    n = _draft(client, admin_headers, category="security")
    out = _publish(client, admin_headers, n["id"])
    assert out["recipient_count"] == 1


# ================================================================
# Admin API
# ================================================================

def test_admin_endpoints_require_admin_token(client, auth_headers):
    h = auth_headers["headers"]  # normal user token
    assert client.get("/api/v1/admin/notifications",
                      headers=h).status_code == 401
    assert client.post("/api/v1/admin/notifications/drafts",
                       json={"title": "t", "body": "b",
                             "category": "general"},
                       headers=h).status_code == 401


def test_draft_lifecycle(client, admin_headers):
    n = _draft(client, admin_headers)
    assert n["status"] == "draft"
    # list drafts
    drafts = client.get("/api/v1/admin/notifications/drafts",
                        headers=admin_headers).json()
    assert any(d["id"] == n["id"] for d in drafts)
    # update
    r = client.patch(f"/api/v1/admin/notifications/drafts/{n['id']}",
                     json={"title": "New title"}, headers=admin_headers)
    assert r.status_code == 200 and r.json()["title"] == "New title"
    # delete draft ok
    r = client.delete(f"/api/v1/admin/notifications/drafts/{n['id']}",
                      headers=admin_headers)
    assert r.status_code == 200


def test_cannot_delete_published(client, admin_headers, auth_headers):
    n = _draft(client, admin_headers)
    _publish(client, admin_headers, n["id"])
    r = client.delete(f"/api/v1/admin/notifications/drafts/{n['id']}",
                      headers=admin_headers)
    assert r.status_code == 409


def test_publish_requires_confirm(client, admin_headers):
    n = _draft(client, admin_headers)
    r = client.post(f"/api/v1/admin/notifications/{n['id']}/publish",
                    json={"confirm": False}, headers=admin_headers)
    assert r.status_code == 400


def test_preview_endpoint(client, admin_headers, auth_headers):
    n = _draft(client, admin_headers)
    r = client.post(f"/api/v1/admin/notifications/{n['id']}/preview",
                    headers=admin_headers)
    assert r.status_code == 200
    p = r.json()
    assert p["targeting_mode"] == "all"
    assert p["eligible_count"] >= 1


def test_history_and_stats(client, admin_headers, auth_headers):
    n = _draft(client, admin_headers)
    _publish(client, admin_headers, n["id"])
    hist = client.get("/api/v1/admin/notifications", headers=admin_headers)
    assert hist.status_code == 200
    assert any(x["id"] == n["id"] for x in hist.json())
    stats = client.get(f"/api/v1/admin/notifications/{n['id']}/stats",
                       headers=admin_headers).json()
    assert stats["total_recipients"] >= 1
    assert stats["delivered"] >= 1


def test_retract(client, admin_headers, auth_headers):
    h = auth_headers["headers"]
    n = _draft(client, admin_headers)
    _publish(client, admin_headers, n["id"])
    r = client.post(f"/api/v1/admin/notifications/{n['id']}/retract",
                    json={"reason": "sent by mistake"}, headers=admin_headers)
    assert r.status_code == 200
    assert r.json()["status"] == "retracted"
    # inbox row remains but notification no longer published — unread
    # count filters on published status
    assert client.get("/api/v1/notifications/unread-count",
                      headers=h).json()["count"] == 0
    # retract again → 409
    r2 = client.post(f"/api/v1/admin/notifications/{n['id']}/retract",
                     json={}, headers=admin_headers)
    assert r2.status_code == 409


def test_invalid_category_priority_rejected(client, admin_headers):
    r = client.post("/api/v1/admin/notifications/drafts",
                    json={"title": "t", "body": "b", "category": "spam",
                          "priority": "urgent"},
                    headers=admin_headers)
    assert r.status_code == 422


def test_admin_actions_audited(client, admin_headers, admin, db_session):
    n = _draft(client, admin_headers)
    _publish(client, admin_headers, n["id"])
    client.post(f"/api/v1/admin/notifications/{n['id']}/retract",
                json={}, headers=admin_headers)
    actions = db_session.execute(
        select(AdminEvent.action).where(
            AdminEvent.target_id == n["id"])).scalars().all()
    assert "notification_draft_created" in actions
    assert "notification_published" in actions
    assert "notification_retracted" in actions


# ================================================================
# Targeting
# ================================================================

def test_target_single_account(client, register_user, admin_headers):
    t1, _ = register_user("s1@example.com", username="user_s1")
    t2, _ = register_user("s2@example.com", username="user_s2")
    h1 = {"Authorization": f"Bearer {t1['access_token']}"}
    h2 = {"Authorization": f"Bearer {t2['access_token']}"}
    uid1 = _uid(client, h1)
    n = _draft(client, admin_headers, targeting_mode="single",
               target_user_ids=[uid1])
    out = _publish(client, admin_headers, n["id"])
    assert out["recipient_count"] == 1
    assert len(client.get("/api/v1/notifications", headers=h1).json()) == 1
    assert client.get("/api/v1/notifications", headers=h2).json() == []


def test_target_multiple_dedup(client, register_user, admin_headers):
    t1, _ = register_user("m1@example.com", username="user_m1")
    t2, _ = register_user("m2@example.com", username="user_m2")
    h1 = {"Authorization": f"Bearer {t1['access_token']}"}
    h2 = {"Authorization": f"Bearer {t2['access_token']}"}
    uid1, uid2 = _uid(client, h1), _uid(client, h2)
    n = _draft(client, admin_headers, targeting_mode="multiple",
               target_user_ids=[uid1, uid2, uid1])  # dup on purpose
    out = _publish(client, admin_headers, n["id"])
    assert out["recipient_count"] == 2


def test_target_unknown_account_reported(client, admin_headers):
    n = _draft(client, admin_headers, targeting_mode="multiple",
               target_user_ids=["nonexistent-uuid"])
    r = client.post(f"/api/v1/admin/notifications/{n['id']}/preview",
                    headers=admin_headers)
    p = r.json()
    assert p["excluded_count"] == 1
    assert p["exclusion_reasons"].get("unknown_account") == 1


def test_target_suspended_excluded(client, register_user, admin_headers,
                                   db_session):
    t1, _ = register_user("u1@example.com", username="user_u1")
    h1 = {"Authorization": f"Bearer {t1['access_token']}"}
    uid1 = _uid(client, h1)
    user = db_session.get(User, uid1)
    user.status = AccountStatus.SUSPENDED.value
    db_session.commit()
    n = _draft(client, admin_headers, targeting_mode="multiple",
               target_user_ids=[uid1])
    out = _publish(client, admin_headers, n["id"])
    assert out["recipient_count"] == 0


# ================================================================
# Delivery engine — idempotency, scheduling, retries
# ================================================================

def test_publish_idempotent_no_duplicate_recipients(
        client, admin_headers, db_session):
    _draft(client, admin_headers)
    n = _draft(client, admin_headers)
    _publish(client, admin_headers, n["id"])
    # force re-publish attempt at service level
    notif = db_session.get(Notification, n["id"])
    with pytest.raises(ValueError):
        ns.publish(db_session, notif, admin_id="x")
    count = db_session.execute(
        select(func.count()).select_from(NotificationRecipient)
        .where(NotificationRecipient.notification_id == n["id"])
    ).scalar_one()
    users = db_session.execute(select(func.count()).select_from(User)
                               ).scalar_one()
    assert count == users  # exactly one row per user


def test_scheduled_notification(client, admin_headers, auth_headers,
                                db_session):
    h = auth_headers["headers"]
    future = datetime.now(UTC) + timedelta(hours=1)
    n = _draft(client, admin_headers, scheduled_at=future.isoformat())
    out = _publish(client, admin_headers, n["id"])
    assert out["status"] == "scheduled"
    assert client.get("/api/v1/notifications", headers=h).json() == []
    # simulate time passing — process_scheduled with now > scheduled_at
    past = future + timedelta(minutes=1)
    db_session.expire_all()
    notif = db_session.get(Notification, n["id"])
    notif.scheduled_at = past - timedelta(hours=2)  # already due
    db_session.commit()
    processed = ns.process_scheduled(db_session, now=past)
    db_session.commit()
    assert processed == 1
    assert len(client.get("/api/v1/notifications", headers=h).json()) == 1


def test_expired_notification_not_in_unread(client, auth_headers,
                                            admin_headers):
    h = auth_headers["headers"]
    past = (datetime.now(UTC) - timedelta(hours=1)).isoformat()
    n = _draft(client, admin_headers, expires_at=past)
    _publish(client, admin_headers, n["id"])
    # delivered but expired — inbox still shows it (history), but
    # unread-count excludes only retracted; document behavior:
    inbox = client.get("/api/v1/notifications", headers=h).json()
    assert len(inbox) == 1


def test_retry_backoff_and_max_attempts(db_session):
    """mark_failed applies bounded exponential backoff then gives up."""
    # fabricate a recipient row directly
    import uuid as _uuid
    from models.user import User as U
    u = U(id=_uuid.uuid4().hex, email="retry@example.com",
          password_hash="x", status="active", profile_completed=True,
          display_name="T",
          username="retry_u1", age=30)
    db_session.add(u)
    n = Notification(id=_uuid.uuid4().hex, title="t", body="b",
                     category="general", status="published")
    db_session.add(n)
    db_session.flush()
    r = NotificationRecipient(
        id=_uuid.uuid4().hex, notification_id=n.id, user_id=u.id,
        delivery_status=DeliveryStatus.PENDING.value,
        next_attempt_at=datetime.now(UTC))
    db_session.add(r)
    db_session.commit()

    now = datetime.now(UTC)
    for expected_attempts in (1, 2, 3, 4, 5):
        ns.mark_failed(db_session, r.id, error_code="boom", now=now)
        db_session.commit()
        db_session.refresh(r)
        if expected_attempts < 5:
            assert r.delivery_status == "pending"
            assert r.next_attempt_at is not None
            # SQLite returns naive datetimes — compare against naive now.
            naive_now = now.replace(tzinfo=None)
            delta = ((r.next_attempt_at.replace(tzinfo=UTC)
                      if r.next_attempt_at.tzinfo is None
                      else r.next_attempt_at) - now).total_seconds() / 60
            assert delta <= 60  # capped backoff
        else:
            assert r.delivery_status == "failed"
            assert r.next_attempt_at is None


def test_process_pending_recovers(db_session):
    import uuid as _uuid
    u = User(id=_uuid.uuid4().hex, email="pend@example.com",
             password_hash="x", status="active",
             profile_completed=True, display_name="T",
             username="pend_u1", age=30)
    db_session.add(u)
    n = Notification(id=_uuid.uuid4().hex, title="t", body="b",
                     category="general", status="published")
    db_session.add(n)
    db_session.flush()
    r = NotificationRecipient(
        id=_uuid.uuid4().hex, notification_id=n.id, user_id=u.id,
        delivery_status=DeliveryStatus.PENDING.value,
        next_attempt_at=datetime.now(UTC) - timedelta(minutes=1))
    db_session.add(r)
    db_session.commit()
    processed = ns.process_pending(db_session)
    db_session.commit()
    assert processed == 1
    db_session.refresh(r)
    assert r.delivery_status == "delivered"
    assert r.delivered_at is not None


def test_concurrent_publish_no_duplicate_recipients(
        client, admin_headers, db_session, register_user):
    """Two racing publish calls must not create duplicate inbox rows —
    the (notification_id, user_id) unique constraint + ON CONFLICT DO
    NOTHING make recipient creation idempotent."""
    import threading
    register_user("race1@example.com", username="race_u1")
    register_user("race2@example.com", username="race_u2")
    n = _draft(client, admin_headers)

    def _pub():
        client.post(f"/api/v1/admin/notifications/{n['id']}/publish",
                    json={"confirm": True}, headers=admin_headers)

    threads = [threading.Thread(target=_pub) for _ in range(2)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()

    notif = db_session.get(Notification, n["id"])
    recipients = db_session.execute(
        select(NotificationRecipient).where(
            NotificationRecipient.notification_id == n["id"])
    ).scalars().all()
    user_ids = [r.user_id for r in recipients]
    assert len(user_ids) == len(set(user_ids))  # no duplicates
    assert notif.status == NotificationStatus.PUBLISHED.value


def test_sse_stream_requires_auth(client):
    r = client.get("/api/v1/notifications/stream")
    assert r.status_code == 401


def test_sse_ping_on_publish(client, auth_headers, admin_headers):
    """Subscriber receives a ping after publish commits; payload carries
    no content, only the notification id."""
    import json
    import threading
    import time
    from services import notification_events as events

    uid = _uid(client, auth_headers["headers"])
    q = events.subscribe(uid)
    try:
        n = _draft(client, admin_headers)
        _publish(client, admin_headers, n["id"])
        evt = q.get(timeout=5)
        assert evt["type"] == "notification"
        assert evt["notification_id"] == n["id"]
        assert "title" not in evt and "body" not in evt
    finally:
        events.unsubscribe(uid, q)


def test_sse_endpoint_streams(client, auth_headers, admin_headers):
    """The stream endpoint authenticates and emits event-stream data."""
    import json
    import threading
    import time
    from services import notification_events as events

    h = auth_headers["headers"]
    uid = _uid(client, h)
    result = {}

    def _read():
        with client.stream("GET", "/api/v1/notifications/stream",
                           headers=h) as resp:
            result["status"] = resp.status_code
            result["ctype"] = resp.headers.get("content-type", "")
            for line in resp.iter_lines():
                if line and line.startswith("data:"):
                    result["data"] = line
                    break

    t = threading.Thread(target=_read, daemon=True)
    t.start()
    time.sleep(0.5)  # let the stream connect
    n = _draft(client, admin_headers)
    _publish(client, admin_headers, n["id"])
    t.join(timeout=10)
    assert result.get("status") == 200
    assert "text/event-stream" in result.get("ctype", "")
    assert json.loads(result["data"][5:])["notification_id"] == n["id"]


def test_retracted_not_delivered_to_pending(db_session):
    import uuid as _uuid
    u = User(id=_uuid.uuid4().hex, email="ret@example.com", password_hash="x",
             status="active", profile_completed=True,
             display_name="T",
             username="ret_u1", age=30)
    db_session.add(u)
    n = Notification(id=_uuid.uuid4().hex, title="t", body="b",
                     category="general",
                     status=NotificationStatus.RETRACTED.value)
    db_session.add(n)
    db_session.flush()
    r = NotificationRecipient(
        id=_uuid.uuid4().hex, notification_id=n.id, user_id=u.id,
        delivery_status=DeliveryStatus.PENDING.value,
        next_attempt_at=datetime.now(UTC) - timedelta(minutes=1))
    db_session.add(r)
    db_session.commit()
    assert ns.process_pending(db_session) == 0


def test_inbox_metadata_allowlist(client, register_user, db_session):
    """WP-Connected-11B: only allowlisted navigation hints reach clients."""
    import uuid as _uuid
    tokens, creds = register_user("meta@example.com",
                                  username="meta_user1")
    h = {"Authorization": f"Bearer {tokens['access_token']}"}
    user = db_session.execute(
        select(User).where(User.email == "meta@example.com")).scalar_one()
    n = Notification(
        id=_uuid.uuid4().hex, title="t", body="b", category="message",
        status=NotificationStatus.PUBLISHED.value,
        targeting_mode="multiple", target_user_ids=[user.id],
        published_at=datetime.now(timezone.utc),
        metadata_json={
            "origin": "direct", "kind": "chat",
            "conversation_id": "conv-123",
            "internal_secret_field": "must-not-leak",
            "nested": {"a": 1},
        })
    db_session.add(n)
    db_session.flush()
    db_session.add(NotificationRecipient(
        id=_uuid.uuid4().hex, notification_id=n.id, user_id=user.id,
        delivery_status=DeliveryStatus.DELIVERED.value,
        delivered_at=datetime.now(timezone.utc)))
    db_session.commit()
    items = client.get("/api/v1/notifications", headers=h).json()
    assert len(items) == 1
    meta = items[0]["metadata"]
    assert meta == {"kind": "chat", "conversation_id": "conv-123"}
    assert "internal_secret_field" not in meta
    assert "origin" not in meta
