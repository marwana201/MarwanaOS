"""Local Ollama provider adapter (G3.2).

Thin wrapper over the existing, battle-tested ``core.ai_lab`` streaming
path. No behaviour change: same payload builder, same think-resolution,
same math-verifier badges, same diagnostics. This adapter only reshapes
fragments into provider StreamEvents so the chat layer can treat local
and cloud uniformly later.
"""
from __future__ import annotations

from core import ai_lab
from core.ai_providers.base import ProviderError, ProviderRequest


class OllamaProvider:
    name = "ollama"

    def available(self) -> tuple[bool, str]:
        ok, models, reason = ai_lab.ollama_status()
        return (bool(ok), "" if ok else (reason or
                "Ollama is niet beschikbaar."))

    def capabilities(self) -> set:
        return {"text", "vision", "stream", "thinking"}

    def list_models(self):
        from core.ai_providers.base import ModelInfo
        out = []
        try:
            for item in ai_lab.ollama_models_detailed() or []:
                caps = set(item.get("capabilities") or [])
                out.append(ModelInfo(
                    name=item.get("name") or "",
                    display_name=item.get("name") or "",
                    provider="ollama",
                    supports_vision="vision" in caps,
                    supports_streaming=True,
                    meta={"capabilities": sorted(caps)}))
        except Exception:
            pass
        return out

    def chat_stream(self, request: ProviderRequest, cancel_event=None):
        """Adapt ProviderRequest -> ai_lab.ollama_chat_stream events."""
        # ProviderRequest.messages is API-ordered incl. the final user
        # turn; ai_lab wants (history, message). The system prompt is
        # built inside ai_lab (identity/memory) — request.system is a
        # cloud-side concept and intentionally ignored here.
        msgs = [m for m in (request.messages or [])
                if isinstance(m, dict)
                and m.get("role") in ("user", "assistant")
                and (m.get("content") or "").strip()]
        if not msgs:
            yield ("error", ProviderError(
                "invalid_response", "Lege request voor lokaal model."))
            return
        history = [{"role": m["role"], "content": m["content"]}
                   for m in msgs[:-1]]
        message = msgs[-1]["content"]
        # check_intent=True heractiveert de social-intent-skip in
        # ai_lab (0-token "hoi"-antwoorden). De hoofdchat/router zet
        # dit uit omdat zij intent upstream afhandelen; surfaces als
        # MarwanAI Lab die géén eigen intent-laag hebben, zetten het
        # expliciet aan via request.metadata.
        check_intent = bool((request.metadata or {}).get(
            "check_intent", False))

        diag = {}
        # thinking_sink is a callable; buffer fragments and flush them
        # as "think" events around content chunks.
        think_events = []

        def sink(fragment):
            think_events.append(("think", fragment))

        try:
            stream = ai_lab.ollama_chat_stream(
                request.model, history, message,
                cancel_event=cancel_event, diagnostics=diag,
                generation_options=request.generation_options,
                check_intent=check_intent,
                images=request.images or None,
                timeout=request.timeout or 180,
                think=request.think,
                thinking_sink=sink)
            for frag in stream:
                while think_events:
                    yield think_events.pop(0)
                if frag:
                    yield ("chunk", frag)
            while think_events:
                yield think_events.pop(0)
            metrics = dict(diag) if isinstance(diag, dict) else {}
            metrics.setdefault("model", request.model)
            metrics["provider"] = "ollama"
            yield ("done", metrics)
        except ProviderError as error:
            yield ("error", error)
        except Exception as error:
            msg = str(error)
            # Map known ai_lab RuntimeErrors onto categories; user-facing
            # text stays untouched for the UI layer.
            category = "unavailable"
            low = msg.casefold()
            if "verbinding" in low or "bereikt" in low:
                category = "network"
            elif "voltooiingssignaal" in low or "voortijdig" in low:
                category = "invalid_response"
            elif "model" in low and "geïnstalleerd" in low:
                category = "unavailable"
            elif cancel_event is not None and cancel_event.is_set():
                category = "user_cancel"
            yield ("error", ProviderError(category, msg))


__all__ = ["OllamaProvider"]
