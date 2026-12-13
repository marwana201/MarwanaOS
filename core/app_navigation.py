"""Generic cross-app activation contract (WP-U-1a).

One entry point — :func:`activate_app` — brings any registered MarwanaOS
app forward, optionally deep-linking to a target inside it:

    activate_app(app, "Connected", kind="conversation", target_id="c1")

Design rules (WP-0 §0 binding conditions + WP-U-1a scope):

* Navigation hints never grant access. ``kind``/``target_id`` are
  validated for shape only; every app re-fetches and re-authorizes the
  target on arrival (Connected does this through its authenticated
  service layer — see ``core.connected.navigation``).
* Window reuse is per app: a live window tagged ``_app_id`` (set by
  ``AppRegistry.launch`` for every registry launch) or matching the
  route's ``window_key`` is lifted and focused instead of duplicated.
  Routes may declare ``multi_instance=True`` to always open a new
  window; instance-keyed reuse (kind+id → window) is deferred to the
  per-module WPs.
* Apps declaring ``requires_authentication`` get pending navigation
  through ``ui.auth_gate``: when a deep link arrives signed-out, the
  canonical login opens and the full activation is replayed on success.
  Untargeted activation keeps today's behavior (the app's own gate).
* ``activate_connected`` remains the Connected-compatible entry point
  and delegates here, so there is exactly one navigation system.

Tk-free and unit-testable: window_manager is imported lazily and all
GUI interaction is guarded.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any, Callable

# Shape checks only — semantics are validated by the receiving app.
_KIND_RE = re.compile(r"^[a-z][a-z0-9_]{0,31}$")
_TARGET_RE = re.compile(r"^[A-Za-z0-9_\-]{1,200}$")
_APP_ID_RE = re.compile(r"^[A-Za-z0-9_ \-]{1,80}$")


@dataclass(frozen=True)
class AppRoute:
    """Per-app navigation adapter.

    ``window_key`` is the ``register_window`` title used to recognize
    windows that predate ``_app_id`` tagging (or were opened outside the
    registry). ``launch_kwargs(kind, target_id, destination)`` maps a
    validated target onto the app's ``open_*`` keyword arguments;
    ``navigate(window, kind, target_id, destination)`` navigates an
    already-open window and returns True on success.
    ``destination`` is an optional pre-validated object (Connected's
    ``Destination``) passed through untouched.
    """
    app_id: str
    window_key: str | None = None
    multi_instance: bool = False
    launch_kwargs: Callable | None = None
    navigate: Callable | None = None
    # WP-U-5A: app can be hosted inside the desktop Focus Pane via
    # ``activate_app(..., surface="pane")``. Pane builders live in
    # ``ui.focus_pane``; the standalone window is always preserved.
    pane_supported: bool = False


# ---------------------------------------------------------------------
# Built-in routes — only apps with real deep-link semantics get adapters.
# Everything else gets the default route (reuse-by-tag + untargeted
# launch) once the app_id resolves in the registry.
# ---------------------------------------------------------------------

def _connected_launch_kwargs(kind, target_id, destination):
    from core.connected import navigation as connected_nav
    dest = destination
    if dest is None and kind and target_id:
        dest = connected_nav.parse_destination(str(kind), str(target_id))
    return {"navigate_to": dest} if dest is not None else {}


def _connected_navigate(window, kind, target_id, destination):
    ctrl = getattr(window, "_connected_controller", None)
    if ctrl is None:
        return False
    from core.connected import navigation as connected_nav
    dest = destination
    if dest is None and kind and target_id:
        dest = connected_nav.parse_destination(str(kind), str(target_id))
    if dest is None:
        return False
    try:
        ctrl._navigate_to(dest)
    except Exception:
        return False
    return True


def _note_launch_kwargs(kind, target_id, destination):
    return ({"note_id": str(target_id)}
            if kind == "note" and target_id is not None else {})


def _lesson_launch_kwargs(kind, target_id, destination):
    if kind != "lesson" or target_id is None:
        return {}
    try:
        return {"lesson_index": int(target_id)}
    except (TypeError, ValueError):
        return {}


def _math_document_launch_kwargs(kind, target_id, destination):
    return ({"document_id": str(target_id)}
            if kind == "math_document" and target_id is not None else {})


def _settings_launch_kwargs(kind, target_id, destination):
    # kind="page", target_id=<settings category key>
    return ({"page": str(target_id)}
            if kind == "page" and target_id is not None else {})


def _settings_navigate(window, kind, target_id, destination):
    fn = getattr(window, "_settings_select_page", None)
    if fn is None or target_id is None:
        return False
    try:
        return bool(fn(str(target_id)))
    except Exception:
        return False


def _whiteboard_launch_kwargs(kind, target_id, destination):
    # Board files are local paths — they cannot fit the target_id shape
    # regex, so the path travels in ``destination`` (an opaque dict the
    # route maps onto the app's ``path`` kwarg).
    if kind != "whiteboard" or not isinstance(destination, dict):
        return {}
    path = destination.get("path")
    return {"path": str(path)} if path else {}


_ROUTES: dict[str, AppRoute] = {
    "Connected": AppRoute(
        app_id="Connected", window_key="CONNECTED",
        launch_kwargs=_connected_launch_kwargs,
        navigate=_connected_navigate),
    # Reuse+focus adapters: these apps have no in-window deep-link
    # surface yet, so a target is ignored for them (documented v1
    # limitation — per-module WPs add real navigation).
    "Chat": AppRoute(app_id="Chat", window_key="CHAT"),
    "Workspaces": AppRoute(app_id="Workspaces", window_key="WORKSPACES"),
    "Notifications": AppRoute(app_id="Notifications",
                              window_key="NOTIFICATIONS"),
    # Content deep links (WP-U-2): ``multi_instance`` applies to TARGETED
    # activation only — a deep link always opens a fresh window carrying
    # its payload (same semantics the old direct open_* dispatch had),
    # while an untargeted activate_app() still reuses the live window.
    "Notes": AppRoute(app_id="Notes", multi_instance=True,
                      launch_kwargs=_note_launch_kwargs,
                      pane_supported=True),
    "Lesson Planner": AppRoute(app_id="Lesson Planner", multi_instance=True,
                               launch_kwargs=_lesson_launch_kwargs,
                               pane_supported=True),
    # WP-U-5G: Teaching Library pane integration — untargeted only
    # (no deep-link kinds); window_key recognizes pre-tagging windows.
    "Teaching Library": AppRoute(app_id="Teaching Library",
                                 window_key="LES MATERIAAL",
                                 pane_supported=True),
    # WP-U-5I: Math Toolbox pane integration — stateless, untargeted.
    "Math Toolbox": AppRoute(app_id="Math Toolbox",
                             window_key="MATH-TOOLS",
                             pane_supported=True),
    "Math Studio": AppRoute(app_id="Math Studio", multi_instance=True,
                            launch_kwargs=_math_document_launch_kwargs),
    "Digital Whiteboard": AppRoute(app_id="Digital Whiteboard",
                                   multi_instance=True,
                                   launch_kwargs=_whiteboard_launch_kwargs),
    # WP-U-3: deep links into a Settings category (kind="page",
    # target_id=<category key>); an open window switches pages via its
    # ``_settings_select_page`` handle instead of duplicating.
    "Settings": AppRoute(app_id="Settings", window_key="SETTINGS",
                         launch_kwargs=_settings_launch_kwargs,
                         navigate=_settings_navigate),
}


def register_route(route: AppRoute) -> None:
    """Register or replace an app's navigation adapter.

    Used by per-module WPs; safe to call before the app is integrated —
    unknown app_ids simply never resolve in the registry.
    """
    _ROUTES[route.app_id] = route


def _route_for(app_id: str) -> AppRoute:
    return _ROUTES.get(app_id) or AppRoute(app_id=app_id)


# ---------------------------------------------------------------------
# Internals
# ---------------------------------------------------------------------

def _win_alive(window: Any) -> bool:
    try:
        return bool(window.winfo_exists())
    except Exception:
        return False


def _lift(window: Any) -> None:
    try:
        window.lift()
        window.focus_force()
    except Exception:
        pass


def _find_app_window(app_id: str, route: AppRoute) -> Any | None:
    """Live window for ``app_id``: ``_app_id`` tag first, then the
    route's ``window_key`` title fallback."""
    try:
        from core.window_manager import OPEN_WINDOWS
    except Exception:
        return None
    fallback = None
    for win, info in list(OPEN_WINDOWS.items()):
        try:
            if not _win_alive(win):
                continue
            if getattr(win, "_app_id", None) == app_id:
                return win
            if (fallback is None and route.window_key
                    and isinstance(info, dict)
                    and info.get("title") == route.window_key):
                fallback = win
        except Exception:
            continue
    return fallback


