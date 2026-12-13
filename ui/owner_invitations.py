"""Owner Console — Invitations tab (Phase F).

Administrative overview: status counts, type/status/search filters,
detail with audit events, and revocation of pending platform
invitations. Admins never see tokens and cannot accept on behalf of
users. All mutations are audit-logged server-side.
"""

from __future__ import annotations

import threading
from typing import Any

import customtkinter as ctk
from tkinter import messagebox

from core.connected import admin_auth
from core.connected.admin_invitations import admin_invitations
from core.i18n import tr
from ui import lifecycle
from ui.design import DANGER, MUTED, PANEL_ACTIVE, SUCCESS, TEXT, WARNING

BG = "#0B131E"
CARD_BG = "#111E2E"
BORDER_COLOR = "#1B2E46"
TEXT_COLOR = TEXT
MUTED_COLOR = MUTED
WARN_COLOR = WARNING
ACCENT = PANEL_ACTIVE
ACCENT_HOVER = "#234668"
OK_COLOR = SUCCESS
BAD_COLOR = DANGER


def T(key: str, **values: Any) -> str:
    return tr(key, **values)


def _fmt_dt(iso: str | None) -> str:
    if not iso:
        return ""
    try:
        from datetime import datetime
        return datetime.fromisoformat(
            str(iso).replace("Z", "+00:00")).strftime(
                "%Y-%m-%d %H:%M UTC")
    except Exception:
        return str(iso)


def render(controller) -> None:
    from ui import owner_accounts
    frame = ctk.CTkFrame(controller.content_area, fg_color="transparent")
    frame.pack(fill="both", expand=True, padx=24, pady=20)

    if not admin_auth.is_signed_in():
        owner_accounts._render_admin_login(controller, frame)
        return

    state = getattr(controller, "_inv_state", None)
    if state is None:
        state = {"overview": None, "items": [], "error": None,
                 "loading": True, "status_filter": "",
                 "type_filter": "", "query": ""}
        controller._inv_state = state
        _load_overview(controller)
        _load_list(controller)

    header = ctk.CTkFrame(frame, fg_color="transparent")
    header.pack(fill="x", pady=(0, 12))
    ctk.CTkLabel(header, text=T("owner.inv.title"),
                 font=("Segoe UI", 16, "bold"),
                 text_color=TEXT_COLOR).pack(side="left")
    ctk.CTkButton(
        header, text=T("owner.inv.refresh"), width=90, height=30,
        corner_radius=6, fg_color=ACCENT, hover_color=ACCENT_HOVER,
        text_color=TEXT_COLOR, font=("Segoe UI", 10),
        command=lambda: controller._render_current_tab()).pack(side="right")

    if state["loading"]:
        ctk.CTkLabel(frame, text=T("owner.inv.loading"),
                     font=("Segoe UI", 12),
                     text_color=MUTED_COLOR).pack(expand=True)
        return
    if state["error"]:
        ctk.CTkLabel(frame, text=state["error"],
                     font=("Segoe UI", 12),
                     text_color="#FF9B9B").pack(expand=True)
        return

    # ---- overview cards ----
    ov = state["overview"] or {}
    cards = ctk.CTkFrame(frame, fg_color="transparent")
    cards.pack(fill="x", pady=(0, 12))
    items = [
        (T("owner.inv.total"), ov.get("total")),
        (T("owner.inv.pending"), ov.get("pending")),
        (T("owner.inv.accepted"), ov.get("accepted")),
        (T("owner.inv.declined"), ov.get("declined")),
        (T("owner.inv.expired"), ov.get("expired")),
        (T("owner.inv.revoked"), ov.get("revoked")),
    ]
    for i, (label, value) in enumerate(items):
        card = ctk.CTkFrame(cards, fg_color=CARD_BG, corner_radius=10,
                            border_width=1, border_color=BORDER_COLOR,
                            height=72)
        card.grid(row=0, column=i, padx=4, sticky="nsew")
        cards.columnconfigure(i, weight=1)
        ctk.CTkLabel(card, text=str(value if value is not None else "—"),
                     font=("Segoe UI", 18, "bold"),
                     text_color=TEXT_COLOR).pack(pady=(10, 0))
        ctk.CTkLabel(card, text=label, font=("Segoe UI", 9),
                     text_color=MUTED_COLOR).pack(pady=(0, 8))

    # ---- filters ----
    filt = ctk.CTkFrame(frame, fg_color="transparent")
    filt.pack(fill="x", pady=(0, 8))
    state_vars = state

    ctk.CTkLabel(filt, text=T("owner.inv.filter.status"),
                 font=("Segoe UI", 9, "bold"),
                 text_color=MUTED_COLOR).pack(side="left", padx=(0, 4))
    status_menu = ctk.CTkOptionMenu(
        filt, values=["", "pending", "accepted", "declined",
                      "expired", "revoked", "cancelled"], width=110,
        fg_color=ACCENT, button_color=ACCENT_HOVER,
        text_color=TEXT_COLOR, font=("Segoe UI", 10),
        command=lambda v: _apply_filters(controller, status=v))
    status_menu.set(state["status_filter"] or "")
    status_menu.pack(side="left", padx=(0, 10))

    ctk.CTkLabel(filt, text=T("owner.inv.filter.type"),
                 font=("Segoe UI", 9, "bold"),
                 text_color=MUTED_COLOR).pack(side="left", padx=(0, 4))
    type_menu = ctk.CTkOptionMenu(
        filt, values=["", "platform", "document_share"], width=130,
        fg_color=ACCENT, button_color=ACCENT_HOVER,
        text_color=TEXT_COLOR, font=("Segoe UI", 10),
        command=lambda v: _apply_filters(controller, itype=v))
    type_menu.set(state["type_filter"] or "")
    type_menu.pack(side="left", padx=(0, 10))

    query_var = ctk.StringVar(value=state["query"])
    query_entry = ctk.CTkEntry(filt, textvariable=query_var, width=200,
                 placeholder_text=T("owner.inv.filter.search"),
                 fg_color="#0D1724", border_color=BORDER_COLOR,
                 text_color=TEXT_COLOR, font=("Segoe UI", 10))
    query_entry.pack(side="left", padx=(0, 6))
    from core import text_limits
    text_limits.guard_paste(query_entry, "search")
    ctk.CTkButton(
        filt, text=T("owner.inv.filter.apply"), width=70, height=26,
        corner_radius=6, fg_color=ACCENT, hover_color=ACCENT_HOVER,
        text_color=TEXT_COLOR, font=("Segoe UI", 10),
        command=lambda: _apply_filters(
            controller, q=query_var.get().strip())
    ).pack(side="left")

    # ---- list ----
    list_frame = ctk.CTkFrame(frame, fg_color=CARD_BG, corner_radius=10,
                              border_width=1, border_color=BORDER_COLOR)
    list_frame.pack(fill="both", expand=True, pady=(0, 8))
    scroll = ctk.CTkScrollableFrame(list_frame, fg_color="transparent")
    scroll.pack(fill="both", expand=True, padx=8, pady=8)
    state["scroll"] = scroll
    _fill_list(controller)

    ctk.CTkLabel(
        frame,
        text=T("owner.inv.privacy_note"),
        font=("Segoe UI", 10), text_color=WARN_COLOR,
        wraplength=900, justify="left").pack(anchor="w")


