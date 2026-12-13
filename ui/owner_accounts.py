"""Owner Console — Account Management tab (Phase C).

Renders into ``controller.content_area``. All backend calls go through
``core.connected.admin_accounts`` on worker threads; results are marshalled
back with ``window.after(0, ...)``. Admin identity is separate from the
local Owner session and from normal online accounts.
"""

from __future__ import annotations

import threading
from datetime import datetime
from typing import Any

import customtkinter as ctk

from core.connected.admin_accounts import admin_accounts
from core.connected.admin_auth import admin_auth
from core.connected.errors import ConnectedError
from core.i18n import tr
from core.logger import get_logger
from ui import lifecycle
from ui.design import DANGER, DANGER_SOFT, MUTED, PANEL_ACTIVE, SUCCESS, TEXT, WARNING
from ui.dialogs import open_dialog

logger = get_logger("OwnerAccounts")

# Palette mirrors ui/owner_console.py
SIDEBAR_BG = "#0B131E"
CARD_BG = "#111E2E"
BORDER_COLOR = "#1B2E46"
TEXT_COLOR = TEXT
MUTED_COLOR = MUTED
OK_COLOR = SUCCESS
WARN_COLOR = WARNING
BAD_COLOR = DANGER

_PAGE_SIZE = 50

_STATUS_COLORS = {
    "active": OK_COLOR,
    "suspended": WARN_COLOR,
    "pending_deletion": WARN_COLOR,
    "pending_verification": MUTED_COLOR,
    "deleted": BAD_COLOR,
}

_STATUS_KEYS = [
    ("", "owner.acct.filter.all"),
    ("active", "owner.acct.status.active"),
    ("suspended", "owner.acct.status.suspended"),
    ("pending_deletion", "owner.acct.status.pending_deletion"),
    ("pending_verification", "owner.acct.status.pending_verification"),
    ("deleted", "owner.acct.status.deleted"),
]

_VERIFIED_KEYS = [
    ("", "owner.acct.filter.all"),
    ("yes", "owner.acct.filter.verified"),
    ("no", "owner.acct.filter.unverified"),
]

_SORT_KEYS = [
    ("created_at", "owner.acct.sort.created"),
    ("last_login_at", "owner.acct.sort.last_login"),
    ("email", "owner.acct.sort.email"),
    ("display_name", "owner.acct.sort.name"),
    ("status", "owner.acct.sort.status"),
]


def T(key: str, **values: Any) -> str:
    return tr(key, **values)


_KNOWN_STATUSES = {k for k, _ in _STATUS_KEYS if k}


def _status_label(status: str) -> str:
    if status in _KNOWN_STATUSES:
        return T(f"owner.acct.status.{status}")
    return status or "?"


def _fmt_ts(value: Any) -> str:
    if not value:
        return "—"
    try:
        dt = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
        return dt.strftime("%Y-%m-%d %H:%M")
    except (ValueError, TypeError):
        return str(value)[:16]


def _state(controller) -> dict[str, Any]:
    """Per-console mutable state for this tab (survives re-renders)."""
    state = getattr(controller, "_acct_state", None)
    if state is None:
        state = {
            "q": "", "status": "", "verified": "",
            "sort": "created_at", "order": "desc",
            "offset": 0, "total": 0, "items": [],
            "detail": None, "detail_id": None,
            "stats": None, "loading": False, "error": "",
            "search_job": None,
        }
        controller._acct_state = state
    return state


# ================================================================
# ENTRY POINT
# ================================================================

def render(controller) -> None:
    """Render the Accounts tab into the console content area."""
    state = _state(controller)
    frame = ctk.CTkFrame(controller.content_area, fg_color="transparent")
    frame.pack(fill="both", expand=True, padx=24, pady=20)

    if not admin_auth.is_signed_in():
        _render_admin_login(controller, frame)
        return

    _render_admin_bar(controller, frame)
    if state["detail_id"]:
        _render_detail(controller, frame)
    else:
        _render_overview(controller, frame)


# ================================================================
# ADMIN SIGN-IN (separate from local Owner auth)
# ================================================================

