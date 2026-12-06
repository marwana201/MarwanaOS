"""Phase G — MarwanaOS Chat API.

Authenticated user endpoints under ``/api/v1/chat``. Identity always
comes from the bearer token; clients never supply user ids for
authorization. Mutations commit in the route, then publish SSE events
post-commit so rolled-back transactions never emit.
"""

from __future__ import annotations

import json
import queue as _queue
from datetime import datetime, timezone
from typing import Any

from fastapi import (
    APIRouter, Depends, HTTPException, Query, Request, status,
)
from fastapi.responses import StreamingResponse
from sqlalchemy import select
from sqlalchemy.orm import Session as DbSession

from api.deps import AuthContext, get_current_auth
from app.config import get_settings
from app.db import get_db
from models.chat import (
    ConversationMember, MemberStatus, NotifyPref,
)
from models.user import User
from schemas.chat import (
    BlockCreate, ChatSettingsUpdate, DirectCreate, GroupCreate,
    MemberAdd, MessageEdit, MessageSend, PrefsUpdate,
    ReactionIn, ReadUpdate, ReportCreate, RoleUpdate,
    TransferOwnership, ConversationPatch,
)
from security.rate_limit import limiter
from services import chat_events, chat_messages as cm
from services import chat_service as cs
from services import notification_events as notif_events
from services import notification_service as ns

router = APIRouter(prefix="/chat", tags=["chat"])


def _fail(e: cs.ChatError) -> None:
    code = e.code
    http = {
        "not_found": status.HTTP_404_NOT_FOUND,
        "not_member": status.HTTP_403_FORBIDDEN,
        "forbidden": status.HTTP_403_FORBIDDEN,
        "not_group": status.HTTP_400_BAD_REQUEST,
        "closed": status.HTTP_409_CONFLICT,
        "blocked": status.HTTP_403_FORBIDDEN,
        "already_member": status.HTTP_409_CONFLICT,
        "duplicate": status.HTTP_409_CONFLICT,
    }.get(code, status.HTTP_400_BAD_REQUEST)
    raise HTTPException(http, detail={"code": code, "message": e.message})


def _rate_limit(request: Request, bucket: str, limit: int,
                window: int) -> None:
    ok, retry = limiter.check(
        f"{bucket}:{request.client.host if request.client else '?'}",
        limit, window)
    if not ok:
        raise HTTPException(
            status.HTTP_429_TOO_MANY_REQUESTS,
            detail={"code": "rate_limited", "retry_after": retry})


def _conv_or_404(db: DbSession, conv_id: str, user: User):
    conv = cs.get_conversation(db, conv_id)
    if conv is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND,
                            detail={"code": "not_found"})
    try:
        cs.require_member(db, conv, user)
    except cs.ChatError as e:
        _fail(e)
    return conv


def _member_ids(db: DbSession, conv_id: str) -> list[str]:
    return cs.member_user_ids(db, conv_id)


def _emit(user_ids: list[str], event: dict[str, Any]) -> None:
    chat_events.emit_to_users(user_ids, event)


def _conv_dict(db: DbSession, conv, user: User) -> dict:
    try:
        return cs.conversation_detail(db, conv, user)
    except cs.ChatError as e:
        _fail(e)


# ---------------------------------------------------------------------------
# Conversations
# ---------------------------------------------------------------------------

@router.get("/conversations")
def list_conversations(auth: AuthContext = Depends(get_current_auth),
                       db: DbSession = Depends(get_db)):
    chat_events.presence_touch(auth.user.id)
    return {"items": cs.list_conversations(db, auth.user)}


@router.post("/conversations/direct", status_code=status.HTTP_201_CREATED)
def create_direct(body: DirectCreate, request: Request,
                  auth: AuthContext = Depends(get_current_auth),
                  db: DbSession = Depends(get_db)):
    settings = get_settings()
    if not settings.chat_enabled:
        raise HTTPException(status.HTTP_403_FORBIDDEN,
                            detail={"code": "chat_disabled"})
    _rate_limit(request, "chat_direct", 30, 3600)
    other = cs.resolve_user(db, body.user)
    if other is None:
        # Generic response — do not reveal account existence.
        raise HTTPException(status.HTTP_404_NOT_FOUND,
                            detail={"code": "not_found"})
    try:
        conv = cs.create_direct(db, auth.user, other)
    except cs.ChatError as e:
        _fail(e)
    db.commit()
    return {"conversation": _conv_dict(db, conv, auth.user)}


