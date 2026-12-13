"""Owner Console — Chat oversight tab (Phase G).

Aggregate operational statistics and abuse-report review only.
There is deliberately no message-content view: the admin API does not
expose one. All actions are audit-logged server-side.
"""

from __future__ import annotations

import threading
from typing import Any

import customtkinter as ctk
from tkinter import messagebox

from core.connected import admin_auth
from core.connected.admin_chat import admin_chat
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


def render(controller) -> None:
    from ui import owner_accounts
    frame = ctk.CTkFrame(controller.content_area, fg_color="transparent")
    frame.pack(fill="both", expand=True, padx=24, pady=20)

    if not admin_auth.is_signed_in():
        owner_accounts._render_admin_login(controller, frame)
        return

    state = getattr(controller, "_chat_state", None)
    if state is None:
        state = {"overview": None, "reports": [], "error": None,
                 "loading": True, "status_filter": ""}
        controller._chat_state = state
        _load(controller)

    header = ctk.CTkFrame(frame, fg_color="transparent")
    header.pack(fill="x", pady=(0, 12))
    ctk.CTkLabel(header, text=T("owner.chat.title"),
                 font=("Segoe UI", 16, "bold"),
                 text_color=TEXT_COLOR).pack(side="left")
    ctk.CTkButton(
        header, text=T("owner.chat.refresh"), width=90, height=30,
        corner_radius=6, fg_color=ACCENT, hover_color=ACCENT_HOVER,
        text_color=TEXT_COLOR, font=("Segoe UI", 10),
        command=lambda: controller._render_current_tab()
    ).pack(side="right")

    if state["loading"]:
        ctk.CTkLabel(frame, text=T("owner.chat.loading"),
                     font=("Segoe UI", 12),
                     text_color=MUTED_COLOR).pack(expand=True)
        return
    if state["error"]:
        ctk.CTkLabel(frame, text=state["error"],
                     font=("Segoe UI", 12),
                     text_color="#FF9B9B").pack(expand=True)
        return

    ov = state["overview"] or {}
    cards = ctk.CTkFrame(frame, fg_color="transparent")
    cards.pack(fill="x", pady=(0, 12))
    items = [
        (T("owner.chat.conversations"), ov.get("conversations_total")),
        (T("owner.chat.direct"), ov.get("conversations_direct")),
        (T("owner.chat.groups"), ov.get("conversations_group")),
        (T("owner.chat.memberships"), ov.get("memberships_active")),
        (T("owner.chat.messages"), ov.get("messages_total")),
        (T("owner.chat.msg7d"), ov.get("messages_last_7d")),
        (T("owner.chat.reports"), ov.get("reports_open")),
        (T("owner.chat.sse"), ov.get("sse_connections")),
    ]
    for i, (label, value) in enumerate(items):
        card = ctk.CTkFrame(cards, fg_color=CARD_BG, corner_radius=10,
                            border_width=1, border_color=BORDER_COLOR,
                            height=72)
        card.grid(row=0, column=i % 4, padx=4, sticky="nsew")
        cards.columnconfigure(i % 4, weight=1)
        if i >= 4:
            card.grid(row=1, column=i % 4, padx=4, sticky="nsew")
        ctk.CTkLabel(card, text=str(value if value is not None else "—"),
                     font=("Segoe UI", 18, "bold"),
                     text_color=TEXT_COLOR).pack(pady=(10, 0))
        ctk.CTkLabel(card, text=label, font=("Segoe UI", 9),
                     text_color=MUTED_COLOR).pack(pady=(0, 8))

    filt = ctk.CTkFrame(frame, fg_color="transparent")
    filt.pack(fill="x", pady=(0, 8))
    ctk.CTkLabel(filt, text=T("owner.chat.filter.status"),
                 font=("Segoe UI", 9, "bold"),
                 text_color=MUTED_COLOR).pack(side="left", padx=(0, 4))
    ctk.CTkOptionMenu(
        filt, values=["", "open", "resolved", "dismissed"], width=110,
        fg_color=ACCENT, button_color=ACCENT_HOVER,
        text_color=TEXT_COLOR, font=("Segoe UI", 10),
        command=lambda v: _apply_filter(controller, v)
    ).pack(side="left", padx=(0, 10))

    list_frame = ctk.CTkFrame(frame, fg_color=CARD_BG, corner_radius=10,
                              border_width=1, border_color=BORDER_COLOR)
    list_frame.pack(fill="both", expand=True)
    scroll = ctk.CTkScrollableFrame(list_frame, fg_color="transparent")
    scroll.pack(fill="both", expand=True, padx=8, pady=8)
    _fill_reports(controller, scroll)

    ctk.CTkLabel(
        frame, text=T("owner.chat.privacy_note"),
        font=("Segoe UI", 10), text_color=WARN_COLOR,
        wraplength=900, justify="left").pack(anchor="w", pady=(8, 0))