def _render_admin_login(controller, frame) -> None:
    card = ctk.CTkFrame(frame, fg_color=CARD_BG, corner_radius=10, width=440,
                        border_width=1, border_color=BORDER_COLOR)
    card.place(relx=0.5, rely=0.4, anchor="center")

    ctk.CTkLabel(card, text=T("owner.acct.login.title"),
                 font=("Segoe UI", 15, "bold"),
                 text_color=TEXT_COLOR).pack(pady=(24, 4), padx=30)
    ctk.CTkLabel(card, text=T("owner.acct.login.subtitle"),
                 font=("Segoe UI", 10), text_color=MUTED_COLOR,
                 wraplength=380, justify="center").pack(pady=(0, 16), padx=30)

    email_var = ctk.StringVar()
    pass_var = ctk.StringVar()
    status_lbl = ctk.CTkLabel(card, text="", font=("Segoe UI", 10),
                              text_color=MUTED_COLOR, wraplength=380,
                              justify="center")
    status_lbl.pack(pady=(0, 10), padx=30)

    from core import text_limits
    from ui.password_field import password_entry
    for label_key, var, placeholder, show, kind in (
            ("owner.acct.login.email", email_var,
             T("owner.acct.login.email_ph"), None, "email"),
            ("owner.acct.login.password", pass_var,
             T("owner.acct.login.pass_ph"), "•", "admin_password")):
        ctk.CTkLabel(card, text=T(label_key), font=("Consolas", 9, "bold"),
                     text_color=MUTED_COLOR, anchor="w").pack(
            fill="x", padx=30, pady=(0, 2))
        if show:
            holder = password_entry(
                card, mask=show, textvariable=var, height=34,
                placeholder_text=placeholder,
                fg_color="#0D1724", border_color=BORDER_COLOR,
                font=("Segoe UI", 11))
            holder.pack(fill="x", padx=30, pady=(0, 10))
            ent = holder.password_entry
        else:
            ent = ctk.CTkEntry(card, textvariable=var, height=34,
                               placeholder_text=placeholder, show=show,
                               fg_color="#0D1724", border_color=BORDER_COLOR,
                               font=("Segoe UI", 11))
            ent.pack(fill="x", padx=30, pady=(0, 10))
        text_limits.guard_paste(ent, kind)

    btn = ctk.CTkButton(
        card, text=T("owner.acct.login.submit"), height=36,
        corner_radius=8, fg_color=PANEL_ACTIVE, hover_color="#234668",
        text_color=TEXT_COLOR, font=("Segoe UI", 11, "bold"))
    btn.pack(pady=(4, 6), padx=30)
    help_btn = ctk.CTkButton(
        card, text=T("owner.acct.login.help"), height=30,
        corner_radius=8, fg_color="transparent", hover_color=PANEL_ACTIVE,
        text_color=MUTED_COLOR, font=("Segoe UI", 10),
        command=lambda: _show_admin_setup_guide(controller))
    help_btn.pack(pady=(0, 20), padx=30)

    def _do_login() -> None:
        email, password = email_var.get().strip(), pass_var.get()
        if not email or not password:
            status_lbl.configure(text=T("owner.acct.login.required"),
                                 text_color=WARN_COLOR)
            return
        btn.configure(state="disabled", text=T("owner.acct.login.working"))
        status_lbl.configure(text="", text_color=MUTED_COLOR)

        def _work() -> None:
            outcome = admin_auth.login(email, password)

            def _done() -> None:
                if outcome.ok:
                    controller._acct_state = None
                    controller._render_current_tab()
                else:
                    btn.configure(state="normal",
                                  text=T("owner.acct.login.submit"))
                    msg = outcome.message or outcome.code
                    if outcome.offline:
                        msg = T("owner.acct.err.offline")
                    elif outcome.code == "invalid_credentials":
                        msg = T("owner.acct.login.err.invalid")
                    elif outcome.code == "account_suspended":
                        msg = T("owner.acct.login.err.suspended")
                    elif outcome.code == "rate_limited":
                        msg = T("owner.acct.login.err.rate_limited")
                    status_lbl.configure(text=msg, text_color=BAD_COLOR)
            lifecycle.post(controller.window, _done)
        threading.Thread(target=_work, daemon=True).start()

    btn.configure(command=_do_login)
    card.bind("<Return>", lambda _e: _do_login())


def _show_admin_setup_guide(controller) -> None:
    """Help dialog: how to provision the first online administrator.

    Mirrors backend/scripts/provision_admin.py — the ONLY supported
    way to create an administrator (no registration endpoint exists).
    """
    guide = open_dialog(controller.window, title=T("owner.acct.guide.title"),
                        geometry="560x480", modal=False, escape_closes=True,
                        resizable=True)
    guide.configure(fg_color=SIDEBAR_BG)

    body = ctk.CTkScrollableFrame(guide, fg_color="transparent")
    body.pack(fill="both", expand=True, padx=20, pady=18)

    ctk.CTkLabel(body, text=T("owner.acct.guide.title"),
                 font=("Segoe UI", 15, "bold"),
                 text_color=TEXT_COLOR).pack(anchor="w", pady=(0, 8))
    ctk.CTkLabel(body, text=T("owner.acct.guide.body"),
                 font=("Segoe UI", 10), text_color=MUTED_COLOR,
                 wraplength=500, justify="left").pack(anchor="w", pady=(0, 12))

    cmd = '..\\.venv\\Scripts\\python.exe scripts\\provision_admin.py --email admin@jouw.nl'
    ctk.CTkLabel(body, text=T("owner.acct.guide.steps", cmd=cmd),
                 font=("Consolas", 10), text_color=TEXT_COLOR,
                 wraplength=500, justify="left").pack(anchor="w", pady=(0, 12))
    ctk.CTkLabel(body, text=T("owner.acct.guide.note"),
                 font=("Segoe UI", 10), text_color=MUTED_COLOR,
                 wraplength=500, justify="left").pack(anchor="w", pady=(0, 14))

    ctk.CTkButton(body, text=T("owner.acct.guide.close"), height=32,
                  fg_color=PANEL_ACTIVE, hover_color="#234668",
                  text_color=TEXT_COLOR,
                  command=guide.destroy).pack(anchor="e")


# ================================================================
# ADMIN BAR + OVERVIEW (list)
# ================================================================

def _render_admin_bar(controller, frame) -> None:
    bar = ctk.CTkFrame(frame, fg_color="transparent")
    bar.pack(fill="x", pady=(0, 8))
    session = admin_auth.current_session()
    admin_info = session.admin or {}
    who = admin_info.get("display_name") or admin_info.get("email") or ""
    ctk.CTkLabel(
        bar, text=T("owner.acct.signed_in_as", who=who),
        font=("Segoe UI", 11), text_color=MUTED_COLOR,
        anchor="w").pack(side="left")
    ctk.CTkButton(
        bar, text=T("owner.acct.sign_out"), width=90, height=26,
        corner_radius=6, fg_color=DANGER_SOFT, hover_color="#3D242C",
        text_color=BAD_COLOR, font=("Consolas", 9, "bold"),
        command=lambda: _admin_logout(controller),
    ).pack(side="right")


def _admin_logout(controller) -> None:
    def _work() -> None:
        try:
            admin_auth.logout()
        except Exception:
            pass

        def _done() -> None:
            controller._acct_state = None
            controller._render_current_tab()
        lifecycle.post(controller.window, _done)
    threading.Thread(target=_work, daemon=True).start()


