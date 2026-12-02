"""Centralized, generous text-input limits for MarwanaOS.

One source of truth for how much text each kind of field accepts.
Limits are deliberately generous — they exist to stop accidental
multi-megabyte pastes from freezing the GUI or producing unusable
records, not to police normal writing.

Desktop limits mirror the backend Pydantic ``max_length`` values where
a backend field exists (see ``backend/schemas/``); local-only editors
have no backend counterpart and use the generous local values below.

Helpers:

* :func:`validate_text` — pure check, returns a :class:`TextCheck`.
* :func:`guard_paste` — binds ``<<Paste>>`` on a Tk/CTk entry or
  textbox so oversized clipboard content is rejected *before* it is
  inserted, with a clear localized message and existing content
  preserved.
* :func:`attach_counter` — unobtrusive ``n / limit`` label for
  multiline editors, shown only near the limit.

All user-facing strings go through ``core.i18n.tr``.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

# ---------------------------------------------------------------- limits
# Values match backend/schemas/* max_length where a backend field exists.
USERNAME = 64            # backend auth.username max_length=64
DISPLAY_NAME = 80        # backend auth.display_name max_length=80
EMAIL = 320              # backend email fields max_length=320
PASSWORD = 128           # backend auth.password max_length=128
TITLE = 250              # short titles (notes, conversations)
SEARCH = 2_000           # search boxes / filters
CHAT_MESSAGE = 50_000    # backend chat.content (raised from 8 000)
AI_PROMPT = 100_000      # local MarwanAI / MARWANA CHAT prompts
NOTE_BODY = 500_000      # local notes.json documents
LONG_DOCUMENT = 1_000_000  # long-form local documents
WHITEBOARD_TEXT = 50_000 # whiteboard text objects
DESCRIPTION = 10_000     # workspace/project descriptions (backend 10k)
WORKSPACE_NAME = 160     # backend workspace name max_length=160
NOTIFICATION_BODY = 8_000    # backend notifications.body max_length=8000
INVITATION_MESSAGE = 2_000   # invitation note/message fields
ADMIN_REASON = 256       # backend admin reason max_length=256
ADMIN_PASSWORD = 256     # backend admin password max_length=256
LESSON_TEXT = 100_000    # lesson planner goals/phases/notes (local)
FORMULA = 2_000          # math expressions (whiteboard algebra, studio)
SHARE_RECIPIENT = 200    # backend share recipient max_length=200

KINDS: dict[str, int] = {
    "username": USERNAME,
    "display_name": DISPLAY_NAME,
    "email": EMAIL,
    "password": PASSWORD,
    "title": TITLE,
    "search": SEARCH,
    "chat_message": CHAT_MESSAGE,
    "ai_prompt": AI_PROMPT,
    "note_body": NOTE_BODY,
    "long_document": LONG_DOCUMENT,
    "whiteboard_text": WHITEBOARD_TEXT,
    "description": DESCRIPTION,
    "workspace_name": WORKSPACE_NAME,
    "notification_body": NOTIFICATION_BODY,
    "invitation_message": INVITATION_MESSAGE,
    "admin_reason": ADMIN_REASON,
    "admin_password": ADMIN_PASSWORD,
    "lesson_text": LESSON_TEXT,
    "formula": FORMULA,
    "share_recipient": SHARE_RECIPIENT,
}

# Fields that get a live counter when they approach the limit.
COUNTER_KINDS = {"chat_message", "ai_prompt", "note_body",
                 "long_document", "whiteboard_text", "description"}


@dataclass(frozen=True)
class TextCheck:
    ok: bool
    length: int
    limit: int
    kind: str

    @property
    def message(self) -> str:
        from core.i18n import tr
        return tr("text.too_large", limit=f"{self.limit:,}".replace(",", "."))


def limit_for(kind: str) -> int:
    return KINDS[kind]


def validate_text(value: Any, kind: str) -> TextCheck:
    """Check ``value`` against the limit for ``kind``.

    ``len()`` counts Unicode code points — safe for emoji and combining
    characters, and O(1) after the string exists (validation itself is
    O(1); it never copies or transforms the text).
    """
    limit = KINDS[kind]
    length = len(value) if isinstance(value, str) else 0
    return TextCheck(ok=length <= limit, length=length, limit=limit,
                     kind=kind)


def _inner(widget: Any) -> Any:
    """Resolve the real tk Text/Entry inside CTk wrappers."""
    for attr in ("_textbox", "_entry"):
        inner = getattr(widget, attr, None)
        if inner is not None:
            return inner
    return widget


def _content_length(inner: Any) -> int:
    try:
        if hasattr(inner, "get"):
            # tk.Text needs indices; tk.Entry/CTkEntry proxy takes none.
            try:
                return len(inner.get("1.0", "end-1c"))
            except Exception:
                return len(inner.get())
    except Exception:
        return 0
    return 0


def _selection_length(inner: Any) -> int:
    try:
        # tk.Text path: sel.first/sel.last index pair.
        try:
            return len(inner.get("sel.first", "sel.last"))
        except Exception:
            pass
        # tk.Entry path: integer offsets.
        if inner.select_present():
            try:
                return max(0, int(inner.index("sel.last"))
                           - int(inner.index("sel.first")))
            except Exception:
                return 0
    except Exception:
        return 0
    return 0


def would_exceed(widget: Any, pasted: str, kind: str) -> TextCheck | None:
    """Return a failing :class:`TextCheck` when inserting ``pasted``
    into ``widget`` would exceed the limit, else ``None``.

    Shared by :func:`guard_paste` and directly unit-testable.
    """
    limit = KINDS[kind]
    inner = _inner(widget)
    try:
        clipboard_len = len(pasted)
    except TypeError:
        return None
    prospective = (_content_length(inner)
                   - _selection_length(inner) + clipboard_len)
    if prospective <= limit:
        return None
    return TextCheck(False, prospective, limit, kind)


def guard_paste(widget: Any, kind: str,
                on_reject: Any = None) -> None:
    """Reject oversized pastes before they reach the widget.

    Binds ``<<Paste>>`` on the underlying tk widget. If the resulting
    content would exceed the limit, the paste is blocked, a localized
    message explains the limit, and existing content is preserved.
    Normal pastes pass through untouched (returns None → default
    handling). ``on_reject`` is an optional callback for custom UX.
    """
    inner = _inner(widget)

    def _on_paste(_event=None):
        try:
            pasted = inner.clipboard_get()
        except Exception:
            return None  # empty/odd clipboard — let Tk handle it
        check = would_exceed(widget, pasted, kind)
        if check is None:
            return None
        if on_reject is not None:
            try:
                on_reject(check)
            except Exception:
                pass
        else:
            from tkinter import messagebox
            messagebox.showwarning(
                "MarwanaOS",
                check.message + " " + _tr("text.paste_kept"))
        return "break"

    try:
        inner.bind("<<Paste>>", _on_paste, add="+")
    except Exception:
        pass


def attach_counter(widget: Any, label: Any, kind: str,
                   show_ratio: float = 0.9) -> None:
    """Show ``n / limit`` on ``label`` only near the limit.

    Updates on key release, paste and cut — cheap ``len()`` reads, no
    re-render of the app, no per-keystroke worker threads.
    """
    if kind not in COUNTER_KINDS:
        return
    limit = KINDS[kind]
    threshold = int(limit * show_ratio)
    inner = _inner(widget)

    def _update(_event=None) -> None:
        try:
            n = _content_length(inner)
            if n >= threshold:
                label.configure(
                    text=f"{n:,} / {limit:,}".replace(",", "."))
            else:
                label.configure(text="")
        except Exception:
            pass

    for seq in ("<KeyRelease>", "<<Paste>>", "<<Cut>>"):
        try:
            inner.bind(seq, _update, add="+")
        except Exception:
            pass


def _tr(key: str) -> str:
    from core.i18n import tr
    return tr(key)
