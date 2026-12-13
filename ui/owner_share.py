"""Owner Console — Share tab (Phase E).

Administrative metadata overview only: document/share/link counts and
storage usage. Administrators have NO access to document contents or
share tokens — the boundary is enforced by the API, not the UI.
"""

from __future__ import annotations

import threading
from typing import Any

import customtkinter as ctk

from core.connected import admin_auth
from core.connected.admin_share import admin_share
from core.i18n import tr
from ui import lifecycle
from ui.design import MUTED, PANEL_ACTIVE, SUCCESS, TEXT, WARNING

BG = "#0B131E"
CARD_BG = "#111E2E"
BORDER_COLOR = "#1B2E46"
TEXT_COLOR = TEXT
MUTED_COLOR = MUTED
ACCENT = PANEL_ACTIVE
ACCENT_HOVER = "#234668"
OK_COLOR = SUCCESS
WARN_COLOR = WARNING


def T(key: str, **values: Any) -> str:
    return tr(key, **values)


def _fmt_bytes(n: int | None) -> str:
    try:
        n = int(n or 0)
    except (TypeError, ValueError):
        n = 0
    for unit in ("B", "KB", "MB", "GB", "TB"):
        if n < 1024 or unit == "TB":
            return f"{n:.1f} {unit}" if unit != "B" else f"{n} B"
        n /= 1024
    return f"{n} B"


def render(controller) -> None:
    from ui import owner_accounts
    frame = ctk.CTkFrame(controller.content_area, fg_color="transparent")
    frame.pack(fill="both", expand=True, padx=24, pady=20)

    if not admin_auth.is_signed_in():
        owner_accounts._render_admin_login(controller, frame)
        return

    header = ctk.CTkFrame(frame, fg_color="transparent")
    header.pack(fill="x", pady=(0, 14))
    ctk.CTkLabel(header, text=T("owner.share.title"),
                 font=("Segoe UI", 16, "bold"),
                 text_color=TEXT_COLOR).pack(side="left")
    ctk.CTkButton(
        header, text=T("owner.share.refresh"), width=90, height=30,
        corner_radius=6, fg_color=ACCENT, hover_color=ACCENT_HOVER,
        text_color=TEXT_COLOR, font=("Segoe UI", 10),
        command=lambda: controller._render_current_tab()).pack(side="right")

    body = ctk.CTkFrame(frame, fg_color="transparent")
    body.pack(fill="both", expand=True)
    cards = ctk.CTkFrame(body, fg_color="transparent")
    cards.pack(fill="both", expand=True)
    state = getattr(controller, "_share_state", None)
    if state is None:
        state = {"data": None, "error": None, "loading": True}
        controller._share_state = state
        _load(controller)

    if state["loading"]:
        ctk.CTkLabel(cards, text=T("owner.share.loading"),
                     font=("Segoe UI", 12),
                     text_color=MUTED_COLOR).pack(expand=True)
        return
    if state["error"]:
        ctk.CTkLabel(cards, text=state["error"],
                     font=("Segoe UI", 12),
                     text_color="#FF9B9B").pack(expand=True)
        return

    data = state["data"] or {}
    grid = ctk.CTkFrame(cards, fg_color="transparent")
    grid.pack(fill="both", expand=True)
    items = [
        (T("owner.share.documents"), data.get("documents_total")),
        (T("owner.share.documents_active"),
         data.get("documents_active")),
        (T("owner.share.documents_archived"),
         data.get("documents_archived")),
        (T("owner.share.account_shares"),
         data.get("account_shares_active")),
        (T("owner.share.links"), data.get("links_total")),
        (T("owner.share.links_active"), data.get("links_active")),
        (T("owner.share.links_revoked"), data.get("links_revoked")),
        (T("owner.share.links_expired"), data.get("links_expired")),
        (T("owner.share.links_password"),
         data.get("links_password_protected")),
        (T("owner.share.storage"),
         _fmt_bytes(data.get("storage_bytes"))),
    ]
    for i, (label, value) in enumerate(items):
        card = ctk.CTkFrame(grid, fg_color=CARD_BG, corner_radius=10,
                            border_width=1, border_color=BORDER_COLOR,
                            height=84)
        card.grid(row=i // 3, column=i % 3, padx=6, pady=6,
                  sticky="nsew")
        grid.rowconfigure(i // 3, weight=1)
        grid.columnconfigure(i % 3, weight=1)
        ctk.CTkLabel(card, text=str(value if value is not None else "—"),
                     font=("Segoe UI", 20, "bold"),
                     text_color=TEXT_COLOR).pack(pady=(14, 0))
        ctk.CTkLabel(card, text=label, font=("Segoe UI", 10),
                     text_color=MUTED_COLOR).pack(pady=(0, 10))

    ctk.CTkLabel(
        cards,
        text=T("owner.share.privacy_note"),
        font=("Segoe UI", 10), text_color=WARN_COLOR,
        wraplength=640, justify="left").pack(anchor="w", pady=(12, 0))


def _load(controller) -> None:
    state = getattr(controller, "_share_state", None)
    if state is None:
        return

    def done(res):
        state["loading"] = False
        if res.ok:
            state["data"] = res.data
            state["error"] = None
        else:
            state["error"] = f"{res.code}: {res.message}"
        try:
            controller._render_current_tab()
        except Exception:
            pass

    def work():
        res = admin_share.overview()
        lifecycle.post(controller.window, done, res)

    threading.Thread(target=work, daemon=True).start()
