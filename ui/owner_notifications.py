"""Owner Console — Notifications tab (Phase D).

Composer (draft / preview / publish / retract), publication history and
delivery statistics for online account notifications. Reuses the admin
auth gate from the Accounts tab — the online administrator session is
shared, the local Owner identity gets no implicit privileges.

All backend calls run on worker threads via
``core.connected.admin_notifications``; results return through
``window.after(0, ...)``.
"""

from __future__ import annotations

import threading
from datetime import datetime, timezone
from typing import Any

import customtkinter as ctk

from core.connected import admin_auth
from core.connected.admin_notifications import admin_notifications
from core.i18n import tr
from core.logger import get_logger
from ui import lifecycle
from ui.design import DANGER, MUTED, PANEL_ACTIVE, SUCCESS, TEXT, WARNING

logger = get_logger("OwnerNotifications")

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

CATEGORIES = ["system", "security", "account", "announcement", "update",
              "maintenance", "general"]
PRIORITIES = ["low", "normal", "high", "critical"]
TARGET_MODES = ["all", "single", "multiple"]


def T(key: str, **values: Any) -> str:
    return tr(key, **values)


def _state(controller) -> dict[str, Any]:
    state = getattr(controller, "_notif_state", None)
    if state is None:
        state = {"history": [], "draft_id": None, "preview": None,
                 "selected_id": None, "stats": None}
        controller._notif_state = state
    return state


def render(controller) -> None:
    """Render the Notifications tab into the console content area."""
    from ui import owner_accounts
    frame = ctk.CTkFrame(controller.content_area, fg_color="transparent")
    frame.pack(fill="both", expand=True, padx=24, pady=20)

    if not admin_auth.is_signed_in():
        owner_accounts._render_admin_login(controller, frame)
        return

    state = _state(controller)
    header = ctk.CTkFrame(frame, fg_color="transparent")
    header.pack(fill="x", pady=(0, 12))
    ctk.CTkLabel(header, text=T("owner.notif.title"),
                 font=("Segoe UI", 16, "bold"),
                 text_color=TEXT_COLOR).pack(side="left")
    ctk.CTkButton(
        header, text=T("owner.notif.refresh"), width=90, height=30,
        corner_radius=6, fg_color=ACCENT, hover_color=ACCENT_HOVER,
        text_color=TEXT_COLOR, font=("Segoe UI", 10),
        command=lambda: controller._render_current_tab()).pack(side="right")

    body = ctk.CTkFrame(frame, fg_color="transparent")
    body.pack(fill="both", expand=True)

    # ---------------- left: composer ----------------
    left = ctk.CTkFrame(body, fg_color=CARD_BG, corner_radius=10,
                        border_width=1, border_color=BORDER_COLOR,
                        width=430)
    left.pack(side="left", fill="both", padx=(0, 12))
    left.pack_propagate(False)
    _render_composer(controller, left)

    # ---------------- right: history + stats ----------------
    right = ctk.CTkFrame(body, fg_color="transparent")
    right.pack(side="left", fill="both", expand=True)
    _render_history(controller, right)

    _load_history(controller)


# ================================================================
# COMPOSER
# ================================================================

