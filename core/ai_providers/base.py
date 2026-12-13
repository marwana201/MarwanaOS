"""Provider contract for MarwanAI hybrid AI (G3.2).

A provider turns a :class:`ProviderRequest` into a stream of events.
The event tuples deliberately mirror the tuples the chat worker already
puts on ``stream_queue`` so G3.5 integration is a thin adapter:

    ("chunk", text)      — answer fragment for the UI
    ("think", fragment)  — reasoning fragment (counted/timed only, never
                            shown raw; same rule as Ollama thinking)
    ("status", message)  — user-safe progress text
    ("error", ProviderError) — terminal failure for this request
    ("done", metrics)    — terminal success; metrics is a plain dict
    ("fallback", info)   — informational: another provider took over

Providers raise nothing for expected failures — they yield ``error``
events. Truly unexpected exceptions may still propagate.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Iterator, Protocol


# Error categories drive retry/fallback policy in later phases.
# ``user_cancel`` must NEVER trigger a fallback or retry.
ERROR_CATEGORIES = {
    "rate_limit",      # HTTP 429
    "server",          # HTTP 5xx
    "auth",            # HTTP 401/403 or invalid key
    "quota",           # provider quota/billing exhausted
    "timeout",
    "network",
    "invalid_response",
    "consent_required",   # privacy gate not satisfied
    "budget_exceeded",    # local cost/request limits reached
    "truncated",          # provider hit its output-token limit
    "unavailable",        # provider disabled/missing prerequisites
    "user_cancel",
}


class ProviderError(Exception):
    """Provider failure with a machine-readable category.

    ``message`` must be user-safe Dutch and must never contain request
    content, prompts, keys or other sensitive data.
    """

    def __init__(self, category: str, message: str,
                 status_code: int | None = None,
                 retryable: bool = False):
        super().__init__(message)
        self.category = category if category in ERROR_CATEGORIES \
            else "invalid_response"
        self.message = message
        self.status_code = status_code
        self.retryable = retryable

    def __str__(self) -> str:  # keep str() safe for logs/UI
        return self.message


@dataclass
class ModelInfo:
    """One remotely/locally known model."""
    name: str
    display_name: str = ""
    provider: str = ""
    supports_text: bool = True
    supports_vision: bool = False
    supports_streaming: bool = True
    context_tokens: int | None = None
    meta: dict = field(default_factory=dict)


@dataclass
class ProviderRequest:
    """One chat request for any provider.

    ``messages`` is the FULL conversation in API order (system handled
    separately via ``system`` so cloud providers can map it to their own
    system-instruction field). The LAST message should be the current
    user turn; callers may also pass a single-message list.

    ``metadata`` carries non-content flags only (e.g. session id,
    ``cloud_consent=True`` after explicit user approval). It must never
    hold secrets or be logged verbatim.
    """
    model: str
    messages: list
    system: str | None = None
    images: list | None = None          # PreparedImage objects
    max_tokens: int | None = None
    timeout: float = 180.0
    temperature: float | None = None
    top_p: float | None = None
    think: bool | None = None           # provider-specific hint
    generation_options: dict | None = None  # local-mode payload opts
    metadata: dict = field(default_factory=dict)


class Provider(Protocol):
    """Uniform provider interface."""

    name: str

    def available(self) -> tuple[bool, str]:
        """(ready, user-safe reason). No network calls allowed here."""
        ...

    def capabilities(self) -> set:
        ...

    def list_models(self) -> list:
        """ModelInfo list; may raise ProviderError."""
        ...

    def chat_stream(self, request: ProviderRequest,
                    cancel_event=None) -> Iterator:
        """Yield StreamEvents; must honour cancel_event promptly."""
        ...


def events_from_text(model: str, text: str):
    """Convenience: wrap a complete answer as chunk+done events."""
    yield ("chunk", text)
    yield ("done", {"model": model, "backend": "buffered"})


__all__ = [
    "ProviderError", "ModelInfo", "ProviderRequest", "Provider",
    "ERROR_CATEGORIES", "events_from_text",
]