@router.post("/conversations/group", status_code=status.HTTP_201_CREATED)
def create_group(body: GroupCreate, request: Request,
                 auth: AuthContext = Depends(get_current_auth),
                 db: DbSession = Depends(get_db)):
    settings = get_settings()
    if not settings.chat_enabled:
        raise HTTPException(status.HTTP_403_FORBIDDEN,
                            detail={"code": "chat_disabled"})
    _rate_limit(request, "chat_group", 20, 3600)
    # member_ids may be usernames/emails/ids — resolve server-side.
    resolved_ids: list[str] = []
    for ref in body.member_ids:
        u = cs.resolve_user(db, ref)
        if u is None:
            raise HTTPException(
                status.HTTP_400_BAD_REQUEST,
                detail={"code": "invalid_member",
                        "message": "One of the selected accounts is "
                                   "not available."})
        resolved_ids.append(u.id)
    try:
        conv = cs.create_group(db, auth.user, body.title,
                               resolved_ids)
    except cs.ChatError as e:
        _fail(e)
    member_ids = _member_ids(db, conv.id)
    db.commit()
    _emit(member_ids, {"type": "conversation.updated",
                       "conversation_id": conv.id})
    return {"conversation": _conv_dict(db, conv, auth.user)}


@router.get("/conversations/{conv_id}")
def conversation_detail(conv_id: str,
                        auth: AuthContext = Depends(get_current_auth),
                        db: DbSession = Depends(get_db)):
    conv = _conv_or_404(db, conv_id, auth.user)
    return {"conversation": _conv_dict(db, conv, auth.user)}


@router.patch("/conversations/{conv_id}")
def patch_conversation(conv_id: str, body: ConversationPatch,
                       auth: AuthContext = Depends(get_current_auth),
                       db: DbSession = Depends(get_db)):
    conv = _conv_or_404(db, conv_id, auth.user)
    if body.title is not None:
        try:
            cs.rename_group(db, conv, auth.user, body.title)
        except cs.ChatError as e:
            _fail(e)
    db.commit()
    _emit(_member_ids(db, conv.id),
          {"type": "conversation.updated", "conversation_id": conv.id})
    return {"conversation": _conv_dict(db, conv, auth.user)}


@router.patch("/conversations/{conv_id}/prefs")
def update_prefs(conv_id: str, body: PrefsUpdate,
                 auth: AuthContext = Depends(get_current_auth),
                 db: DbSession = Depends(get_db)):
    conv = _conv_or_404(db, conv_id, auth.user)
    try:
        cs.update_prefs(db, conv, auth.user, pinned=body.pinned,
                        archived=body.archived, muted=body.muted,
                        notify_pref=body.notify_pref)
    except cs.ChatError as e:
        _fail(e)
    db.commit()
    return {"ok": True}


@router.post("/conversations/{conv_id}/read")
def mark_read(conv_id: str, body: ReadUpdate,
              auth: AuthContext = Depends(get_current_auth),
              db: DbSession = Depends(get_db)):
    conv = _conv_or_404(db, conv_id, auth.user)
    result = cs.mark_read(db, conv, auth.user,
                          up_to_seq=body.up_to_seq)
    db.commit()
    _emit(_member_ids(db, conv.id),
          {"type": "read.updated", "conversation_id": conv.id,
           "user_id": auth.user.id,
           "last_read_seq": result["last_read_seq"]})
    return result


@router.post("/conversations/{conv_id}/unread")
def mark_unread(conv_id: str,
                auth: AuthContext = Depends(get_current_auth),
                db: DbSession = Depends(get_db)):
    conv = _conv_or_404(db, conv_id, auth.user)
    cs.mark_unread(db, conv, auth.user)
    db.commit()
    return {"ok": True}


