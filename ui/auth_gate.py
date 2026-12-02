"""Centralized sign-in gate for connected MarwanaOS applications.

Every application that requires a MarwanaOS account routes through
here instead of growing its own login UI:

* ``install_gate`` overlays a consistent "Inloggen vereist" panel with
  a single **Inloggen** button when the user is signed out, subscribes
  to shared auth-state changes, and re-runs the app's entry point
  automatically after a successful sign-in.
* ``request_login`` focuses the canonical login surface — the
  **My Account** window (``ui.account_window``) — exactly once, and
  records a safe internal return destination.
* ``consume_pending`` is invoked by the account window after a
  successful login/register: it relaunches the recorded app through
  the App Registry so the user lands back where they started.

Return destinations are validated against the App Registry — only
registered application names are accepted, so no arbitrary route,
URL or external redirect can be injected. No credentials or tokens
are ever placed in URLs or persisted by this module.
"""

from __future__ import annotations

import threading
from typing import Any, Callable

from core.connected.auth import account_auth
from core.i18n import tr

# Canonical login destination (App Registry name).
LOGIN_APP_NAME = "My Account"

_lock = threading.RLock()
_pending: dict[str, Any] = {"return_app": None, "on_success": None,
                            "app": None, "alive": None}


# ---------------------------------------------------------------------------
# Return-destination validation (Tk-free, unit-testable)
# ---------------------------------------------------------------------------

def validate_return_app(app: Any, name: str | None) -> str | None:
    """Return ``name`` iff it is a registered application.

    Anything else — URLs, paths, unknown names, non-strings — is
    rejected (returns None). Registration lookup is the allowlist:
    only apps that actually exist inside MarwanaOS can be returned to.
    """
    if not isinstance(name, str):
        return None
    name = name.strip()
    if not name or len(name) > 80:
        return None
    registry = getattr(app, "registry", None)
    if registry is None:
        return None
    try:
        definition = registry.by_name(name, include_hidden=True)
    except Exception:
        return None
    return name if definition is not None else None


def app_requires_auth(app: Any, name: str | None) -> bool:
    """True when the named app declares ``requires_authentication``."""
    if not isinstance(name, str):
        return False
    registry = getattr(app, "registry", None)
    if registry is None:
        return False
    try:
        definition = registry.by_name(name, include_hidden=True)
    except Exception:
        return False
    return bool(getattr(definition, "requires_authentication", False))


# ---------------------------------------------------------------------------
# Pending return state
# ---------------------------------------------------------------------------

def set_pending(return_app: str | None = None,
                on_success: Callable[[], None] | None = None,
                app: Any = None,
                alive: Callable[[], bool] | None = None) -> None:
    """Record where to go after sign-in (validated when consumed).

    ``alive`` optionally reports whether the originating window still
    exists; when it does, ``consume_pending`` skips the registry
    relaunch because the live window refreshes itself via the shared
    auth-state listener (avoids duplicate windows).
    """
    with _lock:
        _pending["return_app"] = return_app
        _pending["on_success"] = on_success
        _pending["app"] = app
        _pending["alive"] = alive


def consume_pending(app: Any = None) -> bool:
    """After successful sign-in: relaunch the recorded app, if any.

    Returns True when a pending return was consumed. ``app`` is the
    MarwanaOS application object used for registry validation/launch;
    falls back to the app captured by ``set_pending``. When the
    originating window is still alive the relaunch is skipped — that
    window already refreshes itself through the auth listener.
    """
    with _lock:
        target = _pending.get("return_app")
        callback = _pending.get("on_success")
        owner = app or _pending.get("app")
        alive = _pending.get("alive")
        _pending["return_app"] = None
        _pending["on_success"] = None
        _pending["app"] = None
        _pending["alive"] = None
    if callback is not None:
        try:
            callback()
        except Exception:
            pass
    valid = validate_return_app(owner, target) if owner else None
    if valid and owner is not None:
        still_open = False
        if alive is not None:
            try:
                still_open = bool(alive())
            except Exception:
                still_open = False
        if not still_open:
            try:
                definition = owner.registry.by_name(valid,
                                                    include_hidden=True)
                if definition is not None:
                    owner.registry.launch(definition)
                    return True
            except Exception:
                return False
        return True
    return callback is not None


# ---------------------------------------------------------------------------
# Login surface
# ---------------------------------------------------------------------------

def open_login(app: Any) -> Any:
    """Open (or focus) the canonical My Account sign-in window."""
    from ui.account_window import open_account_window
    return open_account_window(app)


def request_login(app: Any, return_app: str | None = None,
                  on_success: Callable[[], None] | None = None,
                  alive: Callable[[], bool] | None = None) -> Any:
    """Show the central login window and remember the return target."""
    set_pending(return_app, on_success, app=app, alive=alive)
    return open_login(app)


def login_card(parent, app: Any, *, title_key: str = "auth.gate.title",
               body_key: str = "auth.gate.body",
               return_app: str | None = None):
    """Inline sign-in card for windows that render their own
    signed-out state. Returns the card frame."""
    import customtkinter as ctk
    from ui.design import BORDER, MUTED, PANEL, TEXT, font

    def _alive() -> bool:
        try:
            return bool(parent.winfo_toplevel().winfo_exists())
        except Exception:
            return False

    card = ctk.CTkFrame(parent, fg_color=PANEL, corner_radius=12,
                        border_width=1, border_color=BORDER)
    ctk.CTkLabel(card, text=tr(title_key),
                 font=font("title", "bold"), text_color=TEXT).pack(
        pady=(22, 6))
    ctk.CTkLabel(card, text=tr(body_key), font=font("small"),
                 text_color=MUTED, wraplength=340, justify="center"
                 ).pack(pady=(0, 16))
    _gate_button(
        card,
        lambda: request_login(app, return_app=return_app,
                              alive=_alive)).pack(pady=(0, 8))
    ctk.CTkLabel(card, text=tr("auth.gate.hint"), font=font("micro"),
                 text_color=MUTED, wraplength=340,
                 justify="center").pack(pady=(0, 20))
    return card