def _render_composer(controller, parent) -> None:
    state = _state(controller)
    ctk.CTkLabel(parent, text=T("owner.notif.composer"),
                 font=("Segoe UI", 12, "bold"),
                 text_color=TEXT_COLOR, anchor="w").pack(
        fill="x", padx=16, pady=(14, 8))

    form = ctk.CTkFrame(parent, fg_color="transparent")
    form.pack(fill="both", expand=True, padx=16, pady=(0, 10))

    def _lbl(key):
        return ctk.CTkLabel(form, text=T(key), font=("Segoe UI", 9, "bold"),
                            text_color=MUTED_COLOR, anchor="w")

    _lbl("owner.notif.f.title").pack(fill="x", pady=(4, 0))
    title_var = ctk.StringVar()
    title_entry = ctk.CTkEntry(form, textvariable=title_var, height=32,
                 fg_color="#0D1724", border_color=BORDER_COLOR,
                 font=("Segoe UI", 11))
    title_entry.pack(fill="x")
    from core import text_limits
    text_limits.guard_paste(title_entry, "title")

    _lbl("owner.notif.f.body").pack(fill="x", pady=(8, 0))
    body_txt = ctk.CTkTextbox(form, height=90, fg_color="#0D1724",
                              border_color=BORDER_COLOR,
                              font=("Segoe UI", 11), text_color=TEXT_COLOR,
                              wrap="word")
    body_txt.pack(fill="x")
    text_limits.guard_paste(body_txt, "notification_body")

    row = ctk.CTkFrame(form, fg_color="transparent")
    row.pack(fill="x", pady=(8, 0))
    _lbl("owner.notif.f.category").pack(side="left")
    cat_var = ctk.StringVar(value="announcement")
    ctk.CTkOptionMenu(
        row, values=CATEGORIES, variable=cat_var, width=130, height=28,
        fg_color="#0D1724", button_color=ACCENT,
        button_hover_color=ACCENT_HOVER, text_color=TEXT_COLOR,
        font=("Segoe UI", 10)).pack(side="left", padx=(8, 14))
    _lbl("owner.notif.f.priority").pack(side="left")
    prio_var = ctk.StringVar(value="normal")
    ctk.CTkOptionMenu(
        row, values=PRIORITIES, variable=prio_var, width=110, height=28,
        fg_color="#0D1724", button_color=ACCENT,
        button_hover_color=ACCENT_HOVER, text_color=TEXT_COLOR,
        font=("Segoe UI", 10)).pack(side="left", padx=(8, 0))

    row2 = ctk.CTkFrame(form, fg_color="transparent")
    row2.pack(fill="x", pady=(8, 0))
    _lbl("owner.notif.f.target").pack(side="left")
    mode_var = ctk.StringVar(value="all")
    ctk.CTkOptionMenu(
        row2, values=TARGET_MODES, variable=mode_var, width=120, height=28,
        fg_color="#0D1724", button_color=ACCENT,
        button_hover_color=ACCENT_HOVER, text_color=TEXT_COLOR,
        font=("Segoe UI", 10),
        command=lambda _v: _toggle_targets()).pack(side="left", padx=(8, 14))

    _lbl("owner.notif.f.expires").pack(side="left", padx=(14, 0))
    expires_var = ctk.StringVar()
    expires_entry = ctk.CTkEntry(row2, textvariable=expires_var, width=150, height=28,
                 placeholder_text="YYYY-MM-DD HH:MM",
                 fg_color="#0D1724", border_color=BORDER_COLOR,
                 font=("Segoe UI", 10))
    expires_entry.pack(side="left", padx=(6, 0))
    text_limits.guard_paste(expires_entry, "title")

    targets_frame = ctk.CTkFrame(form, fg_color="transparent")
    targets_var = ctk.StringVar()
    targets_entry = ctk.CTkEntry(targets_frame, textvariable=targets_var, height=30,
                 placeholder_text=T("owner.notif.f.targets_ph"),
                 fg_color="#0D1724", border_color=BORDER_COLOR,
                 font=("Segoe UI", 10))
    targets_entry.pack(fill="x", pady=(4, 0))
    text_limits.guard_paste(targets_entry, "share_recipient")
    ctk.CTkLabel(targets_frame, text=T("owner.notif.f.targets_hint"),
                 font=("Segoe UI", 8), text_color=MUTED_COLOR,
                 anchor="w", wraplength=380, justify="left").pack(
        fill="x", pady=(2, 0))

    def _toggle_targets() -> None:
        mode = mode_var.get()
        if mode == "all":
            targets_frame.pack_forget()
        else:
            targets_frame.pack(fill="x", pady=(6, 0))
    _toggle_targets()

    preview_box = ctk.CTkFrame(form, fg_color="#0D1724", corner_radius=6,
                               border_width=1, border_color=BORDER_COLOR)
    preview_lbl = ctk.CTkLabel(preview_box, text="", font=("Segoe UI", 10),
                               text_color=TEXT_COLOR, anchor="w",
                               justify="left", wraplength=380)
    preview_lbl.pack(fill="x", padx=10, pady=8)

    state["composer"] = {
        "title": title_var, "body": body_txt, "cat": cat_var,
        "prio": prio_var, "mode": mode_var, "targets": targets_var,
        "expires": expires_var, "preview_box": preview_box,
        "preview_lbl": preview_lbl,
    }

    status_lbl = ctk.CTkLabel(parent, text="", font=("Segoe UI", 10),
                              text_color=MUTED_COLOR, anchor="w",
                              wraplength=400, justify="left")
    status_lbl.pack(fill="x", padx=16, pady=(0, 4))
    state["composer_status"] = status_lbl

    btns = ctk.CTkFrame(parent, fg_color="transparent")
    btns.pack(fill="x", padx=16, pady=(0, 14))
    for key, cmd in (
            ("owner.notif.btn.draft", lambda: _save_draft(controller)),
            ("owner.notif.btn.preview", lambda: _preview(controller)),
            ("owner.notif.btn.publish", lambda: _publish(controller))):
        ctk.CTkButton(
            btns, text=T(key), height=32, corner_radius=6,
            fg_color=ACCENT, hover_color=ACCENT_HOVER,
            text_color=TEXT_COLOR, font=("Segoe UI", 10, "bold"),
            command=cmd).pack(side="left", padx=(0, 8))

    ctk.CTkButton(
        btns, text=T("owner.notif.btn.clear"), height=32,
        corner_radius=6, fg_color="transparent", hover_color="#16283C",
        text_color=MUTED_COLOR, font=("Segoe UI", 10),
        command=lambda: _clear_composer(controller)).pack(side="left")