@router.post("/conversations/{conv_id}/leave")
def leave(conv_id: str,
          auth: AuthContext = Depends(get_current_auth),
          db: DbSession = Depends(get_db)):
    conv = _conv_or_404(db, conv_id, auth.user)
    try:
        cs.leave_group(db, conv, auth.user)
    except cs.ChatError as e:
        _fail(e)
    member_ids = _member_ids(db, conv.id)
    db.commit()
    _emit(member_ids + [auth.user.id],
          {"type": "member.updated", "conversation_id": conv.id,
           "user_id": auth.user.id, "action": "left"})
    return {"ok": True}


@router.post("/conversations/{conv_id}/close")
def close(conv_id: str,
          auth: AuthContext = Depends(get_current_auth),
          db: DbSession = Depends(get_db)):
    conv = _conv_or_404(db, conv_id, auth.user)
    try:
        cs.close_group(db, conv, auth.user)
    except cs.ChatError as e:
        _fail(e)
    member_ids = _member_ids(db, conv.id)
    db.commit()
    _emit(member_ids,
          {"type": "conversation.updated", "conversation_id": conv.id,
           "status": "closed"})
    return {"ok": True}


# ---------------------------------------------------------------------------
# Members
# ---------------------------------------------------------------------------

@router.get("/conversations/{conv_id}/members")
def list_members(conv_id: str,
                 auth: AuthContext = Depends(get_current_auth),
                 db: DbSession = Depends(get_db)):
    conv = _conv_or_404(db, conv_id, auth.user)
    detail = _conv_dict(db, conv, auth.user)
    return {"items": detail["members"]}


@router.post("/conversations/{conv_id}/members",
             status_code=status.HTTP_201_CREATED)
def add_member(conv_id: str, body: MemberAdd,
               auth: AuthContext = Depends(get_current_auth),
               db: DbSession = Depends(get_db)):
    conv = _conv_or_404(db, conv_id, auth.user)
    try:
        cs.add_member(db, conv, auth.user, body.user_id)
    except cs.ChatError as e:
        _fail(e)
    member_ids = _member_ids(db, conv.id) + [body.user_id]
    db.commit()
    _emit(member_ids,
          {"type": "member.updated", "conversation_id": conv.id,
           "user_id": body.user_id, "action": "added"})
    return {"ok": True}


@router.delete("/conversations/{conv_id}/members/{user_id}")
def remove_member(conv_id: str, user_id: str,
                  auth: AuthContext = Depends(get_current_auth),
                  db: DbSession = Depends(get_db)):
    conv = _conv_or_404(db, conv_id, auth.user)
    member_ids = _member_ids(db, conv.id)
    try:
        cs.remove_member(db, conv, auth.user, user_id)
    except cs.ChatError as e:
        _fail(e)
    db.commit()
    _emit(member_ids + [user_id],
          {"type": "member.updated", "conversation_id": conv.id,
           "user_id": user_id, "action": "removed"})
    return {"ok": True}


@router.post("/conversations/{conv_id}/members/{user_id}/role")
def set_role(conv_id: str, user_id: str, body: RoleUpdate,
             auth: AuthContext = Depends(get_current_auth),
             db: DbSession = Depends(get_db)):
    conv = _conv_or_404(db, conv_id, auth.user)
    try:
        cs.set_member_role(db, conv, auth.user, user_id, body.role)
    except cs.ChatError as e:
        _fail(e)
    member_ids = _member_ids(db, conv.id)
    db.commit()
    _emit(member_ids,
          {"type": "member.updated", "conversation_id": conv.id,
           "user_id": user_id, "action": "role",
           "role": body.role})
    return {"ok": True}


@router.post("/conversations/{conv_id}/transfer")
def transfer(conv_id: str, body: TransferOwnership,
             auth: AuthContext = Depends(get_current_auth),
             db: DbSession = Depends(get_db)):
    conv = _conv_or_404(db, conv_id, auth.user)
    try:
        cs.transfer_ownership(db, conv, auth.user, body.user_id)
    except cs.ChatError as e:
        _fail(e)
    member_ids = _member_ids(db, conv.id)
    db.commit()
    _emit(member_ids,
          {"type": "member.updated", "conversation_id": conv.id,
           "user_id": body.user_id, "action": "ownership"})
    return {"ok": True}


# ---------------------------------------------------------------------------
# Messages
# ---------------------------------------------------------------------------

