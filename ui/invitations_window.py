"""Invitation Center window (Phase F).

Tabs: Received (accept/decline), Sent (status + revoke), Create
(platform or document-share invitations). All backend calls run on
worker threads via ``core.connected.invitations``; results return via
``window.after(0, ...)``. Invitation tokens are shown exactly once in a
dialog after creation and never persisted.
"""

from __future__ import annotations

import threading
from datetime import datetime, timezone
from typing import Any

import customtkinter as ctk
from tkinter import messagebox

from core.connected.invitations import invitation_center
from core.connected.share import share_service
from core.i18n import tr
from core.logger import get_logger
from core.window_manager import clear_window_content, register_window
from ui.design import DANGER, MUTED, PANEL_ACTIVE, SUCCESS, TEXT, WARNING

logger = get_logger("InvitationsWindow")

def _post(window, fn, *args) -> None:
    """Marshal a callback onto the Tk thread; no-op if the window is
    already destroyed (worker threads can outlive their window)."""
    try:
        window.after(0, fn, *args)
    except Exception:
        pass


BG = "#0B131E"
CARD_BG = "#111E2E"
BORDER_COLOR = "#1B2E46"
TEXT_COLOR = TEXT
MUTED_COLOR = MUTED
OK_COLOR = SUCCESS
WARN_COLOR = WARNING
BAD_COLOR = DANGER
ACCENT = PANEL_ACTIVE
ACCENT_HOVER = "#234668"


def T(key: str, **values: Any) -> str:
    return tr(key, **values)


def _fmt_dt(iso: str | None) -> str:
    if not iso:
        return ""
    try:
        dt = datetime.fromisoformat(str(iso).replace("Z", "+00:00"))
        return dt.strftime("%Y-%m-%d %H:%M UTC")
    except Exception:
        return str(iso)


def open_invitations_window(app: Any) -> ctk.CTkToplevel:
    from ui.beta_gate import ensure_beta_ack
    if not ensure_beta_ack("invitations", parent=app):
        return None
    window = ctk.CTkToplevel(app)
    window.title(T("inv.window.title"))
    window.geometry("860x620")
    window.minsize(700, 480)
    window.configure(fg_color=BG)
    register_window(window, "INVITATIONS")
    _Controller(window, app=app)
    return window