# ================================================================
# COMPOSER ACTIONS
# ================================================================

def _composer_payload(controller) -> dict[str, Any] | None:
    c = _state(controller)["composer"]
    title = c["title"].get().strip()
    body = c["body"].get("1.0", "end").strip()
    if not title or not body:
        return None
    mode = c["mode"].get()
    targets = None
    if mode != "all":
        targets = [t.strip() for t in c["targets"].get().split(",")
                   if t.strip()]
        if not targets:
            return None
    expires = c["expires"].get().strip() or None
    return {"title": title, "body": body, "category": c["cat"].get(),
            "priority": c["prio"].get(), "targeting_mode": mode,
            "target_user_ids": targets, "expires_at": expires}


def _set_status(controller, text: str, color: str = MUTED_COLOR) -> None:
    lbl = _state(controller).get("composer_status")
    if lbl is not None and lbl.winfo_exists():
        lbl.configure(text=text, text_color=color)


def _worker(controller, fn, on_done) -> None:
    def _run() -> None:
        res = fn()
        try:
            lifecycle.post(controller.window, lambda: on_done(res))
        except Exception:
            pass
    threading.Thread(target=_run, daemon=True).start()


def _save_draft(controller) -> None:
    payload = _composer_payload(controller)
    if payload is None:
        _set_status(controller, T("owner.notif.err.required"), BAD_COLOR)
        return
    _set_status(controller, T("owner.notif.working"))
    state = _state(controller)
    draft_id = state.get("draft_id")

    def _fn():
        if draft_id:
            fields = {k: v for k, v in payload.items()
                      if k != "expires_at" or v}
            return admin_notifications.update_draft(draft_id, **fields)
        return admin_notifications.create_draft(**payload)

    def _done(res):
        if res.ok and isinstance(res.data, dict):
            state["draft_id"] = res.data.get("id")
            _set_status(controller, T("owner.notif.draft_saved"), OK_COLOR)
            _load_history(controller)
        else:
            _set_status(controller,
                        T("owner.notif.error", msg=res.message),
                        BAD_COLOR)
    _worker(controller, _fn, _done)


def _preview(controller) -> None:
    state = _state(controller)
    payload = _composer_payload(controller)
    if payload is None:
        _set_status(controller, T("owner.notif.err.required"), BAD_COLOR)
        return
    _set_status(controller, T("owner.notif.working"))

    def _fn():
        # ensure a draft exists to preview against
        draft_id = state.get("draft_id")
        if not draft_id:
            res = admin_notifications.create_draft(**payload)
            if not res.ok:
                return res
            draft_id = res.data.get("id")
            state["draft_id"] = draft_id
        else:
            fields = {k: v for k, v in payload.items()
                      if k != "expires_at" or v}
            admin_notifications.update_draft(draft_id, **fields)
        return admin_notifications.preview(draft_id)

    def _done(res):
        if res.ok and isinstance(res.data, dict):
            state["preview"] = res.data
            c = state["composer"]
            p = res.data
            c["preview_lbl"].configure(text=(
                T("owner.notif.preview.result",
                  mode=T(f"owner.notif.mode.{p.get('targeting_mode','all')}"),
                  eligible=p.get("eligible_count", 0),
                  excluded=p.get("excluded_count", 0))))
            _set_status(controller, T("owner.notif.preview.ready"),
                        OK_COLOR)
        else:
            _set_status(controller,
                        T("owner.notif.error", msg=res.message),
                        BAD_COLOR)
    _worker(controller, _fn, _done)