def _notify_recipients(db: DbSession, conv, sender: User,
                       msg_out: dict) -> tuple[list[str], Any]:
    """Pick notification recipients honoring mute/notify prefs.

    Returns (user_ids, notification) — called inside the transaction.
    """
    from datetime import datetime as _dt
    now = _dt.now(timezone.utc)
    members = db.execute(
        select(ConversationMember).where(
            ConversationMember.conversation_id == conv.id,
            ConversationMember.status == MemberStatus.ACTIVE.value,
            ConversationMember.user_id != sender.id)
    ).scalars().all()
    recipients = []
    for m in members:
        if m.notify_pref == NotifyPref.NONE.value:
            continue
        muted_until = m.muted_until
        if muted_until is not None:
            if muted_until.tzinfo is None:
                muted_until = muted_until.replace(tzinfo=timezone.utc)
            if muted_until > now:
                continue
        recipients.append(m.user_id)
    if not recipients:
        return [], None
    if conv.conv_type == "direct":
        title = sender.display_name or sender.username or "MarwanaOS"
        body = "sent you a message"
    else:
        title = conv.title or "Group conversation"
        body = f"{sender.display_name or sender.username} sent a message"
    n = ns.notify_users(
        db, recipients, title=title, body=body, category="message",
        extra_metadata={"kind": "chat",
                        "conversation_id": conv.id})
    return recipients, n


@router.get("/conversations/{conv_id}/messages")
def history(conv_id: str,
            before: int | None = Query(None, alias="before"),
            limit: int = Query(50, ge=1, le=100),
            auth: AuthContext = Depends(get_current_auth),
            db: DbSession = Depends(get_db)):
    conv = _conv_or_404(db, conv_id, auth.user)
    return cm.list_history(db, conv, auth.user,
                           before_seq=before, limit=limit)


@router.post("/conversations/{conv_id}/messages",
             status_code=status.HTTP_201_CREATED)
def send_message(conv_id: str, body: MessageSend, request: Request,
                 auth: AuthContext = Depends(get_current_auth),
                 db: DbSession = Depends(get_db)):
    settings = get_settings()
    if not settings.chat_enabled:
        raise HTTPException(status.HTTP_403_FORBIDDEN,
                            detail={"code": "chat_disabled"})
    conv = _conv_or_404(db, conv_id, auth.user)
    _rate_limit(request, f"chat_msg:{conv.id}",
                settings.rate_limit_chat_message_per_minute, 60)
    try:
        msg, created = cm.send_message(db, conv, auth.user,
                                       content=body.content,
                                       client_key=body.client_key,
                                       reply_to_id=body.reply_to_id,
                                       ai_response=body.ai_response,
                                       ai_model=body.ai_model,
                                       share_ref=body.share_ref)
    except cs.ChatError as e:
        _fail(e)
    msg_out = cm.serialize_page(db, conv, auth.user, [msg])[0]
    recipients, note = ([], None)
    if created:
        recipients, note = _notify_recipients(db, conv, auth.user, msg_out)
    member_ids = _member_ids(db, conv.id)
    db.commit()
    if created:
        _emit(member_ids, {"type": "message.created",
                           "conversation_id": conv.id,
                           "message": msg_out})
        if note is not None:
            for uid in recipients:
                notif_events.ping_user(uid, note.id)
    return {"message": msg_out}


@router.patch("/conversations/{conv_id}/messages/{message_id}")
def edit_message(conv_id: str, message_id: str, body: MessageEdit,
                 auth: AuthContext = Depends(get_current_auth),
                 db: DbSession = Depends(get_db)):
    conv = _conv_or_404(db, conv_id, auth.user)
    try:
        msg = cm.edit_message(db, conv, auth.user, message_id,
                              body.content)
    except cs.ChatError as e:
        _fail(e)
    msg_out = cm.serialize_page(db, conv, auth.user, [msg])[0]
    member_ids = _member_ids(db, conv.id)
    db.commit()
    _emit(member_ids, {"type": "message.edited",
                       "conversation_id": conv.id,
                       "message": msg_out})
    return {"message": msg_out}