def watch_auth(window, on_auth_change: Callable[[bool], None]) -> None:
    """Call ``on_auth_change(signed_in)`` on the Tk thread whenever the
    shared auth state *transitions* (login, logout, session drop).

    Token refreshes re-notify the same state and are ignored, so open
    windows don't rebuild needlessly. The listener removes itself when
    the window is destroyed.
    """
    state = {"last": account_auth.is_signed_in(), "job": None}

    def _cb(signed_in: bool) -> None:
        if signed_in == state["last"]:
            return
        state["last"] = signed_in

        def _run() -> None:
            try:
                on_auth_change(signed_in)
            except Exception:
                pass

        try:
            window.after(0, _run)
        except Exception:
            pass

    account_auth.add_listener(_cb)
    try:
        # <Destroy> propagates from descendants — only detach when the
        # watched window itself is destroyed, not when children re-render.
        window.bind("<Destroy>",
                    lambda e: (account_auth.remove_listener(_cb)
                               if getattr(e, "widget", None) is window
                               else None),
                    add="+")
    except Exception:
        pass


# ---------------------------------------------------------------------------
# Gate overlay (desktop)
# ---------------------------------------------------------------------------

def _gate_button(parent, command):
    import customtkinter as ctk
    from ui.design import PANEL_ACTIVE, TEXT
    return ctk.CTkButton(
        parent, text=tr("auth.gate.sign_in"), height=38, width=180,
        corner_radius=8, fg_color=PANEL_ACTIVE, hover_color="#28536F",
        text_color=TEXT, font=("Segoe UI", 11, "bold"), command=command)


def _winfo_exists(widget: Any) -> bool:
    try:
        return bool(widget.winfo_exists())
    except Exception:
        return False


def _show_gate(window: Any, state: dict) -> None:
    """Build and place the gate overlay; records it in ``state``."""
    import customtkinter as ctk
    from ui.design import BG_DEEPEST, BORDER, MUTED, PANEL, TEXT, font

    overlay = ctk.CTkFrame(window, fg_color=BG_DEEPEST)
    overlay.place(relx=0, rely=0, relwidth=1, relheight=1)

    card = ctk.CTkFrame(overlay, fg_color=PANEL, corner_radius=14,
                        border_width=1, border_color=BORDER)
    card.place(relx=0.5, rely=0.5, anchor="center")

    ctk.CTkLabel(card, text="◉", font=font("heading", "bold"),
                 text_color="#58D6E8").pack(pady=(26, 4))
    ctk.CTkLabel(card, text=tr("auth.gate.title"),
                 font=font("title", "bold"), text_color=TEXT).pack(
        pady=(0, 6))
    ctk.CTkLabel(card, text=tr(state["message_key"]),
                 font=font("small"), text_color=MUTED, wraplength=320,
                 justify="center").pack(pady=(0, 16))

    def _go() -> None:
        request_login(state["app"], return_app=state["return_app"],
                      alive=lambda: _winfo_exists(window))

    _gate_button(card, _go).pack(pady=(0, 8))
    ctk.CTkLabel(card, text=tr("auth.gate.hint"),
                 font=font("micro"), text_color=MUTED,
                 wraplength=320, justify="center").pack(pady=(0, 20))
    state["overlay"] = overlay


def install_gate(window, app: Any, *, message_key: str,
                 return_app: str | None = None,
                 on_authed: Callable[[], None] | None = None):
    """Install a persistent sign-in gate on ``window``.

    Idempotent per window: repeated calls update the stored parameters
    instead of stacking overlays or listeners. The gate overlays a
    consistent "Inloggen vereist" panel whenever the shared auth state
    is signed-out — including sign-outs that happen *after* the window
    was opened — and dismisses itself on sign-in, invoking
    ``on_authed`` on the Tk thread.

    Returns the overlay frame when the gate is currently shown,
    ``None`` when the user is signed in.
    """
    state = getattr(window, "_marwana_auth_gate", None)
    if state is None:
        state = {"overlay": None}
        try:
            window._marwana_auth_gate = state
        except Exception:
            pass

        def _ensure() -> None:
            if (state.get("overlay") is None
                    and not account_auth.is_signed_in()
                    and _winfo_exists(window)):
                try:
                    _show_gate(window, state)
                except Exception:
                    pass

        def _dismiss() -> None:
            overlay = state.get("overlay")
            state["overlay"] = None
            if overlay is not None:
                try:
                    overlay.destroy()
                except Exception:
                    pass
            cb = state.get("on_authed")
            if cb is not None and account_auth.is_signed_in():
                try:
                    cb()
                except Exception:
                    pass

        def _on_auth_change(signed_in: bool) -> None:
            try:
                if signed_in:
                    window.after(0, _dismiss)
                else:
                    window.after(0, _ensure)
            except Exception:
                pass

        state["_ensure"] = _ensure
        account_auth.add_listener(_on_auth_change)
        try:
            window.bind(
                "<Destroy>",
                lambda e: (account_auth.remove_listener(_on_auth_change)
                           if getattr(e, "widget", None) is window
                           else None),
                add="+")
        except Exception:
            pass

    state["app"] = app
    state["message_key"] = message_key
    state["return_app"] = return_app
    state["on_authed"] = on_authed
    try:
        state["_ensure"]()
    except Exception:
        pass
    return state.get("overlay")