def _apply_filters(controller, status=None, itype=None, q=None) -> None:
    state = controller._inv_state
    if status is not None:
        state["status_filter"] = status
    if itype is not None:
        state["type_filter"] = itype
    if q is not None:
        state["query"] = q
    state["loading"] = True
    controller._render_current_tab()


def _load_overview(controller) -> None:
    state = controller._inv_state

    def work():
        res = admin_invitations.overview()
        lifecycle.post(controller.window, _done, res)

    def _done(res):
        state["loading"] = False
        if res.ok:
            state["overview"] = res.data
            state["error"] = None
        else:
            state["error"] = f"{res.code}: {res.message}"
        try:
            controller._render_current_tab()
        except Exception:
            pass

    threading.Thread(target=work, daemon=True).start()


def _load_list(controller) -> None:
    state = controller._inv_state

    def work():
        res = admin_invitations.listing(
            invitation_type=state["type_filter"] or None,
            status=state["status_filter"] or None,
            q=state["query"] or None, page=1, page_size=100)
        lifecycle.post(controller.window, _done, res)

    def _done(res):
        if res.ok:
            data = res.data or {}
            state["items"] = data.get("items", []) \
                if isinstance(data, dict) else (data or [])
        else:
            state["items"] = []
        try:
            controller._render_current_tab()
        except Exception:
            pass

    threading.Thread(target=work, daemon=True).start()