@router.delete("/conversations/{conv_id}/messages/{message_id}")
def delete_message(conv_id: str, message_id: str,
                   auth: AuthContext = Depends(get_current_auth),
                   db: DbSession = Depends(get_db)):
    conv = _conv_or_404(db, conv_id, auth.user)
    try:
        cm.delete_message(db, conv, auth.user, message_id)
    except cs.ChatError as e:
        _fail(e)
    member_ids = _member_ids(db, conv.id)
    db.commit()
    _emit(member_ids, {"type": "message.deleted",
                       "conversation_id": conv.id,
                       "message_id": message_id})
    return {"ok": True}


# ---------------------------------------------------------------------------
# Reactions (message-scoped; membership resolved via the message's conv)
# ---------------------------------------------------------------------------

def _conv_for_message(db: DbSession, message_id: str,
                      user: User):
    from models.chat import ChatMessage
    msg = db.get(ChatMessage, message_id)
    if msg is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND,
                            detail={"code": "not_found"})
    conv = cs.get_conversation(db, msg.conversation_id)
    if conv is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND,
                            detail={"code": "not_found"})
    try:
        cs.require_member(db, conv, user)
    except cs.ChatError as e:
        _fail(e)
    return conv, msg


@router.post("/messages/{message_id}/reactions",
             status_code=status.HTTP_201_CREATED)
def add_reaction(message_id: str, body: ReactionIn,
                 auth: AuthContext = Depends(get_current_auth),
                 db: DbSession = Depends(get_db)):
    conv, msg = _conv_for_message(db, message_id, auth.user)
    try:
        summary = cm.add_reaction(db, conv, auth.user, message_id,
                                  body.emoji)
    except cs.ChatError as e:
        _fail(e)
    member_ids = _member_ids(db, conv.id)
    db.commit()
    _emit(member_ids, {"type": "reaction.updated",
                       "conversation_id": conv.id,
                       "reaction": summary})
    return summary


@router.delete("/messages/{message_id}/reactions")
def remove_reaction(message_id: str, emoji: str = Query(..., min_length=1,
                                                    max_length=16),
                    auth: AuthContext = Depends(get_current_auth),
                    db: DbSession = Depends(get_db)):
    conv, msg = _conv_for_message(db, message_id, auth.user)
    try:
        summary = cm.remove_reaction(db, conv, auth.user, message_id,
                                     emoji)
    except cs.ChatError as e:
        _fail(e)
    member_ids = _member_ids(db, conv.id)
    db.commit()
    _emit(member_ids, {"type": "reaction.updated",
                       "conversation_id": conv.id,
                       "reaction": summary})
    return summary


# ---------------------------------------------------------------------------
# Search
# ---------------------------------------------------------------------------

@router.get("/search")
def search(q: str = Query(..., min_length=2, max_length=200),
           conversation_id: str | None = Query(None),
           auth: AuthContext = Depends(get_current_auth),
           db: DbSession = Depends(get_db)):
    try:
        return cm.search_messages(db, auth.user, q=q,
                                  conversation_id=conversation_id)
    except cs.ChatError as e:
        _fail(e)


# ---------------------------------------------------------------------------
# Presence & typing
# ---------------------------------------------------------------------------

@router.get("/conversations/{conv_id}/presence")
def presence(conv_id: str,
             auth: AuthContext = Depends(get_current_auth),
             db: DbSession = Depends(get_db)):
    conv = _conv_or_404(db, conv_id, auth.user)
    chat_events.presence_touch(auth.user.id)
    members = db.execute(
        select(ConversationMember.user_id, User.show_presence)
        .join(User, User.id == ConversationMember.user_id)
        .where(ConversationMember.conversation_id == conv.id,
               ConversationMember.status == MemberStatus.ACTIVE.value,
               ConversationMember.user_id != auth.user.id)
    ).all()
    out = {}
    for uid, visible in members:
        if not visible:
            out[uid] = {"online": False, "last_seen": None}
            continue
        out[uid] = chat_events.presence_of(uid)
    return {"presence": out}


@router.post("/conversations/{conv_id}/typing")
def typing(conv_id: str,
           auth: AuthContext = Depends(get_current_auth),
           db: DbSession = Depends(get_db)):
    settings = get_settings()
    conv = _conv_or_404(db, conv_id, auth.user)
    if not chat_events.typing_allowed(conv.id, auth.user.id):
        return {"ok": True}
    others = [u for u in _member_ids(db, conv.id)
              if u != auth.user.id]
    _emit(others, {"type": "typing", "conversation_id": conv.id,
                   "user_id": auth.user.id})
    return {"ok": True}