def _requires_auth(app: Any, app_id: str) -> bool:
    try:
        from ui import auth_gate
        return bool(auth_gate.app_requires_auth(app, app_id))
    except Exception:
        return False


def _signed_in() -> bool:
    try:
        from core.connected.auth import account_auth
        return bool(account_auth.is_signed_in())
    except Exception:
        # Auth state unreadable -> treat as signed out; the app's own
        # gate still protects the window (fail closed, never bypass).
        return False


def _focus_pane(app: Any) -> Any | None:
    """The desktop's Focus Pane host, when the shell provides one."""
    desktop = getattr(app, "desktop", None)
    return getattr(desktop, "focus_pane", None)


def _pending_login(app: Any, app_id: str, kind, target_id,
                   destination, surface: str | None = None) -> Any:
    """Route a targeted deep link through the canonical login surface.

    ``return_app`` stays None so ``consume_pending`` does not relaunch
    the app without its target; ``on_success`` replays the full
    activation (now signed in) instead.
    """
    from ui import auth_gate

    def _resume() -> None:
        activate_app(app, app_id, kind=kind, target_id=target_id,
                     destination=destination, surface=surface)

    return auth_gate.request_login(app, return_app=None,
                                   on_success=_resume)


def _launch(app: Any, app_id: str, route: AppRoute, has_target: bool,
            kind, target_id, destination) -> Any:
    registry = getattr(app, "registry", None)
    nav_kwargs: dict = {}
    if has_target and route.launch_kwargs is not None:
        try:
            nav_kwargs = route.launch_kwargs(kind, target_id,
                                             destination) or {}
        except Exception:
            nav_kwargs = {}
    if registry is not None:
        try:
            definition = registry.by_name(app_id, include_hidden=True)
        except Exception:
            definition = None
        if definition is None:
            return None
        try:
            result = registry.launch(definition, **nav_kwargs)
        except Exception:
            return None
        if result is None:
            # open_* returned no window object — registry.launch still
            # tagged the window it registered. Resolve the NEWEST tagged
            # window (multi-instance apps may have older ones).
            try:
                from core.window_manager import OPEN_WINDOWS
                for win in reversed(list(OPEN_WINDOWS)):
                    if (getattr(win, "_app_id", None) == app_id
                            and _win_alive(win)):
                        result = win
                        break
            except Exception:
                pass
        return result
    # Registry-less fallback (headless/tests): only apps with a known
    # direct opener can launch; everything else fails closed.
    from core.connected import navigation as connected_nav  # noqa: F401
    if app_id == "Connected":
        try:
            from ui.connected_window import open_connected_window
            return open_connected_window(app, **nav_kwargs)
        except Exception:
            return None
    return None


