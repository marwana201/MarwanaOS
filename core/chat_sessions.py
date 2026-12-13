"""Local, versioned conversation storage shared by MARWANA CHAT and AI Lab."""
from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path
import json
import uuid

from core.ai_lab import AI_LAB_DIR, CHAT_FILE, load_chat_history


SESSIONS_FILE = AI_LAB_DIR / "chat_sessions.json"

_read_cache: dict = {"key": None, "data": None}


def _now():
    return datetime.now(timezone.utc).isoformat()


def _cache_key():
    try:
        stat = SESSIONS_FILE.stat()
        return (stat.st_mtime_ns, stat.st_size)
    except OSError:
        return None


def _read():
    key = _cache_key()
    if _read_cache["key"] == key and _read_cache["data"] is not None:
        return _read_cache["data"]
    try:
        data = json.loads(SESSIONS_FILE.read_text(encoding="utf-8"))
        data = data if isinstance(data, dict) and isinstance(data.get("sessions"), list) else {"version": 1, "sessions": []}
    except (OSError, json.JSONDecodeError):
        data = {"version": 1, "sessions": []}
    _read_cache["key"] = key
    _read_cache["data"] = data
    return data


def _write(data):
    import time as _time
    AI_LAB_DIR.mkdir(parents=True, exist_ok=True)
    temporary = SESSIONS_FILE.with_name(
        SESSIONS_FILE.stem + f".{uuid.uuid4().hex}.tmp")
    temporary.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    # Windows: os.replace kan kortstondig falen (WinError 5) als een
    # andere thread het doelbestand leest/schrijft — korte retry.
    for attempt in range(6):
        try:
            temporary.replace(SESSIONS_FILE)
            break
        except PermissionError:
            if attempt == 5:
                raise
            _time.sleep(0.025 * (attempt + 1))
    _read_cache["key"] = _cache_key()
    _read_cache["data"] = data


def _sanitize_messages(messages):
    sanitized = []
    for item in messages:
        if isinstance(item, dict) and item.get("role") in {"user", "assistant"} and isinstance(item.get("content"), str):
            record = {
                "id": str(item.get("id") or uuid.uuid4()),
                "role": item["role"],
                "content": item["content"],
                "at": item.get("at") or _now(),
            }
            if isinstance(item.get("attachments"), list):
                record["attachments"] = [str(name) for name in item["attachments"]]
            if "variants" in item and isinstance(item["variants"], list):
                record["variants"] = [str(v) for v in item["variants"]]
                try:
                    record["active_variant"] = int(item.get("active_variant", 0))
                except (TypeError, ValueError):
                    record["active_variant"] = 0
            if "reactions" in item and isinstance(item["reactions"], list):
                record["reactions"] = [str(r) for r in item["reactions"]]
            if "favorite" in item:
                record["favorite"] = bool(item["favorite"])
            if isinstance(item.get("model_message"), str):
                record["model_message"] = item["model_message"]
            if isinstance(item.get("quality"), dict):
                record["quality"] = item["quality"]
            sanitized.append(record)
    return sanitized


def _migrate_legacy(data):
    if data["sessions"] or not CHAT_FILE.exists():
        return data
    legacy = load_chat_history()
    if legacy:
        session = new_session("Eerder gesprek", persist=False)
        session["messages"] = _sanitize_messages(legacy)
        session["updated_at"] = _now()
        data["sessions"].append(session)
        _write(data)
    return data


def sessions(query="", include_archived=False, favorites_only=False, pinned_first=True):
    data = _migrate_legacy(_read())
    needle = query.casefold().strip()
    values = data["sessions"]
    if not include_archived:
        values = [s for s in values if not s.get("archived", False)]
    if favorites_only:
        values = [s for s in values if s.get("favorite", False)]
    if needle:
        values = [item for item in values if needle in item.get("title", "").casefold() or
                  any(needle in message.get("content", "").casefold() for message in item.get("messages", []))]
    if pinned_first:
        return sorted(values, key=lambda item: (bool(item.get("pinned", False)), item.get("updated_at", "")), reverse=True)
    return sorted(values, key=lambda item: item.get("updated_at", ""), reverse=True)


def new_session(title="Nieuw gesprek", persist=True):
    item = {
        "id": str(uuid.uuid4()),
        "title": title[:100],
        "favorite": False,
        "pinned": False,
        "archived": False,
        "created_at": _now(),
        "updated_at": _now(),
        "messages": []
    }
    if persist:
        data = _migrate_legacy(_read())
        data["sessions"].append(item)
        _write(data)
    return item


def get_session(identifier):
    data = _migrate_legacy(_read())
    return next((item for item in data["sessions"] if item.get("id") == identifier), None)


