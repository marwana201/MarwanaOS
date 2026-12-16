"""Owner Console — Notifications tab (Phase D, v2).

Composer (draft / preview / publish / retract), publication history and
delivery statistics for online account notifications. Reuses the admin
auth gate from the Accounts tab — the online administrator session is
shared, the local Owner identity gets no implicit privileges.

v2 toevoegen:
-Geschiedenis: status-filter, zoekbalk, genabbronteer,
  inline stat-panelen, bewerk/dupliceer/verwijder-acties.
- Composer: char-tellers, expires/schedule presets, draft-resume.

All backend calls run on worker threads via
``core.connected.admin_notifications``; results return through
``window.after(0, ...)``.
"""

from __future__ import annotations

import threading
from datetime import datetime, timedelta, timezone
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
HISTORY_STATUSES = ["", "draft", "scheduled", "published", "retracted",
                    "cancelled"]

STATUS_COLORS = {"published": OK_COLOR, "draft": MUTED_COLOR,
                 "scheduled": WARN_COLOR, "retracted": BAD_COLOR,
                 "cancelled": BAD_COLOR}
STATUS_STRIP = {"published": "#2E7D4F", "draft": "#3A4A5C",
                "scheduled": "#8A6D1F", "retracted": "#8A3030",
                "cancelled": "#8A3030"}
PRIORITY_COLORS = {"low": "#5A7A9A", "normal": MUTED_COLOR,
                   "high": WARN_COLOR, "critical": BAD_COLOR}
TITLE_MAX = 140
BODY_MAX = 4000


def T(key: str, **values: Any) -> str:
    return tr(key, **values)


def _state(controller) -> dict[str, Any]:
    state = getattr(controller, "_notif_state", None)
    if state is None:
        state = {"history": [], "draft_id": None, "preview": None,
                 "selected_id": None, "stats": None, "armed": None,
                 "status_filter": "", "search": ""}
        controller._notif_state = state
    return state


def _fmt_ts(value: Any) -> str:
    """ISO-datetime -> 'DD-MM HH:MM' (UTC)."""
    if not value:
        return "—"
    try:
        dt = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
        return dt.astimezone(timezone.utc).strftime("%d-%m %H:%M")
    except (ValueError, TypeError):
        return str(value)[:16]


