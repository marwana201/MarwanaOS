"""Google Gemini provider (G3.2).

Official REST contract (ai.google.dev, verified Nov 2026):
  POST https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent
  POST .../{model}:streamGenerateContent?alt=sse   (server-sent events)
  GET  .../v1beta/models                            (model discovery)
Auth: ``x-goog-api-key`` header. The key comes from the DPAPI-backed
``secrets`` store — it is never logged, never in config, never in errors.

Privacy gates enforced BEFORE any network I/O:
  * ``ai.cloud_ask_before`` (default True) requires
    ``request.metadata["cloud_consent"] is True`` — set by the UI only
    after explicit user approval (G3.5 wires the dialog).
  * ``budget.check_request`` — daily/monthly/token limits, fail-closed.
"""
from __future__ import annotations

import json
import socket
import urllib.error
import urllib.request

from core.ai_providers import budget, privacy, secrets
from core.ai_providers.base import (
    ModelInfo, ProviderError, ProviderRequest,
)
from core.config import load_config

BASE_URL = "https://generativelanguage.googleapis.com"
API_VERSION = "v1beta"
DEFAULT_TIMEOUT = 120.0
# Bound on inline images per request — PreparedImage is already resized
# to <=1024px edge; the cap is a payload-size guard, not a format limit.
MAX_INLINE_IMAGES = 8

# Models that must never be offered for chat/vision regardless of the
# generation-methods list (TTS, live, image-generation, transcription…).
_NON_CHAT_HINTS = ("tts", "live", "image", "transcribe", "omni",
                   "embedding", "aqa", "robotics")


def _ai() -> dict:
    try:
        return load_config().get("ai", {}) or {}
    except Exception:
        return {}


def _cloud_enabled() -> bool:
    return bool(_ai().get("cloud_enabled", False))


def _looks_multimodal(name: str) -> bool:
    n = name.lower()
    return any(k in n for k in ("flash", "pro")) and not any(
        h in n for h in _NON_CHAT_HINTS)


def model_supports_vision(model: str, ai: dict | None = None) -> bool:
    """Whether ``model`` can accept inline images (G3.6).

    Uses capabilities recorded by Settings model discovery
    (``ai.cloud_model_caps``) when available; falls back to the name
    heuristic. Never invents support: unknown names are judged by the
    same conservative heuristic as ``list_models``. ``ai`` may be passed
    explicitly so router decisions honour the request's config snapshot.
    """
    if not model:
        return False
    try:
        source = ai if ai is not None else _ai()
        caps = (source.get("cloud_model_caps") or {}).get(model)
    except Exception:
        caps = None
    if isinstance(caps, dict) and "vision" in caps:
        return bool(caps["vision"])
    return _looks_multimodal(model)