def save_session(session):
    data = _migrate_legacy(_read())
    session = dict(session)
    session["messages"] = _sanitize_messages(session.get("messages", []))
    session["updated_at"] = _now()
    session.setdefault("favorite", False)
    session.setdefault("pinned", False)
    session.setdefault("archived", False)
    for index, item in enumerate(data["sessions"]):
        if item.get("id") == session.get("id"):
            data["sessions"][index] = session
            _write(data)
            return session
    data["sessions"].append(session)
    _write(data)
    return session


def delete_session(identifier):
    data = _migrate_legacy(_read())
    before = len(data["sessions"])
    data["sessions"] = [item for item in data["sessions"] if item.get("id") != identifier]
    _write(data)
    return len(data["sessions"]) != before


def delete_sessions(identifiers: list[str]) -> int:
    ids = set(identifiers)
    data = _migrate_legacy(_read())
    before = len(data["sessions"])
    data["sessions"] = [item for item in data["sessions"] if item.get("id") not in ids]
    _write(data)
    return before - len(data["sessions"])


def archive_session(identifier: str, archived: bool = True):
    data = _migrate_legacy(_read())
    for item in data["sessions"]:
        if item.get("id") == identifier:
            item["archived"] = bool(archived)
            item["updated_at"] = _now()
            _write(data)
            return item
    return None


def pin_session(identifier: str, pinned: bool = True):
    data = _migrate_legacy(_read())
    for item in data["sessions"]:
        if item.get("id") == identifier:
            item["pinned"] = bool(pinned)
            item["updated_at"] = _now()
            _write(data)
            return item
    return None


def duplicate_session(identifier: str):
    original = get_session(identifier)
    if not original:
        return None
    copy = new_session(title=f"{original.get('title', 'Gesprek')} (kopie)", persist=True)
    copy["messages"] = list(original.get("messages", []))
    copy["favorite"] = original.get("favorite", False)
    copy["pinned"] = False
    copy["archived"] = False
    return save_session(copy)


def cleanup_empty_sessions(exclude_id: str | None = None) -> int:
    """Permanently delete sessions that have zero messages.

    If exclude_id is provided, an empty active draft session is spared while in use.
    """
    data = _migrate_legacy(_read())
    original_count = len(data["sessions"])
    data["sessions"] = [
        item for item in data["sessions"]
        if (item.get("messages") and len(item["messages"]) > 0)
        or (exclude_id and item.get("id") == exclude_id)
    ]
    cleaned = original_count - len(data["sessions"])
    if cleaned > 0:
        _write(data)
    return cleaned


def date_category(iso_timestamp: str) -> str:
    try:
        dt = datetime.fromisoformat(iso_timestamp.replace("Z", "+00:00"))
        today = datetime.now().astimezone().date()
        diff = (today - dt.astimezone().date()).days
        if diff <= 0:
            return "Vandaag"
        elif diff == 1:
            return "Gisteren"
        elif diff < 7:
            return "Deze week"
        elif diff < 30:
            return "Deze maand"
        else:
            return "Eerder"
    except Exception:
        return "Eerder"


def session_preview(session: dict) -> dict:
    msgs = session.get("messages", [])
    count = len(msgs)
    last_snippet = ""
    if count > 0:
        last = msgs[-1]
        text = last.get("content", "").replace("\n", " ").strip()
        last_snippet = text[:55] + ("…" if len(text) > 55 else "")
    cat = date_category(session.get("updated_at") or session.get("created_at") or _now())
    return {
        "message_count": count,
        "last_snippet": last_snippet,
        "category": cat,
        "is_pinned": bool(session.get("pinned", False)),
        "is_archived": bool(session.get("archived", False)),
        "is_favorite": bool(session.get("favorite", False)),
    }


def export_session(session, target, markdown=False):
    lines = [f"# {session.get('title', 'MARWANA CHAT')}" if markdown else session.get("title", "MARWANA CHAT"), ""]
    for message in session.get("messages", []):
        role = "Jij" if message.get("role") == "user" else "MarwanAI"
        stamp = message.get("at", "")[:19].replace("T", " ")
        lines.extend(([f"## {role} — {stamp}", message.get("content", ""), ""] if markdown else
                      [f"{role} — {stamp}", message.get("content", ""), ""]))
        attachments = message.get("attachments") or []
        if attachments:
            lines.insert(len(lines) - 1, "📎 " + ", ".join(str(a) for a in attachments))
    Path(target).write_text("\n".join(lines), encoding="utf-8")


def _escape_html(value: str) -> str:
    return (str(value).replace("&", "&amp;").replace("<", "&lt;")
            .replace(">", "&gt;").replace('"', "&quot;"))