def _iso_in(delta: timedelta) -> str:
    return (datetime.now(timezone.utc) + delta).strftime(
        "%Y-%m-%d %H:%M")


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
                        width=460)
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
    head = ctk.CTkFrame(parent, fg_color="transparent")
    head.pack(fill="x", padx=16, pady=(14, 4))
    ctk.CTkLabel(head, text=T("owner.notif.composer"),
                 font=("Segoe UI", 12, "bold"),
                 text_color=TEXT_COLOR, anchor="w").pack(side="left")
    dirty_lbl = ctk.CTkLabel(head, text="", font=("Segoe UI", 9),
                             text_color=WARN_COLOR, anchor="w")
    dirty_lbl.pack(side="left", padx=(10, 0))

    form = ctk.CTkFrame(parent, fg_color="transparent")
    form.pack(fill="both", expand=True, padx=16, pady=(0, 10))

    def _lbl(key):
        return ctk.CTkLabel(form, text=T(key), font=("Segoe UI", 9, "bold"),
                            text_color=MUTED_COLOR, anchor="w")

    title_row = ctk.CTkFrame(form, fg_color="transparent")
    title_row.pack(fill="x")
    _lbl("owner.notif.f.title").pack(side="left")
    title_count = ctk.CTkLabel(title_row, text=f"0/{TITLE_MAX}",
                               font=("Segoe UI", 8), text_color=MUTED_COLOR)
    title_count.pack(side="right")
    title_var = ctk.StringVar()
    title_entry = ctk.CTkEntry(form, textvariable=title_var, height=32,
                 fg_color="#0D1724", border_color=BORDER_COLOR,
                 font=("Segoe UI", 11))
    title_entry.pack(fill="x")
    from core import text_limits
    text_limits.guard_paste(title_entry, "title")

    body_head = ctk.CTkFrame(form, fg_color="transparent")
    body_head.pack(fill="x", pady=(8, 0))
    _lbl("owner.notif.f.body").pack(side="left")
    body_count = ctk.CTkLabel(body_head, text=f"0/{BODY_MAX}",
                              font=("Segoe UI", 8), text_color=MUTED_COLOR)
    body_count.pack(side="right")
    body_txt = ctk.CTkTextbox(form, height=100, fg_color="#0D1724",
                              border_color=BORDER_COLOR,
                              font=("Segoe UI", 11), text_color=TEXT_COLOR,
                              wrap="word")
    body_txt.pack(fill="x")
    text_limits.guard_paste(body_txt, "notification_body")

    # --- Sjablonen: 1-klik invullen ---
    tpl_row = ctk.CTkFrame(form, fg_color="transparent")
    tpl_row.pack(fill="x", pady=(6, 0))
    ctk.CTkLabel(tpl_row, text=T("owner.notif.templates"),
                 font=("Segoe UI", 8, "bold"), text_color=MUTED_COLOR
                 ).pack(side="left", padx=(0, 6))
    for tpl_key in ("bugfix", "maintenance", "update", "release"):
        ctk.CTkButton(
            tpl_row, text=T(f"owner.notif.tpl.{tpl_key}"), width=78,
            height=22, corner_radius=5, fg_color="transparent",
            hover_color="#16283C", text_color=MUTED_COLOR,
            font=("Segoe UI", 9),
            command=lambda k=tpl_key: _apply_template(controller, k)
            ).pack(side="left", padx=(0, 4))

    def _update_counters(_e=None) -> None:
        t = len(title_var.get())
        b = len(body_txt.get("1.0", "end-1c"))
        title_count.configure(
            text=f"{t}/{TITLE_MAX}",
            text_color=BAD_COLOR if t > TITLE_MAX else MUTED_COLOR)
        body_count.configure(
            text=f"{b}/{BODY_MAX}",
            text_color=BAD_COLOR if b > BODY_MAX else MUTED_COLOR)
    title_var.trace_add("write", _update_counters)
    body_txt.bind("<<Paste>>", lambda _e: parent.after(10, _update_counters))
    def _body_key(_e=None):
        _update_counters()
        _composer_changed(controller)
    body_txt.bind("<KeyRelease>", _body_key)
    # Ctrl+Enter = concept opslaan (vanuit titel én body)
    def _ctrl_enter(_e):
        if _e.state & 0x4:   # Ctrl
            _save_draft(controller)
            return "break"
        return None
    title_entry.bind("<Control-Return>", _ctrl_enter)
    body_txt.bind("<Control-Return>", _ctrl_enter)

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
    prio_menu = ctk.CTkOptionMenu(
        row, values=PRIORITIES, variable=prio_var, width=110, height=28,
        fg_color="#0D1724", button_color=ACCENT,
        button_hover_color=ACCENT_HOVER, text_color=TEXT_COLOR,
        font=("Segoe UI", 10))
    prio_menu.pack(side="left", padx=(8, 0))

    # Prioriteit-uitleg onder de keuzemenu
    prio_hint = ctk.CTkLabel(form, text=T("owner.notif.prio.hint"),
                             font=("Segoe UI", 8), text_color=MUTED_COLOR,
                             anchor="w", wraplength=420, justify="left")
    prio_hint.pack(fill="x", pady=(2, 0))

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

    # --- Verloopt presets ---
    exp_row = ctk.CTkFrame(form, fg_color="transparent")
    exp_row.pack(fill="x", pady=(8, 0))
    _lbl("owner.notif.f.expires").pack(side="left")
    expires_var = ctk.StringVar()
    expires_entry = ctk.CTkEntry(exp_row, textvariable=expires_var, width=140,
                 height=26, placeholder_text="YYYY-MM-DD HH:MM",
                 fg_color="#0D1724", border_color=BORDER_COLOR,
                 font=("Segoe UI", 10))
    expires_entry.pack(side="left", padx=(6, 0))
    text_limits.guard_paste(expires_entry, "title")
    for label, delta in (("+1u", timedelta(hours=1)),
                         ("+24u", timedelta(hours=24)),
                         ("+7d", timedelta(days=7)),
                         ("+30d", timedelta(days=30)),
                         ("∞", None)):
        ctk.CTkButton(
            exp_row, text=label, width=34, height=24, corner_radius=5,
            fg_color="transparent", hover_color="#16283C",
            text_color=MUTED_COLOR, font=("Segoe UI", 9),
            command=lambda d=delta: expires_var.set(
                "" if d is None else _iso_in(d))).pack(side="left", padx=(4, 0))

    # --- Inplannen presets ---
    sch_row = ctk.CTkFrame(form, fg_color="transparent")
    sch_row.pack(fill="x", pady=(6, 0))
    _lbl("owner.notif.f.scheduled").pack(side="left")
    sched_var = ctk.StringVar()
    sched_entry = ctk.CTkEntry(sch_row, textvariable=sched_var, width=140,
                 height=26, placeholder_text="YYYY-MM-DD HH:MM (UTC)",
                 fg_color="#0D1724", border_color=BORDER_COLOR,
                 font=("Segoe UI", 10))
    sched_entry.pack(side="left", padx=(6, 0))
    text_limits.guard_paste(sched_entry, "title")
    for label, delta in (("Nu", timedelta(0)),
                         ("+1u", timedelta(hours=1)),
                         ("+24u", timedelta(hours=24)),
                         ("+7d", timedelta(days=7)),
                         ("✕", None)):
        ctk.CTkButton(
            sch_row, text=label, width=34, height=24, corner_radius=5,
            fg_color="transparent", hover_color="#16283C",
            text_color=MUTED_COLOR, font=("Segoe UI", 9),
            command=lambda d=delta: sched_var.set(
                "" if d is None else _iso_in(d))).pack(side="left", padx=(4, 0))
    ctk.CTkLabel(sch_row, text=T("owner.notif.f.scheduled_hint"),
                 font=("Segoe UI", 8), text_color=MUTED_COLOR,
                 anchor="w").pack(side="left", padx=(8, 0))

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
                 anchor="w", wraplength=400, justify="left").pack(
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
    # Live "zo zien gebruikers het"-kaart
    live_head = ctk.CTkFrame(preview_box, fg_color="transparent")
    live_head.pack(fill="x", padx=10, pady=(8, 2))
    live_cat = ctk.CTkLabel(live_head, text="", font=("Segoe UI", 8, "bold"),
                            text_color="#0D1724", corner_radius=4,
                            fg_color=MUTED_COLOR)
    live_cat.pack(side="left")
    live_prio = ctk.CTkLabel(live_head, text="", font=("Segoe UI", 8, "bold"),
                             text_color=MUTED_COLOR)
    live_prio.pack(side="left", padx=(6, 0))
    ctk.CTkLabel(live_head, text=T("owner.notif.preview.live"),
                 font=("Segoe UI", 8), text_color=MUTED_COLOR
                 ).pack(side="right")
    live_title = ctk.CTkLabel(preview_box, text=T("owner.notif.preview.ph"),
                              font=("Segoe UI", 11, "bold"),
                              text_color=TEXT_COLOR, anchor="w",
                              wraplength=400, justify="left")
    live_title.pack(fill="x", padx=10)
    live_body = ctk.CTkLabel(preview_box, text="", font=("Segoe UI", 10),
                             text_color=MUTED_COLOR, anchor="w",
                             wraplength=400, justify="left")
    live_body.pack(fill="x", padx=10, pady=(0, 4))
    preview_lbl = ctk.CTkLabel(preview_box, text="", font=("Segoe UI", 10),
                               text_color=TEXT_COLOR, anchor="w",
                               justify="left", wraplength=400)
    preview_lbl.pack(fill="x", padx=10, pady=(0, 8))

    state["composer"] = {
        "title": title_var, "body": body_txt, "cat": cat_var,
        "prio": prio_var, "mode": mode_var, "targets": targets_var,
        "expires": expires_var, "scheduled": sched_var,
        "preview_box": preview_box,
        "preview_lbl": preview_lbl,
        "counters": (title_count, body_count),
        "dirty_lbl": dirty_lbl,
        "live": (live_cat, live_prio, live_title, live_body),
        "toggle_targets": _toggle_targets,
        "update_counters": _update_counters,
    }
    # Live-preview + dirty-tracking op alle composer-velden
    for var in (title_var, cat_var, prio_var, mode_var, targets_var,
                expires_var, sched_var):
        var.trace_add("write", lambda *_: _composer_changed(controller))
    _composer_changed(controller)

    status_lbl = ctk.CTkLabel(parent, text="", font=("Segoe UI", 10),
                              text_color=MUTED_COLOR, anchor="w",
                              wraplength=420, justify="left")
    status_lbl.pack(fill="x", padx=16, pady=(0, 4))
    state["composer_status"] = status_lbl

    btns = ctk.CTkFrame(parent, fg_color="transparent")
    btns.pack(fill="x", padx=16, pady=(0, 14))
    for key, cmd in (
            ("owner.notif.btn.draft", lambda: _save_draft(controller)),
            ("owner.notif.btn.save_preview",
             lambda: _save_and_preview(controller)),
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

CATEGORY_COLORS = {"system": "#5A7A9A", "security": BAD_COLOR,
                   "account": "#7A5AA0", "announcement": OK_COLOR,
                   "update": WARN_COLOR, "maintenance": MUTED_COLOR,
                   "general": ACCENT}

TEMPLATES = {
    "bugfix":      {"cat": "system", "prio": "normal",
                    "title": "owner.notif.tpl.bugfix.title",
                    "body": "owner.notif.tpl.bugfix.body"},
    "maintenance": {"cat": "maintenance", "prio": "normal",
                    "title": "owner.notif.tpl.maintenance.title",
                    "body": "owner.notif.tpl.maintenance.body"},
    "update":      {"cat": "update", "prio": "high",
                    "title": "owner.notif.tpl.update.title",
                    "body": "owner.notif.tpl.update.body"},
    "release":     {"cat": "announcement", "prio": "high",
                    "title": "owner.notif.tpl.release.title",
                    "body": "owner.notif.tpl.release.body"},
}


def _apply_template(controller, tpl_key: str) -> None:
    """Vul de composer met een sjabloon (wordt NIET automatisch
    opgeslagen — eerst nakijken)."""
    state = _state(controller)
    c = state.get("composer")
    tpl = TEMPLATES.get(tpl_key)
    if not c or not tpl:
        return
    state["draft_id"] = None
    state["preview"] = None
    c["title"].set(T(tpl["title"]))
    c["body"].delete("1.0", "end")
    c["body"].insert("1.0", T(tpl["body"]))
    c["cat"].set(tpl["cat"])
    c["prio"].set(tpl["prio"])
    c["mode"].set("all")
    if c.get("toggle_targets"):
        c["toggle_targets"]()
    c["targets"].set("")
    c["expires"].set("")
    c["scheduled"].set("")
    c["preview_lbl"].configure(text="")
    if c.get("update_counters"):
        c["update_counters"]()
    _composer_changed(controller)


def _composer_snapshot(controller) -> dict[str, Any]:
    c = _state(controller).get("composer") or {}
    if not c:
        return {}
    return {
        "title": c["title"].get(),
        "body": c["body"].get("1.0", "end"),
        "cat": c["cat"].get(), "prio": c["prio"].get(),
        "mode": c["mode"].get(), "targets": c["targets"].get(),
        "expires": c["expires"].get(), "scheduled": c["scheduled"].get(),
        "draft_id": _state(controller).get("draft_id"),
    }


def _mark_composer_clean(controller) -> None:
    _state(controller)["composer_snapshot"] = _composer_snapshot(controller)


def _composer_changed(controller) -> None:
    """Live-preview verversen + dirty-indicator bijwerken."""
    state = _state(controller)
    c = state.get("composer")
    if not c:
        return
    _refresh_live_preview(controller)
    dirty_lbl = c.get("dirty_lbl")
    if dirty_lbl is None or not dirty_lbl.winfo_exists():
        return
    snap = state.get("composer_snapshot")
    if snap is None:
        dirty_lbl.configure(text="")
        return
    dirty = _composer_snapshot(controller) != snap
    dirty_lbl.configure(
        text=T("owner.notif.dirty") if dirty else "")


def _refresh_live_preview(controller) -> None:
    """Toon live hoe de melding bij gebruikers eruitziet."""
    state = _state(controller)
    c = state.get("composer")
    live = c.get("live") if c else None
    if not live:
        return
    live_cat, live_prio, live_title, live_body = live
    if not live_cat.winfo_exists():
        return
    cat = c["cat"].get()
    prio = c["prio"].get()
    has_title = bool(c["title"].get().strip())
    title = c["title"].get().strip() or T("owner.notif.preview.ph")
    body = c["body"].get("1.0", "end").strip()
    live_cat.configure(text=cat.upper(),
                       fg_color=CATEGORY_COLORS.get(cat, ACCENT))
    live_prio.configure(
        text=T(f"owner.notif.prio.{prio}").upper(),
        text_color=PRIORITY_COLORS.get(prio, MUTED_COLOR))
    live_title.configure(text=title,
                         text_color=TEXT_COLOR if has_title
                         else MUTED_COLOR)
    live_body.configure(text=body if body else "",
                        text_color=TEXT_COLOR if body else MUTED_COLOR)


def _parse_dt(value: str):
    """'YYYY-MM-DD HH:MM' of ISO -> datetime (naive UTC), 'invalid',
    of None bij leeg."""
    v = (value or "").strip()
    if not v:
        return None
    try:
        dt = datetime.fromisoformat(v.replace(" ", "T"))
        # velden worden als UTC ingevoerd — tz-info strippen zodat
        # de vergelijking met `now` (naive) nooit TypeError geeft
        return dt.replace(tzinfo=None)
    except ValueError:
        return "invalid"


def _validate_dates(controller) -> bool:
    """Ongeldige of verstreken verval-/planmoment => blokkade."""
    c = _state(controller)["composer"]
    now = datetime.now(timezone.utc).replace(tzinfo=None)
    for var, key in ((c["expires"], "owner.notif.f.expires"),
                     (c["scheduled"], "owner.notif.f.scheduled")):
        dt = _parse_dt(var.get())
        if dt == "invalid":
            _set_status(controller,
                        T("owner.notif.err.bad_date", field=T(key)),
                        BAD_COLOR)
            return False
        if dt is not None and dt < now:
            _set_status(controller,
                        T("owner.notif.err.past_date", field=T(key)),
                        WARN_COLOR)
            return False
    return True


def _composer_payload(controller) -> dict[str, Any] | None:
    c = _state(controller)["composer"]
    title = c["title"].get().strip()
    body = c["body"].get("1.0", "end").strip()
    if not title or not body:
        return None
    if len(title) > TITLE_MAX or len(body) > BODY_MAX:
        return None
    mode = c["mode"].get()
    if mode == "all":
        # Lege lijst i.p.v. None: update_draft kan zo bestaande
        # target_user_ids thật sự wissen (None wordt overgeslagen).
        targets = []
    else:
        targets = [t.strip() for t in c["targets"].get().split(",")
                   if t.strip()]
        if not targets:
            return None
    expires = c["expires"].get().strip() or None
    scheduled = c["scheduled"].get().strip() or None
    return {"title": title, "body": body, "category": c["cat"].get(),
            "priority": c["prio"].get(), "targeting_mode": mode,
            "target_user_ids": targets, "expires_at": expires,
            "scheduled_at": scheduled}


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


def _save_and_preview(controller) -> None:
    """Opslaan én direct het voorbeeld draaien."""
    _state(controller)["want_preview"] = True
    _save_draft(controller)


def _save_draft(controller) -> None:
    payload = _composer_payload(controller)
    if payload is None:
        _set_status(controller, T("owner.notif.err.required"), BAD_COLOR)
        return
    if not _validate_dates(controller):
        return
    _set_status(controller, T("owner.notif.working"))
    state = _state(controller)
    draft_id = state.get("draft_id")

    def _fn():
        if draft_id:
            return admin_notifications.update_draft(draft_id, **payload)
        return admin_notifications.create_draft(**payload)

    def _done(res):
        if res.ok and isinstance(res.data, dict):
            state["draft_id"] = res.data.get("id") or draft_id
            state["preview"] = None
            c = state.get("composer")
            if c:
                c["preview_lbl"].configure(text="")
            _mark_composer_clean(controller)
            _set_status(controller, T("owner.notif.draft_saved"), OK_COLOR)
            _load_history(controller)
            if state.pop("want_preview", False):
                _preview(controller)
        else:
            state.pop("want_preview", None)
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
    if not _validate_dates(controller):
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
            admin_notifications.update_draft(draft_id, **payload)
        return admin_notifications.preview(draft_id)

    def _done(res):
        if res.ok and isinstance(res.data, dict):
            state["preview"] = res.data
            c = state["composer"]
            p = res.data
            reasons = p.get("exclusion_reasons") or {}
            excl_txt = ""
            if reasons:
                excl_txt = "  ·  " + T(
                    "owner.notif.preview.excl",
                    reasons=", ".join(f"{k}:{v}" for k, v in
                                      sorted(reasons.items())))
            c["preview_lbl"].configure(text=(
                T("owner.notif.preview.result",
                  mode=T(f"owner.notif.mode.{p.get('targeting_mode','all')}"),
                  eligible=p.get("eligible_count", 0),
                  excluded=p.get("excluded_count", 0)) + excl_txt))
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
    c["scheduled"].set("")
    c["preview_lbl"].configure(text="")
    if "counters" in c:
        c["counters"][0].configure(text=f"0/{TITLE_MAX}",
                                   text_color=MUTED_COLOR)
        c["counters"][1].configure(text=f"0/{BODY_MAX}",
                                   text_color=MUTED_COLOR)
    if c.get("toggle_targets"):
        c["toggle_targets"]()   # verberg targets-frame bij mode=all
    state["draft_id"] = None
    state["preview"] = None
    _mark_composer_clean(controller)


def _fill_composer(controller, n: dict[str, Any], *, as_draft: bool) -> None:
    """Laad een history-item in de composer. as_draft=True => bewerken
    (update_draft), False => dupliceren als nieuw concept."""
    state = _state(controller)
    c = state.get("composer")
    if not c:
        return
    _clear_composer(controller)
    c = state["composer"]
    c["title"].set(str(n.get("title", "")))
    c["body"].delete("1.0", "end")
    c["body"].insert("1.0", str(n.get("body", "")))
    c["cat"].set(str(n.get("category", "announcement")))
    c["prio"].set(str(n.get("priority", "normal")))
    c["mode"].set(str(n.get("targeting_mode", "all")))
    if c.get("toggle_targets"):
        c["toggle_targets"]()
    targets = n.get("target_user_ids") or []
    c["targets"].set(", ".join(str(t) for t in targets))
    c["expires"].set(str(n.get("expires_at") or "").replace("T", " ")[:16])
    c["scheduled"].set(str(n.get("scheduled_at") or "").replace("T", " ")[:16])
    state["draft_id"] = n.get("id") if as_draft else None
    state["preview"] = None
    if c.get("update_counters"):
        c["update_counters"]()
    if as_draft:
        # geladen concept = Schonere baseline (geen dirty-markering)
        _mark_composer_clean(controller)
    _set_status(controller,
                T("owner.notif.draft.loaded") if as_draft
                else T("owner.notif.draft.duplicated"), OK_COLOR)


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

    # filter-toolbar: status-chips + zoekbalk
    bar = ctk.CTkFrame(parent, fg_color="transparent")
    bar.pack(fill="x", pady=(0, 6))
    state.setdefault("status_filter", "")
    state.setdefault("page", 1)
    chips_row = ctk.CTkFrame(bar, fg_color="transparent")
    chips_row.pack(side="left")
    state["chips"] = {}
    chip_labels = [T("owner.notif.filter.all")] + [
        T(f"owner.notif.status.{s}") for s in HISTORY_STATUSES[1:]]
    chip_statuses = HISTORY_STATUSES
    for label, st in zip(chip_labels, chip_statuses):
        active = st == state["status_filter"]
        btn = ctk.CTkButton(
            chips_row, text=label, width=86, height=26, corner_radius=13,
            fg_color=ACCENT if active else "transparent",
            hover_color=ACCENT_HOVER if active else "#16283C",
            text_color=TEXT_COLOR if active else MUTED_COLOR,
            font=("Segoe UI", 9),
            command=lambda s=st: _select_status_chip(controller, s))
        btn.pack(side="left", padx=(0, 4))
        state["chips"][st] = btn
    # categorie-filter (client-side, binnen de geladen pagina)
    state.setdefault("cat_filter", "")
    cat_labels = [T("owner.notif.cat.all")] + [
        T(f"owner.notif.cat.{c}") for c in CATEGORIES]
    cat_var = ctk.StringVar(value="")
    if state["cat_filter"] in CATEGORIES:
        cat_var.set(cat_labels[CATEGORIES.index(state["cat_filter"]) + 1])
    state["cat_var"] = cat_var
    cat_menu = ctk.CTkOptionMenu(
        bar, values=cat_labels, variable=state["cat_var"], width=120,
        height=26, fg_color="#0D1724", button_color=ACCENT,
        button_hover_color=ACCENT_HOVER, text_color=TEXT_COLOR,
        font=("Segoe UI", 9),
        command=lambda _v: _on_cat_filter(controller))
    cat_menu.pack(side="right", padx=(0, 6))
    state["search_var"] = ctk.StringVar()
    search = ctk.CTkEntry(bar, textvariable=state["search_var"], width=200,
                          height=28, placeholder_text=T(
                              "owner.notif.filter.search"),
                          fg_color="#0D1724", border_color=BORDER_COLOR,
                          font=("Segoe UI", 10))
    search.pack(side="left", padx=(8, 0), fill="x", expand=True)
    search.bind("<KeyRelease>", lambda _e: _repaint_history(controller))

    # auto-verversen toggle (30s) in de history-header
    state["auto_refresh"] = state.get("auto_refresh", False)
    auto_btn = ctk.CTkButton(
        top, text=T("owner.notif.auto"), width=80, height=24,
        corner_radius=12, font=("Segoe UI", 9),
        fg_color=ACCENT if state["auto_refresh"] else "transparent",
        hover_color=ACCENT_HOVER if state["auto_refresh"] else "#16283C",
        text_color=TEXT_COLOR if state["auto_refresh"] else MUTED_COLOR,
        command=lambda: _toggle_auto_refresh(controller))
    auto_btn.pack(side="right")
    state["auto_btn"] = auto_btn
    if state["auto_refresh"]:
        # evict een eventueel nog lopende timer uit een vorige render
        old = state.pop("auto_after", None)
        if old is not None:
            try:
                controller.window.after_cancel(old)
            except Exception:
                pass
        _schedule_auto_refresh(controller)

    list_card = ctk.CTkFrame(parent, fg_color=CARD_BG, corner_radius=8,
                             border_width=1, border_color=BORDER_COLOR)
    list_card.pack(fill="both", expand=True)
    # pager onderaan (packed vóór de scroll => blijft onder)
    pager = ctk.CTkFrame(list_card, fg_color="transparent")
    pager.pack(side="bottom", fill="x", padx=8, pady=(0, 6))
    state["pager_prev"] = ctk.CTkButton(
        pager, text="‹", width=34, height=26, corner_radius=5,
        fg_color="transparent", hover_color="#16283C",
        text_color=MUTED_COLOR, font=("Segoe UI", 12, "bold"),
        command=lambda: _change_page(controller, -1))
    state["pager_prev"].pack(side="left")
    state["pager_lbl"] = ctk.CTkLabel(pager, text="", font=("Segoe UI", 9),
                                      text_color=MUTED_COLOR)
    state["pager_lbl"].pack(side="left", expand=True)
    state["pager_next"] = ctk.CTkButton(
        pager, text="›", width=34, height=26, corner_radius=5,
        fg_color="transparent", hover_color="#16283C",
        text_color=MUTED_COLOR, font=("Segoe UI", 12, "bold"),
        command=lambda: _change_page(controller, 1))
    state["pager_next"].pack(side="right")
    scroll = ctk.CTkScrollableFrame(list_card, fg_color="transparent")
    scroll.pack(fill="both", expand=True, padx=8, pady=8)
    state["history_frame"] = scroll
    ctk.CTkLabel(scroll, text=T("owner.notif.history.loading"),
                 font=("Segoe UI", 10), text_color=MUTED_COLOR,
                 anchor="w").pack(anchor="w", padx=8, pady=8)


def _select_status_chip(controller, status: str) -> None:
    """Status-chip klik: filter meegeven aan de API + chips restylen."""
    state = _state(controller)
    state["status_filter"] = status
    state["page"] = 1
    for st, btn in state.get("chips", {}).items():
        active = st == status
        btn.configure(
            fg_color=ACCENT if active else "transparent",
            hover_color=ACCENT_HOVER if active else "#16283C",
            text_color=TEXT_COLOR if active else MUTED_COLOR)
    _load_history(controller)


def _change_page(controller, delta: int) -> None:
    state = _state(controller)
    state["page"] = max(1, state.get("page", 1) + delta)
    _load_history(controller)


def _on_cat_filter(controller) -> None:
    state = _state(controller)
    labels = [T("owner.notif.cat.all")] + [
        T(f"owner.notif.cat.{c}") for c in CATEGORIES]
    try:
        idx = labels.index(state["cat_var"].get())
        state["cat_filter"] = "" if idx == 0 else CATEGORIES[idx - 1]
    except ValueError:
        state["cat_filter"] = ""
    _repaint_history(controller)


def _toggle_auto_refresh(controller) -> None:
    state = _state(controller)
    state["auto_refresh"] = not state.get("auto_refresh", False)
    btn = state.get("auto_btn")
    if btn is not None and btn.winfo_exists():
        on = state["auto_refresh"]
        btn.configure(
            fg_color=ACCENT if on else "transparent",
            hover_color=ACCENT_HOVER if on else "#16283C",
            text_color=TEXT_COLOR if on else MUTED_COLOR)
    if state["auto_refresh"]:
        _schedule_auto_refresh(controller)
    else:
        aid = state.pop("auto_after", None)
        if aid is not None:
            try:
                controller.window.after_cancel(aid)
            except Exception:
                pass


def _schedule_auto_refresh(controller) -> None:
    """Volgende auto-fetch over 30s inplannen (alleen als de
    history-pane nog bestaat)."""
    state = _state(controller)
    frame = state.get("history_frame")
    if not state.get("auto_refresh") or frame is None \
            or not frame.winfo_exists():
        return

    def _tick():
        state["auto_after"] = None
        if not state.get("auto_refresh"):
            return
        _load_history(controller)
        _schedule_auto_refresh(controller)

    state["auto_after"] = controller.window.after(30000, _tick)


def _visible_items(state) -> list[dict[str, Any]]:
    q = (state.get("search") or "").strip().lower()
    cat = state.get("cat_filter") or ""
    items = state.get("history") or []
    if cat:
        items = [n for n in items if n.get("category") == cat]
    if not q:
        return items
    return [n for n in items
            if q in str(n.get("title", "")).lower()
            or q in str(n.get("body", "")).lower()
            or q in str(n.get("category", "")).lower()
            or q in str(n.get("status", "")).lower()]


def _repaint_history(controller) -> None:
    """Her-teken de history-lijst zonder opnieuw te fetchen
    (voor zoekfilter)."""
    state = _state(controller)
    state["search"] = state["search_var"].get()
    frame = state.get("history_frame")
    if frame is None or not frame.winfo_exists():
        return
    for child in frame.winfo_children():
        child.destroy()
    items = _visible_items(state)
    if not items:
        ctk.CTkLabel(frame,
                     text=T("owner.notif.history.empty_filter"),
                     font=("Segoe UI", 10), text_color=MUTED_COLOR,
                     anchor="w").pack(anchor="w", padx=8, pady=8)
        return
    for n in items:
        _paint_history_row(controller, frame, n)


def _load_history(controller) -> None:
    state = _state(controller)
    frame = state.get("history_frame")
    if frame is None or not frame.winfo_exists():
        return

    page_size = 50

    def _fn():
        return admin_notifications.history(
            status=state.get("status_filter") or None,
            page=state.get("page", 1), page_size=page_size)

    def _done(res):
        if not frame.winfo_exists():
            return
        if not res.ok:
            for child in frame.winfo_children():
                child.destroy()
            ctk.CTkLabel(frame, text=T("owner.notif.error",
                                       msg=res.message),
                         font=("Segoe UI", 10),
                         text_color=BAD_COLOR, anchor="w",
                         wraplength=460, justify="left").pack(
                anchor="w", padx=8, pady=8)
            return
        items = res.data if isinstance(res.data, list) else []
        state["history"] = items
        # pager-state bijwerken
        page = state.get("page", 1)
        lbl = state.get("pager_lbl")
        if lbl is not None and lbl.winfo_exists():
            lbl.configure(text=T("owner.notif.page", page=page))
        pv, nx = state.get("pager_prev"), state.get("pager_next")
        if pv is not None and pv.winfo_exists():
            pv.configure(state="disabled" if page <= 1 else "normal")
        if nx is not None and nx.winfo_exists():
            nx.configure(state="normal" if len(items) >= page_size
                         else "disabled")
        _repaint_history(controller)
    _worker(controller, _fn, _done)


def _paint_history_row(controller, parent, n: dict[str, Any]) -> None:
    state = _state(controller)
    status = str(n.get("status", ""))
    nid = n.get("id")

    # Linker status-streep + rij-card
    holder = ctk.CTkFrame(parent, fg_color="transparent")
    holder.pack(fill="x", pady=3)
    strip = ctk.CTkFrame(holder, fg_color=STATUS_STRIP.get(status, "#3A4A5C"),
                         corner_radius=3, width=4)
    strip.pack(side="left", fill="y", padx=(0, 6))
    row = ctk.CTkFrame(holder, fg_color="#0D1724", corner_radius=6,
                       border_width=1, border_color=BORDER_COLOR)
    row.pack(side="left", fill="x", expand=True)

    top = ctk.CTkFrame(row, fg_color="transparent")
    top.pack(fill="x", padx=10, pady=(8, 2))
    ctk.CTkLabel(top, text=str(n.get("title", ""))[:80],
                 font=("Segoe UI", 10, "bold"), text_color=TEXT_COLOR,
                 anchor="w").pack(side="left", fill="x", expand=True)
    ctk.CTkLabel(top, text=T(f"owner.notif.status.{status}").upper()
                 if status else "?",
                 font=("Segoe UI", 8, "bold"),
                 text_color=STATUS_COLORS.get(status, MUTED_COLOR)).pack(
        side="right", padx=(8, 0))

    rc = n.get("recipient_count")
    rc_txt = f" · {rc}" if isinstance(rc, int) else ""
    meta = ctk.CTkFrame(row, fg_color="transparent")
    meta.pack(fill="x", padx=10, pady=(0, 2))
    prio_key = f"owner.notif.prio.{n.get('priority', 'normal')}"
    ctk.CTkLabel(
        meta,
        text=(f"{n.get('category','')} · {T(prio_key)} · "
              f"{_fmt_ts(n.get('created_at'))}{rc_txt}"),
        font=("Segoe UI", 8), text_color=MUTED_COLOR,
        anchor="w").pack(side="left")
    if n.get("scheduled_at"):
        ctk.CTkLabel(meta, text=T("owner.notif.scheduled_at",
                                  ts=_fmt_ts(n.get("scheduled_at"))),
                     font=("Segoe UI", 8), text_color=WARN_COLOR,
                     anchor="w").pack(side="left", padx=(10, 0))
    if n.get("expires_at"):
        ctk.CTkLabel(meta, text=T("owner.notif.expires_at",
                                  ts=_fmt_ts(n.get("expires_at"))),
                     font=("Segoe UI", 8), text_color=MUTED_COLOR,
                     anchor="w").pack(side="left", padx=(10, 0))

    # detail-pane (verborgen tot klik): body, timestamps, stats, ID
    detail_key = nid if nid else f"_row{id(n)}"
    detail_pane = ctk.CTkFrame(row, fg_color="#0A1420", corner_radius=4,
                               height=0)
    state.setdefault("detail_panes", {})[detail_key] = detail_pane

    btns = ctk.CTkFrame(row, fg_color="transparent")
    btns.pack(fill="x", padx=10, pady=(4, 8))

    def _mini(key, cmd, color=MUTED_COLOR, hover="#16283C"):
        return ctk.CTkButton(
            btns, text=T(key), height=24, corner_radius=5,
            fg_color="transparent", hover_color=hover,
            text_color=color, font=("Segoe UI", 9), command=cmd)

    _mini("owner.notif.btn.details",
          lambda nn=n: _toggle_detail(controller, nn)).pack(side="left")

    # Backend: bewerken/verwijderen kan ALLEEN op status=draft
    # (scheduled/publiced leveren 409); intrekken geldt voor
    # scheduled + published.
    if status == "draft":
        _mini("owner.notif.btn.edit",
              lambda nn=n: _fill_composer(controller, nn,
                                           as_draft=True)
              ).pack(side="left", padx=(6, 0))
        _mini("owner.notif.btn.delete",
              lambda i=nid: _delete_draft(controller, i),
              color=BAD_COLOR, hover="#3A1D1D").pack(side="left", padx=(6, 0))
    _mini("owner.notif.btn.duplicate",
          lambda nn=n: _fill_composer(controller, nn, as_draft=False)
          ).pack(side="left", padx=(6, 0))

    if status in ("scheduled", "published"):
        _mini("owner.notif.btn.retract",
              lambda i=nid: _retract(controller, i),
              color=WARN_COLOR if status == "scheduled" else BAD_COLOR,
              hover="#3A1D1D").pack(side="left", padx=(6, 0))


def _toggle_detail(controller, n: dict[str, Any]) -> None:
    """Details-pane in/uitklappen: volledige body, timestamps,
    bezorgstatistieken en notification-ID."""
    state = _state(controller)
    nid = n.get("id")
    key = nid if nid else f"_row{id(n)}"
    pane = state.get("detail_panes", {}).get(key)
    if pane is None or not pane.winfo_exists():
        return
    if pane.winfo_ismapped():
        pane.pack_forget()
        return
    pane.pack(fill="x", padx=8, pady=(0, 6))
    for child in pane.winfo_children():
        child.destroy()
    _build_detail(controller, pane, n)


def _build_detail(controller, pane, n: dict[str, Any]) -> None:
    # --- volledige body (read-only, selecteerbaar) ---
    body_box = ctk.CTkTextbox(
        pane, height=90, fg_color="#0A1420",
        border_width=1, border_color=BORDER_COLOR,
        font=("Segoe UI", 10), text_color=TEXT_COLOR, wrap="word")
    body_box.insert("1.0", str(n.get("body", "")))
    # geen state="disabled": tekst moet selecteerbaar/copybaar zijn
    body_box.pack(fill="x", padx=10, pady=(8, 4))

    # --- timestamps + metadata ---
    meta_f = ctk.CTkFrame(pane, fg_color="transparent")
    meta_f.pack(fill="x", padx=10, pady=(0, 4))
    rows = [
        (T("owner.notif.detail.created"), n.get("created_at")),
        (T("owner.notif.detail.published"), n.get("published_at")),
        (T("owner.notif.detail.scheduled"), n.get("scheduled_at")),
        (T("owner.notif.detail.expires"), n.get("expires_at")),
        (T("owner.notif.detail.retracted"), n.get("retracted_at")),
    ]
    for label, val in rows:
        line = ctk.CTkFrame(meta_f, fg_color="transparent")
        line.pack(fill="x", pady=1)
        ctk.CTkLabel(line, text=label, font=("Segoe UI", 8, "bold"),
                     text_color=MUTED_COLOR, width=110,
                     anchor="w").pack(side="left")
        ctk.CTkLabel(line, text=_fmt_ts(val) if val else "—",
                     font=("Segoe UI", 8),
                     text_color=TEXT_COLOR, anchor="w").pack(side="left")
    if n.get("retract_reason"):
        ctk.CTkLabel(meta_f,
                     text=T("owner.notif.detail.reason",
                            reason=n.get("retract_reason")),
                     font=("Segoe UI", 8), text_color=WARN_COLOR,
                     anchor="w").pack(fill="x", pady=(2, 0))
    if isinstance(n.get("recipient_count"), int):
        ctk.CTkLabel(meta_f,
                     text=T("owner.notif.detail.recipients",
                            n=n.get("recipient_count")),
                     font=("Segoe UI", 8), text_color=MUTED_COLOR,
                     anchor="w").pack(fill="x", pady=(2, 0))

    # --- bezorgstatistieken (live ophalen) ---
    nid = n.get("id")
    stats_lbl = ctk.CTkLabel(meta_f, text=T("owner.notif.history.loading"),
                             font=("Segoe UI", 9), text_color=MUTED_COLOR,
                             anchor="w", justify="left", wraplength=460)
    stats_lbl.pack(fill="x", pady=(4, 0))

    def _fn():
        return admin_notifications.notification_stats(nid)

    def _done(res):
        if not stats_lbl.winfo_exists():
            return
        if res.ok and isinstance(res.data, dict):
            s = res.data
            stats_lbl.configure(text=T(
                "owner.notif.stats.line",
                total=s.get("total_recipients", 0),
                delivered=s.get("delivered", 0),
                pending=s.get("pending", 0),
                failed=s.get("failed", 0),
                read=s.get("read", 0),
                archived=s.get("archived", 0)))
        else:
            stats_lbl.configure(
                text=T("owner.notif.error", msg=res.message))
    if nid:
        _worker(controller, _fn, _done)
    else:
        stats_lbl.configure(text="—")

    # --- ID + kopiëren ---
    id_row = ctk.CTkFrame(pane, fg_color="transparent")
    id_row.pack(fill="x", padx=10, pady=(2, 8))
    ctk.CTkLabel(id_row, text=T("owner.notif.detail.id", id=str(nid or "—")),
                 font=("Segoe UI", 8), text_color=MUTED_COLOR,
                 anchor="w").pack(side="left")
    if nid:
        def _copy(_e=None, _nid=nid):
            try:
                controller.window.clipboard_clear()
                controller.window.clipboard_append(str(_nid))
                _set_status(controller, T("owner.notif.detail.copied"),
                            OK_COLOR)
            except Exception:
                pass
        ctk.CTkButton(id_row, text=T("owner.notif.detail.copy"),
                      width=80, height=22, corner_radius=5,
                      fg_color="transparent", hover_color="#16283C",
                      text_color=MUTED_COLOR, font=("Segoe UI", 9),
                      command=_copy).pack(side="right")


def _retract(controller, notification_id: str) -> None:
    """Intrekken met twee-klik bevestiging (arm -> confirm)."""
    state = _state(controller)
    armed = state.get("armed")
    if armed == ("retract", notification_id):
        state["armed"] = None
    else:
        state["armed"] = ("retract", notification_id)
        _set_status(controller, T("owner.notif.retract.confirm"), WARN_COLOR)
        return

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


def _delete_draft(controller, notification_id: str) -> None:
    """Concept verwijderen met twee-klik bevestiging."""
    state = _state(controller)
    armed = state.get("armed")
    if armed == ("delete", notification_id):
        state["armed"] = None
        if state.get("draft_id") == notification_id:
            state["draft_id"] = None
            state["preview"] = None
    else:
        state["armed"] = ("delete", notification_id)
        _set_status(controller, T("owner.notif.delete.confirm"), WARN_COLOR)
        return

    def _fn():
        return admin_notifications.delete_draft(notification_id)

    def _done(res):
        if res.ok:
            _set_status(controller, T("owner.notif.deleted"), OK_COLOR)
        else:
            _set_status(controller,
                        T("owner.notif.error", msg=res.message),
                        BAD_COLOR)
        _load_history(controller)
    _worker(controller, _fn, _done)
