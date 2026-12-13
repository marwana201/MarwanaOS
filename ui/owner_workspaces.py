"""Owner Console — Workspaces oversight tab (Phase H).

Aggregate operational statistics, workspace metadata search and
suspend/restore. Metadata only — the admin API exposes no workspace
content. All actions are audit-logged server-side.
"""

from __future__ import annotations

import threading
from typing import Any

import customtkinter as ctk
from tkinter import messagebox, simpledialog

from core.connected import admin_auth
from core.connected.admin_workspaces import admin_workspaces
from core.i18n import tr
from ui import lifecycle
from ui.design import DANGER, MUTED, PANEL_ACTIVE, TEXT, WARNING

BG = "#0B131E"
CARD_BG = "#111E2E"
BORDER_COLOR = "#1B2E46"
TEXT_COLOR = TEXT
MUTED_COLOR = MUTED
WARN_COLOR = WARNING
ACCENT = PANEL_ACTIVE
ACCENT_HOVER = "#234668"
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

    state = getattr(controller, "_ws_state", None)
    if state is None:
        state = {"overview": None, "items": [], "total": 0,
                 "error": None, "loading": True, "q": "",
                 "status": "", "page": 1}
        controller._ws_state = state
        _load(controller)

    header = ctk.CTkFrame(frame, fg_color="transparent")
    header.pack(fill="x", pady=(0, 12))
    ctk.CTkLabel(header, text=T("owner.ws.title"),
                 font=("Segoe UI", 16, "bold"),
                 text_color=TEXT_COLOR).pack(side="left")
    ctk.CTkButton(
        header, text=T("owner.ws.refresh"), width=90, height=30,
        corner_radius=6, fg_color=ACCENT, hover_color=ACCENT_HOVER,
        text_color=TEXT_COLOR, font=("Segoe UI", 10),
        command=lambda: controller._render_current_tab()
    ).pack(side="right")

    if state["loading"]:
        ctk.CTkLabel(frame, text=T("owner.ws.loading"),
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
        (T("owner.ws.total"), ov.get("workspaces_total")),
        (T("owner.ws.active"), ov.get("workspaces_active")),
        (T("owner.ws.archived"), ov.get("workspaces_archived")),
        (T("owner.ws.suspended"), ov.get("workspaces_suspended")),
        (T("owner.ws.memberships"), ov.get("memberships_active")),
        (T("owner.ws.projects"), ov.get("projects_total")),
        (T("owner.ws.resources"), ov.get("resources_total")),
        (T("owner.ws.invites"), ov.get("pending_invitations")),
    ]
    for i, (label, value) in enumerate(items):
        card = ctk.CTkFrame(cards, fg_color=CARD_BG, corner_radius=10,
                            border_width=1, border_color=BORDER_COLOR,
                            height=72)
        card.grid(row=i // 4, column=i % 4, padx=4, sticky="nsew")
        cards.columnconfigure(i % 4, weight=1)
        ctk.CTkLabel(card, text=str(value if value is not None else "—"),
                     font=("Segoe UI", 18, "bold"),
                     text_color=TEXT_COLOR).pack(pady=(10, 0))
        ctk.CTkLabel(card, text=label, font=("Segoe UI", 9),
                     text_color=MUTED_COLOR).pack(pady=(0, 8))

    filt = ctk.CTkFrame(frame, fg_color="transparent")
    filt.pack(fill="x", pady=(0, 8))
    ctk.CTkLabel(filt, text=T("owner.ws.search"),
                 font=("Segoe UI", 9, "bold"),
                 text_color=MUTED_COLOR).pack(side="left", padx=(0, 4))
    search = ctk.CTkEntry(filt, width=200, fg_color=CARD_BG,
                          border_color=BORDER_COLOR,
                          text_color=TEXT_COLOR, font=("Segoe UI", 10))
    search.insert(0, state["q"])
    search.pack(side="left", padx=(0, 10))
    from core import text_limits
    text_limits.guard_paste(search, "search")

    ctk.CTkLabel(filt, text=T("owner.ws.status"),
                 font=("Segoe UI", 9, "bold"),
                 text_color=MUTED_COLOR).pack(side="left", padx=(0, 4))
    status_var = ctk.StringVar(value=state["status"] or "")
    ctk.CTkOptionMenu(
        filt, values=["", "active", "archived", "suspended",
                      "deleted"], width=110,
        variable=status_var, fg_color=ACCENT,
        button_color=ACCENT_HOVER, text_color=TEXT_COLOR,
        font=("Segoe UI", 10),
        command=lambda v: _apply_filter(controller, search.get(), v)
    ).pack(side="left", padx=(0, 10))
    ctk.CTkButton(
        filt, text=T("owner.ws.search"), width=80, height=28,
        corner_radius=6, fg_color=ACCENT, hover_color=ACCENT_HOVER,
        text_color=TEXT_COLOR, font=("Segoe UI", 10),
        command=lambda: _apply_filter(controller, search.get(),
                                      status_var.get())
    ).pack(side="left")

    list_frame = ctk.CTkFrame(frame, fg_color=CARD_BG, corner_radius=10,
                              border_width=1, border_color=BORDER_COLOR)
    list_frame.pack(fill="both", expand=True)
    scroll = ctk.CTkScrollableFrame(list_frame, fg_color="transparent")
    scroll.pack(fill="both", expand=True, padx=8, pady=8)
    _fill_list(controller, scroll)

    ctk.CTkLabel(frame, text=T("owner.ws.privacy"),
                 font=("Segoe UI", 10), text_color=WARN_COLOR,
                 wraplength=900, justify="left").pack(anchor="w",
                                                       pady=(8, 0))


def _apply_filter(controller, q: str, status: str) -> None:
    state = controller._ws_state
    state["q"] = q
    state["status"] = status
    state["page"] = 1
    state["loading"] = True
    controller._render_current_tab()


def _load(controller) -> None:
    state = controller._ws_state

    def work():
        ov = admin_workspaces.overview()
        lst = admin_workspaces.list(q=state["q"] or None,
                                    status=state["status"] or None,
                                    page=state["page"])
        lifecycle.post(controller.window, _done, ov, lst)

    def _done(ov, lst):
        state["loading"] = False
        if ov.ok:
            state["overview"] = ov.data
        else:
            state["error"] = f"{ov.code}: {ov.message}"
        if lst.ok:
            state["items"] = (lst.data or {}).get("items", [])
            state["total"] = (lst.data or {}).get("total", 0)
        else:
            state["items"] = []
        try:
            controller._render_current_tab()
        except Exception:
            pass

    threading.Thread(target=work, daemon=True).start()


def _fill_list(controller, scroll) -> None:
    state = controller._ws_state
    for child in scroll.winfo_children():
        child.destroy()
    if not state["items"]:
        ctk.CTkLabel(scroll, text=T("owner.ws.none"),
                     font=("Segoe UI", 11),
                     text_color=MUTED_COLOR).pack(anchor="w")
        return
    for w in state["items"]:
        card = ctk.CTkFrame(scroll, fg_color="#0D1724",
                            corner_radius=6, border_width=1,
                            border_color=BORDER_COLOR)
        card.pack(fill="x", pady=3)
        owner = (w.get("owner") or {})
        ctk.CTkLabel(
            card,
            text=f"{w.get('name')} · {w.get('slug')} · "
                 f"{w.get('status')} · {T('owner.ws.memberships')}: "
                 f"{w.get('member_count')} · "
                 f"{T('owner.ws.projects')}: {w.get('project_count')}",
            font=("Segoe UI", 10, "bold"), text_color=TEXT_COLOR,
            anchor="w").pack(fill="x", padx=10, pady=(6, 0))
        ctk.CTkLabel(
            card,
            text=f"owner: "
                 f"{owner.get('display_name') or owner.get('username')}"
                 f" · {(w.get('created_at') or '')[:10]}",
            font=("Segoe UI", 9), text_color=MUTED_COLOR, anchor="w",
        ).pack(fill="x", padx=10, pady=(0, 4))
        if w.get("status") in ("active", "archived"):
            row = ctk.CTkFrame(card, fg_color="transparent")
            row.pack(fill="x", padx=10, pady=(0, 6))
            if w.get("status") == "active":
                ctk.CTkButton(
                    row, text=T("owner.ws.suspend"), width=90,
                    height=24, corner_radius=5, fg_color="#3A1D22",
                    hover_color="#4A2430", text_color="#FF9B9B",
                    font=("Segoe UI", 9),
                    command=lambda wid=w["id"]:
                    _suspend(controller, wid)).pack(side="left",
                                                     padx=(0, 6))
            elif w.get("status") == "suspended":
                pass
            if w.get("status") == "suspended":
                ctk.CTkButton(
                    row, text=T("owner.ws.restore"), width=90,
                    height=24, corner_radius=5, fg_color=ACCENT,
                    hover_color=ACCENT_HOVER, text_color=TEXT_COLOR,
                    font=("Segoe UI", 9),
                    command=lambda wid=w["id"]:
                    _restore(controller, wid)).pack(side="left")


def _suspend(controller, workspace_id: str) -> None:
    reason = simpledialog.askstring(
        T("owner.ws.suspend"), T("owner.ws.reason"),
        parent=controller.window) or ""
    from core import text_limits
    checked = text_limits.validate_text(reason.strip(), "admin_reason")
    if not checked.ok:
        messagebox.showerror(T("owner.ws.suspend"), checked.message)
        return
    if not messagebox.askyesno(T("owner.ws.suspend"),
                               f"{workspace_id}\n{reason}"):
        return

    def work():
        res = admin_workspaces.suspend(workspace_id, reason)
        lifecycle.post(controller.window, _done, res)

    def _done(res):
        if res.ok:
            _load(controller)
        else:
            messagebox.showerror(T("owner.ws.err.title"),
                                 f"{res.code}: {res.message}")

    threading.Thread(target=work, daemon=True).start()


def _restore(controller, workspace_id: str) -> None:
    def work():
        res = admin_workspaces.restore(workspace_id)
        lifecycle.post(controller.window, _done, res)

    def _done(res):
        if res.ok:
            _load(controller)
        else:
            messagebox.showerror(T("owner.ws.err.title"),
                                 f"{res.code}: {res.message}")

    threading.Thread(target=work, daemon=True).start()
