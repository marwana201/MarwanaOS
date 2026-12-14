"""My Account window (Phase C.1) — sign in, register and manage the
online MarwanaOS account profile.

All backend calls run on worker threads via ``core.connected.profile``
and ``core.connected.auth``; results are marshalled back with
``window.after(0, ...)``. Follows the Scientific Minimalism palette used
by the Owner Console.
"""

from __future__ import annotations

import re
import threading
from typing import Any

import customtkinter as ctk

from core.connected.auth import account_auth
from core.connected.profile import account_profile
from core.i18n import tr
from core.logger import get_logger
from core.window_manager import clear_window_content, register_window
from ui.design import (DANGER, DANGER_SOFT, MUTED, PANEL_ACTIVE, SUCCESS,
                       TEXT, WARNING, style_scroll)

logger = get_logger("MyAccount")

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

_USERNAME_RE = re.compile(r"^[a-z0-9](?:[a-z0-9_.\-]{1,22}[a-z0-9])$")


def T(key: str, **values: Any) -> str:
    return tr(key, **values)


def _offline_message() -> str:
    """Distinguish 'backend still starting' from 'backend unreachable'."""
    try:
        from core.connected import backend_host
        if backend_host.last_state() == "starting":
            return T("acct.err.starting")
    except Exception:
        pass
    return T("acct.err.offline")


def _connected_preview_notice() -> str:
    """Preview notice for builds without a reachable Connect backend.

    Only shown for the shipped localhost default — a user-configured
    remote URL is left to the normal online/offline handling. Returns
    '' when the backend reports online/starting/unknown so dev runs
    with a live backend never see the notice.
    """
    try:
        from urllib.parse import urlparse
        from core.connected import backend_host
        from core.connected.config import get_config
        host = urlparse(get_config().base_url).hostname or ""
        if host not in ("localhost", "127.0.0.1", "::1"):
            return ""
        if backend_host.last_state() in ("online", "starting", "unknown"):
            return ""
        return T("acct.preview.offline")
    except Exception:
        return ""


_active_window: ctk.CTkToplevel | None = None


def open_account_window(app: Any) -> ctk.CTkToplevel:
    """Launch (or focus) the canonical My Account sign-in window.

    Singleton: repeated "Inloggen" clicks across the OS reuse the same
    window instead of stacking duplicates.
    """
    from ui.beta_gate import ensure_beta_ack
    if not ensure_beta_ack("account", parent=app):
        return None
    global _active_window
    existing = _active_window
    if existing is not None:
        try:
            if existing.winfo_exists():
                existing.deiconify()
                existing.lift()
                existing.focus_force()
                return existing
        except Exception:
            pass
        _active_window = None
    window = ctk.CTkToplevel(app)
    _active_window = window
    window.title(T("acct.window.title"))
    window.geometry("560x720")
    window.minsize(480, 620)
    window.configure(fg_color=BG)
    register_window(window, "MY ACCOUNT")
    _AccountController(window, app=app)
    try:
        # <Destroy> propagates from descendants — only reset the
        # singleton when the account window itself is destroyed.
        window.bind("<Destroy>",
                    lambda e: (globals().__setitem__(
                        "_active_window", None)
                        if getattr(e, "widget", None) is window
                        else None), add="+")
    except Exception:
        pass
    return window