def _render_overview(controller, frame) -> None:
    state = _state(controller)
    header = ctk.CTkFrame(frame, fg_color="transparent")
    header.pack(fill="x", pady=(0, 10))
    ctk.CTkLabel(header, text=T("owner.acct.title"),
                 font=("Segoe UI", 18, "bold"),
                 text_color=TEXT_COLOR, anchor="w").pack(side="left")

    # ---------------- stats strip ----------------
    stats_card = ctk.CTkFrame(frame, fg_color=CARD_BG, corner_radius=10,
                              border_width=1, border_color=BORDER_COLOR)
    stats_card.pack(fill="x", pady=(0, 8))
    stats_row = ctk.CTkFrame(stats_card, fg_color="transparent")
    stats_row.pack(fill="x", padx=14, pady=10)
    stats_labels: dict[str, ctk.CTkLabel] = {}
    for key, label_key in (
            ("total", "owner.acct.stat.total"),
            ("active", "owner.acct.stat.active"),
            ("suspended", "owner.acct.stat.suspended"),
            ("pending_deletion", "owner.acct.stat.pending_deletion"),
            ("recent_7d", "owner.acct.stat.recent")):
        cell = ctk.CTkFrame(stats_row, fg_color="transparent")
        cell.pack(side="left", expand=True)
        ctk.CTkLabel(cell, text=T(label_key), font=("Segoe UI", 9),
                     text_color=MUTED_COLOR).pack()
        lbl = ctk.CTkLabel(cell, text="—", font=("Consolas", 15, "bold"),
                           text_color=TEXT_COLOR)
        lbl.pack()
        stats_labels[key] = lbl
    if state["stats"]:
        for key, lbl in stats_labels.items():
            lbl.configure(text=str(state["stats"].get(key, 0)))
    else:
        _load_stats(controller, stats_labels)

    # ---------------- controls ----------------
    ctrl = ctk.CTkFrame(frame, fg_color="transparent")
    ctrl.pack(fill="x", pady=(0, 8))

    search_var = ctk.StringVar(value=state["q"])
    search_entry = ctk.CTkEntry(
        ctrl, textvariable=search_var, height=30,
        placeholder_text=T("owner.acct.search_ph"),
        fg_color=CARD_BG, border_color=BORDER_COLOR,
        font=("Segoe UI", 11))
    search_entry.pack(side="left", fill="x", expand=True, padx=(0, 8))
    from core import text_limits
    text_limits.guard_paste(search_entry, "search")

    status_labels = [T(k) for _, k in _STATUS_KEYS]
    status_var = ctk.StringVar(
        value=T(dict(_STATUS_KEYS).get(state["status"],
                                      "owner.acct.filter.all")))
    status_menu = ctk.CTkOptionMenu(
        ctrl, values=status_labels, variable=status_var, width=140, height=30,
        fg_color=CARD_BG, button_color=PANEL_ACTIVE,
        button_hover_color="#234668", text_color=TEXT_COLOR,
        font=("Segoe UI", 10))
    status_menu.pack(side="left", padx=(0, 6))

    ver_labels = [T(k) for _, k in _VERIFIED_KEYS]
    ver_var = ctk.StringVar(value=ver_labels[0])
    ver_menu = ctk.CTkOptionMenu(
        ctrl, values=ver_labels, variable=ver_var, width=120, height=30,
        fg_color=CARD_BG, button_color=PANEL_ACTIVE,
        button_hover_color="#234668", text_color=TEXT_COLOR,
        font=("Segoe UI", 10))
    ver_menu.pack(side="left", padx=(0, 6))

    sort_labels = [T(k) for _, k in _SORT_KEYS]
    sort_var = ctk.StringVar(
        value=T(dict(_SORT_KEYS).get(state["sort"],
                                     "owner.acct.sort.created")))
    sort_menu = ctk.CTkOptionMenu(
        ctrl, values=sort_labels, variable=sort_var, width=130, height=30,
        fg_color=CARD_BG, button_color=PANEL_ACTIVE,
        button_hover_color="#234668", text_color=TEXT_COLOR,
        font=("Segoe UI", 10))
    sort_menu.pack(side="left", padx=(0, 6))

    order_var = ctk.StringVar(
        value=T("owner.acct.order.desc") if state["order"] == "desc"
        else T("owner.acct.order.asc"))
    order_menu = ctk.CTkOptionMenu(
        ctrl, values=[T("owner.acct.order.desc"), T("owner.acct.order.asc")],
        variable=order_var, width=80, height=30,
        fg_color=CARD_BG, button_color=PANEL_ACTIVE,
        button_hover_color="#234668", text_color=TEXT_COLOR,
        font=("Segoe UI", 10))
    order_menu.pack(side="left", padx=(0, 8))

    ctk.CTkButton(
        ctrl, text=T("owner.common.refresh"), width=80, height=30,
        corner_radius=6, fg_color=PANEL_ACTIVE, hover_color="#234668",
        text_color=TEXT_COLOR, font=("Segoe UI", 10, "bold"),
        command=lambda: _reload_accounts(controller),
    ).pack(side="right")

    def _on_search_change(_evt=None) -> None:
        # Debounce: reload 400 ms after the user stops typing.
        if state.get("search_job"):
            try:
                controller.window.after_cancel(state["search_job"])
            except Exception:
                pass
        state["search_job"] = controller.window.after(
            400, lambda: _apply_filters(controller))

    search_entry.bind("<KeyRelease>", _on_search_change)

    def _apply_filters(_evt=None) -> None:
        state["q"] = search_var.get().strip()
        state["status"] = _STATUS_KEYS[status_labels.index(status_var.get())][0]
        ver = _VERIFIED_KEYS[ver_labels.index(ver_var.get())][0]
        state["verified"] = {"yes": True, "no": False}.get(ver)
        state["sort"] = _SORT_KEYS[sort_labels.index(sort_var.get())][0]
        state["order"] = "asc" if order_var.get() == T("owner.acct.order.asc") \
            else "desc"
        state["offset"] = 0
        _load_accounts(controller)

    for menu, var in ((status_menu, status_var), (ver_menu, ver_var),
                      (sort_menu, sort_var), (order_menu, order_var)):
        menu.configure(command=lambda *_: _apply_filters())

    # ---------------- status / error ----------------
    state["error"] = state.get("error", "")
    if state["error"]:
        err_card = ctk.CTkFrame(frame, fg_color="#1A1410", corner_radius=8,
                                border_width=1, border_color="#4A3A20")
        err_card.pack(fill="x", pady=(0, 8))
        ctk.CTkLabel(err_card, text=state["error"], font=("Segoe UI", 11),
                     text_color=WARN_COLOR, wraplength=900,
                     justify="left").pack(fill="x", padx=14, pady=8)
        state["error"] = ""

    # ---------------- list ----------------
    list_frame = ctk.CTkScrollableFrame(frame, fg_color="transparent")
    list_frame.pack(fill="both", expand=True)

    if state["loading"]:
        ctk.CTkLabel(list_frame, text=T("owner.acct.loading"),
                     text_color=MUTED_COLOR).pack(anchor="w", pady=8)
    elif not state["items"]:
        ctk.CTkLabel(list_frame, text=T("owner.acct.empty"),
                     text_color=MUTED_COLOR).pack(anchor="w", pady=8)
    else:
        _header_row(list_frame)
        for item in state["items"]:
            _account_row(controller, list_frame, item)

    # ---------------- pagination ----------------
    _pagination_bar(controller, frame, state)

    if not state["items"] and not state["loading"]:
        _load_accounts(controller)


