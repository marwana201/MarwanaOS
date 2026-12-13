"""Bridge Contract v1 — skeleton implementation (R4a).

Transport-agnostic core: the pywebview host adapts ``js_api`` calls into
:class:`Bridge.dispatch` envelopes and pushes events back through
``evaluate_js``. Contract per R3 §12:

- request/response/event envelopes with ``v``, ``id``, ``op``, ``seq``
- typed error codes; frontend input is untrusted and fully validated
- request registry for cancellation + lifecycle cleanup
- ops are explicitly registered; unregistered ops return
  ``OP_NOT_AVAILABLE`` — no implied functionality

R4a registers only read-only operations backed by existing ``core/*``
services. Everything else is honestly marked unavailable.
"""
from __future__ import annotations

import threading
import time
import uuid
from dataclasses import dataclass, field

BRIDGE_VERSION = 1
MAX_PAYLOAD_BYTES = 256 * 1024
MAX_OP_LEN = 64
MAX_ID_LEN = 80
MAX_SESSION_LEN = 80
DEFAULT_TIMEOUT_MS = 30_000

# Typed error codes (contract §12.3)
E_BAD_ENVELOPE = "BAD_ENVELOPE"
E_UNKNOWN_OP = "UNKNOWN_OP"
E_OP_NOT_AVAILABLE = "OP_NOT_AVAILABLE"
E_VALIDATION = "VALIDATION"
E_VERSION_UNSUPPORTED = "VERSION_UNSUPPORTED"
E_INTERNAL = "INTERNAL"
E_TIMEOUT = "TIMEOUT"
E_CANCELLED = "CANCELLED"
E_CONSENT_REQUIRED = "CONSENT_REQUIRED"
E_PROVIDER_OFFLINE = "PROVIDER_OFFLINE"


class BridgeError(Exception):
    def __init__(self, code: str, message: str, retryable: bool = False):
        super().__init__(message)
        self.code = code
        self.message = message
        self.retryable = retryable


@dataclass
class RequestContext:
    """Per-request state handed to op handlers."""
    request_id: str
    session_id: str | None
    cancel_event: threading.Event = field(default_factory=threading.Event)

    def cancelled(self) -> bool:
        return self.cancel_event.is_set()

    def check_cancelled(self):
        if self.cancelled():
            raise BridgeError(E_CANCELLED, "request cancelled")


class _Waiter:
    """Pending frontend response for consent/tool confirmations."""

    def __init__(self):
        self.event = threading.Event()
        self.result: dict = {}

    def wait(self, timeout: float) -> bool:
        return self.event.wait(timeout)


