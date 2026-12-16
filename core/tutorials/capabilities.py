"""Capability probes for tutorial availability (Tk-free).

Decides whether a tutorial's declared requirements are actually met on
this machine/session.  All external lookups are injectable so tests run
without apps, auth or network.  Defaults lazily import the real
MarwanaOS services — importing this module never initializes them.
"""
from __future__ import annotations

from typing import Any, Callable

from core.logger import get_logger
from core.tutorials.models import TutorialDefinition

logger = get_logger("TutorialCapabilities")

# Shell surfaces that exist for the whole session but are NOT registry
# apps — the app-availability probe cannot see them, so they get an
# explicit always-available exception.  Keep this set tiny and honest:
# only ids that are genuinely present whenever MarwanaOS is running.
SHELL_APP_IDS = frozenset({"Desktop"})


def _default_app_available(app_id: str) -> bool:
    """App visible & launchable via the real registry (lazy import)."""
    try:
        from core.app_lifecycle import get_app_instance, get_registry
        registry = get_registry(get_app_instance())
        if registry is None:
            return False
        app = registry.by_name(app_id, include_hidden=True)
        if app is None or getattr(app, "hidden", False):
            return False
        # Auth-gated apps require a signed-in account to be 'available'.
        if getattr(app, "requires_authentication", False):
            try:
                from core.connected import auth as _auth
                if not _auth.account_auth.is_signed_in():
                    return False
            except Exception:
                return False
        return True
    except Exception as exc:
        logger.debug("app_available(%r) failed: %s", app_id, exc)
        return False


def _default_connected_available() -> bool:
    try:
        from core.connected.status import connection_status
        return bool(connection_status().available)
    except Exception:
        return False


def _default_authenticated() -> bool:
    try:
        from core.connected import auth as _auth
        return bool(_auth.account_auth.is_signed_in())
    except Exception:
        return False


def _default_ollama_available() -> bool:
    """MARWANA CHAT's local AI runtime probe (no guaranteed 'running'
    attribute — treat reachable service as available)."""
    try:
        from core.ai_providers.local_ollama import LocalOllamaProvider
        provider = LocalOllamaProvider()
        for attr in ("is_available", "is_running", "check"):
            fn = getattr(provider, attr, None)
            if callable(fn):
                try:
                    return bool(fn())
                except Exception:
                    continue
        return False
    except Exception:
        return False


def _default_whiteboard_available() -> bool:
    """True while the Whiteboard host (pywebview or fallback server)
    is actually running — the board lives in a separate process, so a
    tutorial for it is only meaningful when the app is open."""
    try:
        from apps import whiteboard as wb
        with wb._lock:
            proc, server = wb._proc, wb._fallback_server
        if proc is not None and proc.poll() is None:
            return True
        return server is not None
    except Exception:
        return False


# Named probes usable in TutorialDefinition.availability tuples.
BUILTIN_PROBES: dict[str, Callable[[], bool]] = {
    "connected": _default_connected_available,
    "authenticated": _default_authenticated,
    "ollama": _default_ollama_available,
    "whiteboard": _default_whiteboard_available,
}


class Capabilities:
    """Resolves tutorial availability from injected or default probes."""

    def __init__(self,
                 app_available: Callable[[str], bool] | None = None,
                 probes: dict[str, Callable[[], bool]] | None = None,
                 current_version: str | None = None) -> None:
        self._app_available = app_available or _default_app_available
        self._probes = dict(BUILTIN_PROBES)
        if probes:
            self._probes.update(probes)
        self.current_version = current_version

    def app_available(self, app_id: str) -> bool:
        # Shell surfaces are part of the running OS itself — always
        # available regardless of what the app-registry probe reports.
        if app_id in SHELL_APP_IDS:
            return True
        try:
            return bool(self._app_available(app_id))
        except Exception as exc:
            logger.debug("app_available(%r) probe failed: %s", app_id, exc)
            return False

    def probe(self, name: str) -> bool:
        fn = self._probes.get(name)
        if fn is None:
            logger.debug("unknown capability probe '%s'", name)
            return False
        try:
            return bool(fn())
        except Exception as exc:
            logger.debug("capability probe '%s' failed: %s", name, exc)
            return False

    def tutorial_available(self, tutorial: TutorialDefinition) -> bool:
        """Full gate: version compat + app visible + declared probes +
        auth flag."""
        if not tutorial.is_compatible(self.current_version):
            return False
        if not self.app_available(tutorial.app_id):
            return False
        if tutorial.requires_auth and not self.probe("authenticated"):
            return False
        return all(self.probe(name) for name in tutorial.availability)

    def available_tutorials(self, catalog) -> list[TutorialDefinition]:
        return [t for t in catalog.all_tutorials()
                if self.tutorial_available(t)]