# ================================================================
# DATA LOADING (worker threads)
# ================================================================

def _bg(controller, work, done) -> None:
    """Run `work` on a thread; call `done(result)` on the GUI thread."""
    def _runner() -> None:
        try:
            result = work()
        except Exception as err:  # never let a worker kill the UI
            logger.error("Admin request failed: %s", err)
            result = admin_accounts.AdminResult(False, "error", str(err))
        lifecycle.post(controller.window, lambda: done(result))
    threading.Thread(target=_runner, daemon=True).start()


def _load_stats(controller, labels: dict) -> None:
    state = _state(controller)

    def _work():
        return admin_accounts.stats()

    def _done(result):
        if result.ok and isinstance(result.data, dict):
            state["stats"] = result.data
            for key, lbl in labels.items():
                if lbl.winfo_exists():
                    lbl.configure(text=str(result.data.get(key, 0)))
        # silent failure — stats are best-effort
    _bg(controller, _work, _done)


def _load_accounts(controller) -> None:
    state = _state(controller)
    if state["loading"]:
        return
    state["loading"] = True
    state["error"] = ""
    controller._render_current_tab()

    def _work():
        return admin_accounts.list_accounts(
            q=state["q"] or None,
            status=state["status"] or None,
            email_verified=state["verified"],
            sort=state["sort"], order=state["order"],
            limit=_PAGE_SIZE, offset=state["offset"])

    def _done(result):
        state["loading"] = False
        if result.ok and isinstance(result.data, dict):
            state["items"] = result.data.get("items", [])
            state["total"] = int(result.data.get("total", 0))
        else:
            state["items"] = []
            state["total"] = 0
            state["error"] = _error_text(result)
            if result.code in ("no_session", "unauthorized",
                               "invalid_token", "session_revoked",
                               "session_expired", "admin_unavailable"):
                # Admin session dead — drop it and show sign-in again.
                try:
                    admin_auth._sessions.clear()
                except Exception:
                    pass
                controller._acct_state = None
                controller._render_current_tab()
                return
        controller._render_current_tab()
    _bg(controller, _work, _done)


def _reload_accounts(controller) -> None:
    state = _state(controller)
    state["offset"] = 0
    _load_accounts(controller)


def _error_text(result) -> str:
    if result.offline or result.code == "offline":
        return T("owner.acct.err.offline")
    if result.code == "no_session":
        return T("owner.acct.err.no_session")
    msg = result.message or result.code or "error"
    return T("owner.acct.err.generic", msg=msg)


# ================================================================
# TABLE
# ================================================================

def _header_row(parent) -> None:
    cols = [
        (T("owner.acct.col.name"), 1.4),
        (T("owner.acct.col.email"), 2.0),
        (T("owner.acct.col.status"), 0.9),
        (T("owner.acct.col.verified"), 0.8),
        (T("owner.acct.col.created"), 1.0),
        (T("owner.acct.col.last_login"), 1.0),
        (T("owner.acct.col.sessions"), 0.6),
        ("", 0.7),
    ]
    row = ctk.CTkFrame(parent, fg_color="transparent")
    row.pack(fill="x", pady=(0, 2))
    for text, weight in cols:
        ctk.CTkLabel(row, text=text, font=("Consolas", 9, "bold"),
                     text_color=MUTED_COLOR, anchor="w").pack(
            side="left", fill="x", expand=bool(weight > 1))


def _account_row(controller, parent, item: dict) -> None:
    row = ctk.CTkFrame(parent, fg_color=CARD_BG, corner_radius=6,
                       border_width=1, border_color=BORDER_COLOR,
                       height=34)
    row.pack(fill="x", pady=1)

    status = str(item.get("status", ""))
    dot_color = _STATUS_COLORS.get(status, MUTED_COLOR)

    name = item.get("display_name") or item.get("email") or item.get("id", "?")
    username = item.get("username")
    if username:
        name = f"{name}  ·  @{username}"
    ctk.CTkLabel(row, text=name[:44], font=("Segoe UI", 10, "bold"),
                 text_color=TEXT_COLOR, anchor="w").pack(
        side="left", fill="x", expand=True, padx=(10, 4))
    ctk.CTkLabel(row, text=str(item.get("email", ""))[:40],
                 font=("Consolas", 9), text_color=MUTED_COLOR,
                 anchor="w").pack(side="left", fill="x", expand=True, padx=4)

    status_lbl = ctk.CTkFrame(row, fg_color="transparent")
    status_lbl.pack(side="left", padx=4)
    ctk.CTkLabel(status_lbl, text="●", text_color=dot_color,
                 font=("Consolas", 10)).pack(side="left")
    ctk.CTkLabel(status_lbl, text=_status_label(status),
                 font=("Segoe UI", 9), text_color=dot_color).pack(side="left",
                                                                  padx=(2, 0))

    verified = item.get("email_verified")
    ctk.CTkLabel(row,
                 text=T("owner.acct.yes") if verified
                 else T("owner.acct.no"),
                 font=("Consolas", 9),
                 text_color=OK_COLOR if verified else MUTED_COLOR).pack(
        side="left", padx=6, fill="x", expand=True)

    ctk.CTkLabel(row, text=_fmt_ts(item.get("created_at")),
                 font=("Consolas", 9), text_color=MUTED_COLOR).pack(
        side="left", padx=4, fill="x", expand=True)
    ctk.CTkLabel(row, text=_fmt_ts(item.get("last_login_at")),
                 font=("Consolas", 9), text_color=MUTED_COLOR).pack(
        side="left", padx=4, fill="x", expand=True)
    ctk.CTkLabel(row, text=str(item.get("active_sessions", 0)),
                 font=("Consolas", 10, "bold"), text_color=TEXT_COLOR).pack(
        side="left", padx=6, fill="x", expand=True)

    ctk.CTkButton(
        row, text=T("owner.acct.manage"), width=64, height=24,
        corner_radius=5, fg_color=PANEL_ACTIVE, hover_color="#234668",
        text_color=TEXT_COLOR, font=("Segoe UI", 9, "bold"),
        command=lambda uid=str(item.get("id", "")): _open_detail(
            controller, uid),
    ).pack(side="right", padx=(4, 10))