class Bridge:
    """Contract dispatcher. Thread-safe; one instance per window."""

    def __init__(self, event_sink=None):
        """event_sink(callable): receives event envelopes for push."""
        self._handlers: dict[str, callable] = {}
        self._requests: dict[str, RequestContext] = {}
        self._waiters: dict[str, _Waiter] = {}
        self._cancellers: dict[str, threading.Event] = {}
        self._lock = threading.Lock()
        self._event_sink = event_sink
        self._seq = 0
        self._engine = None
        self._file_picker = None
        self._register_defaults()

    def set_file_picker(self, fn):
        """Host-injected native file dialog (returns list[str] paths).

        The bridge stays transport-agnostic: the pywebview host wires
        ``window.create_file_dialog`` here; tests inject fakes."""
        self._file_picker = fn

    # -- registration -------------------------------------------------
    def register(self, op: str, handler):
        if not isinstance(op, str) or not op or len(op) > MAX_OP_LEN:
            raise ValueError("invalid op name")
        self._handlers[op] = handler

    def _register_defaults(self):
        self.register("lifecycle.ping", self._op_ping)
        self.register("session.list", self._op_session_list)
        self.register("session.get", self._op_session_get)
        self.register("i18n.get", self._op_i18n_get)
        self.register("provider.state", self._op_provider_state)
        self.register("config.get", self._op_config_get)
        self.register("lab.catalog", self._op_lab_catalog)
        self.register("lab.host_profile", self._op_lab_host_profile)
        self.register("lab.ollama_status", self._op_lab_ollama_status)
        # chat.cancel is transport-level: handled in dispatch, not a
        # data op — registered here for discoverability.
        self.register("chat.cancel", self._op_cancel)
        # R4c — real chat pipeline + session mutations + consent/tools.
        self.register("chat.send", self._op_chat_send)
        self.register("consent.respond", self._op_consent_respond)
        self.register("tool.confirm.respond", self._op_tool_confirm)
        self.register("session.create", self._op_session_create)
        self.register("session.select", self._op_session_select)
        self.register("session.rename", self._op_session_rename)
        self.register("session.delete", self._op_session_delete)
        self.register("session.pin", self._op_session_pin)
        # R4d — functional completeness.
        self.register("attachments.add", self._op_att_add)
        self.register("attachments.remove", self._op_att_remove)
        self.register("attachments.list", self._op_att_list)
        self.register("attachments.pick", self._op_att_pick)
        self.register("attachments.preview", self._op_att_preview)
        self.register("chat.regenerate", self._op_chat_regen)
        self.register("chat.variant", self._op_chat_variant)
        self.register("session.export", self._op_session_export)
        self.register("provider.set_mode", self._op_provider_set_mode)
        self.register("provider.set_model", self._op_provider_set_model)
        self.register("provider.discover_models",
                      self._op_provider_discover)
        self.register("lab.search", self._op_lab_search)
        self.register("lab.readme", self._op_lab_readme)
        self.register("lab.releases", self._op_lab_releases)
        self.register("lab.action", self._op_lab_action)
        self.register("lab.confirm.respond", self._op_lab_confirm)

    # -- engine attachment (R4c) ------------------------------------------
    def attach_engine(self, engine):
        self._engine = engine

    # -- async waiters (consent / tool confirmations) ---------------------
    def register_waiter(self, key: str) -> _Waiter:
        waiter = _Waiter()
        with self._lock:
            self._waiters[key] = waiter
        return waiter

    def resolve_waiter(self, key, result: dict) -> bool:
        with self._lock:
            waiter = self._waiters.pop(key, None)
        if waiter is None:
            return False
        waiter.result = result if isinstance(result, dict) else {}
        waiter.event.set()
        return True

    def unregister_waiter(self, key: str):
        with self._lock:
            self._waiters.pop(key, None)

    # -- long-lived cancellers (stream requests outlive dispatch) ---------
    def register_canceller(self, request_id: str, event: threading.Event):
        with self._lock:
            self._cancellers[request_id] = event

    def unregister_canceller(self, request_id: str):
        with self._lock:
            self._cancellers.pop(request_id, None)

    # -- envelope validation -------------------------------------------
    @staticmethod
    def _validate_envelope(env) -> dict:
        if not isinstance(env, dict):
            raise BridgeError(E_BAD_ENVELOPE, "envelope must be an object")
        v = env.get("v")
        if v != BRIDGE_VERSION:
            raise BridgeError(
                E_VERSION_UNSUPPORTED,
                f"bridge version {v!r} unsupported (want {BRIDGE_VERSION})")
        rid = env.get("id")
        if not isinstance(rid, str) or not rid or len(rid) > MAX_ID_LEN:
            raise BridgeError(E_BAD_ENVELOPE, "missing/invalid request id")
        op = env.get("op")
        if not isinstance(op, str) or not op or len(op) > MAX_OP_LEN:
            raise BridgeError(E_BAD_ENVELOPE, "missing/invalid op")
        payload = env.get("payload", {})
        if not isinstance(payload, dict):
            raise BridgeError(E_BAD_ENVELOPE, "payload must be an object")
        session = env.get("session")
        if session is not None and (
                not isinstance(session, str) or len(session) > MAX_SESSION_LEN):
            raise BridgeError(E_BAD_ENVELOPE, "invalid session id")
        return {"id": rid, "op": op, "payload": payload,
                "session": session}

    # -- dispatch --------------------------------------------------------
    def dispatch(self, envelope: dict) -> dict:
        """Validate + route one request envelope -> response envelope."""
        try:
            req = self._validate_envelope(envelope)
        except BridgeError as exc:
            return self._error("invalid", exc)

        rid, op = req["id"], req["op"]
        ctx = RequestContext(request_id=rid, session_id=req["session"])
        with self._lock:
            self._requests[rid] = ctx
        try:
            if op == "chat.cancel":
                # Transport op: cancel the *target* request id carried in
                # payload, never the cancel call itself.
                target = req["payload"].get("request_id")
                return self._op_cancel_envelope(req, target)
            handler = self._handlers.get(op)
            if handler is None:
                if op in self._CONTRACT_OPS:
                    raise BridgeError(
                        E_OP_NOT_AVAILABLE,
                        f"op '{op}' is defined by Bridge Contract v1 "
                        "but not implemented yet")
                raise BridgeError(E_UNKNOWN_OP, f"unknown op: {op}")
            data = handler(ctx, req["payload"])
            return {"v": BRIDGE_VERSION, "id": rid, "ok": True,
                    "data": data if data is not None else {}}
        except BridgeError as exc:
            return self._error(rid, exc)
        except Exception as exc:  # never leak internals to frontend
            return self._error(rid, BridgeError(E_INTERNAL, str(exc)[:200]))
        finally:
            with self._lock:
                self._requests.pop(rid, None)

    # ops explicitly wired in R4a (read-only / lifecycle). Contract ops
    # are matched by name against _CONTRACT_OPS for OP_NOT_AVAILABLE.
    _AVAILABLE_OPS = {
        "lifecycle.ping", "session.list", "session.get", "i18n.get",
        "provider.state", "config.get", "chat.cancel",
        "lab.catalog", "lab.host_profile", "lab.ollama_status",
        # R4c — production chat + session mutations.
        "chat.send", "consent.respond", "tool.confirm.respond",
        "session.create", "session.select", "session.rename",
        "session.delete", "session.pin",
        # R4d — functional completeness.
        "attachments.add", "attachments.remove", "attachments.list",
        "attachments.pick", "attachments.preview",
        "chat.regenerate", "chat.variant",
        "session.export", "provider.set_mode", "provider.set_model",
        "provider.discover_models", "lab.search", "lab.readme",
        "lab.releases", "lab.action", "lab.confirm.respond",
    }

    _CONTRACT_OPS = {
        # R4e+ — defined in contract, intentionally unavailable now.
        "session.import",
        "stream.chunk", "stream.done", "stream.error",
        "consent.request",
        "math.validate", "math.insert",
        "lesson.propose", "lesson.confirm", "lesson.discard",
        "worksheet.propose", "worksheet.confirm",
        "quality.get", "quality.report",
        "memory.list", "memory.forget",
        "i18n.set", "config.set",
        "lifecycle.ready", "lifecycle.shutdown",
    }

    # -- cancellation ----------------------------------------------------
    def _op_cancel_envelope(self, req: dict, target) -> dict:
        if not isinstance(target, str) or not target:
            return self._error(req["id"], BridgeError(
                E_VALIDATION, "chat.cancel requires payload.request_id"))
        with self._lock:
            ctx = self._requests.get(target)
            extra = self._cancellers.get(target)
        if ctx is not None:
            ctx.cancel_event.set()
        if extra is not None:
            extra.set()
        # Idempotent: cancelling an unknown/finished id is a no-op success.
        return {"v": BRIDGE_VERSION, "id": req["id"], "ok": True,
                "data": {"cancelled": target}}

    def cancel_all(self):
        """Lifecycle cleanup: cancel every in-flight request."""
        with self._lock:
            for ctx in self._requests.values():
                ctx.cancel_event.set()
            for event in self._cancellers.values():
                event.set()

    # -- events ----------------------------------------------------------
    def _next_seq(self) -> int:
        with self._lock:
            self._seq += 1
            return self._seq

    def emit(self, event_type: str, payload: dict | None = None,
             session: str | None = None) -> dict:
        env = {"v": BRIDGE_VERSION, "type": event_type,
               "seq": self._next_seq(),
               "session": session, "payload": payload or {}}
        if self._event_sink:
            try:
                self._event_sink(env)
            except Exception:
                pass
        return env

    # -- error helper ----------------------------------------------------
    @staticmethod
    def _error(rid, exc: BridgeError) -> dict:
        return {"v": BRIDGE_VERSION, "id": rid, "ok": False,
                "error": {"code": exc.code, "message": exc.message,
                          "retryable": exc.retryable}}

    # -- R4a read-only op implementations --------------------------------
    def _op_ping(self, ctx, payload):
        return {"pong": True, "v": BRIDGE_VERSION,
                "ts": time.time()}

    def _op_session_list(self, ctx, payload):
        """Read-only session summaries via core.chat_sessions.

        Returns id/title/pin/favorite/updated_at/message_count only —
        message bodies stay server-side (privacy + payload size)."""
        from core.chat_sessions import sessions as list_sessions
        query = str(payload.get("query", ""))[:200]
        items = list_sessions(query=query)[:200]
        return {"sessions": [
            {"id": s.get("id"), "title": s.get("title", ""),
             "pinned": bool(s.get("pinned")),
             "favorite": bool(s.get("favorite")),
             "archived": bool(s.get("archived")),
             "updated_at": s.get("updated_at", ""),
             "message_count": len(s.get("messages", []))}
            for s in items]}

    def _op_session_get(self, ctx, payload):
        """Read-only transcript fetch for one session.

        Returns sanitized messages (role/content/at + metadata flags) —
        never writes, never exposes anything beyond what the Tk UI shows.
        """
        sid = payload.get("id")
        if not isinstance(sid, str) or not sid or len(sid) > 80:
            raise BridgeError(E_VALIDATION, "session.get requires id")
        from core.chat_sessions import get_session
        s = get_session(sid)
        if s is None:
            raise BridgeError(E_VALIDATION, "unknown session id")
        msgs = []
        for m in s.get("messages", [])[-500:]:  # cap payload size
            if not isinstance(m, dict):
                continue
            if m.get("role") not in ("user", "assistant"):
                continue  # same allowlist as core._sanitize_messages
            rec = {"id": m.get("id"), "role": m.get("role"),
                   "content": str(m.get("content", ""))[:200_000],
                   "at": m.get("at", "")}
            if m.get("attachments"):
                rec["attachments"] = [str(a) for a in m["attachments"]][:10]
            if isinstance(m.get("variants"), list) \
                    and len(m["variants"]) > 1:
                rec["variants"] = [str(v)[:50_000]
                                   for v in m["variants"][-8:]]
                rec["active_variant"] = int(
                    m.get("active_variant",
                          len(m["variants"]) - 1))
            if isinstance(m.get("quality"), dict):
                rec["quality"] = {"verified": bool(
                    m["quality"].get("verified"))}
            msgs.append(rec)
        return {"id": s.get("id"), "title": s.get("title", ""),
                "pinned": bool(s.get("pinned")),
                "favorite": bool(s.get("favorite")),
                "updated_at": s.get("updated_at", ""),
                "messages": msgs}

    # -- Research & Library read-only ops (R4b) -------------------------
    def _op_lab_catalog(self, ctx, payload):
        """Read-only AI-Lab candidate catalog (local JSON, no network)."""
        from core.ai_lab import catalog
        items = catalog()[:100]
        return {"candidates": [
            {"identifier": c.get("identifier"),
             "name": c.get("name"), "source": c.get("source"),
             "description": str(c.get("description", ""))[:500],
             "license": c.get("license"),
             "url": c.get("url", ""),
             "default_branch": c.get("default_branch", ""),
             "approved": bool(c.get("approved")),
             "stargazers": c.get("stargazers_count")
                          or c.get("stars"),
             "updated_at": c.get("updated_at")}
            for c in items if isinstance(c, dict)]}

    def _op_lab_host_profile(self, ctx, payload):
        """Read-only host capability profile (RAM/storage/arch)."""
        from core.ai_lab import host_profile
        return host_profile()

    def _op_lab_ollama_status(self, ctx, payload):
        """Read-only Ollama availability probe (localhost GET /api/tags)."""
        from core.ai_lab import ollama_status
        ok, models, reason = ollama_status()
        return {"available": bool(ok), "reason": reason,
                "models": [{"name": m.get("name"),
                            "size": m.get("size")}
                           for m in (models or [])][:50]}

    def _op_i18n_get(self, ctx, payload):
        """Read-only locale payload for the webview (nl/en)."""
        from core.webview_i18n import get_webview_i18n_payload
        lang = payload.get("lang")
        prefixes = payload.get("prefixes")
        if prefixes is not None and not (
                isinstance(prefixes, list)
                and all(isinstance(p, str) and len(p) <= 80
                        for p in prefixes[:50])):
            raise BridgeError(E_VALIDATION, "invalid prefixes")
        return get_webview_i18n_payload(
            language=lang, prefixes=prefixes)

    def _op_provider_state(self, ctx, payload):
        """Provider/mode/model state — read-only; consent decisions and
        secrets never cross the bridge (R4d adds the editable surface
        via provider.set_mode/set_model/discover_models)."""
        from core.config import load_config
        cfg = load_config() or {}
        ai = cfg.get("ai", {}) if isinstance(cfg.get("ai"), dict) else {}
        from core.ai_providers import chat_bridge as _b
        mode = ai.get("provider_mode", "local_only")
        label = _b.provider_choice_label(mode)
        return {
            "provider_mode": mode,
            "choice_label": label,
            "cloud_picker_visible": _b.cloud_picker_visible(label),
            "cloud_enabled": bool(ai.get("cloud_enabled", False)),
            "cloud_provider": ai.get("cloud_provider", ""),
            "cloud_model": ai.get("cloud_model", ""),
            "cloud_model_display": ai.get("cloud_model_display", ""),
            "cloud_model_menu": ai.get("cloud_model_menu") or {},
            "cloud_ask_before": bool(ai.get("cloud_ask_before", True)),
            "cloud_consent_persistent": bool(
                ai.get("cloud_consent_persistent")),
            "cloud_free_tier_only": bool(
                ai.get("cloud_free_tier_only")),
            "consent": "read_only_view",
        }

    # Allowlisted config keys readable via config.get (chat-appearance
    # subset only — provider secrets/keys are never exposed).
    _CONFIG_GET_ALLOWLIST = {
        "ai.chat_font_size", "ai.chat_diagnostics", "ai.live_progress",
        "appearance", "language", "accessibility.text_scale",
        "motion.enabled",
    }

    def _op_config_get(self, ctx, payload):
        key = payload.get("key")
        if not isinstance(key, str) or key not in self._CONFIG_GET_ALLOWLIST:
            raise BridgeError(
                E_VALIDATION,
                f"config key not readable via bridge: {key!r}")
        from core.config import load_config
        cfg = load_config() or {}
        cur = cfg
        for part in key.split("."):
            if not isinstance(cur, dict) or part not in cur:
                raise BridgeError(E_VALIDATION, f"unknown config key {key!r}")
            cur = cur[part]
        return {"key": key, "value": cur}

    def _op_cancel(self, ctx, payload):
        # Reaching here means chat.cancel was dispatched as a normal op
        # (target cancel is handled in dispatch). Treat as no-op.
        return {"cancelled": None}

    # -- R4c ops -----------------------------------------------------------
    def _op_chat_send(self, ctx, payload):
        """Start a real chat generation. Returns immediately; the
        pipeline reports via stream.*/chat.message/session.updated
        events correlated by request_id."""
        if self._engine is None:
            raise BridgeError(E_OP_NOT_AVAILABLE,
                              "chat engine not attached")
        return self._engine.send(ctx, payload)

    def _op_consent_respond(self, ctx, payload):
        """Resolve a pending consent.request. granted/remember are
        booleans; the engine applies standing consent itself."""
        cid = payload.get("consent_id")
        if not isinstance(cid, str) or not cid.startswith("consent-"):
            raise BridgeError(E_VALIDATION,
                              "consent.respond requires consent_id")
        granted = bool(payload.get("granted"))
        remember = bool(payload.get("remember")) and granted
        ok = self.resolve_waiter(cid, {"granted": granted,
                                       "remember": remember})
        return {"resolved": ok}

    def _op_tool_confirm(self, ctx, payload):
        """Resolve a pending tool.confirm.request (single-use — the
        waiter is consumed on first response)."""
        cid = payload.get("confirm_id")
        if not isinstance(cid, str) or not cid.startswith("tool-"):
            raise BridgeError(E_VALIDATION,
                              "tool.confirm.respond requires confirm_id")
        approved = bool(payload.get("approved"))
        ok = self.resolve_waiter(cid, {"approved": approved})
        return {"resolved": ok}

    # -- session mutations (R4c) -------------------------------------------
    @staticmethod
    def _session_summary(s) -> dict:
        return {"id": s.get("id"), "title": s.get("title", ""),
                "pinned": bool(s.get("pinned")),
                "favorite": bool(s.get("favorite")),
                "archived": bool(s.get("archived")),
                "updated_at": s.get("updated_at", ""),
                "message_count": len(s.get("messages", []))}

    def _op_session_create(self, ctx, payload):
        from core.chat_sessions import new_session
        if self._engine is not None:
            try:
                self._engine.clear_attachments()
            except Exception:
                pass
        s = new_session(title="Nieuw gesprek", persist=True)
        return self._session_summary(s)

    def _op_session_select(self, ctx, payload):
        """Validate + summarise a session for selection (transcript
        itself is fetched via session.get)."""
        sid = payload.get("id")
        if not isinstance(sid, str) or not sid or len(sid) > 80:
            raise BridgeError(E_VALIDATION, "session.select requires id")
        from core.chat_sessions import get_session
        s = get_session(sid)
        if s is None:
            raise BridgeError(E_VALIDATION, "unknown session id")
        if self._engine is not None:
            try:
                self._engine.clear_attachments()
            except Exception:
                pass
        return self._session_summary(s)

    def _op_session_rename(self, ctx, payload):
        sid = payload.get("id")
        title = payload.get("title")
        if not isinstance(sid, str) or not sid or len(sid) > 80:
            raise BridgeError(E_VALIDATION, "session.rename requires id")
        if not isinstance(title, str) or not title.strip() \
                or len(title) > 100:
            raise BridgeError(E_VALIDATION,
                              "session.rename requires title (1-100)")
        from core.chat_sessions import get_session, save_session
        s = get_session(sid)
        if s is None:
            raise BridgeError(E_VALIDATION, "unknown session id")
        s["title"] = title.strip()[:100]
        save_session(s)
        return self._session_summary(s)

    def _op_session_delete(self, ctx, payload):
        sid = payload.get("id")
        if not isinstance(sid, str) or not sid or len(sid) > 80:
            raise BridgeError(E_VALIDATION, "session.delete requires id")
        # Cancel any in-flight generation owned by this session first.
        if self._engine is not None:
            try:
                self._engine.cancel_session(sid)
            except Exception:
                pass
        from core.chat_sessions import delete_session
        ok = delete_session(sid)
        if not ok:
            raise BridgeError(E_VALIDATION, "unknown session id")
        return {"deleted": sid}

    def _op_session_pin(self, ctx, payload):
        sid = payload.get("id")
        pinned = payload.get("pinned", True)
        if not isinstance(sid, str) or not sid or len(sid) > 80:
            raise BridgeError(E_VALIDATION, "session.pin requires id")
        from core.chat_sessions import pin_session
        s = pin_session(sid, pinned=bool(pinned))
        if s is None:
            raise BridgeError(E_VALIDATION, "unknown session id")
        return self._session_summary(s)

    # -- R4d ops -------------------------------------------------------------
    def _require_engine(self):
        if self._engine is None:
            raise BridgeError(E_OP_NOT_AVAILABLE,
                              "chat engine not attached")
        return self._engine

    # attachments -----------------------------------------------------
    def _op_att_add(self, ctx, payload):
        return self._require_engine().attachments_add(ctx, payload)

    def _op_att_remove(self, ctx, payload):
        return self._require_engine().attachments_remove(ctx, payload)

    def _op_att_list(self, ctx, payload):
        return self._require_engine().attachments_list(ctx, payload)

    def _op_att_preview(self, ctx, payload):
        return self._require_engine().attachments_preview(ctx, payload)

    def _op_att_pick(self, ctx, payload):
        """Native open-file dialog via the host-injected picker.
        Returns raw paths — validation stays in attachments.add."""
        if self._file_picker is None:
            raise BridgeError(E_OP_NOT_AVAILABLE,
                              "no file picker available")
        try:
            result = self._file_picker()
        except Exception as exc:
            raise BridgeError(E_INTERNAL,
                              f"file dialog failed: {exc}"[:200])
        if result is None:
            return {"paths": []}
        if isinstance(result, str):
            result = [result]
        if not isinstance(result, (list, tuple)):
            raise BridgeError(E_INTERNAL, "file picker returned invalid")
        paths = [str(p) for p in result[:10] if isinstance(p, str)]
        return {"paths": paths}

    # chat actions -----------------------------------------------------
    def _op_chat_regen(self, ctx, payload):
        return self._require_engine().regenerate(ctx, payload)

    def _op_chat_variant(self, ctx, payload):
        return self._require_engine().set_variant(ctx, payload)

    def _op_session_export(self, ctx, payload):
        """Export one session via core.chat_sessions.export_session_advanced
        into ~/Documents/MarwanaOS — markdown/json/html, no secrets."""
        sid = payload.get("id")
        if not isinstance(sid, str) or not sid or len(sid) > 80:
            raise BridgeError(E_VALIDATION, "session.export requires id")
        fmt = str(payload.get("format") or "markdown").lower()
        if fmt not in ("markdown", "json", "html"):
            raise BridgeError(E_VALIDATION, "invalid export format")
        from core.chat_sessions import get_session, export_session_advanced
        sess = get_session(sid)
        if sess is None:
            raise BridgeError(E_VALIDATION, "unknown session id")
        import re as _re
        from pathlib import Path as _P
        title = _re.sub(r"[^\w\-]+", "-",
                        str(sess.get("title") or "session"))[:60] \
            .strip("-") or "session"
        outdir = _P.home() / "Documents" / "MarwanaOS"
        outdir.mkdir(parents=True, exist_ok=True)
        fname = f"{title}-{time.strftime('%Y%m%d-%H%M%S')}.{fmt}"
        path = export_session_advanced(sess, outdir / fname, fmt)
        return {"path": str(path), "format": fmt}

    # provider settings -------------------------------------------------
    def _op_provider_set_mode(self, ctx, payload):
        """Persist the chat provider choice — same code path as the Tk
        selector (apply_provider_choice + save_config)."""
        choice = payload.get("choice")
        from core.ai_providers import chat_bridge as _b
        if choice not in _b.PROVIDER_CHOICES:
            raise BridgeError(E_VALIDATION,
                              "provider.set_mode requires choice in "
                              "{Lokaal, Cloud, Automatisch}")
        from core.config import load_config, save_config
        cfg = _b.apply_provider_choice(choice, load_config())
        save_config(cfg)
        return {"provider_mode": cfg.get("ai", {}).get("provider_mode"),
                "choice_label": choice}

    def _op_provider_set_model(self, ctx, payload):
        """Persist the cloud model selection (display -> api via the
        cached discovery names; unknown displays pass through as api,
        same as ai_catalog.cloud_model_choice)."""
        display = payload.get("display")
        if not isinstance(display, str) or not display.strip() \
                or len(display) > 160:
            raise BridgeError(E_VALIDATION,
                              "provider.set_model requires display")
        display = display.strip()
        from core.config import load_config, save_config
        from core import ai_catalog
        cfg = load_config()
        ai = cfg.setdefault("ai", {})
        names = dict(ai.get("cloud_model_menu") or {})
        api, disp = ai_catalog.cloud_model_choice(display, names)
        ai["cloud_model"] = api
        ai["cloud_model_display"] = disp
        save_config(cfg)
        return {"cloud_model": api, "cloud_model_display": disp}

    def _op_provider_discover(self, ctx, payload):
        """Async Gemini model discovery (explicit user action only —
        same call the Tk lazy fetch makes). Result arrives as a
        provider.models event; caps are cached in config like Tk."""
        action_id = "pdisc-" + uuid.uuid4().hex[:12]

        def work():
            try:
                from core.ai_providers.gemini import GeminiProvider
                models = GeminiProvider().list_models()
                caps = {m.name: {"vision": bool(m.supports_vision),
                                 "streaming": bool(m.supports_streaming)}
                        for m in models}
                from core.config import load_config, save_config
                cfg = load_config()
                ai = cfg.setdefault("ai", {})
                ai["cloud_model_caps"] = caps
                # persist the display->api menu names for set_model
                from core.ai_providers import chat_bridge as _b
                values, names = _b.cloud_model_menu_values(
                    ai, discovered=models, names={})
                ai["cloud_model_menu"] = {
                    k: v for k, v in names.items() if k != "— geen —"}
                save_config(cfg)
                self.emit("provider.models", {
                    "action_id": action_id, "ok": True,
                    "values": values,
                    "names": {k: v for k, v in names.items()
                              if k != "— geen —"}})
            except Exception as exc:
                self.emit("provider.models", {
                    "action_id": action_id, "ok": False,
                    "error": str(exc)[:300]})

        threading.Thread(target=work, daemon=True,
                         name="mwai-cloud-discover").start()
        return {"action_id": action_id, "started": True}

    # research & library -----------------------------------------------
    @staticmethod
    def _jsonable(value, depth=0):
        if depth > 5:
            return str(value)[:200]
        if value is None or isinstance(value, (str, int, float, bool)):
            return value
        if isinstance(value, dict):
            return {str(k): Bridge._jsonable(v, depth + 1)
                    for k, v in list(value.items())[:40]}
        if isinstance(value, (list, tuple)):
            return [Bridge._jsonable(v, depth + 1) for v in value[:40]]
        return str(value)[:300]

    def _lab_async(self, kind: str, fn) -> dict:
        """Run a lab call on a daemon thread; result -> lab.result."""
        action_id = "lab-" + uuid.uuid4().hex[:12]

        def work():
            try:
                data = fn()
                self.emit("lab.result", {
                    "action_id": action_id, "kind": kind, "ok": True,
                    "data": self._jsonable(data)})
            except Exception as exc:
                self.emit("lab.result", {
                    "action_id": action_id, "kind": kind,
                    "ok": False, "error": str(exc)[:300]})

        threading.Thread(target=work, daemon=True,
                         name="mwai-lab").start()
        return {"action_id": action_id, "kind": kind, "started": True}

    def _op_lab_search(self, ctx, payload):
        query = payload.get("query")
        if not isinstance(query, str) or not query.strip() \
                or len(query) > 200:
            raise BridgeError(E_VALIDATION,
                              "lab.search requires query")
        try:
            limit = int(payload.get("limit") or 10)
        except (TypeError, ValueError):
            limit = 10
        limit = max(1, min(limit, 30))
        from core import ai_lab
        from dataclasses import asdict
        return self._lab_async(
            "search",
            lambda: [asdict(c) for c in
                     ai_lab.search_github(query.strip(), limit)])

    def _op_lab_readme(self, ctx, payload):
        ident = payload.get("identifier")
        if not isinstance(ident, str) or not ident.strip() \
                or len(ident) > 200:
            raise BridgeError(E_VALIDATION,
                              "lab.readme requires identifier")
        branch = str(payload.get("branch") or "")[:100]
        from core import ai_lab
        return self._lab_async(
            "readme",
            lambda: ai_lab.github_readme(ident.strip(), branch)[:60_000])

    def _op_lab_releases(self, ctx, payload):
        ident = payload.get("identifier")
        if not isinstance(ident, str) or not ident.strip() \
                or len(ident) > 200:
            raise BridgeError(E_VALIDATION,
                              "lab.releases requires identifier")
        from core import ai_lab
        return self._lab_async(
            "releases", lambda: ai_lab.github_releases(ident.strip()))

    def _op_lab_action(self, ctx, payload):
        """Mutating lab action (approve/unapprove/stage) — ALWAYS behind
        an explicit lab.confirm.request round-trip; the action runs on
        a worker thread after approval."""
        action = payload.get("action")
        ident = payload.get("identifier")
        if action not in ("approve", "unapprove", "stage"):
            raise BridgeError(E_VALIDATION,
                              "lab.action requires action in "
                              "{approve, unapprove, stage}")
        if not isinstance(ident, str) or not ident.strip() \
                or len(ident) > 200:
            raise BridgeError(E_VALIDATION,
                              "lab.action requires identifier")
        approved_flag = payload.get("approved", action == "approve")
        source_url = payload.get("source_url")
        sha256 = payload.get("sha256")
        if source_url is not None and not (
                isinstance(source_url, str)
                and source_url.startswith(("http://", "https://"))
                and len(source_url) <= 1000):
            raise BridgeError(E_VALIDATION, "invalid source_url")
        if sha256 is not None and not (
                isinstance(sha256, str) and len(sha256) <= 128):
            raise BridgeError(E_VALIDATION, "invalid sha256")
        action_id = "labact-" + uuid.uuid4().hex[:12]
        confirm_id = "lab-" + uuid.uuid4().hex[:12]
        summary = {
            "approve": f"Kandidaat goedkeuren: {ident}",
            "unapprove": f"Goedkeuring intrekken: {ident}",
            "stage": f"Downloadmanifest klaargezet: {ident}",
        }[action]

        def work():
            waiter = self.register_waiter(confirm_id)
            self.emit("lab.confirm.request", {
                "confirm_id": confirm_id, "action_id": action_id,
                "action": action, "identifier": ident,
                "summary": summary})
            answered = waiter.wait(timeout=120.0)
            self.unregister_waiter(confirm_id)
            if not answered or not waiter.result.get("approved"):
                self.emit("lab.result", {
                    "action_id": action_id, "kind": "action",
                    "ok": False, "error": "Geannuleerd of geweigerd."})
                return
            try:
                from core import ai_lab
                if action == "stage":
                    if not source_url:
                        raise ValueError(
                            "stage vereist source_url")
                    path = ai_lab.stage_download(
                        ident.strip(), source_url,
                        sha256=sha256 or None)
                    data = {"manifest": str(path)}
                else:
                    ai_lab.approve_candidate(
                        ident.strip(), approved=bool(approved_flag))
                    data = {"approved": bool(approved_flag)}
                self.emit("lab.result", {
                    "action_id": action_id, "kind": "action",
                    "ok": True, "data": self._jsonable(data)})
            except Exception as exc:
                self.emit("lab.result", {
                    "action_id": action_id, "kind": "action",
                    "ok": False, "error": str(exc)[:300]})

        threading.Thread(target=work, daemon=True,
                         name="mwai-lab-action").start()
        return {"action_id": action_id, "confirm_id": confirm_id,
                "started": True}

    def _op_lab_confirm(self, ctx, payload):
        cid = payload.get("confirm_id")
        if not isinstance(cid, str) or not cid.startswith("lab-"):
            raise BridgeError(E_VALIDATION,
                              "lab.confirm.respond requires confirm_id")
        approved = bool(payload.get("approved"))
        ok = self.resolve_waiter(cid, {"approved": approved})
        return {"resolved": ok}