def _fill_list(controller) -> None:
    state = controller._inv_state
    scroll = state.get("scroll")
    if scroll is None:
        return
    for child in scroll.winfo_children():
        child.destroy()
    items = state["items"]
    if not items:
        ctk.CTkLabel(scroll, text=T("owner.inv.empty"),
                     font=("Segoe UI", 11),
                     text_color=MUTED_COLOR).pack(anchor="w")
        return
    for inv in items:
        card = ctk.CTkFrame(scroll, fg_color="#0D1724",
                            corner_radius=6, border_width=1,
                            border_color=BORDER_COLOR)
        card.pack(fill="x", pady=3)
        status = inv.get("status", "")
        itype = T("owner.inv.type.platform") \
            if inv.get("invitation_type") == "platform" \
            else T("owner.inv.type.document")
        line1 = (f"{inv.get('recipient_masked') or inv.get('recipient_email')}"
                 f" · {itype} · {status}")
        line2 = (f"{inv.get('inviter_name', '—')} → "
                 f"{inv.get('permission') or '—'} · "
                 f"{_fmt_dt(inv.get('created_at'))} · "
                 f"{T('owner.inv.expires')}: "
                 f"{_fmt_dt(inv.get('expires_at'))}")
        ctk.CTkLabel(card, text=line1, font=("Segoe UI", 10, "bold"),
                     text_color=TEXT_COLOR, anchor="w").pack(
                         fill="x", padx=10, pady=(6, 0))
        ctk.CTkLabel(card, text=line2, font=("Segoe UI", 9),
                     text_color=MUTED_COLOR, anchor="w",
                     wraplength=860, justify="left").pack(
                         fill="x", padx=10, pady=(0, 4))
        row = ctk.CTkFrame(card, fg_color="transparent")
        row.pack(fill="x", padx=10, pady=(0, 6))
        if status == "pending" and inv.get("invitation_type") \
                == "platform":
            ctk.CTkButton(
                row, text=T("owner.inv.revoke"), width=80, height=24,
                corner_radius=5, fg_color="#3A1D22",
                hover_color="#4A2430", text_color="#FF9B9B",
                font=("Segoe UI", 9),
                command=lambda i=inv: _revoke(controller, i)
            ).pack(side="right")
        ctk.CTkButton(
            row, text=T("owner.inv.detail"), width=80, height=24,
            corner_radius=5, fg_color=ACCENT, hover_color=ACCENT_HOVER,
            text_color=TEXT_COLOR, font=("Segoe UI", 9),
            command=lambda i=inv: _detail(controller, i)
        ).pack(side="right", padx=(0, 6))


def _revoke(controller, inv: dict[str, Any]) -> None:
    if not messagebox.askyesno(
            T("owner.inv.revoke.title"),
            T("owner.inv.revoke.msg",
              who=inv.get("recipient_masked") or "")):
        return
    state = controller._inv_state

    def work():
        res = admin_invitations.revoke(inv["id"])
        lifecycle.post(controller.window, _done, res)

    def _done(res):
        if res.ok:
            _load_overview(controller)
            _load_list(controller)
        else:
            messagebox.showerror(
                T("owner.inv.err.title"),
                f"{res.code}: {res.message}")

    threading.Thread(target=work, daemon=True).start()


def _detail(controller, inv: dict[str, Any]) -> None:
    state = controller._inv_state

    def work():
        res = admin_invitations.detail(inv["id"])
        lifecycle.post(controller.window, _done, res)

    def _done(res):
        if not res.ok:
            messagebox.showerror(
                T("owner.inv.err.title"),
                f"{res.code}: {res.message}")
            return
        d = res.data or {}
        lines = [
            f"{T('owner.inv.d.id')}: {d.get('id')}",
            f"{T('owner.inv.d.type')}: {d.get('invitation_type')}",
            f"{T('owner.inv.d.status')}: {d.get('status')}",
            f"{T('owner.inv.d.created')}: {_fmt_dt(d.get('created_at'))}",
            f"{T('owner.inv.d.expires')}: {_fmt_dt(d.get('expires_at'))}",
            f"{T('owner.inv.d.accepted')}: "
            f"{_fmt_dt(d.get('accepted_at')) or '—'}",
            f"{T('owner.inv.d.inviter')}: {d.get('inviter_name')}",
            f"{T('owner.inv.d.recipient')}: "
            f"{d.get('recipient_masked') or d.get('recipient_email')}",
            f"{T('owner.inv.d.target')}: "
            f"{d.get('target_type') or '—'} "
            f"{(d.get('target_id') or '')[:8]}",
            f"{T('owner.inv.d.permission')}: {d.get('permission') or '—'}",
            "",
            T("owner.inv.d.events"),
        ]
        for e in (d.get("events") or [])[-12:]:
            lines.append(
                f"  {_fmt_dt(e.get('created_at'))} · "
                f"{e.get('action')} · {e.get('result')}")
        messagebox.showinfo(T("owner.inv.d.title"), "\n".join(lines))

    threading.Thread(target=work, daemon=True).start()
