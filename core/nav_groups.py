"""Unified Experience navigation groups (WP-U-1 structure, WP-U-2 launcher).

Tk-free mapping from registry app names to the approved WP-U-1
navigation groups. The desktop shell and the start-menu launcher share
this single source so grouping never forks.

Groups (WP-U-1 §C):

* ``home``      — Overview/zoekt surface (not an app group; chips only)
* ``connected`` — Connected collaboration suite (one inbox, no dupes)
* ``create``    — Create & Teach (Whiteboard/Math Studio/MarwanAI pane)
* ``classroom`` — Classroom Mode/Timer + teaching-day utilities
* ``system``    — File Manager, Terminal, monitors, utilities
* ``settings``  — Settings + central account surface

Deviations from the WP-U-1 sketch (documented in the WP-U-2 report):
MarwanAI has no registry entry — "MARWANA CHAT" fills the MarwanAI slot
(the old MarwanAI lab app was removed; the web MarwanAI is not yet
integrated pending R4H acceptance). Invitations/Notifications/Chat/
Workspaces/Share sit under Connected because they are the authenticated
collaboration suite. My Account sits under Settings (central account
provision per WP-0 D6).
"""

from __future__ import annotations

# Ordered for display; "home" is the launcher surface itself.
GROUP_ORDER = ("home", "connected", "create", "classroom", "system",
               "settings")

# i18n keys for chip/section labels (locales/*.json).
GROUP_LABEL_KEYS = {
    "home": "launcher.group.all",
    "connected": "launcher.group.connected",
    "create": "launcher.group.create",
    "classroom": "launcher.group.classroom",
    "system": "launcher.group.system",
    "settings": "launcher.group.settings",
}

_GROUP_NAMES = {
    "home": "Home",
    "connected": "Connected",
    "create": "Create & Teach",
    "classroom": "Classroom",
    "system": "System",
    "settings": "Settings",
}

# Explicit app → group assignments. Registry ``name`` values are the
# canonical keys (they are what ``recent_apps``/``favorites`` store).
_APP_GROUPS = {
    # Connected suite — the authenticated collaboration environment.
    "Connected": "connected",
    "Chat": "connected",
    "Workspaces": "connected",
    "Notifications": "connected",
    "Invitations": "connected",
    "MarwanaOS Share": "connected",
    # Create & Teach — dedicated windows stay dedicated (WP-0 §0.1).
    "Digital Whiteboard": "create",
    "Math Studio": "create",
    "Math Toolbox": "create",
    "MARWANA CHAT": "create",   # MarwanAI slot — see module docstring
    "Notes": "create",
    "Lesson Planner": "create",
    "Teaching Library": "create",
    # Classroom — teaching-day tools.
    "Classroom Mode": "classroom",
    "Classroom Timer": "classroom",
    "Teacher Workspace": "classroom",
    "Calendar": "classroom",
    # System — shell utilities and monitors.
    "File Manager": "system",
    "Terminal": "system",
    "System Monitor": "system",
    "Task Manager": "system",
    "Display Guard": "system",
    "Calculator": "system",
    "Owner Console": "system",
    # Settings — central preferences + account.
    "Settings": "settings",
    "My Account": "settings",
}

# Fallback for apps added to the registry after this table: derive the
# group from the registry category so new apps land somewhere sensible.
_CATEGORY_FALLBACK = {
    "System": "system",
    "Tools": "system",
    "Settings": "settings",
    "Classroom": "classroom",
    "Mathematics": "create",
    "Productivity": "create",
}


def group_name(group: str) -> str:
    """English display name for a group id (tests/docs; UI uses tr())."""
    return _GROUP_NAMES.get(group, group)


def group_for(app_name: str | None, category: str | None = None) -> str:
    """Resolve the nav group for a registry app name.

    ``category`` is the app's registry category, used only when the name
    is not explicitly mapped. Unknown names without a category fall back
    to ``"system"`` — visible but never silently dropped.
    """
    if app_name:
        mapped = _APP_GROUPS.get(str(app_name))
        if mapped:
            return mapped
    if category:
        return _CATEGORY_FALLBACK.get(str(category), "system")
    return "system"


def group_for_result(result) -> str | None:
    """Nav group for a ``core.search_engine.SearchResult``.

    App results resolve through their payload app name; content results
    (note/lesson/math_document/event/whiteboard/material) resolve via
    the app they open into. Returns ``None`` for results with no app
    binding so callers can decide the default.
    """
    payload = getattr(result, "payload", None) or {}
    app_name = payload.get("app") or payload.get("fallback_app")
    if app_name:
        return group_for(str(app_name))
    kind = getattr(result, "kind", "")
    # Kinds that always open inside a known app even without payload.
    kind_app = {
        "note": "Notes",
        "lesson": "Lesson Planner",
        "math_document": "Math Studio",
        "event": "Calendar",
        "whiteboard": "Digital Whiteboard",
    }.get(kind)
    return group_for(kind_app) if kind_app else None


def apps_by_group(registry, include_hidden: bool = False) -> dict:
    """``{group: tuple[AppDefinition, ...]}`` in ``GROUP_ORDER``.

    Groups with no apps are omitted. Order inside a group follows the
    registry declaration order (the product's canonical ordering).
    """
    grouped: dict[str, list] = {}
    for app in getattr(registry, "apps", ()):
        if getattr(app, "hidden", False) and not include_hidden:
            continue
        grouped.setdefault(group_for(app.name, app.category), []).append(app)
    return {group: tuple(grouped[group])
            for group in GROUP_ORDER[1:] if group in grouped}