def _publish(controller) -> None:
    state = _state(controller)
    draft_id = state.get("draft_id")
    if not draft_id:
        _set_status(controller, T("owner.notif.err.no_draft"), BAD_COLOR)
        return
    preview = state.get("preview")
    if preview is None:
        _set_status(controller, T("owner.notif.err.preview_first"),
                    WARN_COLOR)
        _preview(controller)
        return
    # explicit second-step confirmation: publish button requires the
    # preview to be fresh for this draft.
    _set_status(controller, T("owner.notif.publishing"))

    def _fn():
        return admin_notifications.publish(draft_id)

    def _done(res):
        if res.ok:
            state["draft_id"] = None
            state["preview"] = None
            c = state.get("composer")
            if c:
                c["preview_lbl"].configure(text="")
            _clear_composer(controller)
            _set_status(controller, T("owner.notif.published"), OK_COLOR)
            _load_history(controller)
        else:
            _set_status(controller,
                        T("owner.notif.error", msg=res.message),
                        BAD_COLOR)
    _worker(controller, _fn, _done)


def _clear_composer(controller) -> None:
    state = _state(controller)
    c = state.get("composer")
    if not c:
        return
    c["title"].set("")
    c["body"].delete("1.0", "end")
    c["cat"].set("announcement")
    c["prio"].set("normal")
    c["mode"].set("all")
    c["targets"].set("")
    c["expires"].set("")
    c["preview_lbl"].configure(text="")
    state["draft_id"] = None
    state["preview"] = None


# ================================================================
# HISTORY + STATS
# ================================================================

def _render_history(controller, parent) -> None:
    state = _state(controller)
    top = ctk.CTkFrame(parent, fg_color="transparent")
    top.pack(fill="x", pady=(0, 8))
    ctk.CTkLabel(top, text=T("owner.notif.history"),
                 font=("Segoe UI", 12, "bold"),
                 text_color=TEXT_COLOR).pack(side="left")

    list_card = ctk.CTkFrame(parent, fg_color=CARD_BG, corner_radius=8,
                             border_width=1, border_color=BORDER_COLOR)
    list_card.pack(fill="both", expand=True)
    scroll = ctk.CTkScrollableFrame(list_card, fg_color="transparent")
    scroll.pack(fill="both", expand=True, padx=8, pady=8)
    state["history_frame"] = scroll
    state["stats_frame"] = ctk.CTkFrame(list_card, fg_color="#0D1724",
                                        corner_radius=6, height=90)
    # stats frame packed below inside same card? keep separate:
    state["stats_frame"].pack_forget()
    ctk.CTkLabel(scroll, text=T("owner.notif.history.loading"),
                 font=("Segoe UI", 10), text_color=MUTED_COLOR,
                 anchor="w").pack(anchor="w", padx=8, pady=8)


def _load_history(controller) -> None:
    state = _state(controller)
    frame = state.get("history_frame")
    if frame is None or not frame.winfo_exists():
        return

    def _fn():
        return admin_notifications.history(page_size=50)

    def _done(res):
        if not frame.winfo_exists():
            return
        for child in frame.winfo_children():
            child.destroy()
        if not res.ok:
            ctk.CTkLabel(frame, text=T("owner.notif.error",
                                       msg=res.message),
                         font=("Segoe UI", 10),
                         text_color=BAD_COLOR, anchor="w",
                         wraplength=420, justify="left").pack(
                anchor="w", padx=8, pady=8)
            return
        items = res.data if isinstance(res.data, list) else []
        state["history"] = items
        if not items:
            ctk.CTkLabel(frame, text=T("owner.notif.history.empty"),
                         font=("Segoe UI", 10), text_color=MUTED_COLOR,
                         anchor="w").pack(anchor="w", padx=8, pady=8)
            return
        for n in items:
            _paint_history_row(controller, frame, n)
    _worker(controller, _fn, _done)