# ---------------------------------------------------------------------
# Public contract
# ---------------------------------------------------------------------

def activate_app(app: Any, app_id: str, *, kind: str | None = None,
                 target_id: str | None = None,
                 destination: Any = None,
                 surface: str | None = None) -> Any | None:
    """Activate ``app_id``, optionally deep-linking to ``kind``/``target``.

    ``surface="pane"`` (WP-U-5A) requests the desktop Focus Pane for
    apps whose route declares ``pane_supported``; it bypasses window
    reuse (the pane host owns single-instance + rebuild-on-show) and
    degrades to the normal window path when no pane host exists or the
    app has no pane support. Returns the reused/opened window — or the
    pane content widget for pane activations — ``None`` when the app or
    destination cannot be resolved. Never raises for bad input —
    invalid hints degrade to a plain app activation.
    """
    if not isinstance(app_id, str) or not _APP_ID_RE.match(app_id):
        return None
    app_id = app_id.strip()
    route = _route_for(app_id)

    # Shape-validate the hint; malformed hints degrade to untargeted.
    has_kind = isinstance(kind, str) and bool(_KIND_RE.match(kind))
    has_target_id = (target_id is not None
                     and bool(_TARGET_RE.match(str(target_id))))
    has_target = (destination is not None
                  or (has_kind and has_target_id))

    kind_arg = kind if has_kind else None
    target_arg = str(target_id) if has_target_id else None

    # 0) Focus Pane surface: explicit pane requests are handled by the
    #    desktop pane host before any window reuse/launch. Auth-gated
    #    deep links keep the same pending-navigation semantics.
    if (surface or "").strip().lower() == "pane" and route.pane_supported:
        pane = _focus_pane(app)
        if pane is not None:
            registry = getattr(app, "registry", None)
            if (has_target and registry is not None
                    and _requires_auth(app, app_id) and not _signed_in()):
                return _pending_login(app, app_id, kind_arg, target_arg,
                                      destination, surface="pane")
            nav_kwargs: dict = {}
            if has_target and route.launch_kwargs is not None:
                try:
                    nav_kwargs = route.launch_kwargs(
                        kind_arg, target_arg, destination) or {}
                except Exception:
                    nav_kwargs = {}
            try:
                result = pane.show(app, app_id, nav_kwargs)
            except Exception:
                result = None
            if result is not None:
                # WP-U-5B: pane activation is a real app activation —
                # record recency with the same identity the window path
                # uses. Only on success: failed builds and internal
                # rebuilds never reach this line.
                try:
                    rec = getattr(registry, "record_recent", None)
                    if callable(rec):
                        rec(app_id)
                except Exception:
                    pass
                return result
            # pane build failed — degrade to the window path

    # 1) Reuse: lift + focus the live window; navigate when the route
    #    supports it. ``multi_instance`` routes skip reuse only for
    #    TARGETED activation (a deep link must open its payload); an
    #    untargeted activate still reuses the running window.
    if not route.multi_instance or not has_target:
        win = _find_app_window(app_id, route)
        if win is not None:
            _lift(win)
            if has_target and route.navigate is not None:
                try:
                    route.navigate(win, kind_arg, target_arg, destination)
                except Exception:
                    pass
            # Rebuild-on-focus hook (WP-U-5A): surfaces that share a
            # JSON store with another view (Notes window ↔ Focus Pane)
            # refresh from disk when clean. Opt-in per window; a dirty
            # or persisting surface declines inside its own handler.
            reload_fn = getattr(win, "_surface_reload", None)
            if callable(reload_fn):
                try:
                    reload_fn()
                except Exception:
                    pass
            return win

    # 2) Auth gate: targeted deep links into gated apps wait for
    #    sign-in, then replay the full activation. Only possible with a
    #    real registry (the login surface needs the shell).
    registry = getattr(app, "registry", None)
    if (has_target and registry is not None
            and _requires_auth(app, app_id) and not _signed_in()):
        return _pending_login(app, app_id, kind_arg, target_arg,
                              destination)

    # 3) Fresh launch through the registry (recent-apps, fullscreen,
    #    loader, ``_app_id`` tagging) or the direct fallback.
    return _launch(app, app_id, route, has_target,
                   kind_arg, target_arg, destination)