def _pagination_bar(controller, frame, state) -> None:
    bar = ctk.CTkFrame(frame, fg_color="transparent")
    bar.pack(fill="x", pady=(6, 0))
    total = state["total"]
    shown_start = state["offset"] + 1 if total else 0
    shown_end = min(state["offset"] + _PAGE_SIZE, total)
    ctk.CTkLabel(
        bar,
        text=T("owner.acct.page_info", start=shown_start, end=shown_end,
               total=total),
        font=("Segoe UI", 10), text_color=MUTED_COLOR,
        anchor="w").pack(side="left")

    def _page(delta: int) -> None:
        state["offset"] = max(0, state["offset"] + delta * _PAGE_SIZE)
        _load_accounts(controller)

    ctk.CTkButton(
        bar, text="‹ " + T("owner.acct.prev"), width=80, height=26,
        corner_radius=6, fg_color=PANEL_ACTIVE, hover_color="#234668",
        text_color=TEXT_COLOR, font=("Segoe UI", 10, "bold"),
        command=lambda: _page(-1),
        state="disabled" if state["offset"] <= 0 else "normal",
    ).pack(side="right", padx=(6, 0))
    ctk.CTkButton(
        bar, text=T("owner.acct.next") + " ›", width=80, height=26,
        corner_radius=6, fg_color=PANEL_ACTIVE, hover_color="#234668",
        text_color=TEXT_COLOR, font=("Segoe UI", 10, "bold"),
        command=lambda: _page(1),
        state="disabled" if shown_end >= total else "normal",
    ).pack(side="right")


# ================================================================
# DETAIL VIEW
# ================================================================

def _open_detail(controller, user_id: str) -> None:
    state = _state(controller)
    state["detail_id"] = user_id
    state["detail"] = None
    controller._render_current_tab()


