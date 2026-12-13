"""Beta-feature gate.

Connected surfaces (My Account, MarwanaOS Share, Invitations, Connected,
Chat, MARWANA CHAT) and the tutorial system are still beta.  The first
launch of each feature asks for confirmation in the active UI language;
"Niet meer weergeven" persists per feature in ``config["beta_ack"]``.
Every failure path fails open — the feature launches normally.
"""
from __future__ import annotations

from core.config import load_config, save_config

_FEATURES = {
    "account": "My Account",
    "share": "MarwanaOS Share",
    "invitations": "Invitations",
    "connected": "Connected",
    "chat": "Chat",
    "marwana_chat": "MARWANA CHAT",
    "tutorials": "Tutorials & Tours",
}


def beta_acknowledged(feature: str) -> bool:
    try:
        return bool((load_config().get("beta_ack") or {}).get(feature))
    except Exception:
        return True


def _ack(feature: str) -> None:
    try:
        cfg = load_config()
        cfg.setdefault("beta_ack", {})[feature] = True
        save_config(cfg)
    except Exception:
        pass


def _default_root():
    try:
        import tkinter
        return tkinter._default_root
    except Exception:
        return None


def ensure_beta_ack(feature: str, parent=None) -> bool:
    """Return True when the caller may proceed.

    Prompts once per feature in the active UI language unless the user
    picks "Niet meer weergeven".  Synchronous: blocks on a nested event
    loop until the dialog closes.
    """
    try:
        if beta_acknowledged(feature):
            return True
    except Exception:
        return True
    if parent is None:
        parent = _default_root()
    if parent is None:
        return True
    try:
        import customtkinter as ctk
        from core.i18n import tr
        from ui import design
        from ui.dialogs import open_dialog

        name = _FEATURES.get(feature, feature)
        result = {"proceed": False, "ack": False}
        dlg = open_dialog(parent, title=tr("beta_gate.title"),
                          geometry="410x220", modal=True,
                          escape_closes=True, resizable=False)
        dlg.configure(fg_color=design.BG)
        body = ctk.CTkFrame(dlg, fg_color="transparent")
        body.pack(fill="both", expand=True, padx=18, pady=16)
        ctk.CTkLabel(
            body,
            text=(f"{tr('beta_gate.warning', name=name)}\n\n"
                  f"{tr('beta_gate.confirm')}"),
            font=design.font("small"), text_color=design.TEXT,
            wraplength=370, justify="left").pack(anchor="w", pady=(0, 14))
        row = ctk.CTkFrame(body, fg_color="transparent")
        row.pack(fill="x")

        def _use():
            result["proceed"] = True
            dlg.destroy()

        def _never():
            result["proceed"] = True
            result["ack"] = True
            dlg.destroy()

        ctk.CTkButton(row, text=tr("beta_gate.use_anyway"), height=32,
                      corner_radius=8, fg_color=design.ACCENT,
                      hover_color=design.ACCENT, text_color="#FFFFFF",
                      font=design.font("small", "bold"),
                      command=_use).pack(side="right", padx=(8, 0))
        ctk.CTkButton(row, text=tr("beta_gate.dont_show"), height=32,
                      corner_radius=8, fg_color=design.PANEL,
                      hover_color=design.PANEL_HOVER,
                      border_width=1, border_color=design.BORDER,
                      text_color=design.TEXT,
                      font=design.font("small"),
                      command=_never).pack(side="right", padx=(8, 0))
        ctk.CTkButton(row, text=tr("beta_gate.cancel"), height=32, corner_radius=8,
                      fg_color="transparent", hover_color=design.PANEL_HOVER,
                      text_color=design.MUTED,
                      font=design.font("small"),
                      command=lambda: dlg.destroy()).pack(side="right")
        dlg.wait_window()
    except Exception:
        # Dialog infrastructure unavailable — never block a feature.
        return True
    if result["ack"]:
        _ack(feature)
    return result["proceed"]


__all__ = ["ensure_beta_ack", "beta_acknowledged"]