class _AccountController:
    def __init__(self, window: ctk.CTkToplevel,
                 app: Any = None) -> None:
        self.window = window
        self.app = app
        self.profile: dict[str, Any] | None = None
        self._auth_state = {"signed_in": account_auth.is_signed_in(),
                            "restoring": account_auth.is_restoring()}
        self._bind_auth_state()
        self._render()

    def _bind_auth_state(self) -> None:
        """Re-render when the shared auth state *transitions* — sign-in,
        sign-out, account switch — or when a background session restore
        starts/finishes. Token refreshes keep the same state and are
        ignored so typing is never interrupted."""
        def _cb(_signed_in: bool) -> None:
            cur = account_auth.is_signed_in()
            restoring = account_auth.is_restoring()
            if cur == self._auth_state["signed_in"] and \
                    restoring == self._auth_state["restoring"]:
                return
            if cur != self._auth_state["signed_in"]:
                # Sign-in/out or account switch — drop the cached profile
                # so the next render reads the new session user.
                self.profile = None
            self._auth_state["signed_in"] = cur
            self._auth_state["restoring"] = restoring
            _post(self.window, self._render)

        account_auth.add_listener(_cb)
        try:
            self.window.bind(
                "<Destroy>",
                lambda e: (account_auth.remove_listener(_cb)
                           if getattr(e, "widget", None) is self.window
                           else None), add="+")
        except Exception:
            pass

    # ------------------------------------------------------------ render
    def _render(self) -> None:
        clear_window_content(self.window)
        # Scrollable: register-formulier (6 velden) en het profile-,
        # edit- en email-blok samen overstijgen de 720px-vensterhoogte —
        # zonder scroll raakten de onderste knoppen onbereikbaar.
        frame = ctk.CTkScrollableFrame(self.window, fg_color="transparent")
        style_scroll(frame)
        frame.pack(fill="both", expand=True, padx=20, pady=20)

        ctk.CTkLabel(frame, text=T("acct.window.title"),
                     font=("Segoe UI", 18, "bold"),
                     text_color=TEXT_COLOR, anchor="w").pack(
            fill="x", pady=(0, 12))

        if account_auth.is_restoring():
            ctk.CTkLabel(frame, text=T("acct.restoring"),
                         font=("Segoe UI", 10), text_color=MUTED_COLOR,
                         anchor="w").pack(fill="x", pady=(0, 8))

        if account_auth.is_signed_in():
            self._render_profile(frame)
        else:
            self._render_auth(frame)

    # ------------------------------------------------- sign in / register
    def _render_auth(self, frame) -> None:
        state = {"mode": "login"}

        card = ctk.CTkFrame(frame, fg_color=CARD_BG, corner_radius=10,
                            border_width=1, border_color=BORDER_COLOR)
        card.pack(fill="both", expand=True)

        tabs = ctk.CTkFrame(card, fg_color="transparent")
        tabs.pack(fill="x", padx=20, pady=(18, 4))
        login_btn = ctk.CTkButton(
            tabs, text=T("acct.auth.login_tab"), height=30, width=140,
            corner_radius=6, fg_color=ACCENT, hover_color=ACCENT_HOVER,
            text_color=TEXT_COLOR, font=("Segoe UI", 10, "bold"))
        reg_btn = ctk.CTkButton(
            tabs, text=T("acct.auth.register_tab"), height=30, width=140,
            corner_radius=6, fg_color="transparent", hover_color="#16283C",
            text_color=MUTED_COLOR, font=("Segoe UI", 10, "bold"))
        login_btn.pack(side="left", padx=(0, 6))
        reg_btn.pack(side="left")

        body = ctk.CTkFrame(card, fg_color="transparent")
        body.pack(fill="both", expand=True, padx=20, pady=(4, 20))

        status_lbl = ctk.CTkLabel(body, text=_connected_preview_notice(),
                                  font=("Segoe UI", 10),
                                  text_color=MUTED_COLOR, wraplength=460,
                                  justify="left")
        submit_btn = ctk.CTkButton(body, height=36, corner_radius=8,
                                   fg_color=ACCENT, hover_color=ACCENT_HOVER,
                                   text_color=TEXT_COLOR,
                                   font=("Segoe UI", 11, "bold"))
        fields: dict[str, ctk.CTkEntry] = {}

        from core import text_limits
        _field_kinds = {"email": "email", "r_email": "email",
                        "password": "password", "r_password": "password",
                        "r_confirm": "password", "username": "username",
                        "display_name": "display_name"}

        def _entry(parent, key, label_key, placeholder_key="", show=None):
            ctk.CTkLabel(parent, text=T(label_key),
                         font=("Segoe UI", 10, "bold"),
                         text_color=MUTED_COLOR, anchor="w").pack(
                fill="x", pady=(8, 2))
            kwargs = dict(
                height=34,
                placeholder_text=T(placeholder_key) if placeholder_key
                else "",
                fg_color="#0D1724", border_color=BORDER_COLOR,
                font=("Segoe UI", 11))
            if show:
                from ui.password_field import password_entry
                holder = password_entry(parent, mask=show, **kwargs)
                holder.pack(fill="x")
                ent = holder.password_entry
            else:
                ent = ctk.CTkEntry(parent, show=show, **kwargs)
                ent.pack(fill="x")
            fields[key] = ent
            kind = _field_kinds.get(key)
            if kind:
                text_limits.guard_paste(ent, kind)
            ent.bind("<Return>", lambda _e: _submit())
            return ent

        login_fields = ctk.CTkFrame(body, fg_color="transparent")
        _entry(login_fields, "email", "acct.f.email", "acct.f.email_ph")
        _entry(login_fields, "password", "acct.f.password",
               "acct.f.password_ph", show="•")

        reg_fields = ctk.CTkFrame(body, fg_color="transparent")
        _entry(reg_fields, "r_email", "acct.f.email", "acct.f.email_ph")
        _entry(reg_fields, "username", "acct.f.username",
               "acct.f.username_ph")
        _entry(reg_fields, "display_name", "acct.f.display_name",
               "acct.f.display_name_ph")
        _entry(reg_fields, "age", "acct.f.age", "acct.f.age_ph")
        _entry(reg_fields, "r_password", "acct.f.password",
               "acct.f.password_ph", show="•")
        _entry(reg_fields, "r_confirm", "acct.f.confirm",
               "acct.f.confirm_ph", show="•")

        avail_lbl = ctk.CTkLabel(reg_fields, text="", font=("Segoe UI", 9),
                                 text_color=MUTED_COLOR, anchor="w")
        avail_lbl.pack(fill="x", pady=(2, 0))

        status_lbl.pack(fill="x", pady=(10, 6))
        submit_btn.pack(fill="x")

        def _paint() -> None:
            is_reg = state["mode"] == "register"
            login_fields.pack_forget()
            reg_fields.pack_forget()
            (reg_fields if is_reg else login_fields).pack(
                fill="x", pady=(4, 0), before=status_lbl)
            submit_btn.configure(
                text=T("acct.auth.register_submit") if is_reg
                else T("acct.auth.login_submit"))
            login_btn.configure(
                fg_color=ACCENT if not is_reg else "transparent",
                text_color=TEXT_COLOR if not is_reg else MUTED_COLOR)
            reg_btn.configure(
                fg_color=ACCENT if is_reg else "transparent",
                text_color=TEXT_COLOR if is_reg else MUTED_COLOR)

        def _set_mode(mode: str) -> None:
            state["mode"] = mode
            _paint()

        login_btn.configure(command=lambda: _set_mode("login"))
        reg_btn.configure(command=lambda: _set_mode("register"))
        _paint()

        # ---- username availability (register mode, debounced) ----
        avail_job = {"id": None}

        def _check_username() -> None:
            # The debounced after(450) can fire after a mode-switch
            # re-render or window destroy — both kill these widgets.
            entry = fields.get("username")
            if entry is None or not entry.winfo_exists() \
                    or not avail_lbl.winfo_exists():
                return
            if state["mode"] != "register":
                return
            name = entry.get().strip()
            if len(name) < 3:
                avail_lbl.configure(text="", text_color=MUTED_COLOR)
                return
            avail_lbl.configure(text=T("acct.auth.checking_username"),
                                text_color=MUTED_COLOR)

            def _work() -> None:
                result = account_profile.username_availability(name)

                def _done() -> None:
                    if not avail_lbl.winfo_exists():
                        return
                    if result.ok and isinstance(result.data, dict):
                        if result.data.get("available"):
                            avail_lbl.configure(
                                text=T("acct.auth.username_free"),
                                text_color=OK_COLOR)
                        else:
                            avail_lbl.configure(
                                text=T("acct.auth.username_taken"),
                                text_color=WARN_COLOR)
                    else:
                        avail_lbl.configure(text="",
                                            text_color=MUTED_COLOR)
                _post(self.window, _done)
            threading.Thread(target=_work, daemon=True).start()

        def _on_username_key(_evt=None) -> None:
            if avail_job["id"]:
                try:
                    self.window.after_cancel(avail_job["id"])
                except Exception:
                    pass
            avail_job["id"] = self.window.after(450, _check_username)

        fields["username"].bind("<KeyRelease>", _on_username_key)

        def _err(msg: str) -> None:
            status_lbl.configure(text=msg, text_color=BAD_COLOR)

        def _local_validate() -> str | None:
            for key, kind in _field_kinds.items():
                if key in fields:
                    chk = text_limits.validate_text(fields[key].get(), kind)
                    if not chk.ok:
                        return chk.message
            if state["mode"] == "login":
                if not fields["email"].get().strip() or \
                        not fields["password"].get():
                    return T("acct.err.required")
                return None
            email = fields["r_email"].get().strip()
            username = fields["username"].get().strip()
            display = fields["display_name"].get().strip()
            age_s = fields["age"].get().strip()
            pw1 = fields["r_password"].get()
            pw2 = fields["r_confirm"].get()
            if not all([email, username, display, age_s, pw1, pw2]):
                return T("acct.err.required")
            if not _USERNAME_RE.match(username.lower()):
                return T("acct.err.username_format")
            try:
                age = int(age_s)
                if not 1 <= age <= 120:
                    raise ValueError
            except ValueError:
                return T("acct.err.age_range")
            if pw1 != pw2:
                return T("acct.err.password_mismatch")
            if len(pw1) < 10:
                return T("acct.err.password_short")
            return None

        def _busy(on: bool) -> None:
            submit_btn.configure(
                state="disabled" if on else "normal",
                text=T("acct.auth.working") if on else (
                    T("acct.auth.register_submit")
                    if state["mode"] == "register"
                    else T("acct.auth.login_submit")))

        def _submit(_evt=None) -> None:
            problem = _local_validate()
            if problem:
                _err(problem)
                return
            _busy(True)
            status_lbl.configure(text="", text_color=MUTED_COLOR)
            mode = state["mode"]

            def _work() -> None:
                if mode == "login":
                    outcome = account_auth.login(
                        fields["email"].get().strip(),
                        fields["password"].get())
                else:
                    outcome = account_auth.register(
                        fields["r_email"].get().strip(),
                        fields["r_password"].get(),
                        fields["display_name"].get().strip(),
                        fields["username"].get().strip(),
                        int(fields["age"].get().strip()))

                def _done() -> None:
                    if not submit_btn.winfo_exists():
                        return
                    _busy(False)
                    if outcome.ok:
                        self.profile = outcome.user
                        self._render()
                        # Central return navigation: if a connected app
                        # asked for sign-in, send the user back to it.
                        try:
                            from ui import auth_gate
                            auth_gate.consume_pending(self.app)
                        except Exception:
                            pass
                    else:
                        msg = outcome.message or outcome.code
                        if outcome.offline or outcome.code == "offline":
                            msg = _offline_message()
                        _err(msg)
                _post(self.window, _done)
            threading.Thread(target=_work, daemon=True).start()

        submit_btn.configure(command=_submit)
        fields["email"].focus_set()

    # -------------------------------------------------------- profile view
    def _render_profile(self, frame) -> None:
        if self.profile is None:
            session = account_auth.current_session()
            self.profile = dict(session.user or {})

        top = ctk.CTkFrame(frame, fg_color="transparent")
        top.pack(fill="x", pady=(0, 10))
        ctk.CTkButton(
            top, text=T("acct.profile.sign_out"), width=100, height=28,
            corner_radius=6, fg_color=DANGER_SOFT, hover_color="#3D242C",
            text_color=BAD_COLOR, font=("Consolas", 9, "bold"),
            command=self._sign_out,
        ).pack(side="right")

        # Completion banner for legacy/incomplete profiles.
        if self.profile.get("profile_completed") is False or (
                not self.profile.get("username")
                or not self.profile.get("display_name")
                or self.profile.get("age") is None):
            banner = ctk.CTkFrame(frame, fg_color="#1A1410", corner_radius=8,
                                  border_width=1, border_color="#4A3A20")
            banner.pack(fill="x", pady=(0, 10))
            ctk.CTkLabel(
                banner, text=T("acct.profile.incomplete"),
                font=("Segoe UI", 10), text_color=WARN_COLOR,
                wraplength=480, justify="left").pack(fill="x", padx=12,
                                                      pady=8)

        card = ctk.CTkFrame(frame, fg_color=CARD_BG, corner_radius=10,
                            border_width=1, border_color=BORDER_COLOR)
        card.pack(fill="x", pady=(0, 10))
        ctk.CTkLabel(card, text=T("acct.profile.title"),
                     font=("Segoe UI", 13, "bold"),
                     text_color=TEXT_COLOR, anchor="w").pack(
            fill="x", padx=16, pady=(10, 4))

        p = self.profile
        rows = [
            (T("acct.f.username"), "@" + str(p.get("username") or "—")),
            (T("acct.f.display_name"), p.get("display_name") or "—"),
            (T("acct.f.email"), p.get("email") or "—"),
            (T("acct.f.age"), str(p.get("age") if p.get("age") is not None
                                  else "—")),
            (T("acct.f.verified"),
             T("acct.yes") if p.get("email_verified") else T("acct.no")),
            (T("acct.f.pending_email"), p.get("pending_email") or "—"),
        ]
        for label, value in rows:
            row = ctk.CTkFrame(card, fg_color="transparent")
            row.pack(fill="x", padx=16, pady=2)
            ctk.CTkLabel(row, text=label, font=("Segoe UI", 10),
                         text_color=MUTED_COLOR, anchor="w").pack(
                side="left")
            ctk.CTkLabel(row, text=str(value), font=("Consolas", 10),
                         text_color=TEXT_COLOR, anchor="e").pack(side="right")

        # ---- edit form ----
        edit = ctk.CTkFrame(frame, fg_color=CARD_BG, corner_radius=10,
                            border_width=1, border_color=BORDER_COLOR)
        edit.pack(fill="x", pady=(0, 10))
        ctk.CTkLabel(edit, text=T("acct.profile.edit_title"),
                     font=("Segoe UI", 12, "bold"),
                     text_color=TEXT_COLOR, anchor="w").pack(
            fill="x", padx=16, pady=(10, 4))

        vars_ = {
            "username": ctk.StringVar(value=str(p.get("username") or "")),
            "display_name": ctk.StringVar(
                value=str(p.get("display_name") or "")),
            "age": ctk.StringVar(
                value="" if p.get("age") is None else str(p.get("age"))),
        }
        for key, label_key in (("username", "acct.f.username"),
                               ("display_name", "acct.f.display_name"),
                               ("age", "acct.f.age")):
            ctk.CTkLabel(edit, text=T(label_key), font=("Segoe UI", 9, "bold"),
                         text_color=MUTED_COLOR, anchor="w").pack(
                fill="x", padx=16, pady=(8, 1))
            ctk.CTkEntry(edit, textvariable=vars_[key], height=32,
                         fg_color="#0D1724", border_color=BORDER_COLOR,
                         font=("Segoe UI", 11)).pack(fill="x", padx=16)

        msg_lbl = ctk.CTkLabel(edit, text="", font=("Segoe UI", 10),
                               text_color=MUTED_COLOR, wraplength=460,
                               justify="left")
        msg_lbl.pack(fill="x", padx=16, pady=(8, 0))

        def _save(_evt=None) -> None:
            username = vars_["username"].get().strip()
            display = vars_["display_name"].get().strip()
            age_s = vars_["age"].get().strip()
            if not username or not display:
                msg_lbl.configure(text=T("acct.err.required"),
                                  text_color=WARN_COLOR)
                return
            if not _USERNAME_RE.match(username.lower()):
                msg_lbl.configure(text=T("acct.err.username_format"),
                                  text_color=WARN_COLOR)
                return
            age = None
            if age_s:
                try:
                    age = int(age_s)
                    if not 1 <= age <= 120:
                        raise ValueError
                except ValueError:
                    msg_lbl.configure(text=T("acct.err.age_range"),
                                      text_color=WARN_COLOR)
                    return
            msg_lbl.configure(text=T("acct.profile.saving"),
                              text_color=MUTED_COLOR)

            def _work() -> None:
                result = account_profile.update_profile(
                    username=username, display_name=display, age=age)

                def _done() -> None:
                    if not self.window.winfo_exists():
                        return
                    if result.ok and isinstance(result.data, dict):
                        self.profile = result.data
                        self._render()
                    elif msg_lbl.winfo_exists():
                        msg = result.message or result.code
                        if result.offline or result.code == "offline":
                            msg = _offline_message()
                        msg_lbl.configure(text=msg,
                                          text_color=BAD_COLOR)
                _post(self.window, _done)
            threading.Thread(target=_work, daemon=True).start()

        ctk.CTkButton(edit, text=T("acct.profile.save"), height=32,
                      corner_radius=6, fg_color=ACCENT,
                      hover_color=ACCENT_HOVER, text_color=TEXT_COLOR,
                      font=("Segoe UI", 10, "bold"),
                      command=_save).pack(fill="x", padx=16, pady=(8, 14))

        # ---- email change ----
        mail = ctk.CTkFrame(frame, fg_color=CARD_BG, corner_radius=10,
                            border_width=1, border_color=BORDER_COLOR)
        mail.pack(fill="x", pady=(0, 10))
        ctk.CTkLabel(mail, text=T("acct.mail.title"),
                     font=("Segoe UI", 12, "bold"),
                     text_color=TEXT_COLOR, anchor="w").pack(
            fill="x", padx=16, pady=(10, 4))
        ctk.CTkLabel(mail, text=T("acct.mail.hint"), font=("Segoe UI", 9),
                     text_color=MUTED_COLOR, wraplength=460,
                     justify="left").pack(fill="x", padx=16)

        mail_var = ctk.StringVar()
        mail_lbl = ctk.CTkLabel(mail, text="", font=("Segoe UI", 9),
                                text_color=MUTED_COLOR, anchor="w")
        mail_lbl.pack(fill="x", padx=16, pady=(6, 0))
        btn_row = ctk.CTkFrame(mail, fg_color="transparent")
        btn_row.pack(fill="x", padx=16, pady=(6, 14))

        def _request_change() -> None:
            new_email = mail_var.get().strip()
            if not new_email or "@" not in new_email:
                mail_lbl.configure(text=T("acct.err.email_invalid"),
                                   text_color=WARN_COLOR)
                return
            mail_lbl.configure(text=T("acct.mail.working"),
                               text_color=MUTED_COLOR)

            def _work() -> None:
                result = account_profile.request_email_change(new_email)

                def _done() -> None:
                    if not self.window.winfo_exists():
                        return
                    if result.ok:
                        if mail_lbl.winfo_exists():
                            mail_lbl.configure(
                                text=T("acct.mail.queued"),
                                text_color=OK_COLOR)
                        self._refresh_profile()
                    elif mail_lbl.winfo_exists():
                        msg = result.message or result.code
                        if result.offline or result.code == "offline":
                            msg = _offline_message()
                        mail_lbl.configure(text=msg,
                                           text_color=BAD_COLOR)
                _post(self.window, _done)
            threading.Thread(target=_work, daemon=True).start()

        ctk.CTkEntry(mail, textvariable=mail_var, height=32,
                     placeholder_text=T("acct.mail.new_ph"),
                     fg_color="#0D1724", border_color=BORDER_COLOR,
                     font=("Segoe UI", 11)).pack(fill="x", padx=16, pady=(8, 6))
        ctk.CTkButton(btn_row, text=T("acct.mail.request"), height=30,
                      width=170, corner_radius=6, fg_color=ACCENT,
                      hover_color=ACCENT_HOVER, text_color=TEXT_COLOR,
                      font=("Segoe UI", 10, "bold"),
                      command=_request_change).pack(side="left")

        # Manual confirm fallback (dev outbox delivers no real email).
        token_var = ctk.StringVar()
        ctk.CTkEntry(mail, textvariable=token_var, height=30,
                     placeholder_text=T("acct.mail.token_ph"),
                     fg_color="#0D1724", border_color=BORDER_COLOR,
                     font=("Consolas", 10)).pack(fill="x", padx=16,
                                                pady=(0, 6))

        def _confirm_change() -> None:
            token = token_var.get().strip()
            if len(token) < 10:
                mail_lbl.configure(text=T("acct.mail.token_required"),
                                   text_color=WARN_COLOR)
                return
            mail_lbl.configure(text=T("acct.mail.working"),
                               text_color=MUTED_COLOR)

            def _work() -> None:
                result = account_profile.confirm_email_change(token)

                def _done() -> None:
                    if not self.window.winfo_exists():
                        return
                    if result.ok:
                        if mail_lbl.winfo_exists():
                            mail_lbl.configure(
                                text=T("acct.mail.confirmed"),
                                text_color=OK_COLOR)
                        self._refresh_profile()
                    elif mail_lbl.winfo_exists():
                        msg = result.message or result.code
                        if result.offline or result.code == "offline":
                            msg = _offline_message()
                        mail_lbl.configure(text=msg,
                                           text_color=BAD_COLOR)
                _post(self.window, _done)
            threading.Thread(target=_work, daemon=True).start()

        ctk.CTkButton(btn_row, text=T("acct.mail.confirm"), height=30,
                      width=140, corner_radius=6, fg_color="#1E3A2A",
                      hover_color="#24503A", text_color=OK_COLOR,
                      font=("Segoe UI", 10, "bold"),
                      command=_confirm_change).pack(side="left", padx=(8, 0))

    # ------------------------------------------------------------- actions
    def _sign_out(self) -> None:
        def _work() -> None:
            try:
                account_auth.logout()
            except Exception:
                pass

            def _done() -> None:
                if not self.window.winfo_exists():
                    return
                self.profile = None
                self._render()
            _post(self.window, _done)
        threading.Thread(target=_work, daemon=True).start()

    def _refresh_profile(self) -> None:
        def _work() -> None:
            result = account_profile.get_profile()

            def _done() -> None:
                if not self.window.winfo_exists():
                    return
                if result.ok and isinstance(result.data, dict):
                    self.profile = result.data
                    self._render()
            _post(self.window, _done)
        threading.Thread(target=_work, daemon=True).start()
