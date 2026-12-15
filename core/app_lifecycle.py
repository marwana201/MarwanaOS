"""Runtime handle to the single running shell instance.

Services that need read-only access to the live AppRegistry (tutorial
capability probes, future integrations) must not construct a second
shell or import Tk.  The shell registers itself once during startup;
lookups degrade cleanly to ``None`` before registration or in tests.
"""
from __future__ import annotations

_app = None


def register_app_instance(app) -> None:
    """Called once by the shell (MarwanaOS) during startup."""
    global _app
    _app = app


def get_app_instance():
    return _app


def get_registry(app=None):
    """Return the live ``AppRegistry`` of the running shell, or ``None``.

    Falls back to constructing a registry for duck-typed app objects
    that do not expose ``.registry`` yet (tests, partial shells).
    """
    if app is None:
        app = get_app_instance()
    if app is None:
        return None
    registry = getattr(app, "registry", None)
    if registry is None:
        try:
            from core.app_registry import AppRegistry
            registry = AppRegistry(app)
            try:
                app.registry = registry
            except Exception:
                pass
        except Exception:
            return None
    return registry
