"""Admin chat oversight — /api/v1/admin/chat/*

Aggregate operational statistics and abuse-report review only.
Administrators get **no** message-content access: there is deliberately
no endpoint that returns conversation messages. Report details carry
metadata (target ids, reason, reporter) — never message bodies.
Every mutation is recorded via the admin audit trail.
"""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session as DbSession

from api.admin_deps import AdminContext, get_current_admin
from api.deps import client_ip, user_agent
from app.db import get_db
from services import chat_service as cs
from services.admin_auth_service import record_event
from fastapi import Request

router = APIRouter(prefix="/admin/chat", tags=["admin-chat"])


class ReportResolve(BaseModel):
    status: str = Field(pattern="^(resolved|dismissed)$")


def _fail(e: cs.ChatError) -> None:
    code = e.code
    http = status.HTTP_404_NOT_FOUND if code == "not_found" \
        else status.HTTP_400_BAD_REQUEST
    raise HTTPException(http, detail={"code": code, "message": e.message})


@router.get("/overview")
def overview(ctx: AdminContext = Depends(get_current_admin),
             db: DbSession = Depends(get_db)):
    record_event(db, "chat_overview_viewed", ctx.admin.id,
                 result="ok")
    db.commit()
    return cs.admin_overview(db)


@router.get("/reports")
def reports(status_filter: str | None = Query(None, alias="status"),
            page: int = Query(1, ge=1),
            page_size: int = Query(50, ge=1, le=100),
            ctx: AdminContext = Depends(get_current_admin),
            db: DbSession = Depends(get_db)):
    if status_filter and status_filter not in (
            "open", "resolved", "dismissed"):
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT,
                            detail={"code": "invalid_status"})
    record_event(db, "chat_reports_viewed", ctx.admin.id, result="ok")
    db.commit()
    return cs.admin_list_reports(db, status=status_filter, page=page,
                                 page_size=page_size)


@router.post("/reports/{report_id}/resolve")
def resolve(report_id: str, body: ReportResolve, request: Request,
            ctx: AdminContext = Depends(get_current_admin),
            db: DbSession = Depends(get_db)):
    try:
        r = cs.admin_resolve_report(db, report_id, ctx.admin.id,
                                    body.status)
    except cs.ChatError as e:
        _fail(e)
    record_event(db, "chat_report_resolved", ctx.admin.id,
                 target_type="chat_report", target_id=report_id,
                 result="ok", ip=client_ip(request),
                 user_agent=user_agent(request),
                 detail={"status": body.status})
    db.commit()
    return {"id": r.id, "status": r.status}


@router.get("/health")
def health(ctx: AdminContext = Depends(get_current_admin),
           db: DbSession = Depends(get_db)):
    ov = cs.admin_overview(db)
    return {
        "status": "ok",
        "sse_connections": ov["sse_connections"],
        "open_reports": ov["reports_open"],
        "messages_last_7d": ov["messages_last_7d"],
    }