def _render_detail(controller, frame) -> None:
    state = _state(controller)
    user_id = state["detail_id"]

    top = ctk.CTkFrame(frame, fg_color="transparent")
    top.pack(fill="x", pady=(0, 8))
    ctk.CTkButton(
        top, text="‹ " + T("owner.acct.back"), width=110, height=28,
        corner_radius=6, fg_color=PANEL_ACTIVE, hover_color="#234668",
        text_color=TEXT_COLOR, font=("Segoe UI", 10, "bold"),
        command=lambda: _close_detail(controller),
    ).pack(side="left")

    body = ctk.CTkFrame(frame, fg_color="transparent")
    body.pack(fill="both", expand=True)

    if state["detail"] is None:
        ctk.CTkLabel(body, text=T("owner.acct.loading"),
                     text_color=MUTED_COLOR).pack(anchor="w", pady=8)
        _load_detail(controller)
        return

    detail = state["detail"]

    # ---- profile card ----
    card = ctk.CTkFrame(body, fg_color=CARD_BG, corner_radius=10,
                        border_width=1, border_color=BORDER_COLOR)
    card.pack(fill="x", pady=(0, 8))
    ctk.CTkLabel(card, text=T("owner.acct.detail.title"),
                 font=("Segoe UI", 13, "bold"),
                 text_color=TEXT_COLOR, anchor="w").pack(
        fill="x", padx=16, pady=(10, 4))
    for label_key, value in (
            ("owner.acct.f.username",
             "@" + str(detail.get("username") or "—")),
            ("owner.acct.f.name", detail.get("display_name") or "—"),
            ("owner.acct.f.email", detail.get("email") or "—"),
            ("owner.acct.f.age",
             str(detail.get("age") if detail.get("age") is not None
                 else "—")),
            ("owner.acct.f.profile",
             T("owner.acct.yes") if detail.get("profile_completed")
             else T("owner.acct.no")),
            ("owner.acct.f.pending_email",
             detail.get("pending_email") or "—"),
            ("owner.acct.f.status", _status_label(str(detail.get("status", "")))),
            ("owner.acct.f.verified",
             T("owner.acct.yes") if detail.get("email_verified")
             else T("owner.acct.no")),
            ("owner.acct.f.created", _fmt_ts(detail.get("created_at"))),
            ("owner.acct.f.last_login", _fmt_ts(detail.get("last_login_at"))),
            ("owner.acct.f.updated", _fmt_ts(detail.get("updated_at"))),
            ("owner.acct.f.sessions",
             str(detail.get("active_session_count", 0)))):
        row = ctk.CTkFrame(card, fg_color="transparent")
        row.pack(fill="x", padx=16, pady=2)
        ctk.CTkLabel(row, text=T(label_key), font=("Segoe UI", 10),
                     text_color=MUTED_COLOR, anchor="w").pack(side="left")
        ctk.CTkLabel(row, text=str(value), font=("Consolas", 10),
                     text_color=TEXT_COLOR, anchor="e").pack(side="right")

    # ---- action bar ----
    actions = ctk.CTkFrame(body, fg_color="transparent")
    actions.pack(fill="x", pady=(0, 8))
    status = str(detail.get("status", ""))

    def _run_action(fn, *args, **kwargs):
        _bg(controller, lambda: fn(*args, **kwargs),
             lambda r: _action_done(controller, r))

    if status != "deleted":
        ctk.CTkButton(
            actions, text=T("owner.acct.act.edit_profile"), width=120,
            height=30, corner_radius=6, fg_color=PANEL_ACTIVE,
            hover_color="#234668", text_color=TEXT_COLOR,
            font=("Segoe UI", 10, "bold"),
            command=lambda: _edit_profile_dialog(controller, user_id,
                                                 detail),
        ).pack(side="left", padx=(0, 8))
        if status == "suspended":
            ctk.CTkButton(
                actions, text=T("owner.acct.act.reactivate"), width=120,
                height=30, corner_radius=6, fg_color="#1E3A2A",
                hover_color="#24503A", text_color=OK_COLOR,
                font=("Segoe UI", 10, "bold"),
                command=lambda: _confirm_reactivate(controller, user_id),
            ).pack(side="left", padx=(0, 8))
        else:
            ctk.CTkButton(
                actions, text=T("owner.acct.act.suspend"), width=110,
                height=30, corner_radius=6, fg_color="#4A3410",
                hover_color="#5C4214", text_color=WARN_COLOR,
                font=("Segoe UI", 10, "bold"),
                command=lambda: _reason_dialog(
                    controller, T("owner.acct.act.suspend"),
                    T("owner.acct.reason.suspend"),
                    lambda reason: _run_action(
                        admin_accounts.suspend_account, user_id, reason)),
            ).pack(side="left", padx=(0, 8))

        ctk.CTkButton(
            actions, text=T("owner.acct.act.revoke_all"), width=140,
            height=30, corner_radius=6, fg_color="#3A2A10",
            hover_color="#4A3814", text_color=WARN_COLOR,
            font=("Segoe UI", 10, "bold"),
            command=lambda: _confirm_dialog_action(
                controller,
                T("owner.acct.act.revoke_all"),
                T("owner.acct.confirm.revoke_all"),
                lambda: _run_action(
                    admin_accounts.revoke_sessions, user_id, None)),
        ).pack(side="left", padx=(0, 8))

        ctk.CTkButton(
            actions, text=T("owner.acct.act.delete"), width=110,
            height=30, corner_radius=6, fg_color=DANGER_SOFT,
            hover_color="#3D242C", text_color=BAD_COLOR,
            font=("Segoe UI", 10, "bold"),
            command=lambda: _delete_dialog(controller, user_id),
        ).pack(side="left")

    # ---- sessions ----
    ctk.CTkLabel(body, text=T("owner.acct.sessions.title"),
                 font=("Segoe UI", 12, "bold"),
                 text_color=TEXT_COLOR, anchor="w").pack(fill="x", pady=(4, 4))
    sessions = detail.get("sessions") or []
    if not sessions:
        ctk.CTkLabel(body, text=T("owner.acct.sessions.empty"),
                     text_color=MUTED_COLOR, font=("Segoe UI", 10)).pack(
            anchor="w", pady=4)
    for s in sessions[:50]:
        srow = ctk.CTkFrame(body, fg_color=CARD_BG, corner_radius=6,
                            border_width=1, border_color=BORDER_COLOR,
                            height=30)
        srow.pack(fill="x", pady=1)
        active = bool(s.get("active"))
        ctk.CTkLabel(srow, text="●", width=16,
                     text_color=OK_COLOR if active else MUTED_COLOR,
                     font=("Consolas", 10)).pack(side="left", padx=(10, 2))
        ctk.CTkLabel(srow, text=str(s.get("id", ""))[:8],
                     font=("Consolas", 9), text_color=MUTED_COLOR).pack(
            side="left", padx=4)
        ctk.CTkLabel(srow,
                     text=_fmt_ts(s.get("last_activity_at")
                                  or s.get("created_at")),
                     font=("Consolas", 9), text_color=MUTED_COLOR).pack(
            side="left", padx=6)
        ctk.CTkLabel(srow, text=str(s.get("ip_address") or "—"),
                     font=("Consolas", 9), text_color=MUTED_COLOR).pack(
            side="left", padx=6)
        ua = str(s.get("user_agent") or "")
        ctk.CTkLabel(srow, text=ua[:40], font=("Consolas", 8),
                     text_color="#3E5A72").pack(side="left", padx=6,
                                                fill="x", expand=True)
        ctk.CTkLabel(srow,
                     text=T("owner.acct.sessions.active") if active
                     else T("owner.acct.sessions.revoked",
                            reason=s.get("revoked_reason") or ""),
                     font=("Segoe UI", 9),
                     text_color=OK_COLOR if active else MUTED_COLOR).pack(
            side="left", padx=8)
        if active:
            ctk.CTkButton(
                srow, text=T("owner.acct.sessions.revoke"), width=60,
                height=20, corner_radius=4, fg_color="#3A2A10",
                hover_color="#4A3814", text_color=WARN_COLOR,
                font=("Segoe UI", 8, "bold"),
                command=lambda sid=str(s.get("id", "")): _confirm_dialog_action(
                    controller, T("owner.acct.sessions.revoke"),
                    T("owner.acct.confirm.revoke_one"),
                    lambda: _run_action(admin_accounts.revoke_sessions,
                                        user_id, sid)),
            ).pack(side="right", padx=(4, 10))


def _load_detail(controller) -> None:
    state = _state(controller)
    user_id = state["detail_id"]

    def _work():
        return admin_accounts.account_detail(user_id)

    def _done(result):
        if result.ok and isinstance(result.data, dict):
            state["detail"] = result.data
        else:
            state["detail"] = {"error": _error_text(result)}
        controller._render_current_tab()
    _bg(controller, _work, _done)


