"""Typed internal navigation contract for Connected (WP-Connected-11B).

Notification payloads carry only *hints* — a destination kind and a
stable entity id. This module validates those hints into a
:class:`Destination`; it never authorizes anything. Every destination
is re-fetched through the existing authenticated service layer by the
Connected window controller, so Share/workspace/conversation permission
checks always run again at navigation time.

Kinds:
    conversation — direct/group chat (metadata kind "chat")
    workspace    — team workspace (metadata "workspace_id")
    document     — shared document (metadata kind "share"/"document")
    colleague    — directory entry (reserved; currently informational)
    notification — the notification center itself
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any

# Allowlisted metadata keys -> destination kind. Mirrors the backend
# _SAFE_METADATA_KEYS allowlist; unknown keys are ignored.
_KIND_MAP = {
    ("chat", "conversation_id"): "conversation",
    ("conversation", "conversation_id"): "conversation",
    ("workspace", "workspace_id"): "workspace",
    ("workspace", "workspace_slug"): "workspace",
    ("share", "document_id"): "document",
    ("share", "doc_id"): "document",
    ("document", "document_id"): "document",
    ("document", "doc_id"): "document",
}

_ID_RE = re.compile(r"^[A-Za-z0-9_\-]{1,64}$")
KINDS = frozenset(
    {"conversation", "workspace", "document", "colleague",
     "notification"})


@dataclass(frozen=True)
class Destination:
    """A validated, authorization-free navigation hint."""
    kind: str
    id: str

    def __post_init__(self) -> None:
        if self.kind not in KINDS:
            raise ValueError(f"unknown destination kind: {self.kind}")
        if not _ID_RE.match(self.id or ""):
            raise ValueError("invalid destination id")


def destination_from_metadata(meta: dict[str, Any] | None
                              ) -> Destination | None:
    """Extract a Destination from sanitized notification metadata.

    Returns None for missing/malformed/unsupported metadata — callers
    treat that as 'no deep link', never as an error.
    """
    if not isinstance(meta, dict):
        return None
    kind_hint = meta.get("kind")
    for (k, id_key), kind in _KIND_MAP.items():
        if kind_hint == k and meta.get(id_key):
            try:
                return Destination(kind, str(meta[id_key]))
            except ValueError:
                return None
    # Kind-less workspace hints (workspace_service emits bare ids).
    if meta.get("workspace_id"):
        try:
            return Destination("workspace", str(meta["workspace_id"]))
        except ValueError:
            return None
    return None


def parse_destination(kind: str, ident: str) -> Destination | None:
    """Validate an explicit (kind, id) pair; None when invalid."""
    if ident is None or kind is None:
        return None
    try:
        return Destination(str(kind), str(ident))
    except (ValueError, TypeError):
        return None


# ---------------------------------------------------------------------
# Window lookup / activation
# ---------------------------------------------------------------------

def find_connected_window() -> Any | None:
    """Return the live Connected toplevel, if one exists.

    Identified by the controller back-reference set in
    ``ui.connected_window`` — never by title text.
    """
    try:
        from core.window_manager import OPEN_WINDOWS
    except Exception:
        return None
    for win in list(OPEN_WINDOWS):
        try:
            if getattr(win, "_connected_controller", None) is not None:
                if win.winfo_exists():
                    return win
        except Exception:
            continue
    return None


def activate_connected(app: Any, dest: Destination | None = None
                       ) -> Any | None:
    """Bring the Connected window forward, navigating to ``dest``.

    Reuses the existing window when present (no duplicates); opens a new
    one via the normal entry point otherwise. Returns the window or
    None when the app cannot host it.
    """
    win = find_connected_window()
    if win is not None:
        try:
            win.lift()
            win.focus_force()
        except Exception:
            pass
        ctrl = getattr(win, "_connected_controller", None)
        if ctrl is not None and dest is not None:
            try:
                ctrl._navigate_to(dest)
            except Exception:
                pass
        return win
    try:
        from ui.connected_window import open_connected_window
        return open_connected_window(app, navigate_to=dest)
    except Exception:
        return None