class GeminiProvider:
    name = "gemini"

    def __init__(self, api_key: str | None = None,
                 base_url: str = BASE_URL, opener=None):
        """``opener`` is injectable for tests (urlopen-compatible)."""
        self._key_override = api_key
        self._base = base_url.rstrip("/")
        self._opener = opener or urllib.request.urlopen

    # -- status ---------------------------------------------------------

    def _key(self) -> str | None:
        return self._key_override or secrets.load_api_key()

    def available(self) -> tuple[bool, str]:
        if not _cloud_enabled():
            return False, "Cloud AI is uitgeschakeld in Settings."
        if not self._key():
            return False, "Geen Gemini API-key ingesteld."
        return True, ""

    def capabilities(self) -> set:
        return {"text", "vision", "stream"}

    # -- helpers --------------------------------------------------------

    def _request(self, path: str, payload: dict | None = None,
                 stream: bool = False, timeout: float = DEFAULT_TIMEOUT):
        key = self._key()
        if not key:
            raise ProviderError("auth", "Geen Gemini API-key ingesteld.")
        url = f"{self._base}/{API_VERSION}{path}"
        data = None
        headers = {"x-goog-api-key": key,
                   "User-Agent": "MarwanaOS-Gemini"}
        if payload is not None:
            data = json.dumps(payload).encode("utf-8")
            headers["Content-Type"] = "application/json"
        if stream:
            sep = "&" if "?" in url else "?"
            url += f"{sep}alt=sse"
        req = urllib.request.Request(url, data=data, headers=headers,
                                     method="POST" if data else "GET")
        return self._opener(req, timeout=timeout)

    @staticmethod
    def _map_http_error(error) -> ProviderError:
        code = getattr(error, "code", None)
        if code == 429:
            return ProviderError("rate_limit",
                                 "Gemini limiet bereikt (429).",
                                 status_code=429, retryable=True)
        if code == 401 or code == 403:
            return ProviderError("auth",
                                 "Gemini API-key ongeldig of zonder "
                                 "toegang (403/401).",
                                 status_code=code)
        if code in (500, 502, 503, 504):
            return ProviderError("server",
                                 f"Gemini serverfout ({code}).",
                                 status_code=code, retryable=True)
        return ProviderError("invalid_response",
                             f"Gemini gaf een onverwacht antwoord "
                             f"({code or 'onbekend'}).",
                             status_code=code)

    # -- model discovery -------------------------------------------------

    def list_models(self) -> list:
        """GET /v1beta/models — dynamic, no hardcoded model names."""
        try:
            with self._request("/models", timeout=30) as resp:
                data = json.loads(resp.read().decode("utf-8"))
        except ProviderError:
            raise
        except urllib.error.HTTPError as error:
            raise self._map_http_error(error) from error
        except (urllib.error.URLError, TimeoutError, socket.timeout,
                OSError) as error:
            raise ProviderError("network",
                                "Gemini is niet bereikbaar.") from error
        except (json.JSONDecodeError, UnicodeError) as error:
            raise ProviderError("invalid_response",
                                "Onverwacht antwoord van Gemini.") from error

        out = []
        for m in data.get("models") or []:
            name = m.get("name") or ""
            short = name.split("/", 1)[-1] if "/" in name else name
            methods = set(m.get("supportedGenerationMethods") or [])
            if not ({"generateContent", "streamGenerateContent"}
                    & methods):
                continue
            if any(h in short.lower() for h in _NON_CHAT_HINTS):
                continue
            out.append(ModelInfo(
                name=short,
                display_name=m.get("displayName") or short,
                provider="gemini",
                supports_vision=_looks_multimodal(short),
                # De Gemini /models-API list 'streamGenerateContent'
                # niet (meer) in supportedGenerationMethods — streaming
                # is een transportvariant van generateContent via de
                # :streamGenerateContent-endpoint. Elk model met
                # generateContent kan dus streamen; de echte call
                # verifieert dit alsnog op request-tijd.
                supports_streaming=(
                    "generateContent" in methods
                    or "streamGenerateContent" in methods),
                context_tokens=m.get("inputTokenLimit"),
                meta={"output_limit": m.get("outputTokenLimit")}))
        return out

    # -- request building -------------------------------------------------

    def _to_contents(self, request: ProviderRequest) -> tuple[list, dict]:
        """Map messages -> Gemini contents + systemInstruction + config.

        Privacy controls (G3.4) are applied HERE so no caller can bypass
        them: context is windowed to the most recent turns and every
        text fragment is scrubbed of key-shaped secrets and absolute
        local paths before it can leave the machine.
        """
        contents = []
        windowed = privacy.minimize_messages(
            request.messages, privacy.cloud_context_limit())
        last_msg = windowed[-1] if windowed else None
        for msg in windowed:
            role = msg.get("role")
            if role == "system":
                continue  # handled via system_instruction
            grole = "model" if role == "assistant" else "user"
            text = privacy.scrub_sensitive(msg.get("content") or "")
            parts = [{"text": text}] if text else []
            # images attach to the LAST user turn only. Only real
            # PreparedImage payloads (base64 + media_type) may be sent —
            # anything else (paths, bare strings) is dropped, never
            # forwarded as image data (G3.6, fail-closed).
            if (request.images and grole == "user"
                    and msg is last_msg):
                for img in request.images[:MAX_INLINE_IMAGES]:
                    b64 = getattr(img, "base64", None)
                    mime = getattr(img, "media_type", None)
                    if not b64 or not mime:
                        continue
                    parts.append({"inline_data": {
                        "mime_type": mime, "data": b64}})
            if parts:
                contents.append({"role": grole, "parts": parts})
        if not contents:
            contents = [{"role": "user", "parts": [{"text": "…"}]}]

        gen_cfg = {}
        mt = budget.effective_max_tokens(request.max_tokens)
        if mt:
            gen_cfg["maxOutputTokens"] = mt
        if request.temperature is not None:
            gen_cfg["temperature"] = request.temperature
        if request.top_p is not None:
            gen_cfg["topP"] = request.top_p

        body = {"contents": contents}
        system = request.system
        ai = _ai()
        if system is None and ai.get("cloud_include_identity"):
            # Router decides context minimisation; identity is opt-in.
            try:
                from core.ai_lab import load_ai_identity
                system = load_ai_identity()
            except Exception:
                system = None
        if system:
            body["system_instruction"] = {"parts": [{
                "text": privacy.scrub_sensitive(system)}]}
        if gen_cfg:
            body["generationConfig"] = gen_cfg
        return contents, body

    # -- streaming --------------------------------------------------------

    def chat_stream(self, request: ProviderRequest,
                    cancel_event=None):
        """Yield StreamEvents. All expected failures -> ("error", …)."""
        # Reservation travels in metadata when the router drives this
        # request: retries share ONE slot, settled exactly once by the
        # router. Direct calls keep the legacy check-then-record path.
        res_id = (request.metadata or {}).get("budget_reservation")
        model = request.model or _ai().get("cloud_model") or ""

        def _release():
            """Request never reached the wire -> free the slot."""
            if res_id:
                budget.release_request(res_id)

        def _account(usage):
            """Legacy path only — the router settles reservations."""
            if not res_id:
                budget.record_usage("gemini", model, usage)

        # 1. Privacy gate — before ANY network I/O.
        ai = _ai()
        if ai.get("cloud_ask_before", True) \
                and not (request.metadata or {}).get("cloud_consent"):
            _release()
            yield ("error", ProviderError(
                "consent_required",
                "Toestemming voor cloudverwerking ontbreekt."))
            return
        # 2. Provider availability (key/config) before budget accounting.
        ok_avail, why = self.available()
        if not ok_avail:
            _release()
            yield ("error", ProviderError("unavailable", why))
            return
        # 3. Budget gate.
        if res_id:
            if not budget.reservation_open(res_id):
                yield ("error", ProviderError(
                    "budget_exceeded",
                    "Cloud-budget of limiet is bereikt."))
                return
        else:
            ok, reason = budget.check_request(request.max_tokens)
            if not ok:
                yield ("error", ProviderError("budget_exceeded", reason))
                return

        if not model:
            _release()
            yield ("error", ProviderError(
                "unavailable", "Geen cloudmodel geselecteerd."))
            return

        try:
            _contents, body = self._to_contents(request)
        except Exception:
            _release()
            yield ("error", ProviderError(
                "invalid_response", "Kon request niet opbouwen."))
            return

        path = f"/models/{model}:streamGenerateContent"
        try:
            resp = self._request(path, body, stream=True,
                                 timeout=request.timeout or DEFAULT_TIMEOUT)
        except ProviderError as error:
            _release()  # auth/key failure happens before any bytes sent
            yield ("error", error)
            return
        except urllib.error.HTTPError as error:
            # Server responded — the request WAS sent; unknown cost is
            # conservative (unpriced), never silently zero.
            _account(None)
            yield ("error", self._map_http_error(error))
            return
        except (urllib.error.URLError, TimeoutError, socket.timeout,
                OSError) as error:
            # Ambiguous: may or may not have reached Google. Count it —
            # fail-safe beats under-counting spend.
            _account(None)
            yield ("error", ProviderError(
                "timeout" if isinstance(error, (TimeoutError,
                                              socket.timeout))
                else "network",
                "Verbinding met Gemini mislukt."))
            return

        usage = None
        finish_reason = None
        try:
            # SSE: events separated by blank lines; each 'data:' line is
            # one JSON payload. Iterate raw lines to survive fragmentation.
            for raw in resp:
                if cancel_event is not None and cancel_event.is_set():
                    _account(None)  # request was sent; usage unknown
                    yield ("error", ProviderError(
                        "user_cancel", "Verzoek geannuleerd."))
                    return
                line = raw.decode("utf-8", "replace").strip()
                if not line or line.startswith(":"):
                    continue
                if not line.startswith("data:"):
                    continue
                payload_text = line[5:].strip()
                if payload_text == "[DONE]":
                    break
                try:
                    event = json.loads(payload_text)
                except json.JSONDecodeError:
                    continue  # tolerate partial/trailing SSE noise
                # promptFeedback block
                pf = event.get("promptFeedback") or {}
                if pf.get("blockReason"):
                    _account(None)
                    yield ("error", ProviderError(
                        "invalid_response",
                        "Gemini weigerde de invoer."))
                    return
                usage = event.get("usageMetadata") or usage
                cand = (event.get("candidates") or [{}])[0]
                fr = cand.get("finishReason")
                if fr:
                    finish_reason = fr
                parts = ((cand.get("content") or {}).get("parts")) or []
                for part in parts:
                    if part.get("thought"):
                        t = part.get("text") or ""
                        if t:
                            yield ("think", t)
                        continue
                    text = part.get("text") or ""
                    if text:
                        yield ("chunk", text)
            # stream ended
            metrics = {"model": model, "provider": "gemini",
                       "backend": "Google Gemini API",
                       "usage": usage or {}}
            if usage:
                metrics["prompt_tokens"] = usage.get("promptTokenCount")
                metrics["generation_tokens"] = usage.get(
                    "candidatesTokenCount")
                metrics["total_tokens"] = usage.get("totalTokenCount")
            # Normalise Gemini usageMetadata -> canonical token keys so
            # budget accounting is provider-agnostic.
            norm_usage = None
            if usage:
                norm_usage = {
                    "prompt_tokens": usage.get("promptTokenCount"),
                    "candidates_tokens": usage.get(
                        "candidatesTokenCount"),
                    "total_tokens": usage.get("totalTokenCount"),
                }
            _account(norm_usage)
            if finish_reason == "MAX_TOKENS":
                # De outputlimiet is bereikt — de tekst is afgekapt.
                # Nooit als volledig antwoord presenteren.
                yield ("error", ProviderError(
                    "truncated",
                    "Antwoord afgekapt: de maximale uitvoerlengte is "
                    "bereikt. Stel een specifieker/kortere vraag of pas "
                    "de cloud-tokenlimiet aan in Instellingen."))
                return
            yield ("done", metrics)
        except (urllib.error.URLError, TimeoutError, socket.timeout,
                OSError) as error:
            # The request DID reach the provider — count it against the
            # daily limit even though token usage is unknown (unpriced,
            # never silently zero).
            _account(None)
            yield ("error", ProviderError(
                "timeout" if isinstance(error, (TimeoutError,
                                              socket.timeout))
                else "network",
                "Verbinding met Gemini onderbroken."))
        except Exception:
            _account(None)
            yield ("error", ProviderError(
                "invalid_response",
                "Onverwacht streamingfout bij Gemini."))
        finally:
            try:
                resp.close()
            except Exception:
                pass

    def chat(self, request: ProviderRequest,
             cancel_event=None) -> str:
        """Non-streaming convenience: collect all chunk events."""
        parts = []
        for kind, payload in self.chat_stream(request, cancel_event):
            if kind == "chunk":
                parts.append(payload)
            elif kind == "error":
                raise payload
        return "".join(parts)


__all__ = ["GeminiProvider", "model_supports_vision", "BASE_URL",
           "API_VERSION"]
