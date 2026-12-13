"""Minimal JSON-over-HTTP client (stdlib only).

Synchronous by design — callers run it on worker threads. Every failure
mode maps to a ConnectedError subclass; nothing here raises raw
urllib/JSON exceptions to UI code.
"""

from __future__ import annotations

import json
import urllib.error
import urllib.parse
import urllib.request
from typing import Any

from core.connected.config import ConnectedConfig
from core.connected.errors import (
    AuthError, ConnectedError, OfflineError, RateLimitedError,
)


class HttpClient:
    def __init__(self, config: ConnectedConfig) -> None:
        self.config = config

    def request(
        self,
        method: str,
        path: str,
        body: dict[str, Any] | None = None,
        token: str | None = None,
        timeout: float | None = None,
        params: dict[str, Any] | None = None,
    ) -> dict[str, Any] | list[Any]:
        url = self.config.endpoint(path)
        if params:
            clean = {k: v for k, v in params.items()
                     if v is not None and v != ""}
            if clean:
                url = f"{url}?{urllib.parse.urlencode(clean)}"
        data = json.dumps(body).encode("utf-8") if body is not None else None
        headers = {
            "Accept": "application/json",
            "User-Agent": self.config.user_agent,
        }
        if data is not None:
            headers["Content-Type"] = "application/json"
        if token:
            headers["Authorization"] = f"Bearer {token}"

        req = urllib.request.Request(url, data=data, headers=headers,
                                     method=method.upper())
        try:
            with urllib.request.urlopen(
                    req, timeout=timeout or self.config.timeout) as resp:
                raw = resp.read().decode("utf-8")
                parsed = json.loads(raw) if raw else {}
        except urllib.error.HTTPError as err:
            self._raise_for_status(err)
        except (urllib.error.URLError, TimeoutError, OSError) as err:
            raise OfflineError(*self._classify_net_error(err)) from err
        except json.JSONDecodeError as err:
            raise ConnectedError("bad_response",
                                 "Backend returned invalid JSON.") from err
        # Guard against unexpected payload types (string/number/null).
        if not isinstance(parsed, (dict, list)):
            raise ConnectedError(
                "bad_response",
                f"Backend returned unexpected JSON type "
                f"{type(parsed).__name__}.")
        return parsed

    def get(self, path: str, token: str | None = None,
            timeout: float | None = None,
            params: dict[str, Any] | None = None
            ) -> dict[str, Any] | list[Any]:
        return self.request("GET", path, token=token, timeout=timeout,
                            params=params)

    def post(self, path: str, body: dict[str, Any] | None = None,
             token: str | None = None,
             timeout: float | None = None) -> dict[str, Any] | list[Any]:
        return self.request("POST", path, body=body, token=token,
                            timeout=timeout)

    def put(self, path: str, body: dict[str, Any] | None = None,
            token: str | None = None,
            timeout: float | None = None) -> dict[str, Any] | list[Any]:
        return self.request("PUT", path, body=body, token=token,
                            timeout=timeout)

    def patch(self, path: str, body: dict[str, Any] | None = None,
              token: str | None = None,
              timeout: float | None = None) -> dict[str, Any] | list[Any]:
        return self.request("PATCH", path, body=body, token=token,
                            timeout=timeout)

    def delete(self, path: str, token: str | None = None,
               timeout: float | None = None,
               params: dict[str, Any] | None = None) -> dict[str, Any] | list[Any]:
        return self.request("DELETE", path, token=token, timeout=timeout,
                            params=params)

    def stream_sse(self, path: str, token: str | None = None,
                   timeout: float = 45.0,
                   include_heartbeat: bool = False):
        """Yield parsed JSON payloads from an SSE endpoint.

        Blocking generator — run on a worker thread. Raises
        OfflineError/AuthError on connect failure; socket timeouts
        propagate as TimeoutError so the caller can reconnect.

        With ``include_heartbeat=True`` each ``: heartbeat`` comment is
        yielded as ``{"type": "_heartbeat"}`` so the caller can detect a
        live-but-idle connection; default False preserves the existing
        contract for other consumers.
        """
        url = self.config.endpoint(path)
        headers = {
            "Accept": "text/event-stream",
            "User-Agent": self.config.user_agent,
        }
        if token:
            headers["Authorization"] = f"Bearer {token}"
        req = urllib.request.Request(url, headers=headers,
                                     method="GET")
        try:
            resp = urllib.request.urlopen(req, timeout=timeout)
        except urllib.error.HTTPError as err:
            self._raise_for_status(err)
        except (urllib.error.URLError, OSError) as err:
            code, msg = self._classify_net_error(err)
            raise OfflineError(code, f"Backend onbereikbaar: {msg}") \
                from err
        try:
            while True:
                line = resp.readline()
                if not line:
                    break
                line = line.strip()
                if line.startswith(b":"):
                    if include_heartbeat and line != b":":
                        yield {"type": "_heartbeat"}
                    continue
                if not line.startswith(b"data:"):
                    continue
                payload = line[5:].strip()
                if not payload:
                    continue
                try:
                    yield json.loads(payload.decode("utf-8"))
                except (json.JSONDecodeError, UnicodeDecodeError):
                    continue
        finally:
            try:
                resp.close()
            except Exception:
                pass

    @staticmethod
    def _classify_net_error(err: BaseException) -> tuple[str, str]:
        """Map low-level network failures to stable diagnostic codes.

        Codes: dns_failure | connection_refused | timeout |
        tls_error | offline. Never includes tokens or URLs with
        credentials.
        """
        reason = getattr(err, "reason", err)
        text = f"{type(reason).__name__} {reason}".lower()
        if isinstance(reason, TimeoutError) or "timed out" in text                 or "timeout" in text:
            return "timeout", "De backend reageert niet (timeout)."
        if "gaierror" in text or "name or service" in text                 or "temporary failure" in text:
            return "dns_failure", ("De backend-hostnaam is niet "
                                   "gekend (DNS).")
        if "certificate" in text or "ssl" in type(reason).__name__.lower()                 or "cert" in text:
            return "tls_error", ("Beveiligde verbinding met de backend "
                                 "mislukt (TLS).")
        if "refused" in text or "10061" in text                 or "errno 111" in text:
            return "connection_refused", ("De backend draait niet op "
                                          "het verwachte adres.")
        return "offline", f"Backend onbereikbaar: {reason}"

    @staticmethod
    def _raise_for_status(err: urllib.error.HTTPError) -> None:
        code = ""
        message = ""
        try:
            payload = json.loads(err.read().decode("utf-8"))
            api_err = payload.get("error") or {}
            code = str(api_err.get("code") or "")
            message = str(api_err.get("message") or "")
            if not message:
                detail = payload.get("detail")
                if isinstance(detail, str):
                    message = detail
                elif detail:
                    message = str(detail)
        except Exception:
            pass
        # WP-SHARE-20: zonder envelope-code is de HTTP-status zelf de
        # foutcode — http_4xx is permanent (geen retry), http_5xx wordt
        # hierboven al als OfflineError('backend_error') geraised.
        if not code:
            code = f"http_{err.code}"
        if not message:
            message = f"HTTP {err.code}"
        if err.code == 401:
            raise AuthError(code or "unauthorized", message)
        if err.code == 429:
            retry = 60
            try:
                retry = int(err.headers.get("Retry-After", "60"))
            except (TypeError, ValueError):
                pass
            raise RateLimitedError(retry)
        if err.code >= 500:
            raise OfflineError("backend_error", message)
        raise ConnectedError(code, message)