def export_session_advanced(session: dict, target: str | Path, format_type: str = "markdown") -> Path:
    path = Path(target)
    fmt = format_type.lower()
    title = session.get("title", "MARWANA CHAT")
    messages = session.get("messages", [])

    if fmt == "json":
        export_data = {
            "title": title,
            "created_at": session.get("created_at"),
            "updated_at": session.get("updated_at"),
            "messages": messages,
            "exporter": "MarwanaOS MARWANA CHAT",
        }
        path.write_text(json.dumps(export_data, ensure_ascii=False, indent=2), encoding="utf-8")
        return path

    if fmt == "html":
        rows = []
        for m in messages:
            role = "Jij" if m.get("role") == "user" else "MarwanAI"
            stamp = (m.get("at", "")[:19]).replace("T", " ")
            cls = "user" if m.get("role") == "user" else "assistant"
            content = _escape_html(m.get("content", "")).replace("\n", "<br>")
            attachments = m.get("attachments") or []
            att_html = (f'<div class="atts">📎 {_escape_html(", ".join(str(a) for a in attachments))}</div>'
                        if attachments else "")
            rows.append(f"""<div class="msg {cls}"><div class="author">{role} <span class="time">{stamp}</span></div><div class="bubble">{content}</div>{att_html}</div>""")
        
        html = f"""<!DOCTYPE html>
<html lang="nl">
<head>
<meta charset="utf-8">
<title>{_escape_html(title)} — MARWANA CHAT</title>
<style>
  body {{ font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, Helvetica, Arial, sans-serif; background: #070E17; color: #E8ECEF; max-width: 860px; margin: 40px auto; padding: 0 20px; line-height: 1.6; }}
  h1 {{ color: #58D6E8; border-bottom: 1px solid #1E2D3D; padding-bottom: 12px; font-size: 24px; }}
  .msg {{ margin: 20px 0; padding: 14px 18px; border-radius: 8px; }}
  .user {{ background: #0E1A27; border-left: 4px solid #4A90E2; }}
  .assistant {{ background: #0A1420; border-left: 4px solid #58D6E8; }}
  .author {{ font-size: 13px; font-weight: bold; color: #C6B895; margin-bottom: 6px; }}
  .time {{ font-weight: normal; color: #7B8794; font-size: 11px; margin-left: 8px; }}
  .bubble {{ font-size: 14px; word-break: break-word; }}
  .atts {{ font-size: 12px; color: #7B8794; margin-top: 6px; }}
  footer {{ text-align: center; color: #52606D; font-size: 11px; margin-top: 50px; border-top: 1px solid #14202C; padding-top: 15px; }}
</style>
</head>
<body>
<h1>{_escape_html(title)}</h1>
{"".join(rows)}
<footer>Geëxporteerd uit MarwanaOS MARWANA CHAT</footer>
</body>
</html>"""
        path.write_text(html, encoding="utf-8")
        return path

    if fmt == "txt":
        lines = [title, "=" * len(title), ""]
        for m in messages:
            role = "Jij" if m.get("role") == "user" else "MarwanAI"
            stamp = (m.get("at", "")[:19]).replace("T", " ")
            lines.append(f"{role} [{stamp}]:")
            lines.append(m.get("content", ""))
            attachments = m.get("attachments") or []
            if attachments:
                lines.append("📎 " + ", ".join(str(a) for a in attachments))
            lines.append("")
        path.write_text("\n".join(lines), encoding="utf-8")
        return path

    export_session(session, path, markdown=True)
    return path


def import_session(file_path: str | Path) -> dict:
    path = Path(file_path)
    if not path.exists():
        raise FileNotFoundError(f"Bestand niet gevonden: {path}")
    raw = path.read_text(encoding="utf-8")
    title = path.stem
    messages = []
    
    if path.suffix.lower() == ".json":
        data = json.loads(raw)
        title = data.get("title", title)
        messages = data.get("messages", [])
    elif path.suffix.lower() in {".md", ".txt"}:
        current_role = None
        current_lines = []
        for line in raw.splitlines():
            if line.startswith("## Jij") or line.startswith("Jij [") or line.startswith("Jij —"):
                if current_role and current_lines:
                    messages.append({"role": current_role, "content": "\n".join(current_lines).strip()})
                    current_lines = []
                current_role = "user"
            elif (line.startswith("## MarwanAI") or line.startswith("## MARWANA AI")
                    or line.startswith("MarwanAI [") or line.startswith("MARWANA AI [")
                    or line.startswith("MarwanAI —") or line.startswith("MARWANA AI —")):
                if current_role and current_lines:
                    messages.append({"role": current_role, "content": "\n".join(current_lines).strip()})
                    current_lines = []
                current_role = "assistant"
            elif current_role is not None:
                current_lines.append(line)
        if current_role and current_lines:
            messages.append({"role": current_role, "content": "\n".join(current_lines).strip()})
    
    new_sess = new_session(title=title, persist=True)
    new_sess["messages"] = _sanitize_messages(messages)
    return save_session(new_sess)