def _close_detail(controller) -> None:
    state = _state(controller)
    state["detail_id"] = None
    state["detail"] = None
    controller._render_current_tab()


def _action_done(controller, result) -> None:
    state = _state(controller)
    if result.ok:
        # Re-render refreshes stats + detail (or list) automatically.
        if state["detail_id"]:
            state["detail"] = None
        controller._render_current_tab()
        if state["detail_id"]:
            _load_detail(controller)
        else:
            _load_accounts(controller)
    else:
        state["error"] = _error_text(result)
        controller._render_current_tab()


# ================================================================
# CONFIRMATION / REASON DIALOGS
# ================================================================

def _confirm_dialog_action(controller, title: str, message: str,
                           on_confirm) -> None:
    dlg = open_dialog(controller.window, title=title, geometry="460x200",
                      modal=True, escape_closes=True, resizable=True)
    dlg.configure(fg_color=SIDEBAR_BG)

    ctk.CTkLabel(dlg, text=title, font=("Segoe UI", 13, "bold"),
                 text_color=TEXT_COLOR).pack(anchor="w", padx=18, pady=(16, 4))
    ctk.CTkLabel(dlg, text=message, font=("Segoe UI", 11),
                 text_color=MUTED_COLOR, wraplength=420, justify="left"
                 ).pack(anchor="w", padx=18, pady=(0, 14))
    btns = ctk.CTkFrame(dlg, fg_color="transparent")
    btns.pack(fill="x", padx=18, pady=(0, 16))

    def _yes() -> None:
        dlg.destroy()
        on_confirm()

    ctk.CTkButton(btns, text=T("owner.common.cancel"), width=100, height=30,
                  corner_radius=6, fg_color=PANEL_ACTIVE,
                  hover_color="#234668", text_color=TEXT_COLOR,
                  font=("Segoe UI", 10, "bold"),
                  command=dlg.destroy).pack(side="right", padx=(8, 0))
    ctk.CTkButton(btns, text=T("owner.common.confirm"), width=100,
                  height=30, corner_radius=6, fg_color=DANGER_SOFT,
                  hover_color="#3D242C", text_color=BAD_COLOR,
                  font=("Segoe UI", 10, "bold"),
                  command=_yes).pack(side="right")


def _reason_dialog(controller, title: str, prompt: str, on_reason) -> None:
    """Dialog requiring a free-text reason (suspend / delete)."""
    dlg = open_dialog(controller.window, title=title, geometry="480x230",
                      modal=True, escape_closes=True, resizable=True)
    dlg.configure(fg_color=SIDEBAR_BG)

    ctk.CTkLabel(dlg, text=title, font=("Segoe UI", 13, "bold"),
                 text_color=TEXT_COLOR).pack(anchor="w", padx=18, pady=(16, 4))
    ctk.CTkLabel(dlg, text=prompt, font=("Segoe UI", 11),
                 text_color=MUTED_COLOR, wraplength=440, justify="left"
                 ).pack(anchor="w", padx=18, pady=(0, 10))
    reason_var = ctk.StringVar()
    entry = ctk.CTkEntry(dlg, textvariable=reason_var, height=32,
                         placeholder_text=T("owner.acct.reason.placeholder"),
                         fg_color="#0D1724", border_color=BORDER_COLOR,
                         font=("Segoe UI", 11))
    entry.pack(fill="x", padx=18, pady=(0, 10))
    entry.focus_set()
    err_lbl = ctk.CTkLabel(dlg, text="", font=("Segoe UI", 9),
                           text_color=WARN_COLOR)
    err_lbl.pack(anchor="w", padx=18)

    btns = ctk.CTkFrame(dlg, fg_color="transparent")
    btns.pack(fill="x", padx=18, pady=(8, 16))

    def _submit(_evt=None) -> None:
        reason = reason_var.get().strip()
        if len(reason) < 3:
            err_lbl.configure(text=T("owner.acct.reason.required"))
            return
        dlg.destroy()
        on_reason(reason)

    ctk.CTkButton(btns, text=T("owner.common.cancel"), width=100, height=30,
                  corner_radius=6, fg_color=PANEL_ACTIVE,
                  hover_color="#234668", text_color=TEXT_COLOR,
                  font=("Segoe UI", 10, "bold"),
                  command=dlg.destroy).pack(side="right", padx=(8, 0))
    ctk.CTkButton(btns, text=T("owner.common.confirm"), width=100,
                  height=30, corner_radius=6, fg_color=DANGER_SOFT,
                  hover_color="#3D242C", text_color=BAD_COLOR,
                  font=("Segoe UI", 10, "bold"),
                  command=_submit).pack(side="right")
    dlg.bind("<Return>", _submit)