# ---------------------------------------------------------------------------
# Realtime — authenticated SSE stream
# ---------------------------------------------------------------------------

@router.get("/events")
async def events_stream(auth: AuthContext = Depends(get_current_auth)):
    """SSE stream of chat events for the caller's account.

    Emits typed events (``message.created``, ``message.edited``,
    ``message.deleted``, ``reaction.updated``, ``read.updated``,
    ``member.updated``, ``conversation.updated``, ``typing``). Events
    are published only to active conversation members after commit.
    Clients treat events as hints and re-fetch state over REST — the
    database is the source of truth, so reconnects lose nothing.
    """
    import asyncio

    user_id = auth.user.id
    chat_events.presence_touch(user_id)
    q = chat_events.subscribe(user_id)

    async def _gen():
        try:
            yield 'data: {"type": "connected"}\n\n'
            while True:
                try:
                    evt = await asyncio.to_thread(q.get, True, 25)
                    yield f"data: {json.dumps(evt)}\n\n"
                except _queue.Empty:
                    chat_events.presence_touch(user_id)
                    yield ": heartbeat\n\n"
        finally:
            chat_events.unsubscribe(user_id, q)
            chat_events.presence_remove(user_id)

    return StreamingResponse(
        _gen(), media_type="text/event-stream",
        headers={"Cache-Control": "no-cache",
                 "X-Accel-Buffering": "no"})


# ---------------------------------------------------------------------------
# Blocking
# ---------------------------------------------------------------------------

@router.get("/blocks")
def list_blocks(auth: AuthContext = Depends(get_current_auth),
                db: DbSession = Depends(get_db)):
    return {"items": cs.list_blocks(db, auth.user)}


@router.post("/blocks", status_code=status.HTTP_201_CREATED)
def block(body: BlockCreate,
          auth: AuthContext = Depends(get_current_auth),
          db: DbSession = Depends(get_db)):
    target = cs.resolve_user(db, body.user_id)
    if target is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND,
                            detail={"code": "not_found"})
    try:
        cs.block_user(db, auth.user, target.id)
    except cs.ChatError as e:
        _fail(e)
    db.commit()
    return {"ok": True}


@router.delete("/blocks/{user_id}")
def unblock(user_id: str,
            auth: AuthContext = Depends(get_current_auth),
            db: DbSession = Depends(get_db)):
    try:
        cs.unblock_user(db, auth.user, user_id)
    except cs.ChatError as e:
        _fail(e)
    db.commit()
    return {"ok": True}


# ---------------------------------------------------------------------------
# Reports
# ---------------------------------------------------------------------------

@router.post("/reports", status_code=status.HTTP_201_CREATED)
def report(body: ReportCreate,
           auth: AuthContext = Depends(get_current_auth),
           db: DbSession = Depends(get_db)):
    try:
        r = cs.create_report(db, auth.user, target_type=body.target_type,
                             target_id=body.target_id, reason=body.reason,
                             details=body.details)
    except cs.ChatError as e:
        _fail(e)
    db.commit()
    return {"id": r.id, "status": r.status}


@router.get("/reports/mine")
def my_reports(auth: AuthContext = Depends(get_current_auth),
               db: DbSession = Depends(get_db)):
    return {"items": cs.list_my_reports(db, auth.user)}


# ---------------------------------------------------------------------------
# Settings
# ---------------------------------------------------------------------------

@router.get("/settings")
def get_settings_ep(auth: AuthContext = Depends(get_current_auth),
                    db: DbSession = Depends(get_db)):
    return {"show_presence": bool(auth.user.show_presence)}


@router.patch("/settings")
def patch_settings(body: ChatSettingsUpdate,
                   auth: AuthContext = Depends(get_current_auth),
                   db: DbSession = Depends(get_db)):
    if body.show_presence is not None:
        auth.user.show_presence = body.show_presence
        db.commit()
    return {"show_presence": bool(auth.user.show_presence)}