def _apply_filter(controller, status: str) -> None:
    state = controller._chat_state
    state["status_filter"] = status
    state["loading"] = True
    controller._render_current_tab()


def _load(controller) -> None:
    state = controller._chat_state

    def work():
        ov = admin_chat.overview()
        reps = admin_chat.reports(status=state["status_filter"] or None)
        lifecycle.post(controller.window, _done, ov, reps)

    def _done(ov, reps):
        state["loading"] = False
        if ov.ok:
            state["overview"] = ov.data
        else:
            state["error"] = f"{ov.code}: {ov.message}"
        if reps.ok:
            state["reports"] = (reps.data or {}).get("items", [])
        else:
            state["reports"] = []
        try:
            controller._render_current_tab()
        except Exception:
            pass

    threading.Thread(target=work, daemon=True).start()


def _fill_reports(controller, scroll) -> None:
    state = controller._chat_state
    for child in scroll.winfo_children():
        child.destroy()
    reports = state["reports"]
    if not reports:
        ctk.CTkLabel(scroll, text=T("owner.chat.no_reports"),
                     font=("Segoe UI", 11),
                     text_color=MUTED_COLOR).pack(anchor="w")
        return
    for r in reports:
        card = ctk.CTkFrame(scroll, fg_color="#0D1724",
                            corner_radius=6, border_width=1,
                            border_color=BORDER_COLOR)
        card.pack(fill="x", pady=3)
        reporter = (r.get("reporter") or {})
        line1 = (f"{r.get('reason')} · {r.get('target_type')}: "
                 f"{str(r.get('target_id'))[:12]}… · {r.get('status')} · "
                 f"{(r.get('created_at') or '')[:16].replace('T', ' ')}")
        ctk.CTkLabel(card, text=line1, font=("Segoe UI", 10, "bold"),
                     text_color=TEXT_COLOR, anchor="w").pack(
                         fill="x", padx=10, pady=(6, 0))
        ctk.CTkLabel(
            card,
            text=f"{T('owner.chat.by')}: "
                 f"{reporter.get('display_name') or reporter.get('username') or '—'}"
                 + (f" · {r.get('details')}" if r.get("details") else ""),
            font=("Segoe UI", 9), text_color=MUTED_COLOR, anchor="w",
            wraplength=860, justify="left").pack(
                fill="x", padx=10, pady=(0, 4))
        if r.get("status") == "open":
            row = ctk.CTkFrame(card, fg_color="transparent")
            row.pack(fill="x", padx=10, pady=(0, 6))
            ctk.CTkButton(
                row, text=T("owner.chat.resolve"), width=90, height=24,
                corner_radius=5, fg_color=ACCENT,
                hover_color=ACCENT_HOVER, text_color=TEXT_COLOR,
                font=("Segoe UI", 9),
                command=lambda rid=r["id"]: _resolve(controller, rid,
                                                      "resolved")
            ).pack(side="left", padx=(0, 6))
            ctk.CTkButton(
                row, text=T("owner.chat.dismiss"), width=90, height=24,
                corner_radius=5, fg_color="#3A1D22",
                hover_color="#4A2430", text_color="#FF9B9B",
                font=("Segoe UI", 9),
                command=lambda rid=r["id"]: _resolve(controller, rid,
                                                      "dismissed")
            ).pack(side="left")


def _resolve(controller, report_id: str, status: str) -> None:
    def work():
        res = admin_chat.resolve(report_id, status)
        lifecycle.post(controller.window, _done, res)

    def _done(res):
        if res.ok:
            _load(controller)
        else:
            messagebox.showerror(
                T("owner.chat.err.title"),
                f"{res.code}: {res.message}")

    threading.Thread(target=work, daemon=True).start()