def _edit_profile_dialog(controller, user_id: str, detail: dict) -> None:
    """Administrative profile correction — username / display name / age.
    Server validates everything; the change is audit-logged."""
    dlg = open_dialog(controller.window,
                      title=T("owner.acct.edit_profile.title"),
                      geometry="440x330", modal=True, escape_closes=True,
                      resizable=True)
    dlg.configure(fg_color=SIDEBAR_BG)

    ctk.CTkLabel(dlg, text=T("owner.acct.edit_profile.title"),
                 font=("Segoe UI", 13, "bold"),
                 text_color=TEXT_COLOR).pack(anchor="w", padx=18, pady=(16, 4))
    ctk.CTkLabel(dlg, text=T("owner.acct.edit_profile.hint"),
                 font=("Segoe UI", 10), text_color=MUTED_COLOR,
                 wraplength=400, justify="left").pack(
        anchor="w", padx=18, pady=(0, 10))

    fields: dict[str, ctk.CTkEntry] = {}
    values = {
        "username": str(detail.get("username") or ""),
        "display_name": str(detail.get("display_name") or ""),
        "age": "" if detail.get("age") is None else str(detail.get("age")),
    }
    for key, label_key in (("username", "owner.acct.f.username"),
                           ("display_name", "owner.acct.f.name"),
                           ("age", "owner.acct.f.age")):
        ctk.CTkLabel(dlg, text=T(label_key), font=("Consolas", 9, "bold"),
                     text_color=MUTED_COLOR, anchor="w").pack(
            fill="x", padx=18, pady=(6, 1))
        ent = ctk.CTkEntry(dlg, height=30, fg_color="#0D1724",
                           border_color=BORDER_COLOR,
                           font=("Segoe UI", 11))
        ent.insert(0, values[key])
        ent.pack(fill="x", padx=18)
        fields[key] = ent

    err_lbl = ctk.CTkLabel(dlg, text="", font=("Segoe UI", 9),
                           text_color=WARN_COLOR)
    err_lbl.pack(anchor="w", padx=18, pady=(6, 0))

    btns = ctk.CTkFrame(dlg, fg_color="transparent")
    btns.pack(fill="x", padx=18, pady=(8, 16))

    def _submit(_evt=None) -> None:
        username = fields["username"].get().strip()
        display = fields["display_name"].get().strip()
        age_s = fields["age"].get().strip()
        age = None
        if age_s:
            try:
                age = int(age_s)
            except ValueError:
                err_lbl.configure(text=T("owner.acct.edit_profile.bad_age"))
                return
        # Send only fields that actually changed — empty optional fields
        # mean "leave unchanged" except display_name which is required.
        kwargs: dict[str, Any] = {}
        if username != str(detail.get("username") or ""):
            kwargs["username"] = username
        if display != str(detail.get("display_name") or ""):
            kwargs["display_name"] = display
        if age is not None and age != detail.get("age"):
            kwargs["age"] = age
        if not kwargs:
            dlg.destroy()
            return
        dlg.destroy()
        _bg(controller,
            lambda: admin_accounts.update_profile(user_id, **kwargs),
            lambda r: _action_done(controller, r))

    ctk.CTkButton(btns, text=T("owner.common.cancel"), width=100, height=30,
                  corner_radius=6, fg_color=PANEL_ACTIVE,
                  hover_color="#234668", text_color=TEXT_COLOR,
                  font=("Segoe UI", 10, "bold"),
                  command=dlg.destroy).pack(side="right", padx=(8, 0))
    ctk.CTkButton(btns, text=T("owner.common.confirm"), width=100,
                  height=30, corner_radius=6, fg_color=PANEL_ACTIVE,
                  hover_color="#234668", text_color=TEXT_COLOR,
                  font=("Segoe UI", 10, "bold"),
                  command=_submit).pack(side="right")
    dlg.bind("<Return>", _submit)


def _confirm_reactivate(controller, user_id: str) -> None:
    _confirm_dialog_action(
        controller, T("owner.acct.act.reactivate"),
        T("owner.acct.confirm.reactivate"),
        lambda: _bg(
            controller,
            lambda: admin_accounts.reactivate_account(user_id),
            lambda r: _action_done(controller, r)))


def _delete_dialog(controller, user_id: str) -> None:
    """Two-step delete: reason dialog, then typed 'DELETE' confirmation."""
    _reason_dialog(
        controller, T("owner.acct.act.delete"),
        T("owner.acct.reason.delete"),
        lambda reason: _delete_confirm(controller, user_id, reason))


def _delete_confirm(controller, user_id: str, reason: str) -> None:
    dlg = open_dialog(controller.window, title=T("owner.acct.act.delete"),
                      geometry="480x260", modal=True, escape_closes=True,
                      resizable=True)
    dlg.configure(fg_color=SIDEBAR_BG)

    ctk.CTkLabel(dlg, text=T("owner.acct.delete.title"),
                 font=("Segoe UI", 13, "bold"),
                 text_color=BAD_COLOR).pack(anchor="w", padx=18, pady=(16, 4))
    ctk.CTkLabel(dlg, text=T("owner.acct.delete.warning"),
                 font=("Segoe UI", 11), text_color=MUTED_COLOR,
                 wraplength=440, justify="left").pack(
        anchor="w", padx=18, pady=(0, 10))
    ctk.CTkLabel(dlg, text=T("owner.acct.delete.type"),
                 font=("Consolas", 10, "bold"),
                 text_color=TEXT_COLOR).pack(anchor="w", padx=18)
    confirm_var = ctk.StringVar()
    entry = ctk.CTkEntry(dlg, textvariable=confirm_var, height=32,
                         placeholder_text="DELETE",
                         fg_color="#0D1724", border_color=BORDER_COLOR,
                         font=("Consolas", 11))
    entry.pack(fill="x", padx=18, pady=(4, 6))
    entry.focus_set()
    err_lbl = ctk.CTkLabel(dlg, text="", font=("Segoe UI", 9),
                           text_color=WARN_COLOR)
    err_lbl.pack(anchor="w", padx=18)

    btns = ctk.CTkFrame(dlg, fg_color="transparent")
    btns.pack(fill="x", padx=18, pady=(8, 16))

    def _submit(_evt=None) -> None:
        if confirm_var.get().strip() != "DELETE":
            err_lbl.configure(text=T("owner.acct.delete.mismatch"))
            return
        dlg.destroy()
        _bg(controller,
            lambda: admin_accounts.delete_account(user_id, reason, "DELETE"),
            lambda r: _action_done(controller, r))

    ctk.CTkButton(btns, text=T("owner.common.cancel"), width=100, height=30,
                  corner_radius=6, fg_color=PANEL_ACTIVE,
                  hover_color="#234668", text_color=TEXT_COLOR,
                  font=("Segoe UI", 10, "bold"),
                  command=dlg.destroy).pack(side="right", padx=(8, 0))
    ctk.CTkButton(btns, text=T("owner.acct.act.delete"), width=110,
                  height=30, corner_radius=6, fg_color=DANGER_SOFT,
                  hover_color="#3D242C", text_color=BAD_COLOR,
                  font=("Segoe UI", 10, "bold"),
                  command=_submit).pack(side="right")
    dlg.bind("<Return>", _submit)
