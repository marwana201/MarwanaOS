"""Beta-feature gate.

Connected surfaces (My Account, MarwanaOS Share, Invitations, Connected,
Chat, MarwanAI) and the tutorial system are still beta.  The first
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
    "marwana_chat": "MarwanAI",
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


# ---------------------------------------------------------------------------
# Release-status gate (WP-RELEASE-1.0.0-FINAL-READINESS WP-02)
#
# Centrale waarschuwingsdialoog voor apps die niet ``stable`` zijn in
# ``core.app_status``. Voorkeuren worden per app opgeslagen in
# ``config["release_status_ack"]``. De dialoog wordt aangeroepen vanuit
# ``AppRegistry.launch()`` — de enige plek die élke launchpad dekt.
# ---------------------------------------------------------------------------

_ACK_CONFIG_KEY = "release_status_ack"


def status_acknowledged(app_name: str) -> bool:
    """True wanneer de gebruiker de waarschuwing voor deze app al ackte."""
    try:
        from core.config import load_config
        return bool((load_config().get(_ACK_CONFIG_KEY) or {}).get(app_name))
    except Exception:
        return False


def _ack_status(app_name: str) -> None:
    try:
        from core.config import load_config, save_config
        cfg = load_config()
        cfg.setdefault(_ACK_CONFIG_KEY, {})[app_name] = True
        save_config(cfg)
    except Exception:
        pass


def reset_status_ack(app_name: str | None = None) -> int:
    """Wis opgeslagen release-waarschuwingen (per app of alles).

    Gebruikt door Settings om waarschuwingen opnieuw in te schakelen.
    Geeft het aantal gewiste vermeldingen terug.
    """
    try:
        from core.config import load_config, save_config
        cfg = load_config()
        acks = cfg.get(_ACK_CONFIG_KEY) or {}
        if app_name is None:
            n = len(acks)
            cfg[_ACK_CONFIG_KEY] = {}
        else:
            n = 1 if app_name in acks else 0
            acks.pop(app_name, None)
        save_config(cfg)
        return n
    except Exception:
        return 0


def status_ack_entries() -> dict:
    """Alle opgeslagen release-waarschuwing-acks ({app: True})."""
    try:
        from core.config import load_config
        return dict(load_config().get(_ACK_CONFIG_KEY) or {})
    except Exception:
        return {}


def _confirm_dialog(parent, app_name: str, status: str):
    """Toon de statusdialoog. Retourneert 'cancel' | 'proceed' | 'never'.

    Geïnjecteerd voor tests; de echte implementatie gebruikt
    ``ui.dialogs.open_dialog`` in de MarwanaOS-stijl.
    """
    import customtkinter as ctk
    from core.i18n import tr
    from ui import design
    from ui.dialogs import open_dialog

    prefix = ("release_gate.beta" if status == "beta"
              else "release_gate.dev")
    result = {"choice": "cancel"}
    dlg = open_dialog(parent, title=tr(f"{prefix}_title", name=app_name),
                      geometry="430x230", modal=True,
                      escape_closes=True, resizable=False)
    dlg.configure(fg_color=design.BG)
    body = ctk.CTkFrame(dlg, fg_color="transparent")
    body.pack(fill="both", expand=True, padx=18, pady=16)
    ctk.CTkLabel(
        body,
        text=(f"{tr(f'{prefix}_body')}\n\n{tr('beta_gate.confirm')}"),
        font=design.font("small"), text_color=design.TEXT,
        wraplength=390, justify="left").pack(anchor="w", pady=(0, 14))
    row = ctk.CTkFrame(body, fg_color="transparent")
    row.pack(fill="x")

    def _pick(choice):
        result["choice"] = choice
        dlg.destroy()

    ctk.CTkButton(row, text=tr("beta_gate.use_anyway"), height=32,
                  corner_radius=8, fg_color=design.ACCENT,
                  hover_color=design.ACCENT, text_color="#FFFFFF",
                  font=design.font("small", "bold"),
                  command=lambda: _pick("proceed")).pack(side="right",
                                                         padx=(8, 0))
    ctk.CTkButton(row, text=tr("beta_gate.dont_show"), height=32,
                  corner_radius=8, fg_color=design.PANEL,
                  hover_color=design.PANEL_HOVER,
                  border_width=1, border_color=design.BORDER,
                  text_color=design.TEXT,
                  font=design.font("small"),
                  command=lambda: _pick("never")).pack(side="right",
                                                        padx=(8, 0))
    ctk.CTkButton(row, text=tr("beta_gate.cancel"), height=32,
                  corner_radius=8, fg_color="transparent",
                  hover_color=design.PANEL_HOVER,
                  text_color=design.MUTED,
                  font=design.font("small"),
                  command=lambda: _pick("cancel")).pack(side="right")
    dlg.wait_window()
    return result["choice"]


def ensure_release_status_ack(app_name: str, parent=None,
                              dialog=None) -> bool:
    """Release-status gate voor app-lanceringen.

    * ``stable``                    → altijd doorgaan.
    "* ``beta`` / ``in_development`` →dialoog, per app te onderdrukken.
    * Foutpad                    → fail-open (app start gewoon).

    ``dialog`` is een injecteerbare callable voor tests
    ``(parent, name, status) -> 'cancel'|'proceed'|'never'``.
    """
    try:
        from core.app_status import status_for, STATUS_STABLE
        status = status_for(app_name)
        if status == STATUS_STABLE:
            return True
        if status_acknowledged(app_name):
            return True
        if parent is None:
            parent = _default_root()
        if parent is None:
            return True
        confirm = dialog or _confirm_dialog
        choice = confirm(parent, app_name, status)
        if choice == "never":
            _ack_status(app_name)
            return True
        return choice == "proceed"
    except Exception:
        return True


__all__ = ["ensure_beta_ack", "beta_acknowledged",
           "ensure_release_status_ack", "status_acknowledged",
           "reset_status_ack", "status_ack_entries"]
