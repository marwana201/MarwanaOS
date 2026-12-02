"""MarwanAI bridge for connected Chat (Phase I).

MarwanAI runs **locally** on the user's machine via Ollama
(``core.ai_lab``) — the backend has no AI provider and never sees
prompts or keys. This module adapts the existing local engine to the
Chat use-case:

* ``ai_status()`` — availability + user-safe reason (same checks as
  the MarwanAI app).
* ``pick_model()`` — first installed model mode.
* ``chat_history_from_messages()`` — maps authorized Chat messages to
  the ``[{"role","content"}]`` shape ``ollama_chat_stream`` expects.
  Only messages the requesting user can already read are included —
  the backend enforces conversation membership before any message is
  fetched, so no cross-conversation or private data can leak into the
  prompt.
* ``generate()`` — collects the Ollama stream into one response;
  honors ``cancel_event``; never raises provider details to callers.
"""

from __future__ import annotations

import threading
from typing import Any, Iterator

AI_MENTION = "@MarwanAI"
# Legacy mention kept working after the product rename.
AI_MENTION_LEGACY = "@Marwana AI"
MAX_CONTEXT_MESSAGES = 30
MAX_CONTEXT_CHARS = 12000


def strip_mention(text: str) -> tuple[bool, str]:
    """Return (is_ai_request, prompt). Explicit invocation only."""
    stripped = (text or "").strip()
    low = stripped.casefold()
    for mention in (AI_MENTION, AI_MENTION_LEGACY):
        if low.startswith(mention.casefold()):
            rest = stripped[len(mention):].lstrip(" ,:;-–—")
            return True, rest
    return False, stripped


def ai_status() -> tuple[bool, str, str | None]:
    """(available, user_safe_message, model_name_or_None)."""
    try:
        from core.ai_lab import available_model_modes, ollama_status
    except Exception:
        return False, "AI bridge unavailable.", None
    ok, _models, message = ollama_status()
    if not ok:
        return False, message or "Ollama is niet beschikbaar.", None
    for mode in available_model_modes():
        if mode.get("available"):
            return True, "", mode.get("model")
    return False, ("Ollama is beschikbaar, maar er is geen "
                   "geïnstalleerd model."), None


def chat_history_from_messages(
        messages: list[dict[str, Any]], my_user_id: str | None
        ) -> list[dict[str, str]]:
    """Convert serialized chat messages to Ollama history.

    Only ``text`` messages are included; deleted/system/AI messages
    are skipped to keep the prompt clean and avoid loops.
    """
    history: list[dict[str, str]] = []
    for m in messages[-MAX_CONTEXT_MESSAGES:]:
        if m.get("deleted") or m.get("ai"):
            continue
        if m.get("type") not in (None, "text"):
            continue
        content = (m.get("content") or "").strip()
        if not content:
            continue
        sender_id = ((m.get("sender") or {}).get("id"))
        role = "user" if sender_id == my_user_id else "assistant"
        history.append({"role": role, "content": content[:4000]})
    # Bound total context.
    total = 0
    trimmed: list[dict[str, str]] = []
    for item in reversed(history):
        total += len(item["content"])
        if total > MAX_CONTEXT_CHARS:
            break
        trimmed.append(item)
    trimmed.reverse()
    return trimmed


def generate(prompt: str, history: list[dict[str, str]], *,
             model: str, cancel_event: threading.Event | None = None,
             on_chunk: Any = None) -> Iterator[str]:
    """Stream fragments from the local Ollama chat endpoint."""
    from core.ai_lab import ollama_chat_stream
    yield from ollama_chat_stream(
        model, history, prompt, cancel_event=cancel_event,
        check_intent=False)


def generate_full(prompt: str, history: list[dict[str, str]], *,
                  model: str,
                  cancel_event: threading.Event | None = None
                  ) -> str:
    """Collect a full response; returns "" when cancelled."""
    parts: list[str] = []
    try:
        for frag in generate(prompt, history, model=model,
                             cancel_event=cancel_event):
            if cancel_event is not None and cancel_event.is_set():
                return ""
            if frag:
                parts.append(frag)
    except Exception:
        # Provider errors surface as a single safe message upstream.
        raise
    return "".join(parts).strip()