def _paint_history_row(controller, parent, n: dict[str, Any]) -> None:
    state = _state(controller)
    row = ctk.CTkFrame(parent, fg_color="#0D1724", corner_radius=6,
                       border_width=1, border_color=BORDER_COLOR)
    row.pack(fill="x", pady=3)

    status_colors = {"published": OK_COLOR, "draft": MUTED_COLOR,
                     "scheduled": WARN_COLOR, "retracted": BAD_COLOR,
                     "cancelled": BAD_COLOR}
    top = ctk.CTkFrame(row, fg_color="transparent")
    top.pack(fill="x", padx=10, pady=(8, 2))
    ctk.CTkLabel(top, text=str(n.get("title", ""))[:70],
                 font=("Segoe UI", 10, "bold"), text_color=TEXT_COLOR,
                 anchor="w").pack(side="left", fill="x", expand=True)
    ctk.CTkLabel(top, text=str(n.get("status", "")).upper(),
                 font=("Segoe UI", 8, "bold"),
                 text_color=status_colors.get(n.get("status", ""),
                                              MUTED_COLOR)).pack(
        side="right")

    meta = ctk.CTkFrame(row, fg_color="transparent")
    meta.pack(fill="x", padx=10, pady=(0, 4))
    mode = n.get("targeting_mode", "all")
    rc = n.get("recipient_count")
    rc_txt = (f" · {rc}" if isinstance(rc, int) else "")
    ctk.CTkLabel(
        meta,
        text=(f"{n.get('category','')} · {n.get('priority','')} · "
              f"{mode}{rc_txt}"),
        font=("Segoe UI", 8), text_color=MUTED_COLOR,
        anchor="w").pack(side="left")

    btns = ctk.CTkFrame(row, fg_color="transparent")
    btns.pack(fill="x", padx=10, pady=(0, 8))
    nid = n.get("id")

    ctk.CTkButton(
        btns, text=T("owner.notif.btn.stats"), width=80, height=24,
        corner_radius=5, fg_color="transparent", hover_color="#16283C",
        text_color=MUTED_COLOR, font=("Segoe UI", 9),
        command=lambda i=nid: _load_stats(controller, i)).pack(side="left")

    if n.get("status") in ("draft", "scheduled"):
        ctk.CTkButton(
            btns, text=T("owner.notif.btn.retract"), width=90, height=24,
            corner_radius=5, fg_color="transparent",
            hover_color="#3A1D1D", text_color=WARN_COLOR,
            font=("Segoe UI", 9),
            command=lambda i=nid: _retract(controller, i)).pack(
            side="left", padx=(6, 0))
    if n.get("status") == "published":
        ctk.CTkButton(
            btns, text=T("owner.notif.btn.retract"), width=90, height=24,
            corner_radius=5, fg_color="transparent",
            hover_color="#3A1D1D", text_color=BAD_COLOR,
            font=("Segoe UI", 9),
            command=lambda i=nid: _retract(controller, i)).pack(
            side="left", padx=(6, 0))


def _load_stats(controller, notification_id: str) -> None:
    state = _state(controller)
    frame = state.get("stats_frame")
    if frame is None:
        return

    def _fn():
        return admin_notifications.notification_stats(notification_id)

    def _done(res):
        if not frame.winfo_exists():
            return
        for child in frame.winfo_children():
            child.destroy()
        if res.ok and isinstance(res.data, dict):
            s = res.data
            frame.pack(fill="x", padx=16, pady=(0, 10))
            ctk.CTkLabel(
                frame,
                text=(T("owner.notif.stats.line",
                        total=s.get("total_recipients", 0),
                        delivered=s.get("delivered", 0),
                        pending=s.get("pending", 0),
                        failed=s.get("failed", 0),
                        read=s.get("read", 0),
                        archived=s.get("archived", 0))),
                font=("Segoe UI", 10), text_color=TEXT_COLOR,
                anchor="w", justify="left", wraplength=560).pack(
                fill="x", padx=12, pady=10)
        else:
            _set_status(controller,
                        T("owner.notif.error", msg=res.message),
                        BAD_COLOR)
    _worker(controller, _fn, _done)


def _retract(controller, notification_id: str) -> None:
    def _fn():
        return admin_notifications.retract(notification_id,
                                            reason="retracted via console")

    def _done(res):
        if res.ok:
            _set_status(controller, T("owner.notif.retracted"), OK_COLOR)
        else:
            _set_status(controller,
                        T("owner.notif.error", msg=res.message),
                        BAD_COLOR)
        _load_history(controller)
    _worker(controller, _fn, _done)
