"""Shared helpers and palette for the Connected shell (WP-Connected-13.1).

Pure functions and constants used by ``ui.connected_window`` (shell)
and ``ui.connected_chat`` (conversation surface). No Tk widgets are
created here, so every helper stays unit-testable without a display.
"""

from __future__ import annotations

from typing import Any

from core.i18n import tr
from ui.design import DANGER, MUTED, PANEL_ACTIVE, SUCCESS, TEXT, \
    WARNING

BG = "#0E1420"
PANEL = "#151C2B"
CARD = "#1B2436"
BORDER = "#26314A"
ACCENT = "#4C7DFF"
ACCENT_HOVER = "#5E8FFF"
OWN_BUBBLE = "#22304F"  # subtle accent tint for the user's own messages

MAX_RENDERED = 120      # bounded message widgets per conversation
TYPING_TTL = 6.0        # seconds a typing indicator stays visible
PAGE_SIZE = 50          # messages per history page
REACTIONS = ["👍", "❤️", "😂"]


def T(key: str, **values: Any) -> str:
    return tr(key, **values)


def _post(window, fn, *args) -> None:
    try:
        window.after(0, fn, *args)
    except Exception:
        pass


def _fmt_time(iso: str | None) -> str:
    if not iso:
        return ""
    try:
        from datetime import datetime
        dt = datetime.fromisoformat(str(iso).replace("Z", "+00:00"))
        return dt.strftime("%d-%m %H:%M")
    except Exception:
        return ""


def _fmt_day(iso: str | None) -> str:
    if not iso:
        return ""
    try:
        from datetime import datetime
        dt = datetime.fromisoformat(str(iso).replace("Z", "+00:00"))
        return dt.strftime("%d %b %Y")
    except Exception:
        return ""


def _items_list(data: Any) -> list:
    """Normalize list endpoints that return ``{"items": [...]}``,
    ``{"conversations": [...]}``, ``{"workspaces": [...]}`` or
    ``{"messages": [...]}`` — or a bare list. Anything else -> []."""
    if isinstance(data, list):
        return data
    if isinstance(data, dict):
        for key in ("items", "conversations", "workspaces",
                    "messages", "notifications"):
            val = data.get(key)
            if isinstance(val, list):
                return val
    return []


def _members_list(data: Any) -> list:
    """Conversation-member endpoints return ``{"members": [...]}``,
    ``{"items": [...]}`` or a bare list."""
    if isinstance(data, list):
        return data
    if isinstance(data, dict):
        for key in ("members", "items"):
            val = data.get(key)
            if isinstance(val, list):
                return val
    return []


def _conv_display_title(c: dict) -> str:
    """Conversation label: explicit title, else the DM counterpart's
    display name/username (direct conversations carry no title)."""
    title = c.get("title") or c.get("name")
    if title:
        return str(title)
    other = c.get("other_user") or {}
    if isinstance(other, dict):
        return str(other.get("display_name")
                   or other.get("username")
                   or tr("connected.chat_fallback"))
    return tr("connected.chat_fallback")


def _message_sender_id(m: dict) -> str | None:
    """Stable sender identity for ownership checks — the authenticated
    account id, never a display name."""
    sender = m.get("sender")
    if isinstance(sender, dict):
        sid = sender.get("id")
        if sid:
            return str(sid)
    sid = m.get("sender_id")
    return str(sid) if sid else None


def _is_own_message(m: dict, my_id: str | None) -> bool:
    """True only when the sender id provably equals the session user id."""
    if not my_id:
        return False
    return _message_sender_id(m) == str(my_id)


def _sender_name(m: dict) -> str:
    s = m.get("sender") if isinstance(m.get("sender"), dict) else {}
    return str(s.get("display_name") or s.get("username")
               or m.get("sender_name") or m.get("sender_id") or "?")


def _message_actions(m: dict, my_id: str | None) -> dict:
    """Which affordances a message row may show. Edit/delete are gated
    on authenticated sender id AND server-side authorization remains
    authoritative — this only hides UI the backend would reject."""
    own = _is_own_message(m, my_id)
    system = m.get("type") == "system" or bool(m.get("deleted"))
    editable = own and not system and not m.get("share_ref")
    return {"reply": not system, "react": not system,
            "edit": editable, "delete": editable}


def _reaction_is_mine(reaction: dict, my_id: str | None) -> bool:
    if not my_id:
        return False
    for u in reaction.get("users") or []:
        if isinstance(u, dict) and str(u.get("user_id")) == str(my_id):
            return True
        if u == my_id:
            return True
    return False


def _member_permissions(my_role: str | None, member: dict,
                        my_id: str | None) -> dict:
    """Group-info action rules — mirrors ui/chat_window.py exactly:
    add member for owner/admin; role change + removal for owner;
    removal of plain members for owner/admin. Never for self/owner."""
    uid = member.get("user_id") or member.get("id")
    is_self = bool(my_id) and str(uid) == str(my_id)
    role = member.get("role")
    privileged = my_role in ("owner", "admin")
    can_touch = privileged and not is_self and role != "owner"
    return {
        "remove": can_touch and (
            my_role == "owner" or role == "member"),
        "promote": can_touch and my_role == "owner"
        and role == "member",
        "demote": can_touch and my_role == "owner"
        and role == "admin",
    }


def _parse_member_refs(text: str) -> list[str]:
    """Comma/semicolon separated member references -> clean list."""
    return [m.strip() for m in
            str(text or "").replace(";", ",").split(",")
            if m.strip()]


def _typing_prune(typing_users: dict, now: float) -> dict:
    return {u: exp for u, exp in typing_users.items() if exp > now}


# ------------------------------------------------- conv list search/filter
CONV_FILTERS = ("all", "unread", "direct", "group")


def _conv_unread(c: dict) -> int:
    """Unread count tolerant of both backend spellings."""
    try:
        return int(c.get("unread") or c.get("unread_count") or 0)
    except (TypeError, ValueError):
        return 0


def _conv_search_text(c: dict) -> str:
    """Case-folded haystack for conversation-list search.

    Covers the display title, the DM counterpart's display name and
    username, and the last-message preview — all fields already present
    in the ``/chat/conversations`` payload. Group member names are NOT
    in that payload (only ``member_count``), so they cannot be matched
    without a per-conversation members fetch; documented limitation.
    """
    parts = [_conv_display_title(c)]
    other = c.get("other_user")
    if isinstance(other, dict):
        parts.append(str(other.get("display_name") or ""))
        parts.append(str(other.get("username") or ""))
    lm = c.get("last_message")
    if isinstance(lm, dict):
        parts.append(str(lm.get("preview") or ""))
    return "\n".join(p for p in parts if p).casefold()


def _conv_filter_match(c: dict, filt: str) -> bool:
    if filt == "unread":
        return _conv_unread(c) > 0
    if filt in ("direct", "group"):
        return c.get("type") == filt
    return True


def _filter_conversations(convs: Any, query: str = "",
                          filt: str = "all") -> list:
    """Client-side narrowing of the loaded conversation list.

    There is no server-side conversation-search endpoint
    (``chat_service.search`` searches *messages*), so this filters the
    full list returned by ``chat_conversations`` — not just a visible
    page. Order is preserved; selection/active state is untouched.
    """
    q = (query or "").strip().casefold()
    out = []
    for c in convs or []:
        if not isinstance(c, dict):
            continue
        if not _conv_filter_match(c, filt):
            continue
        if q and q not in _conv_search_text(c):
            continue
        out.append(c)
    return out
