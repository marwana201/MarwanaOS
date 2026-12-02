"""Privacy guards for cloud-bound content (G3.4).

Two independent, always-on controls applied inside the Gemini provider
itself (defence in depth — callers cannot accidentally bypass them):

``scrub_sensitive``
    Redacts patterns that must never leave the machine: API-key-shaped
    strings and absolute local filesystem paths.

``minimize_messages``
    Bounds conversation context to the most recent turns so a cloud
    request never carries the full history by default.

Both are pure functions — no I/O, no logging, no exceptions for weird
input.
"""
from __future__ import annotations

import re

# API-key-shaped secrets. Conservative patterns — better to over-redact
# than to leak. These run on TEXT ONLY; binary image payloads are never
# touched here.
_SECRET_PATTERNS = [
    re.compile(r"AIza[0-9A-Za-z_\-]{20,}"),          # Google API keys
    re.compile(r"\bsk-[0-9A-Za-z_\-]{16,}"),         # OpenAI-style
    re.compile(r"\bxox[baprs]-[0-9A-Za-z\-]{10,}"),  # Slack tokens
    re.compile(r"\bghp_[0-9A-Za-z]{20,}"),           # GitHub PAT
    re.compile(r"\bBearer\s+[0-9A-Za-z_\-\.]{16,}", re.IGNORECASE),
]

# Absolute local paths: Windows drive/UNC and POSIX home paths.
_PATH_PATTERNS = [
    re.compile(r"(?<![\w/])[A-Za-z]:\\(?:[^\\\s\"'<>()\[\]{}|]+\\?)+"),
    re.compile(r"(?<![\w/])\\\\[^\\\s\"'<>()\[\]{}|]+\\[^\\\s\"'<>()\[\]{}|]+"),
    re.compile(r"(?<![\w/])/(?:home|Users|root|tmp|var|etc)/[^\s\"'<>()\[\]{}|]+"),
]

_SECRET_MASK = "[API-sleutel verwijderd]"
_PATH_MASK = "[lokaal pad]"


def scrub_sensitive(text: str) -> str:
    """Redact secrets and local paths from a text fragment."""
    if not text:
        return text
    out = text
    for pattern in _SECRET_PATTERNS:
        out = pattern.sub(_SECRET_MASK, out)
    for pattern in _PATH_PATTERNS:
        out = pattern.sub(_PATH_MASK, out)
    return out


def minimize_messages(messages: list, max_messages: int = 12) -> list:
    """Keep only the most recent ``max_messages`` turns.

    A system message is never included here — callers pass it via the
    dedicated system field. Non-dict entries are dropped. ``max_messages
    <= 0`` disables the window (explicit opt-out only).
    """
    if not messages:
        return []
    clean = [m for m in messages
             if isinstance(m, dict)
             and m.get("role") in ("user", "assistant", "system")
             and isinstance(m.get("content", ""), str)]
    if max_messages and max_messages > 0 and len(clean) > max_messages:
        clean = clean[-max_messages:]
    return clean


def cloud_context_limit() -> int:
    """Configured context window for cloud requests (default 12)."""
    try:
        from core.config import load_config
        value = load_config().get("ai", {}).get(
            "cloud_max_context_messages", 12)
        return int(value)
    except Exception:
        return 12


__all__ = [
    "scrub_sensitive", "minimize_messages", "cloud_context_limit",
]