class _Controller:
    def __init__(self, window: ctk.CTkToplevel,
                 app: Any = None) -> None:
        self.window = window
        self.app = app
        self.received: list[dict[str, Any]] = []
        self.sent: list[dict[str, Any]] = []
        self.my_docs: list[dict[str, Any]] = []
        self._closed = False
        window.bind("<Destroy>", self._on_widget_destroy)
        self._render()
        from ui import auth_gate
        auth_gate.watch_auth(self.window, lambda _s: self._render())

    # ------------------------------------------------------------ render
    def _render(self) -> None:
        clear_window_content(self.window)
        root = ctk.CTkFrame(self.window, fg_color="transparent")
        root.pack(fill="both", expand=True, padx=16, pady=16)

        header = ctk.CTkFrame(root, fg_color="transparent")
        header.pack(fill="x", pady=(0, 10))
        ctk.CTkLabel(header, text=T("inv.window.title"),
                     font=("Segoe UI", 18, "bold"),
                     text_color=TEXT_COLOR).pack(side="left")
        ctk.CTkButton(
            header, text=T("inv.refresh"), width=90, height=30,
            corner_radius=6, fg_color=ACCENT, hover_color=ACCENT_HOVER,
            text_color=TEXT_COLOR, font=("Segoe UI", 10),
            command=self._refresh).pack(side="right")

        tabs = ctk.CTkFrame(root, fg_color="transparent")
        tabs.pack(fill="x", pady=(0, 10))
        for label, key in ((T("inv.tab.received"), "received"),
                           (T("inv.tab.sent"), "sent"),
                           (T("inv.tab.create"), "create")):
            ctk.CTkButton(
                tabs, text=label, width=130, height=30,
                corner_radius=6, fg_color=ACCENT, hover_color=ACCENT_HOVER,
                text_color=TEXT_COLOR, font=("Segoe UI", 10),
                command=lambda k=key: self._render_tab(k)
            ).pack(side="left", padx=(0, 6))

        self.body = ctk.CTkFrame(root, fg_color=CARD_BG, corner_radius=10,
                                 border_width=1, border_color=BORDER_COLOR)
        self.body.pack(fill="both", expand=True)

        if not invitation_center.is_available():
            wrap = ctk.CTkFrame(self.body, fg_color="transparent")
            wrap.pack(expand=True)
            from ui import auth_gate
            app = self.app or self.window.master
            auth_gate.login_card(
                wrap, app,
                body_key="inv.signed_out",
                return_app="Invitations").pack()
            return
        self._render_tab("received")

    def _on_widget_destroy(self, event) -> None:
        # Programmatic destroy() bypasses WM_DELETE_WINDOW; Tk `after`
        # callbacks are interpreter-level and still fire — mark closed
        # so queued workers can't touch dead widgets.
        if getattr(event, "widget", None) is self.window:
            self._closed = True

    # ------------------------------------------------------------- data
    def _bg(self, fn, done):
        def work():
            res = fn()
            _post(self.window, self._deliver, done, res)
        threading.Thread(target=work, daemon=True).start()

    def _deliver(self, done, res) -> None:
        if not self._closed:
            done(res)

    def _refresh(self) -> None:
        self._render_tab("received")

    def _render_tab(self, which: str) -> None:
        for child in self.body.winfo_children():
            child.destroy()
        if which == "received":
            self._render_received()
        elif which == "sent":
            self._render_sent()
        else:
            self._render_create()

    def _list_scroll(self):
        scroll = ctk.CTkScrollableFrame(self.body, fg_color="transparent")
        scroll.pack(fill="both", expand=True, padx=10, pady=10)
        return scroll

    # ---------------------------------------------------------- received
    def _render_received(self) -> None:
        scroll = self._list_scroll()
        ctk.CTkLabel(scroll, text=T("inv.received_hint"),
                     font=("Segoe UI", 10),
                     text_color=MUTED_COLOR).pack(anchor="w", pady=(0, 8))
        self.rec_scroll = scroll
        self._load_received()

    def _load_received(self) -> None:
        def done(res):
            if res.ok:
                data = res.data or {}
                self.received = data.get("items", []) \
                    if isinstance(data, dict) else (data or [])
                self._fill_received()
            else:
                self._fill_received_error(res)
        self._bg(lambda: invitation_center.received(
            include_closed=True), done)

    def _fill_received_error(self, res) -> None:
        for child in self.rec_scroll.winfo_children():
            if child is not self.rec_scroll:
                pass
        ctk.CTkLabel(self.rec_scroll,
                     text=f"{res.code}: {res.message}",
                     font=("Segoe UI", 11),
                     text_color=BAD_COLOR).pack(anchor="w")

    def _fill_received(self) -> None:
        # clear old cards but keep the hint label (first child)
        children = self.rec_scroll.winfo_children()
        for child in children[1:]:
            child.destroy()
        if not self.received:
            ctk.CTkLabel(self.rec_scroll, text=T("inv.none_received"),
                         font=("Segoe UI", 11),
                         text_color=MUTED_COLOR).pack(anchor="w")
            return
        for inv in self.received:
            self._inv_card(self.rec_scroll, inv, incoming=True)

    def _inv_card(self, parent, inv: dict[str, Any],
                  incoming: bool) -> None:
        card = ctk.CTkFrame(parent, fg_color="#0D1724", corner_radius=8,
                            border_width=1, border_color=BORDER_COLOR)
        card.pack(fill="x", pady=4)
        status = inv.get("status", "")
        badge_color = {"pending": WARN_COLOR, "accepted": OK_COLOR,
                       "declined": MUTED_COLOR, "expired": MUTED_COLOR,
                       "revoked": BAD_COLOR,
                       "cancelled": MUTED_COLOR}.get(status, MUTED_COLOR)
        kind = T("inv.type.platform") if inv.get("invitation_type") \
            == "platform" else T("inv.type.document")
        target = inv.get("target_name") or ""
        perm = inv.get("permission") or ""
        title = (f"{inv.get('inviter_name', '—')} → "
                 f"{inv.get('recipient_masked', '')}")
        ctk.CTkLabel(card, text=title,
                     font=("Segoe UI", 11, "bold"),
                     text_color=TEXT_COLOR, anchor="w").pack(
                         fill="x", padx=10, pady=(8, 0))
        detail = (f"{kind} · {perm} {target} · "
                  f"{T('inv.status.' + status)} · "
                  f"{T('inv.expires')}: {_fmt_dt(inv.get('expires_at'))}")
        ctk.CTkLabel(card, text=detail,
                     font=("Segoe UI", 10), text_color=MUTED_COLOR,
                     anchor="w", wraplength=560, justify="left").pack(
                         fill="x", padx=10, pady=(0, 6))
        row = ctk.CTkFrame(card, fg_color="transparent")
        row.pack(fill="x", padx=10, pady=(0, 8))
        ctk.CTkLabel(row, text="", font=("Segoe UI", 9),
                     text_color=badge_color).pack(side="left")
        if incoming and status == "pending" and inv.get("is_recipient"):
            ctk.CTkButton(
                row, text=T("inv.accept"), width=80, height=26,
                corner_radius=6, fg_color="#1E3A2A",
                hover_color="#24503A", text_color=OK_COLOR,
                font=("Segoe UI", 10),
                command=lambda i=inv: self._act(i, "accept")).pack(
                    side="right", padx=(4, 0))
            ctk.CTkButton(
                row, text=T("inv.decline"), width=80, height=26,
                corner_radius=6, fg_color="#3A1D22",
                hover_color="#4A2430", text_color="#FF9B9B",
                font=("Segoe UI", 10),
                command=lambda i=inv: self._act(i, "decline")).pack(
                    side="right")
        if (not incoming) and status == "pending" \
                and inv.get("is_inviter"):
            ctk.CTkButton(
                row, text=T("inv.revoke"), width=80, height=26,
                corner_radius=6, fg_color="#3A1D22",
                hover_color="#4A2430", text_color="#FF9B9B",
                font=("Segoe UI", 10),
                command=lambda i=inv: self._act(i, "revoke")).pack(
                    side="right")

    # -------------------------------------------------------------- sent
    def _render_sent(self) -> None:
        scroll = self._list_scroll()
        self.sent_scroll = scroll
        self._load_sent()

    def _load_sent(self) -> None:
        def done(res):
            if res.ok:
                data = res.data or {}
                self.sent = data.get("items", []) \
                    if isinstance(data, dict) else (data or [])
                self._fill_sent()
            else:
                ctk.CTkLabel(self.sent_scroll,
                             text=f"{res.code}: {res.message}",
                             font=("Segoe UI", 11),
                             text_color=BAD_COLOR).pack(anchor="w")
        self._bg(lambda: invitation_center.sent(), done)

    def _fill_sent(self) -> None:
        for child in self.sent_scroll.winfo_children():
            child.destroy()
        if not self.sent:
            ctk.CTkLabel(self.sent_scroll, text=T("inv.none_sent"),
                         font=("Segoe UI", 11),
                         text_color=MUTED_COLOR).pack(anchor="w")
            return
        for inv in self.sent:
            self._inv_card(self.sent_scroll, inv, incoming=False)

    # ------------------------------------------------------------- create
    def _render_create(self) -> None:
        scroll = ctk.CTkScrollableFrame(self.body, fg_color="transparent")
        scroll.pack(fill="both", expand=True, padx=12, pady=12)

        ctk.CTkLabel(scroll, text=T("inv.create.title"),
                     font=("Segoe UI", 13, "bold"),
                     text_color=TEXT_COLOR, anchor="w").pack(fill="x")
        ctk.CTkLabel(scroll, text=T("inv.create.subtitle"),
                     font=("Segoe UI", 10), text_color=MUTED_COLOR,
                     anchor="w", wraplength=560, justify="left").pack(
                         fill="x", pady=(2, 10))

        form = ctk.CTkFrame(scroll, fg_color="transparent")
        form.pack(fill="x")

        ctk.CTkLabel(form, text=T("inv.f.type"),
                     font=("Segoe UI", 10, "bold"),
                     text_color=MUTED_COLOR, anchor="w").pack(fill="x")
        self.inv_type = ctk.CTkOptionMenu(
            form, values=["platform", "document_share"], width=200,
            fg_color=ACCENT, button_color=ACCENT_HOVER,
            text_color=TEXT_COLOR,
            command=lambda *_: self._toggle_doc_fields())
        self.inv_type.set("platform")
        self.inv_type.pack(anchor="w", pady=(2, 8))

        ctk.CTkLabel(form, text=T("inv.f.email"),
                     font=("Segoe UI", 10, "bold"),
                     text_color=MUTED_COLOR, anchor="w").pack(fill="x")
        self.email_var = ctk.StringVar()
        self.email_entry = ctk.CTkEntry(form, textvariable=self.email_var, width=340,
                     fg_color="#0D1724", border_color=BORDER_COLOR,
                     text_color=TEXT_COLOR)
        self.email_entry.pack(anchor="w", pady=(2, 8))
        from core import text_limits
        text_limits.guard_paste(self.email_entry, "email")

        ctk.CTkLabel(form, text=T("inv.f.account"),
                     font=("Segoe UI", 10, "bold"),
                     text_color=MUTED_COLOR, anchor="w").pack(fill="x")
        self.account_var = ctk.StringVar()
        self.account_entry = ctk.CTkEntry(form, textvariable=self.account_var, width=340,
                     fg_color="#0D1724", border_color=BORDER_COLOR,
                     text_color=TEXT_COLOR)
        self.account_entry.pack(anchor="w", pady=(2, 4))
        text_limits.guard_paste(self.account_entry, "username")
        ctk.CTkLabel(form, text=T("inv.f.account_hint"),
                     font=("Segoe UI", 9), text_color=MUTED_COLOR,
                     anchor="w", wraplength=560, justify="left").pack(
                         fill="x", pady=(0, 8))

        # document-share-only fields
        self.doc_frame = ctk.CTkFrame(form, fg_color="transparent")
        self.doc_frame.pack(fill="x")

        ctk.CTkLabel(self.doc_frame, text=T("inv.f.document"),
                     font=("Segoe UI", 10, "bold"),
                     text_color=MUTED_COLOR, anchor="w").pack(fill="x")
        self.doc_menu = ctk.CTkOptionMenu(
            self.doc_frame, values=["—"], width=340,
            fg_color=ACCENT, button_color=ACCENT_HOVER,
            text_color=TEXT_COLOR)
        self.doc_menu.pack(anchor="w", pady=(2, 8))
        self._doc_ids: dict[str, str] = {}

        row = ctk.CTkFrame(self.doc_frame, fg_color="transparent")
        row.pack(fill="x", pady=(0, 8))
        ctk.CTkLabel(row, text=T("inv.f.permission"),
                     font=("Segoe UI", 10, "bold"),
                     text_color=MUTED_COLOR).pack(side="left",
                                                  padx=(0, 8))
        self.perm_menu = ctk.CTkOptionMenu(
            row, values=["viewer", "editor"], width=110,
            fg_color=ACCENT, button_color=ACCENT_HOVER,
            text_color=TEXT_COLOR)
        self.perm_menu.set("viewer")
        self.perm_menu.pack(side="left", padx=(0, 16))
        ctk.CTkLabel(row, text=T("inv.f.expiry"),
                     font=("Segoe UI", 10, "bold"),
                     text_color=MUTED_COLOR).pack(side="left",
                                                  padx=(0, 8))
        self.expiry_var = ctk.StringVar()
        self.expiry_entry = ctk.CTkEntry(row, textvariable=self.expiry_var, width=180,
                     placeholder_text="YYYY-MM-DD",
                     fg_color="#0D1724", border_color=BORDER_COLOR,
                     text_color=TEXT_COLOR)
        self.expiry_entry.pack(side="left")
        text_limits.guard_paste(self.expiry_entry, "title")

        ctk.CTkButton(
            form, text=T("inv.create.submit"), width=160, height=32,
            corner_radius=6, fg_color=ACCENT, hover_color=ACCENT_HOVER,
            text_color=TEXT_COLOR, font=("Segoe UI", 11),
            command=self._submit_create).pack(anchor="w", pady=(10, 0))
        self._toggle_doc_fields()
        self._load_my_docs()

    def _toggle_doc_fields(self) -> None:
        if self.inv_type.get() == "document_share":
            self.doc_frame.pack(fill="x")
        else:
            self.doc_frame.pack_forget()

    def _load_my_docs(self) -> None:
        def done(res):
            if res.ok:
                docs = res.data or []
                self.my_docs = [d for d in docs
                                if d.get("status") == "active"]
                names = [d.get("display_name") or d.get("filename")
                         or d.get("id", "")[:8] for d in self.my_docs] or ["—"]
                self.doc_menu.configure(values=names)
                self.doc_menu.set(names[0])
                self._doc_ids = {
                    (d.get("display_name") or d.get("filename")
                     or d.get("id", "")[:8]): d.get("id")
                    for d in self.my_docs}
        self._bg(lambda: share_service.documents(), done)

    def _submit_create(self) -> None:
        email = self.email_var.get().strip()
        if not email or "@" not in email:
            messagebox.showerror(T("inv.err.title"),
                                 T("inv.err.email"))
            return
        account = self.account_var.get().strip() or None
        itype = self.inv_type.get()
        kwargs: dict[str, Any] = {
            "invitation_type": itype,
            "recipient_email": email,
            "recipient": account,
        }
        if itype == "document_share":
            doc_id = self._doc_ids.get(self.doc_menu.get())
            if not doc_id:
                messagebox.showerror(T("inv.err.title"),
                                     T("inv.err.document"))
                return
            kwargs.update({
                "target_type": "document", "target_id": doc_id,
                "permission": self.perm_menu.get()})
        expiry = self.expiry_var.get().strip()
        if expiry:
            try:
                datetime.fromisoformat(expiry)
                kwargs["expires_at"] = expiry
            except ValueError:
                messagebox.showerror(T("inv.err.title"),
                                     T("inv.err.expiry"))
                return
        self._toast(T("inv.creating"))
        def done(res):
            if res.ok:
                data = res.data or {}
                url = data.get("url", "")
                try:
                    self.window.clipboard_clear()
                    self.window.clipboard_append(url)
                except Exception:
                    pass
                messagebox.showinfo(
                    T("inv.created.title"),
                    T("inv.created.msg", url=url))
                self._render_tab("sent")
            else:
                messagebox.showerror(
                    T("inv.err.title"),
                    f"{res.code}: {res.message}")
        self._bg(lambda: invitation_center.create(**kwargs), done)

    # ------------------------------------------------------------- acts
    def _act(self, inv: dict[str, Any], action: str) -> None:
        inv_id = inv["id"]
        if action == "accept":
            if not messagebox.askyesno(
                    T("inv.accept.title"), T("inv.accept.msg")):
                return
        elif action == "decline":
            if not messagebox.askyesno(
                    T("inv.decline.title"), T("inv.decline.msg")):
                return
        elif action == "revoke":
            if not messagebox.askyesno(
                    T("inv.revoke.title"), T("inv.revoke.msg")):
                return
        fn = {"accept": invitation_center.accept,
              "decline": invitation_center.decline,
              "revoke": invitation_center.revoke}[action]
        def done(res):
            if res.ok:
                self._toast(T("inv.done." + action))
                self._render_tab(
                    "received" if action in ("accept", "decline")
                    else "sent")
            else:
                messagebox.showerror(
                    T("inv.err.title"),
                    f"{res.code}: {res.message}")
        self._bg(lambda: fn(inv_id), done)

    # ------------------------------------------------------------ misc
    def _toast(self, msg: str) -> None:
        logger.info("invitations: %s", msg)
        try:
            messagebox.showinfo("MarwanaOS Invitations", msg)
        except Exception:
            pass


__all__ = ["open_invitations_window"]
