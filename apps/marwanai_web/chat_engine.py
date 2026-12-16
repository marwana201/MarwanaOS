"""MarwanAI web chat engine (R4c) — headless chat pipeline.

Replicates the Tkinter ``MarwanaChat`` send/poll/finish pipeline
(``apps/marwana_chat_parts/{conversation,providers,memory,lesson_flow,
commands,attachments}.py``) without any Tk dependency: instead of a
``stream_queue`` + ``window.after`` poller it emits Bridge Contract v1
events through ``bridge.emit`` and runs every generation on a daemon
worker thread.

Faithfulness rules (G3/G4 preserved, nothing re-implemented):

- same order as ``send()``: slash commands -> lesson workflow ->
  worksheet stays Tk-only (documented limitation) -> social intent ->
  G4.2 intel -> G4.5 math plan -> G4.6 tools -> G3.5 provider routing
  -> local ``ollama_chat_stream`` OR ``router.stream``.
- same session model: ``core.chat_sessions`` is the single store;
  user+assistant records are persisted only when an exchange
  completes — a cancelled/failed stream never saves a partial answer.
- same consent path: ``plan_for_chat(ask_consent=...)`` with a
  bridge-mediated consent dialog (``consent.request`` /
  ``consent.respond``); standing consent still lives in config and is
  revocable in Settings — the frontend never decides policy.
- same tool path: ``select_tools`` + ``execute_plan`` through
  ``ToolExecutor``; mutating tools surface ``tool.confirm.request``
  events resolved by ``tool.confirm.respond`` (single-use,
  request/args-bound via the existing ConfirmationBroker).
- same lesson workflow: ``core.lesson_workflow`` state machine per
  session (preview -> edit -> explicit confirm -> whiteboard.add_lesson
  via the same executor/confirmation path).

Injectable ``deps`` keep provider boundaries mockable for tests —
production defaults resolve to the real ``core/*`` services lazily.
"""
from __future__ import annotations

import json
import re
import threading
import time
import unicodedata
from pathlib import Path

from core.i18n import tr

E_BUSY = "BUSY"

# ---------------------------------------------------------------------
# Small helpers
# ---------------------------------------------------------------------

def _now_iso() -> str:
    return time.strftime("%Y-%m-%dT%H:%M:%S")


def _safe_jsonable(value, depth: int = 0):
    """Coerce diagnostics/metrics into JSON-safe primitives."""
    if depth > 6:
        return str(value)[:200]
    if value is None or isinstance(value, (str, int, float, bool)):
        return value
    if isinstance(value, dict):
        return {str(k): _safe_jsonable(v, depth + 1)
                for k, v in list(value.items())[:60]}
    if isinstance(value, (list, tuple)):
        return [_safe_jsonable(v, depth + 1) for v in value[:60]]
    return str(value)[:200]


class _Gen:
    """One in-flight chat.send generation (owner of a cancel_event)."""

    __slots__ = ("request_id", "session_id", "cancel_event", "answer",
                 "diagnostics", "provider_metrics", "actual_provider",
                 "intel", "math_plan", "tool_results", "started",
                 "first_event_at", "thinking_active", "think_start",
                 "think_chars", "content_started", "user_message",
                 "model_message", "record_model_message", "lesson_token",
                 "attachment_paths", "attachment_names",
                 "prepared_images", "pending_variants",
                 "model_message_override", "mode_override",
                 "regen_tail", "persisted")

    def __init__(self, request_id: str, session_id: str,
                 user_message: str):
        self.request_id = request_id
        self.session_id = session_id
        self.cancel_event = threading.Event()
        self.answer = ""
        self.diagnostics: dict = {}
        self.provider_metrics = None
        self.actual_provider = None
        self.intel = None
        self.math_plan = None
        self.tool_results = []
        self.started = time.time()
        self.first_event_at = None
        self.thinking_active = False
        self.think_start = 0.0
        self.think_chars = 0
        self.content_started = False
        self.user_message = user_message
        self.model_message = None
        self.record_model_message = None
        self.lesson_token = None
        self.attachment_paths: list = []
        self.attachment_names: list = []
        self.prepared_images: list = []
        self.pending_variants: list = []
        self.model_message_override = None
        self.mode_override = None
        self.regen_tail = None      # popped records, restored on failure
        self.persisted = False      # exchange reached durable storage

    def cancelled(self) -> bool:
        return self.cancel_event.is_set()


class _AnimFlow:
    """ANIMATION_01/02: één actieve animatie-flow per sessie —
    spiegel van ``_WorksheetFlow`` maar voor MarwanaMathAnimation.

    ANIMATION_02: ``history`` bewaart voorgaande specs voor
    conversational undo; ``created`` is zetbaar zodat een uit de
    durable proposal-store herstelde flow zijn echte leeftijd
    (TTL blijft correct over herstarts)."""
    __slots__ = ("request_id", "request_text", "build", "status",
                 "created", "preview_client", "history",
                 "lesson_placed")

    def __init__(self, request_id: str, request_text: str, build,
                 created: float | None = None):
        self.request_id = request_id
        self.request_text = request_text
        self.build = build
        self.status = "preview"     # preview|opened|placing|done|cancelled
        self.created = (time.monotonic() if created is None
                        else created)
        self.preview_client = None
        self.history: list = []     # voorgaande AnimationBuild's
        self.lesson_placed = None   # whiteboard-placement resultaat

    def expired(self) -> bool:
        return (time.monotonic() - self.created) > 1800.0

    def dispose_preview(self):
        client = self.preview_client
        self.preview_client = None
        if client is not None:
            try:
                client.dispose()
            except Exception:
                pass


# ---------------------------------------------------------------------
# Engine
# ---------------------------------------------------------------------

class ChatEngine:
    """Headless chat pipeline bound to one Bridge instance."""

    def __init__(self, bridge, deps: dict | None = None, app=None):
        self._bridge = bridge
        self._deps = deps or {}
        self._app = app
        self._active: dict[str, _Gen] = {}       # request_id -> _Gen
        self._active_sid: dict[str, str] = {}    # session_id -> request_id
        self._lesson_wfs: dict[str, object] = {}  # sid -> LessonWorkflow
        self._lesson_pending: dict[str, object] = {}
        self._ws_wf_map: dict[str, object] = {}   # sid -> _WorksheetFlow
        self._ws_pending: dict[str, object] = {}
        self._anim_wf_map: dict[str, _AnimFlow] = {}  # sid -> _AnimFlow
        self._anim_pending: dict[str, object] = {}
        # ANIMATION_02: eenmalig verlopen voorstellen opruimen
        # (best-effort; expired entries worden sowieso geweigerd).
        try:
            from core import animation_proposals as _aprop
            _aprop.sweep_expired()
        except Exception:
            pass
        # Pending file attachments — single list like the Tk
        # ``_attached_files``: cleared on session switch/create and
        # consumed by the next chat.send.
        self._pending_att: list[str] = []
        self._shutdown = False
        self._tool_executor = None
        self._lock = threading.Lock()
        # Prefer-cloud toggle equivalent (Tk keeps it in-memory per chat).
        self.prefer_cloud = False

    # -- dependency resolution (mockable) --------------------------------
    @staticmethod
    def _tool_result_payload(res):
        """``ToolExecutor.execute`` retourneert een ``ToolResult``;
        het eigenlijke handler-resultaat zit in ``.output``. Maps naar
        een dict voor ``lesson_workflow.placement_message`` — zelfde
        unwrap als de Tk-``_lesson_place_done``."""
        if isinstance(res, dict):
            return res
        status = getattr(res, "status", "")
        out = getattr(res, "output", None)
        if status == "completed" and isinstance(out, dict):
            return out
        err = getattr(res, "error", None) or status or "onbekend"
        return {"ok": False, "error": str(err)}

    def _dep(self, name, module_attr=None, default=None):
        if name in self._deps:
            return self._deps[name]
        if module_attr:
            mod_name, _, attr = module_attr.rpartition(".")
            try:
                import importlib
                mod = importlib.import_module(mod_name)
                return getattr(mod, attr)
            except Exception:
                return default
        return default

    # -- events -----------------------------------------------------------
    def _emit(self, event: str, gen: _Gen | None, payload: dict | None = None,
              session: str | None = None):
        data = dict(payload or {})
        if gen is not None:
            data.setdefault("request_id", gen.request_id)
            session = session or gen.session_id
        try:
            self._bridge.emit(event, data, session=session)
        except Exception:
            pass

    def _chat_message(self, session_id: str, record: dict,
                      gen: _Gen | None = None):
        """Push one persisted assistant record to the frontend."""
        msg = {"role": record.get("role", "assistant"),
               "content": str(record.get("content", "")),
               "at": record.get("at", "")}
        for key in ("quality", "vision", "math_vision", "variants",
                    "active_variant", "attachments", "model_message"):
            if record.get(key) is not None:
                msg[key] = _safe_jsonable(record[key])
        self._emit("chat.message", gen,
                   {"message": msg}, session=session_id)
        self._emit("session.updated", gen, {}, session=session_id)

    def _session_updated(self, session_id: str):
        self._emit("session.updated", None, {}, session=session_id)

    # -- public API --------------------------------------------------------
    def send(self, ctx, payload: dict) -> dict:
        """chat.send handler — validates, then runs async.

        Returns immediately with {request_id, session_id}; all further
        communication is via events correlated by request_id."""
        text = payload.get("text")
        if not isinstance(text, str) or not text.strip():
            from apps.marwanai_web.bridge import BridgeError, E_VALIDATION
            raise BridgeError(E_VALIDATION, "chat.send requires text")
        text = text.strip()
        if len(text) > 20000:
            from apps.marwanai_web.bridge import BridgeError, E_VALIDATION
            raise BridgeError(E_VALIDATION, "message too long")
        # same text_limits guard as the Tk send()
        try:
            from core import text_limits
            chk = text_limits.validate_text(text, "ai_prompt")
            if not chk.ok:
                from apps.marwanai_web.bridge import BridgeError, E_VALIDATION
                raise BridgeError(E_VALIDATION, chk.message)
        except BridgeError:
            raise
        except Exception:
            pass

        from core.chat_sessions import get_session, new_session
        sid = payload.get("session")
        if sid is not None:
            if not isinstance(sid, str) or len(sid) > 80:
                from apps.marwanai_web.bridge import BridgeError, E_VALIDATION
                raise BridgeError(E_VALIDATION, "invalid session id")
            sess = get_session(sid)
            if sess is None:
                from apps.marwanai_web.bridge import BridgeError, E_VALIDATION
                raise BridgeError(E_VALIDATION, "unknown session id")
        else:
            sess = new_session(title=tr("marwanai.engine.new_chat"), persist=True)
            sid = sess["id"]

        with self._lock:
            if self._shutdown:
                return {"accepted": False, "reason": "shutdown",
                        "session_id": sid}
            if self._active:
                active = next(iter(self._active.values()))
                return {"accepted": False, "reason": "busy",
                        "active_request_id": active.request_id,
                        "session_id": sid}
            gen = _Gen(ctx.request_id, sid, text)
            # Consume pending attachments (Tk clears _attached_files
            # when the generation starts).
            gen.attachment_paths = list(self._pending_att)
            self._pending_att = []
            gen.attachment_names = [
                Path(p).name for p in gen.attachment_paths]
            self._active[gen.request_id] = gen
            self._active_sid[sid] = gen.request_id
        self._bridge.register_canceller(gen.request_id, gen.cancel_event)

        threading.Thread(target=self._run, args=(gen,),
                         daemon=True, name="mwai-chat").start()
        return {"accepted": True, "request_id": gen.request_id,
                "session_id": sid}

    # -- attachments (R4d) ---------------------------------------------------
    def attachments_add(self, ctx, payload: dict) -> dict:
        """Validate + stage file paths for the next chat.send.

        Same allowlist as the Tk attach flow: SUPPORTED_FILE_TYPES for
        text context, IMAGE_EXTENSIONS for the vision pipeline. Files
        must exist and be regular files; text reads are capped by
        ``_read_text_file`` (512 KB) downstream."""
        from ui.chat_display import IMAGE_EXTENSIONS, SUPPORTED_FILE_TYPES
        paths = payload.get("paths")
        if not isinstance(paths, list) or not paths \
                or len(paths) > 10:
            from apps.marwanai_web.bridge import BridgeError, E_VALIDATION
            raise BridgeError(E_VALIDATION,
                              "attachments.add requires paths[1..10]")
        allowed = set(SUPPORTED_FILE_TYPES) | set(IMAGE_EXTENSIONS)
        added, rejected = [], []
        for raw in paths:
            if not isinstance(raw, str) or len(raw) > 500:
                rejected.append(str(raw)[:80])
                continue
            fp = Path(raw)
            if not fp.is_file():
                rejected.append(fp.name)
                continue
            if fp.suffix.lower() not in allowed:
                rejected.append(fp.name)
                continue
            sp = str(fp)
            if sp not in self._pending_att and len(self._pending_att) < 10:
                self._pending_att.append(sp)
                added.append(fp.name)
        return {"added": added, "rejected": rejected,
                "pending": [Path(p).name for p in self._pending_att]}

    def attachments_remove(self, ctx, payload: dict) -> dict:
        name = payload.get("name")
        if not isinstance(name, str) or not name:
            from apps.marwanai_web.bridge import BridgeError, E_VALIDATION
            raise BridgeError(E_VALIDATION,
                              "attachments.remove requires name")
        before = len(self._pending_att)
        self._pending_att = [p for p in self._pending_att
                             if Path(p).name != name]
        return {"removed": before - len(self._pending_att),
                "pending": [Path(p).name for p in self._pending_att]}

    def attachments_list(self, ctx, payload: dict) -> dict:
        return {"pending": [
            {"name": Path(p).name, "path": p,
             "kind": ("image"
                      if Path(p).suffix.lower() in
                      {".png", ".jpg", ".jpeg", ".gif", ".bmp",
                       ".webp", ".svg"} else "file")}
            for p in self._pending_att]}

    def attachments_preview(self, ctx, payload: dict) -> dict:
        """Thumbnail data-URL for a pending image attachment (R4e).

        Only pending attachments, image extensions only, hard size cap —
        the file never leaves the machine; the data URL is rendered
        locally by WebView2."""
        import base64
        import mimetypes
        name = payload.get("name")
        if not isinstance(name, str) or not name:
            from apps.marwanai_web.bridge import BridgeError, E_VALIDATION
            raise BridgeError(E_VALIDATION,
                              "attachments.preview requires name")
        path = next((p for p in self._pending_att
                     if Path(p).name == name), None)
        if path is None:
            from apps.marwanai_web.bridge import BridgeError, E_VALIDATION
            raise BridgeError(E_VALIDATION, "unknown attachment")
        fp = Path(path)
        if fp.suffix.lower() not in {".png", ".jpg", ".jpeg", ".gif",
                                     ".bmp", ".webp"}:
            from apps.marwanai_web.bridge import BridgeError, E_VALIDATION
            raise BridgeError(E_VALIDATION, "not an image")
        if fp.stat().st_size > 800 * 1024:
            return {"data_url": None, "reason": "too_large"}
        mime = mimetypes.guess_type(fp.name)[0] or "image/png"
        data = base64.b64encode(fp.read_bytes()).decode("ascii")
        return {"data_url": f"data:{mime};base64,{data}",
                "name": fp.name}

    def clear_attachments(self):
        """Tk parity: _clear_attachments on session switch/create."""
        self._pending_att = []

    # -- regenerate (R4d port of commands._regenerate_last) ---------------
    def regenerate(self, ctx, payload: dict) -> dict:
        """Re-run the pipeline for the last user message of a session.

        Mirrors ``_regenerate_last``: trailing assistant answers are
        popped (kept as variants), the user record is popped, the
        session is saved, then the normal pipeline re-adds the exchange
        exactly once — with the stored ``model_message`` so attachment
        context is resent identically."""
        sid = payload.get("session")
        if not isinstance(sid, str) or not sid or len(sid) > 80:
            from apps.marwanai_web.bridge import BridgeError, E_VALIDATION
            raise BridgeError(E_VALIDATION,
                              "chat.regenerate requires session")
        from core.chat_sessions import get_session, save_session
        # Busy/shutdown check BEFORE mutating the session — a rejected
        # regenerate must never drop the stored exchange.
        with self._lock:
            if self._shutdown:
                return {"accepted": False, "reason": "shutdown",
                        "session_id": sid}
            if self._active:
                active = next(iter(self._active.values()))
                return {"accepted": False, "reason": "busy",
                        "active_request_id": active.request_id,
                        "session_id": sid}
        sess = get_session(sid)
        if sess is None:
            from apps.marwanai_web.bridge import BridgeError, E_VALIDATION
            raise BridgeError(E_VALIDATION, "unknown session id")
        msgs = sess.get("messages", [])
        last_user = None
        for m in reversed(msgs):
            if m.get("role") == "user":
                last_user = m
                break
        if last_user is None:
            from apps.marwanai_web.bridge import BridgeError, E_VALIDATION
            raise BridgeError(E_VALIDATION, "nothing to regenerate")
        # Pop trailing assistant records, then the user record itself.
        # Keep the popped records so a lost busy-race can restore them.
        popped_assistants = []
        while msgs and msgs[-1].get("role") == "assistant":
            popped_assistants.insert(0, msgs.pop())
        user_popped = None
        if msgs and msgs[-1].get("role") == "user":
            user_popped = msgs.pop()
        variants = []
        for old in popped_assistants:
            vs = old.get("variants") or [old.get("content", "")]
            variants.extend(v for v in vs if v)
        variants = [v for v in variants if v]
        sess["messages"] = msgs
        save_session(sess)

        mode_override = payload.get("mode")
        if mode_override is not None and not (
                isinstance(mode_override, str)
                and 0 < len(mode_override) <= 60):
            from apps.marwanai_web.bridge import BridgeError, E_VALIDATION
            raise BridgeError(E_VALIDATION, "invalid mode")

        with self._lock:
            if self._shutdown or self._active:
                # restore the popped exchange verbatim — nothing sent
                sess = get_session(sid)
                if sess is not None:
                    sess["messages"] = msgs + ([user_popped]
                                               if user_popped else []) \
                        + popped_assistants
                    save_session(sess)
                reason = "shutdown" if self._shutdown else "busy"
                out = {"accepted": False, "reason": reason,
                       "session_id": sid}
                if reason == "busy":
                    out["active_request_id"] = next(
                        iter(self._active.values())).request_id
                return out
            gen = _Gen(ctx.request_id, sid, str(last_user.get("content")))
            gen.model_message_override = last_user.get("model_message")
            gen.pending_variants = variants
            gen.mode_override = mode_override
            # tail = [user record] + popped assistant records, in
            # original order — restored verbatim if the regen fails.
            gen.regen_tail = ([user_popped] if user_popped else []) \
                + popped_assistants
            self._active[gen.request_id] = gen
            self._active_sid[sid] = gen.request_id
        self._bridge.register_canceller(gen.request_id, gen.cancel_event)
        threading.Thread(target=self._run, args=(gen,),
                         daemon=True, name="mwai-regen").start()
        return {"accepted": True, "request_id": gen.request_id,
                "session_id": sid, "variants": len(variants)}

    def set_variant(self, ctx, payload: dict) -> dict:
        """Flip the active variant of the last assistant answer —
        parity with reactions._switch_variant (content := variants[i],
        persisted on save)."""
        sid = payload.get("session")
        index = payload.get("index")
        if not isinstance(sid, str) or not sid or len(sid) > 80:
            from apps.marwanai_web.bridge import BridgeError, E_VALIDATION
            raise BridgeError(E_VALIDATION, "chat.variant requires session")
        if not isinstance(index, int) or isinstance(index, bool):
            from apps.marwanai_web.bridge import BridgeError, E_VALIDATION
            raise BridgeError(E_VALIDATION, "chat.variant requires index")
        from core.chat_sessions import get_session, save_session
        sess = get_session(sid)
        if sess is None:
            from apps.marwanai_web.bridge import BridgeError, E_VALIDATION
            raise BridgeError(E_VALIDATION, "unknown session id")
        msgs = sess.get("messages", [])
        for m in reversed(msgs):
            if m.get("role") == "assistant" \
                    and isinstance(m.get("variants"), list) \
                    and len(m["variants"]) > 1:
                idx = max(0, min(index, len(m["variants"]) - 1))
                m["active_variant"] = idx
                m["content"] = m["variants"][idx]
                save_session(sess)
                self._session_updated(sid)
                return {"index": idx,
                        "count": len(m["variants"]),
                        "content": m["content"],
                        "variants": [str(v)[:50_000]
                                     for v in m["variants"][-8:]],
                        "active_variant": idx}
        from apps.marwanai_web.bridge import BridgeError, E_VALIDATION
        raise BridgeError(E_VALIDATION, "no variants available")

    def cancel(self, request_id: str) -> bool:
        gen = self._active.get(request_id)
        if gen is not None:
            gen.cancel_event.set()
            return True
        return False

    def cancel_session(self, session_id: str) -> bool:
        """Cancel the in-flight generation owned by a session (used by
        session.delete so a deleted chat never keeps streaming)."""
        rid = self._active_sid.get(session_id)
        if rid is None:
            return False
        return self.cancel(rid)

    def shutdown(self):
        with self._lock:
            self._shutdown = True
            gens = list(self._active.values())
        for gen in gens:
            gen.cancel_event.set()
        # ANIMATION_01: aislamiento-bewaking — preview-hosts zijn
        # daemon-threads maar moeten toch netjes worden gesloten.
        for wf in list(self._anim_wf_map.values()):
            try:
                wf.dispose_preview()
            except Exception:
                pass
        self._anim_wf_map.clear()

    # -- consent / tool-confirm plumbing ----------------------------------
    def _ask_cloud_consent(self, gen: _Gen, has_images: bool = False) -> bool:
        """Bridge-mediated consent: emit consent.request, wait for
        consent.respond. 120s timeout -> conservative deny (headless-safe;
        the Tk dialog waits on a modal window instead)."""
        from core.ai_providers import chat_bridge as _b
        try:
            text = _b.cloud_consent_text(has_images=has_images)
        except Exception:
            text = tr("marwanai.provider.consent_body")
        consent_id = "consent-" + gen.request_id
        waiter = self._bridge.register_waiter(consent_id)
        self._emit("consent.request", gen, {
            "consent_id": consent_id,
            "text": text,
            "has_images": bool(has_images),
        })
        granted = waiter.wait(timeout=120.0)
        self._bridge.unregister_waiter(consent_id)
        if not granted:
            return False
        remember = waiter.result.get("remember", False)
        if remember:
            try:
                from core.config import load_config, save_config
                cfg = load_config()
                cfg.setdefault("ai", {})["cloud_consent_persistent"] = True
                save_config(cfg)
            except Exception:
                pass
        return bool(waiter.result.get("granted"))

    def _confirm_tool(self, gen: _Gen, tool, request) -> bool:
        """Bridge-mediated G4.6 confirmation — same semantics as the Tk
        dialog: shows tool id, permission level and arguments; single-use
        is additionally enforced by the ConfirmationBroker."""
        confirm_id = "tool-" + gen.request_id + "-" + str(
            getattr(self, "_confirm_seq", 0)) + "-" + getattr(
            tool, "tool_id", "tool").replace(".", "_")
        self._confirm_seq = getattr(self, "_confirm_seq", 0) + 1
        waiter = self._bridge.register_waiter(confirm_id)
        args = getattr(request, "arguments", {}) or {}
        self._emit("tool.confirm.request", gen, {
            "confirm_id": confirm_id,
            "tool_id": getattr(tool, "tool_id", ""),
            "permission_level": int(getattr(tool, "permission_level", 0)),
            "arguments": _safe_jsonable(
                {k: str(v)[:200] for k, v in list(args.items())[:10]}),
        })
        answered = waiter.wait(timeout=180.0)
        self._bridge.unregister_waiter(confirm_id)
        if not answered:
            return False
        return bool(waiter.result.get("approved"))

    # -- session/message persistence --------------------------------------
    def _append_and_save(self, session_id: str, records: list[dict]):
        from core.chat_sessions import get_session, save_session
        sess = get_session(session_id)
        if sess is None:
            return None
        sess.setdefault("messages", []).extend(records)
        return save_session(sess)

    def _local_reply(self, gen: _Gen | None, session_id: str,
                     user_text: str | None, response: str, *,
                     echo_user: bool = True):
        """Persist + push a non-model reply (slash/social/lesson/etc.).

        ``echo_user`` mirrors the Tk flag: follow-up messages inside an
        async workflow only add the assistant record."""
        records = []
        if echo_user and user_text is not None:
            records.append({"role": "user", "content": user_text})
        records.append({"role": "assistant", "content": response})
        self._append_and_save(session_id, records)
        if gen is not None:
            gen.persisted = True   # handled — never restore regen tail
        self._chat_message(session_id, records[-1], gen)
        return records[-1]

    # -- slash commands (port of commands.py, mode from config) -----------
    def _slash_reply(self, message: str) -> str | None:
        parts = message.strip().split(None, 1)
        cmd = parts[0].casefold()
        arg = parts[1].strip() if len(parts) > 1 else ""
        try:
            if cmd in {"/onthoud", "/onth"}:
                if not arg:
                    return tr("marwanai.engine.slash_remember_usage")
                from core.ai_lab import remember_fact
                try:
                    added = remember_fact(arg)
                except ValueError as exc:
                    return str(exc)
                return (tr("marwanai.engine.remembered", arg=arg) if added
                        else tr("marwanai.engine.already_knew", arg=arg))
            if cmd in {"/vergeet", "/verget"}:
                if not arg:
                    return tr("marwanai.engine.slash_forget_usage")
                from core.ai_lab import forget_memory
                removed = forget_memory(arg)
                if removed:
                    return tr("marwanai.engine.forgotten", removed=removed)
                return tr("marwanai.engine.nothing_to_forget")
            if cmd in {"/geheugen", "/memory"}:
                from core.ai_lab import load_user_memory
                entries = load_user_memory()
                if not entries:
                    return tr("marwanai.engine.memory_empty")
                listing = "\n".join(
                    f"{i + 1}. {e}" for i, e in enumerate(entries))
                return (tr("marwanai.engine.memory_listing", n=len(entries))
                        + listing)
            if cmd in {"/modus", "/mode"}:
                mode_label = self._mode_label()
                mode = self._resolve_mode(mode_label)
                if not mode:
                    return tr("marwanai.engine.no_mode")
                status = (tr("marwanai.engine.mode_available") if mode.get("available")
                          else tr("marwanai.engine.mode_not_installed"))
                return (tr("marwanai.engine.mode_status", label=mode_label, model=mode["model"],
                        status=status, context=mode.get("context_size"),
                        temp=mode.get("temperature")))
            if cmd in {"/models", "/modellen"}:
                from core.ai_lab import (available_model_modes,
                                         ollama_models, resolve_model_mode)
                installed = {m["name"] for m in ollama_models()}
                if not installed:
                    return tr("marwanai.engine.no_ollama")
                active = (resolve_model_mode(self._mode_label()) or {}
                          ).get("model")
                lines = []
                for m in available_model_modes():
                    mark = tr("marwanai.engine.active_mark") if m["model"] == active else ""
                    lines.append(
                        f"{'✓' if m['available'] else '✗'} "
                        f"{m['name']} — {m['model']}{mark}")
                return tr("marwanai.engine.modes_header") + "\n".join(lines)
            if cmd in {"/help", "/hulp", "/?"}:
                return tr("marwanai.engine.help_text")
        except Exception:
            return None
        return None

    # -- mode selection (parity with refresh_runtime/mode_changed) --------
    def _mode_label(self) -> str:
        try:
            from core.config import load_config
            ai = load_config().get("ai", {})
            return str(ai.get("last_mode") or "Balanced+ Mode")
        except Exception:
            return "Balanced+ Mode"

    def _resolve_mode(self, label: str | None = None):
        try:
            fn = self._dep("resolve_model_mode",
                           "core.ai_lab.resolve_model_mode")
            if fn is None:
                from core.ai_lab import resolve_model_mode as fn
            name = (label or self._mode_label()).split("·")[0].strip()
            return fn(name)
        except Exception:
            return None

    # -- retrieval context (port of attachments._retrieval_context) ------
    def _retrieval_context(self, message: str) -> str:
        try:
            import re as _re
            from ui.chat_display import (RETRIEVAL_MAX_CHARS,
                                         RETRIEVAL_STOPWORDS)
            words = {w for w in _re.findall(r"[a-zà-ÿ]{4,}",
                                            message.casefold())} \
                - RETRIEVAL_STOPWORDS
            if len(words) < 2:
                return ""
            hits = []
            try:
                from core.math_studio import load_question_bank
                from core.math_content import model as _mc
                for item in load_question_bank() or []:
                    if not isinstance(item, dict):
                        continue
                    hay = " ".join([_mc.block_prompt_text(item),
                                    _mc.block_answer_text(item),
                                    str(item.get("topic", "")),
                                    str(item.get("level", ""))]
                                   ).casefold()
                    score = len(words & set(_re.findall(
                        r"[a-zà-ÿ]{4,}", hay)))
                    if score >= 2:
                        topic = item.get("topic") or item.get("level") or ""
                        label = "Vragenbank" + (
                            f" · {topic}" if topic else "")
                        snippet = _mc.block_prompt_text(item)
                        answer = _mc.block_answer_text(item).strip()
                        if answer:
                            snippet += f" → {answer[:120]}"
                        hits.append((score, label, snippet[:220]))
            except Exception:
                pass
            try:
                from core.data_store import read_json
                for rec in read_json("library.json", []) or []:
                    if not isinstance(rec, dict):
                        continue
                    hay = " ".join(str(rec.get(k, "")) for k in
                                   ("name", "category", "notes")
                                   ).casefold()
                    score = len(words & set(_re.findall(
                        r"[a-zà-ÿ]{4,}", hay)))
                    if score >= 2:
                        hits.append((score,
                                     f"Lesmateriaal · {rec.get('name', '')}",
                                     str(rec.get("notes", ""))[:220]))
            except Exception:
                pass
            if not hits:
                return ""
            hits.sort(key=lambda h: -h[0])
            parts, used = [], 0
            for _score, label, snippet in hits[:3]:
                if not snippet.strip():
                    continue
                chunk = f"- [{label}] {snippet.strip()}"
                if used + len(chunk) > RETRIEVAL_MAX_CHARS:
                    break
                parts.append(chunk)
                used += len(chunk)
            if not parts:
                return ""
            return ("[Relevant uit je eigen materiaal]\n"
                    + "\n".join(parts) + "\n\n")
        except Exception:
            return ""

    # -- attachment context (port of attachments._build_attachment_context)
    def _build_attachment_context(self, paths) -> str:
        """Text context from attached files — identical composition to
        the Tk mixin (SUPPORTED_FILE_TYPES inlined as fenced blocks,
        vision-capable images travel in the payload instead)."""
        if not paths:
            return ""
        try:
            from ui.chat_display import (
                IMAGE_EXTENSIONS, MAX_TOTAL_ATTACHMENT_CHARS,
                SUPPORTED_FILE_TYPES, _read_text_file)
        except Exception:
            return ""
        parts = []
        total = 0
        for raw in paths:
            fp = Path(raw)
            ext = fp.suffix.lower()
            if ext in SUPPORTED_FILE_TYPES:
                content = _read_text_file(fp) or ""
                remaining = MAX_TOTAL_ATTACHMENT_CHARS - total
                if remaining <= 0:
                    parts.append(
                        f"[Bijlage overgeslagen (limiet bereikt): "
                        f"{fp.name}]")
                    continue
                if len(content) > remaining:
                    content = (content[:remaining]
                               + "\n…[afgekapt: bijlage-limiet bereikt]")
                total += len(content)
                parts.append(
                    f"[Bijlage: {fp.name}]\n```{ext.lstrip('.')}\n"
                    f"{content}\n```")
            elif ext in IMAGE_EXTENSIONS:
                from core.ai_vision import VISION_EXTENSIONS
                if ext in VISION_EXTENSIONS:
                    continue  # travels in the Ollama payload
                parts.append(
                    f"[Afbeelding bijgevoegd: {fp.name} — dit format "
                    "wordt niet door de vision-pipeline "
                    "ondersteund]")
            else:
                parts.append(
                    f"[Bijlage: {fp.name} — bestandstype niet "
                    "ondersteund voor verwerking]")
        return ("\n\n".join(parts) + "\n\n") if parts else ""

    # -- lesson workflow (headless port of lesson_flow.py) -----------------
    def _lesson_step(self, gen: _Gen, message: str) -> bool:
        """Returns True when the message was consumed by the G4.7
        workflow. Mirrors ``_lesson_workflow_step`` exactly."""
        from core import lesson_workflow as lw
        sid = gen.session_id
        wfs = self._lesson_wfs
        wf = wfs.get(sid)

        if lw.is_request(message):
            self._lesson_start_async(gen, message, sid, wfs)
            return True
        if wf is None:
            return False
        if lw.is_expired(wf):
            wfs.pop(sid, None)
            self._emit("stream.status", gen,
                       {"text": "lespreview verlopen"})
            self._local_reply(gen, sid, message,
                              tr("marwanai.engine.lesson_preview_expired"))
            self._emit_done(gen, local=True)
            return True

        action = lw.classify(message)
        if action == "other":
            return False
        if action == "cancel":
            if wf.status == "done":
                reply = tr("marwanai.engine.lesson_placed_cant_cancel")
            elif wf.status == "placing":
                reply = tr("marwanai.engine.lesson_placing_cant_cancel")
            else:
                wfs.pop(sid, None)
                reply = tr("marwanai.engine.lesson_cancelled")
            self._local_reply(gen, sid, message, reply)
            self._emit_done(gen, local=True)
            return True
        if action == "edit":
            ok, note = lw.apply_edit(wf, message)
            if ok:
                reply = (tr("marwanai.engine.lesson_edited") + note
                         + "\n\n" + lw.preview_message(wf))
            else:
                reply = note
            self._local_reply(gen, sid, message, reply)
            self._emit_done(gen, local=True)
            return True

        # confirm
        if wf.status == "done":
            self._local_reply(
                gen, sid, message,
                tr("marwanai.engine.lesson_already_placed", doc=(wf.placed or {}).get("document_id", "")))
            self._emit_done(gen, local=True)
            return True
        if wf.status == "placing":
            self._local_reply(
                gen, sid, message,
                tr("marwanai.engine.lesson_placing_busy"))
            self._emit_done(gen, local=True)
            return True
        if wf.status != "preview":
            self._local_reply(gen, sid, message,
                              tr("marwanai.engine.lesson_wf_inactive"))
            self._emit_done(gen, local=True)
            return True

        req = lw.to_tool_request(wf)
        executor = self._get_tool_executor()
        if executor is None:
            self._local_reply(
                gen, sid, message,
                tr("marwanai.engine.tool_layer_failed"))
            self._emit_done(gen, local=True)
            return True
        wf.status = "placing"
        self._local_reply(gen, sid, message,
                          tr("marwanai.engine.lesson_placing"))
        self._emit_done(gen, local=True)
        self._lesson_place_async(gen, wf, req, sid)
        return True

    def _lesson_context_text(self, session_id: str,
                             max_chars: int = 5000) -> str:
        from core.chat_sessions import get_session
        sess = get_session(session_id) or {}
        msgs = sess.get("messages", []) or []
        parts, total = [], 0
        for m in reversed(msgs[-8:]):
            role = m.get("role")
            if role not in ("user", "assistant"):
                continue
            text = str(m.get("content", "") or "").strip()
            if not text:
                continue
            who = "Gebruiker" if role == "user" else "MarwanAI"
            chunk = f"{who}: {text[:1200]}"
            parts.append(chunk)
            total += len(chunk)
            if total >= max_chars:
                break
        parts.reverse()
        return "\n\n".join(parts)[:max_chars]

    def _lesson_ai_fill(self, wf, session_id: str):
        """G8.y port: AI vult placeholder-secties; verified engine
        content blijft. Elke fout -> origineel wf onaangeroerd."""
        try:
            from core import lesson_ai_content as lac
            from core import lesson_content as lc
            from core import lesson_whiteboard as lwb
            from core import lesson_workflow as lw
            content = lac.ai_fill_content(
                wf.content,
                context_text=self._lesson_context_text(session_id),
                goal=str(getattr(wf.plan, "goal", "") or ""))
            if content is None:
                return wf
            spec = lwb.content_to_lesson_spec(content)
            if lw.validate_lesson_spec(spec):
                return wf
            wf.content = content
            wf.spec = spec
            wf.preview = lc.render_preview(content)
            return wf
        except Exception:
            return wf

    def _lesson_start_async(self, gen: _Gen, message: str, sid: str,
                            wfs: dict):
        """Async spec-extract + build (port of _lesson_ai_start/_done)."""
        from core import lesson_workflow as lw
        token = object()
        self._lesson_pending[sid] = token
        gen.lesson_token = token
        self._emit("stream.status", gen, {"text": "les buildup"})
        # "Even nadenken over de les…" — persisted like the Tk flow.
        self._local_reply(gen, sid, message, tr("marwanai.engine.thinking_lesson"))

        def _worker():
            wf = clarify = None
            try:
                from core import ai_spec_extract as ase
                canonical = ase.extract_lesson_request(message)
                try:
                    wf = lw.start(canonical or message)
                except lw.WorkflowClarify:
                    if canonical:
                        try:
                            wf = lw.start(message)
                        except lw.WorkflowClarify as c2:
                            clarify = str(c2)
                    else:
                        raise
                if wf is not None:
                    wf = self._lesson_ai_fill(wf, sid)
            except lw.WorkflowClarify as c:
                clarify = str(c)
            except Exception as e:  # noqa: BLE001
                clarify = tr("marwanai.engine.lesson_build_failed", err=type(e).__name__)
            # Only the newest pending request may publish.
            if self._lesson_pending.get(sid) is not token:
                return
            self._lesson_pending.pop(sid, None)
            if clarify is not None or wf is None:
                wfs.pop(sid, None)
                self._local_reply(gen, sid, None,
                                  clarify or tr("marwanai.engine.lesson_build_failed2"),
                                  echo_user=False)
            else:
                if len(wfs) >= 8:
                    for k in list(wfs):
                        if k != sid:
                            wfs.pop(k, None)
                            break
                wfs[sid] = wf
                self._local_reply(gen, sid, None,
                                  lw.preview_message(wf),
                                  echo_user=False)
            self._emit_done(gen, local=True)

        threading.Thread(target=_worker, daemon=True,
                         name="mwai-lesson-spec").start()

    def _lesson_place_async(self, gen: _Gen, wf, req, sid: str):
        """Port of _lesson_place_async: executor on daemon thread,
        confirmation via bridge waiter, result -> placement_message."""
        executor = self._get_tool_executor()
        if executor is None:
            return

        def _worker():
            res = err = None
            try:
                res = executor.execute(
                    req,
                    on_confirm=lambda t, r: self._confirm_tool(gen, t, r))
            except Exception as e:  # noqa: BLE001
                err = e
            from core import lesson_workflow as lw
            if err is not None:
                text = tr("marwanai.engine.lesson_place_failed", err=type(err).__name__)
            else:
                # ToolExecutor.execute() retourneert een ToolResult —
                # het handler-resultaat zit in .output (zelfde unwrap
                # als de Tk-variant _lesson_place_done).
                payload = self._tool_result_payload(res)
                text = lw.placement_message(payload)
                if payload.get("ok") and payload.get("document_id"):
                    wf.placed = payload
                    wf.place_done = True
                    wf.status = "done"
                elif wf.status == "placing":
                    wf.status = "preview"
            try:
                self._local_reply(gen, sid, None, text, echo_user=False)
                self._session_updated(sid)
            except Exception:
                pass

        threading.Thread(target=_worker, daemon=True,
                         name="mwai-lesson-place").start()

    def _get_tool_executor(self):
        if self._tool_executor is not None:
            return self._tool_executor
        try:
            from core.ai_tools.catalog import build_catalog
            from core.ai_tools.executor import ToolExecutor
            self._tool_executor = ToolExecutor(build_catalog({
                "app_registry": None}))
            return self._tool_executor
        except Exception:
            return None

    # -- worksheet workflow (R4d port of worksheet_flow.py) ---------------
    # Detection regexes, TTL and the _WorksheetFlow dataclass are
    # imported from the Tk mixin module — zero duplication; only the
    # UI-bound parts (window.after, _handle_local_response) are adapted.
    def _worksheet_step(self, gen: _Gen, message: str) -> bool:
        """Mirror of ``_worksheet_workflow_step``: True when consumed."""
        from apps.marwana_chat_parts.worksheet_flow import (
            _CONFIRM_RE, _CANCEL_RE, is_request as ws_is_request)
        sid = gen.session_id
        wfs = self._ws_wf_map
        wf = wfs.get(sid)

        if ws_is_request(message):
            self._worksheet_ai_start(gen, message, sid, wfs)
            return True
        if wf is None:
            return False
        if wf.expired():
            wfs.pop(sid, None)
            self._local_reply(
                gen, sid, message,
                tr("marwanai.engine.ws_preview_expired"))
            self._emit_done(gen, local=True)
            return True
        if _CANCEL_RE.search(message or ""):
            if wf.status == "opened":
                reply = tr("marwanai.engine.ws_opened_cant_cancel")
            else:
                wfs.pop(sid, None)
                reply = tr("marwanai.engine.ws_cancelled")
            self._local_reply(gen, sid, message, reply)
            self._emit_done(gen, local=True)
            return True
        if _CONFIRM_RE.search(message or ""):
            if wf.status == "opened":
                self._local_reply(
                    gen, sid, message,
                    tr("marwanai.engine.ws_already_opened"))
                self._emit_done(gen, local=True)
                return True
            try:
                opener = self._deps.get("mathstudio_open")
                if opener is not None:
                    # R4f subprocess mode: remote IPC to the Tk parent
                    opener(wf.build.document)
                else:
                    from apps.math_studio import open_math_studio
                    open_math_studio(self._app,
                                     document=wf.build.document)
            except Exception as e:
                self._local_reply(
                    gen, sid, message,
                    tr("marwanai.engine.ws_open_failed", err=type(e).__name__))
                self._emit_done(gen, local=True)
                return True
            wf.status = "opened"
            wfs.pop(sid, None)
            self._local_reply(
                gen, sid, message,
                tr("marwanai.engine.ws_opened", title=wf.build.title))
            self._emit_done(gen, local=True)
            return True
        return False

    def _worksheet_ai_start(self, gen: _Gen, message: str, sid: str,
                            wfs: dict):
        """Port of ``_worksheet_ai_start``: AI spec-extractie async,
        deterministische build als fallback — de workflow blijft
        altijd bruikbaar, ook offline."""
        import uuid as _uuid
        from apps.marwana_chat_parts.worksheet_flow import _WorksheetFlow
        token = object()
        self._ws_pending[sid] = token
        self._emit("stream.status", gen, {"text": "werkblad"})
        # persisted like the Tk flow (user + "nadenken" assistant)
        self._local_reply(gen, sid, message,
                          tr("marwanai.engine.thinking_ws"))

        def _worker():
            from core import ai_spec_extract as ase
            from core import math_document_gen as _mdg
            build = err = None
            try:
                spec = ase.extract_worksheet_spec(message)
                if spec:
                    build = _mdg.build_worksheet(
                        message,
                        topics=spec.get("topics"),
                        level=spec.get("level"),
                        amount=spec.get("amount"),
                        kind=spec.get("kind"),
                        title=spec.get("title"))
            except Exception:
                build = None
            if build is None:
                try:
                    build = _mdg.build_worksheet(message)
                except Exception as e:  # noqa: BLE001
                    err = e
            # Only the newest pending request may publish.
            if self._ws_pending.get(sid) is not token:
                return
            self._ws_pending.pop(sid, None)
            from core import math_document_gen as mdg
            if err is not None:
                if isinstance(err, mdg.WorksheetSpecError):
                    reply = str(err)
                else:
                    reply = tr("marwanai.engine.ws_build_failed", err=type(err).__name__)
                wfs.pop(sid, None)
                self._local_reply(gen, sid, None, reply,
                                  echo_user=False)
            elif build is None:
                wfs.pop(sid, None)
                self._local_reply(
                    gen, sid, None,
                    tr("marwanai.engine.ws_build_failed2"),
                    echo_user=False)
            else:
                if len(wfs) >= 8:
                    for k in list(wfs):
                        if k != sid:
                            wfs.pop(k, None)
                            break
                wf = _WorksheetFlow(
                    request_id="ws-" + _uuid.uuid4().hex[:12],
                    request_text=message, build=build)
                wfs[sid] = wf
                self._local_reply(gen, sid, None,
                                  mdg.preview_text(build),
                                  echo_user=False)
            self._emit_done(gen, local=True)

        threading.Thread(target=_worker, daemon=True,
                         name="mwai-ws-spec").start()

    # -- animation workflow (ANIMATION_01 port of worksheet_flow) -----
    # Detectie/build living in core.math_animation_gen; deze stap is
    # het UI-contract: preview -> 'ja' opent een Math-Studio-document
    # met een echt animation-block, 'preview' opent de geïsoleerde
    # MarwanaMathAnimation-preview, 'annuleer' breekt af. Bij elke
    # mislukking een eerlijke clarify — nooit code/plaatje-omwegen.
    _ANIM_PREVIEW_RE = re.compile(
        r"^\s*(preview|voorbeeld\s+tonen|toon\s+preview|"
        r"play\s+preview|afspelen)\b", re.IGNORECASE)
    # ANIMATION_08A: exacte bare preview-commando's — zónder open
    # animatie-flow deterministisch beatantwoorden i.p.v. provider.
    _BARE_PREVIEW_RE = re.compile(
        r"^\s*(preview|afspelen|play|toon\s+preview|"
        r"voorbeeld\s+tonen|play\s+preview)\s*[.!?]?\s*$",
        re.IGNORECASE)
    _ANIM_MODIFY_RE = re.compile(
        r"^\s*(pas\s+(?:het|de|deze|mijn)?\s*(?:animatie\s+)?"
        r"(?:het\s+)?(?:aan|aan\s+op)|"
        r"wijzig\w*|verander\w*|pas\s+aan\b|"
        r"adjust\w*|modify|change\s+the)", re.IGNORECASE)
    # ANIMATION_02: 'zet in een nieuwe les' / 'plaats op het
    # whiteboard' — de G4.7-lesflow (whiteboard.add_lesson).
    _ANIM_LESSON_RE = re.compile(
        r"\b(zet|plaats|neem|maak|voeg)\b[^.?!]{0,60}"
        r"\b(nieuwe\s+)?les\b|"
        r"\b(les|lesdocument)\s+(?:maak|voor|met\s+deze)\b|"
        r"\bop\s+het\s+whiteboard\b|\bnaar\s+de\s+les\b",
        re.IGNORECASE)
    # ANIMATION_24D: 'sla (deze|de|mijn) animatie op' — standalone
    # opslaan in de animatiebibliotheek, los van les/place-flow.
    _ANIM_SAVE_RE = re.compile(
        r"^\s*(?:sla|bewaar|save|store)\b[^.?!]{0,40}"
        r"\banimatie\b[^.?!]{0,20}\b(?:op|in\s+de\s+bibliotheek)"
        r"|^\s*(?:sla|bewaar|save)\s+(?:deze|de|mijn)\s+"
        r"animatie\s+op\b", re.IGNORECASE)
    # ANIMATION_08: 'voeg toe aan de bestaande/huidige les' →
    # plaatsing op het open whiteboard-document i.p.v. een nieuw doc.
    _ANIM_EXISTING_LESSON_RE = re.compile(
        r"\b(bestaande|huidige|dezelfde|lopende|open)\s+les\b|"
        r"\b(?:aan|in|op|naar)\s+de\s+(?:bestaande\s+|huidige\s+)?"
        r"les\b(?!\s+(?:maak|voor|met))",
        re.IGNORECASE)

    # -- ANIMATION_02: durable proposal-store helpers ---------------

    def _anim_persist(self, sid: str, wf: _AnimFlow):
        """Bewaart het openstaande voorstel zodat een herstart of
        sessiehervatting de flow niet verliest."""
        try:
            from core import animation_proposals as aprop
            from core import math_animation_gen as mag
            aprop.save(sid, {
                "build": mag.build_to_dict(wf.build),
                "history": [mag.build_to_dict(b)
                            for b in wf.history[-8:]],
                "request_text": wf.request_text,
                "created": time.time()})
        except Exception:
            pass

    def _anim_forget(self, sid: str):
        try:
            from core import animation_proposals as aprop
            aprop.delete(sid)
        except Exception:
            pass

    def _anim_restore(self, sid: str):
        """Hernemt een openstaande animatie-flow uit de store.
        Retourneert ``_AnimFlow`` of ``None`` (geen/expired entry —
        expired entries worden opgeruimd)."""
        try:
            import uuid as _uuid
            from core import animation_proposals as aprop
            from core import math_animation_gen as mag
            entry = aprop.get(sid)
            if not entry:
                return None
            if aprop.is_expired(entry):
                aprop.delete(sid)
                return None
            build = mag.build_from_dict(entry.get("build") or {})
            if build is None:
                aprop.delete(sid)
                return None
            age = max(0.0, time.time()
                      - float(entry.get("created") or time.time()))
            wf = _AnimFlow(
                request_id="anim-" + _uuid.uuid4().hex[:12],
                request_text=str(entry.get("request_text") or ""),
                build=build,
                created=time.monotonic() - min(age, 1700.0))
            # ANIMATION_03: undo-history meebehouden in dezelfde
            # proposal-store (geen tweede history-systeem).
            for hdata in (entry.get("history") or [])[-8:]:
                hb = mag.build_from_dict(hdata)
                if hb is not None:
                    wf.history.append(hb)
            return wf
        except Exception:
            return None

    def _animation_flow_command(self, message: str) -> bool:
        """True als het bericht een animatie-flow-commando kán zijn —
        usado om de durable store te raadplegen."""
        from apps.marwana_chat_parts.worksheet_flow import (
            _CONFIRM_RE, _CANCEL_RE)
        from core import math_animation_gen as mag
        low = message or ""
        return bool(
            _CONFIRM_RE.search(low) or _CANCEL_RE.search(low)
            or self._ANIM_PREVIEW_RE.match(low)
            or self._ANIM_LESSON_RE.search(low)
            or self._ANIM_MODIFY_RE.match(low)
            or mag.is_animation_edit_candidate(low)
            or mag.is_undo_request(low))

    def _animation_step(self, gen: _Gen, message: str) -> bool:
        """True wanneer het bericht door de animatie-flow is
        geconsumeerd — spiegel van ``_worksheet_step`` plus
        ANIMATION_02: durable-herstel, conversational patching en
        de G4.7-lesplaatsing."""
        from apps.marwana_chat_parts.worksheet_flow import (
            _CONFIRM_RE, _CANCEL_RE)
        from core import math_animation_gen as mag
        sid = gen.session_id
        wfs = self._anim_wf_map
        wf = wfs.get(sid)
        low = message or ""

        # ANIMATION_02: bij een open flow (= of hersteld) worden
        # commando's afgewogen vóór het detecteren van een NIEUW
        # animatieverzoek — "vertraag de animatie" mag nooit een
        # nieuwe buildup triggeren.
        if wf is None and self._animation_flow_command(low):
            wf = self._anim_restore(sid)
            if wf is not None:
                wfs[sid] = wf

        # ANIMATION_08A: een los 'preview'-commando zonder open
        # animatie-flow mag nooit bij de provider belanden —
        # dat leverde los technische tekst ('svg', JSON) op.
        if wf is None and self._BARE_PREVIEW_RE.match(low):
            self._local_reply(
                gen, sid, message,
                tr("marwanai.engine.anim_no_proposal"))
            self._emit_done(gen, local=True)
            return True

        if wf is not None:
            if wf.expired():
                wfs.pop(sid, None)
                wf.dispose_preview()
                self._anim_forget(sid)
                self._local_reply(
                    gen, sid, message,
                    tr("marwanai.engine.anim_preview_expired"))
                self._emit_done(gen, local=True)
                return True
            #/fris genereren-verzoek wint van flow-commando's
            fresh = (mag.is_animation_request(low)
                     and not mag.references_existing_animation(low)
                     and not mag.is_animation_edit_candidate(low)
                     and not mag.is_undo_request(low))
            if fresh:
                self._animation_ai_start(gen, message, sid, wfs)
                return True
            if _CANCEL_RE.search(low):
                if wf.status in ("opened", "done"):
                    reply = tr("marwanai.engine.anim_opened_cant_cancel")
                elif wf.status == "placing":
                    reply = tr(
                        "marwanai.engine.anim_placing_cant_cancel")
                else:
                    wfs.pop(sid, None)
                    wf.dispose_preview()
                    self._anim_forget(sid)
                    reply = tr("marwanai.engine.anim_cancelled")
                self._local_reply(gen, sid, message, reply)
                self._emit_done(gen, local=True)
                return True
            # undo — herstelt de vorige spec-versie (conversational edit)
            if mag.is_undo_request(low):
                if wf.history:
                    prev = wf.history.pop()
                    wf.build = prev
                    self._anim_persist(sid, wf)
                    self._animation_sync_preview(wf)
                    reply = (tr("marwanai.engine.anim_undone")
                             + "\n\n" + mag.preview_text(wf.build))
                else:
                    reply = tr("marwanai.engine.anim_undo_empty")
                self._local_reply(gen, sid, message, reply)
                self._emit_done(gen, local=True)
                return True
            # ANIMATION_24D: standalone opslaan in de bibliotheek
            if self._ANIM_SAVE_RE.search(low):
                self._animation_save(gen, wf, sid, message)
                return True
            # G4.7: 'zet in een nieuwe les' → whiteboard.add_lesson
            if self._ANIM_LESSON_RE.search(low):
                self._animation_place_lesson(gen, wf, sid, message)
                return True
            # conversational spec-patch (ANIMATION_02) —candidate
            # vóór de bredere modify-regex, anders wint 'verander…'
            # altijd van de patcher.
            if mag.is_animation_edit_candidate(low) \
                    and not self._ANIM_PREVIEW_RE.match(low):
                self._animation_edit(gen, wf, sid, message)
                return True
            if self._ANIM_MODIFY_RE.match(low):
                # 'pas het aan' zonder concrete instructie — de
                # patcher krijgt één kans; faalt die, dan de
                # eerlijke hint.
                try:
                    self._animation_edit(gen, wf, sid, message,
                                         force=True)
                except mag.AnimationSpecError:
                    self._local_reply(
                        gen, sid, message,
                        tr("marwanai.engine.anim_modify_hint"))
                    self._emit_done(gen, local=True)
                return True
            if self._ANIM_PREVIEW_RE.match(low):
                if wf.status in ("opened", "done"):
                    self._local_reply(
                        gen, sid, message,
                        tr("marwanai.engine.anim_opened_cant_cancel"))
                else:
                    self._animation_open_preview(gen, wf, sid, message)
                self._emit_done(gen, local=True)
                return True
            if _CONFIRM_RE.search(low):
                if wf.status in ("opened", "done"):
                    self._local_reply(
                        gen, sid, message,
                        tr("marwanai.engine.anim_opened_cant_cancel"))
                    self._emit_done(gen, local=True)
                    return True
                if wf.status == "placing":
                    self._local_reply(
                        gen, sid, message,
                        tr("marwanai.engine.anim_placing_busy"))
                    self._emit_done(gen, local=True)
                    return True
                try:
                    opener = self._deps.get("mathstudio_open")
                    if opener is not None:
                        opener(wf.build.document)
                    else:
                        from apps.math_studio import open_math_studio
                        open_math_studio(self._app,
                                         document=wf.build.document)
                except Exception as e:
                    self._local_reply(
                        gen, sid, message,
                        tr("marwanai.engine.anim_open_failed",
                           err=type(e).__name__))
                    self._emit_done(gen, local=True)
                    return True
                wf.status = "opened"
                wf.dispose_preview()
                wfs.pop(sid, None)
                self._anim_forget(sid)
                self._local_reply(
                    gen, sid, message,
                    tr("marwanai.engine.anim_opened",
                       title=wf.build.title))
                self._emit_done(gen, local=True)
                return True
            # open voorstel maar ongerelate chat -> doorlaten naar de
            # gewone pipeline; het voorstel blijft bewaard.
            return False

        # geen open flow — detecteer een verse animatie-aanvraag
        if mag.is_animation_request(message):
            self._animation_ai_start(gen, message, sid, wfs)
            return True
        return False

    # -- ANIMATION_24D: standalone bibliotheek ---------------------

    def _animation_save(self, gen: _Gen, wf: _AnimFlow, sid: str,
                        message: str):
        """Sla de huidige animatie-spec standalone op in de
        animatiebibliotheek. De flow blijft-open: de docente kan
        daarna nog steeds previewen, placeren of annuleren."""
        try:
            from core import animation_library as alib
            entry = alib.save(
                wf.build.spec,
                name=getattr(wf.build, "title", "") or "Animatie",
                topic=getattr(wf.build, "topic", "") or "")
        except Exception as e:  # noqa: BLE001
            self._local_reply(
                gen, sid, message,
                tr("marwanai.engine.anim_build_failed",
                   err=type(e).__name__))
            self._emit_done(gen, local=True)
            return
        self._local_reply(
            gen, sid, message,
            tr("marwanai.engine.anim_saved", name=entry["name"]))
        self._emit_done(gen, local=True)

    # -- ANIMATION_02: edit / undo / lesson-place --------------------

    def _animation_edit(self, gen: _Gen, wf: _AnimFlow, sid: str,
                        message: str, force: bool = False):
        """Patch de spec via ``patch_animation_spec``; bij succes een
        nieuwe build + persistente proposal + diff-notitie."""
        from core import math_animation_gen as mag
        try:
            new_spec, note = mag.patch_animation_spec(
                wf.build.spec, message)
            wf.history.append(wf.build)
            if len(wf.history) > 8:
                wf.history = wf.history[-8:]
            wf.build = mag.rebuild_document(wf.build, new_spec)
        except mag.AnimationSpecError as e:
            if force:
                raise
            self._local_reply(gen, sid, message, str(e))
            self._emit_done(gen, local=True)
            return
        except Exception as e:  # noqa: BLE001
            self._local_reply(
                gen, sid, message,
                tr("marwanai.engine.anim_build_failed",
                   err=type(e).__name__))
            self._emit_done(gen, local=True)
            return
        self._anim_persist(sid, wf)
        self._animation_sync_preview(wf)
        reply = (tr("marwanai.engine.anim_edited", note=note)
                 + "\n\n" + mag.preview_text(wf.build))
        self._local_reply(gen, sid, message, reply)
        self._emit_done(gen, local=True)

    @staticmethod
    def _animation_sync_preview(wf: "_AnimFlow") -> None:
        """ANIMATION_05: push een gepatchte spec naar een open
        preview — sliders/parameters lopen dan direct mee. Fail-
        silent: een gesloten of dode preview blokkeert de chat
        nooit."""
        client = getattr(wf, "preview_client", None)
        if client is None or client.host is None \
                or client.host.server is None:
            return
        try:
            client.update_animation(wf.build.spec)
        except Exception:  # noqa: BLE001
            pass

    def _whiteboard_current_document_id(self):
        """ANIMATION_08: document_id van de open whiteboard-les via de
        read-only state-tool; None bij onbereikbare/onbekende state."""
        hook = self._deps.get("whiteboard_state")
        if hook is not None:
            try:
                res = hook()
            except Exception:  # noqa: BLE001
                res = None
            st = (res or {}).get("state") or res or {}
            did = st.get("document_id") if isinstance(st, dict) else None
            return did if isinstance(did, str) and did else None
        try:
            from core.ai_tools import catalog as _cat
            res = _cat._h_whiteboard_get_state()
            st = (res or {}).get("state") or {}
            did = st.get("document_id")
            return did if isinstance(did, str) and did else None
        except Exception:  # noqa: BLE001
            return None

    def _animation_place_lesson(self, gen: _Gen, wf: _AnimFlow,
                                sid: str, message: str):
        """'zet in een nieuwe les' → whiteboard.add_lesson via de
        bestaande G4.6-executor (zelfde confirm/audit-pad als
        G4.7). Async — plaatsing is nooit stil."""
        from core import math_animation_gen as mag
        if wf.status in ("opened", "done"):
            self._local_reply(
                gen, sid, message,
                tr("marwanai.engine.anim_opened_cant_cancel"))
            self._emit_done(gen, local=True)
            return
        if wf.status == "placing":
            self._local_reply(
                gen, sid, message,
                tr("marwanai.engine.anim_placing_busy"))
            self._emit_done(gen, local=True)
            return
        # ANIMATION_08: 'aan de bestaande les' → target = open
        # whiteboard-document; zonder open document eerlijk melden.
        target_doc = None
        if message and self._ANIM_EXISTING_LESSON_RE.search(message):
            target_doc = self._whiteboard_current_document_id()
            if not target_doc:
                self._local_reply(
                    gen, sid, message,
                    tr("marwanai.engine.anim_no_open_lesson"))
                self._emit_done(gen, local=True)
                return
        try:
            req_args = mag.lesson_placement_request(
                wf.build, target_document_id=target_doc)
        except mag.AnimationSpecError as e:
            self._local_reply(gen, sid, message, str(e))
            self._emit_done(gen, local=True)
            return
        # test-hook eerst: deps["anim_lesson_place"] krijgt de
        # gevalideerde lesson-spec (provider-/host-vrij testen).
        hook = self._deps.get("anim_lesson_place")
        if hook is not None:
            try:
                res = hook(req_args["arguments"]["lesson_spec"])
            except Exception as e:
                res = {"ok": False, "error": type(e).__name__}
            self._animation_lesson_done(gen, wf, sid, message, res)
            self._emit_done(gen, local=True)
            return
        executor = self._get_tool_executor()
        if executor is None:
            self._local_reply(
                gen, sid, message,
                tr("marwanai.engine.tool_layer_failed"))
            self._emit_done(gen, local=True)
            return
        from core.ai_tools.registry import ToolRequest
        req = ToolRequest(
            tool_id=req_args["tool_id"],
            arguments=req_args["arguments"],
            request_id=req_args["request_id"])
        wf.status = "placing"
        self._local_reply(gen, sid, message,
                          tr("marwanai.engine.lesson_placing"))
        self._emit_done(gen, local=True)

        def _worker():
            res = err = None
            try:
                res = executor.execute(
                    req,
                    on_confirm=lambda t, r: self._confirm_tool(
                        gen, t, r))
            except Exception as e:  # noqa: BLE001
                err = e
            if err is not None:
                res = {"ok": False, "error": type(err).__name__}
            self._animation_lesson_done(gen, wf, sid, None, res)

        threading.Thread(target=_worker, daemon=True,
                         name="mwai-anim-lesson").start()

    def _animation_lesson_done(self, gen: _Gen, wf: _AnimFlow,
                               sid: str, message: str, res):
        """Plaatsingsresultaat → chatfeedback; alleen succes claimen
        bij ok + document_id (spiegel van lesson_workflow)."""
        from core import lesson_workflow as lw
        try:
            res = self._tool_result_payload(res)
            text = lw.placement_message(res)
            if res.get("ok") and res.get("document_id"):
                wf.lesson_placed = res
                wf.status = "done"
                self._anim_wf_map.pop(sid, None)
                self._anim_forget(sid)
                wf.dispose_preview()
            elif wf.status == "placing":
                wf.status = "preview"
            self._local_reply(gen, sid, message, text,
                              echo_user=message is not None)
            self._session_updated(sid)
        except Exception:
            pass

    def _animation_ai_start(self, gen: _Gen, message: str, sid: str,
                            wfs: dict):
        """Async spec-build + preview — zelfde patroon als
        ``_worksheet_ai_start`` (token-publish, latest-wins)."""
        import uuid as _uuid
        token = object()
        self._anim_pending[sid] = token
        self._emit("stream.status", gen, {"text": "animatie"})
        self._local_reply(gen, sid, message,
                          tr("marwanai.engine.thinking_anim"))

        def _worker():
            from core import math_animation_gen as mag
            build = err = clarify = None
            try:
                # test-hook: deps["animation_build"] mag een eigen
                # builder injecteren (mock-ai Without provider)
                custom = self._deps.get("animation_build")
                if custom is not None:
                    build = custom(message)
                else:
                    build = mag.build_animation(message)
            except mag.AnimationSpecError as e:
                clarify = str(e)
            except Exception as e:  # noqa: BLE001
                err = e
            if self._anim_pending.get(sid) is not token:
                return
            self._anim_pending.pop(sid, None)
            if clarify is not None or err is not None or build is None:
                wfs.pop(sid, None)
                self._anim_forget(sid)
                if clarify is not None:
                    reply = clarify
                elif err is not None:
                    reply = tr("marwanai.engine.anim_build_failed",
                               err=type(err).__name__)
                else:
                    reply = tr("marwanai.engine.anim_build_failed2")
                self._local_reply(gen, sid, None, reply,
                                  echo_user=False)
            else:
                if len(wfs) >= 8:
                    for k in list(wfs):
                        if k != sid:
                            evicted = wfs.pop(k)
                            if evicted is not None:
                                evicted.dispose_preview()
                            break
                old = wfs.get(sid)
                if old is not None:
                    old.dispose_preview()
                wf = _AnimFlow(
                    request_id="anim-" + _uuid.uuid4().hex[:12],
                    request_text=message, build=build)
                wfs[sid] = wf
                self._anim_persist(sid, wf)
                self._local_reply(gen, sid, None,
                                  mag.preview_text(build),
                                  echo_user=False)
            self._emit_done(gen, local=True)

        threading.Thread(target=_worker, daemon=True,
                         name="mwai-anim-spec").start()

    def _animation_open_preview(self, gen: _Gen, wf: _AnimFlow,
                                sid: str, message: str):
        """Isolated MarwanaMathAnimation-preview (token-auth loopback,
        niet-persistent) — het echte native preview-oppervlak."""
        try:
            if wf.preview_client is None:
                from core.math_animation_preview_client import (
                    MathAnimationPreviewClient)
                wf.preview_client = MathAnimationPreviewClient()
            client = wf.preview_client
            client.start_preview(open_window=True)
            client.initialize_animation(wf.build.spec)
            self._local_reply(
                gen, sid, message,
                tr("marwanai.engine.anim_preview_opened"))
        except Exception as e:
            self._local_reply(
                gen, sid, message,
                tr("marwanai.engine.anim_preview_failed",
                   err=type(e).__name__))

    # -- memory: autotitle + compaction (port of memory.py) ---------------
    def _maybe_autotitle(self, session_id: str, first_user_message: str):
        try:
            from core.chat_sessions import get_session, save_session
            sess = get_session(session_id)
            if sess is None:
                return
            title = (sess.get("title") or "").strip()
            if title and title != tr("marwanai.engine.new_chat"):
                return
            user_msgs = [m for m in sess.get("messages", [])
                         if m.get("role") == "user"]
            if len(user_msgs) != 1:
                return
            snippet = " ".join(first_user_message.split())[:60] \
                .rstrip(" ,.;:")
            if not snippet:
                return
            if len(snippet) >= 60:
                snippet = snippet.rsplit(" ", 1)[0].rstrip(" ,.;:") \
                    + "…"
            sess["title"] = snippet[:1].upper() + snippet[1:]
            save_session(sess)
            self._session_updated(session_id)
            mode_label = self._mode_label()
            threading.Thread(target=self._generate_model_title,
                             args=(session_id, sess["title"],
                                   mode_label),
                             daemon=True).start()
        except Exception:
            pass

    def _wait_for_idle(self, timeout: float = 180.0):
        # Poll WITHOUT holding the lock — holding it while sleeping
        # deadlocked _finish_cleanup (which needs the same lock) for
        # the full timeout whenever a title/compaction worker won the
        # race, leaving the engine busy for up to 180 s.
        deadline = time.time() + timeout
        while time.time() < deadline:
            with self._lock:
                busy = bool(self._active)
            if not busy:
                return
            time.sleep(1.5)

    def _generate_model_title(self, session_id: str,
                              heuristic_title: str, mode_label: str):
        try:
            self._wait_for_idle()
            mode = self._resolve_mode(mode_label)
            if not mode or not mode.get("available"):
                return
            from core.chat_sessions import get_session, save_session
            sess = get_session(session_id)
            if not sess:
                return
            excerpt = "\n".join(
                f"{m.get('role')}: {m.get('content', '')[:400]}"
                for m in sess.get("messages", [])[:4])
            if not excerpt.strip():
                return
            chat_fn = self._dep("ollama_chat",
                                "core.ai_lab.ollama_chat")
            if chat_fn is None:
                from core.ai_lab import ollama_chat as chat_fn
            raw = chat_fn(mode["model"], [],
                              "Geef een korte titel (maximaal 5 woorden, "
                              "Nederlands, geen aanhalingstekens, geen "
                              "punt aan het eind) voor dit gesprek:\n"
                              + excerpt, check_intent=False)
            title = " ".join(str(raw).split()).strip("\"'“”‘’ .")
            if not title or len(title) > 60:
                return
            sess = get_session(session_id)
            if sess and sess.get("title") == heuristic_title:
                sess["title"] = title[:1].upper() + title[1:]
                save_session(sess)
                self._session_updated(session_id)
        except Exception:
            pass

    def _maybe_compact(self, session_id: str):
        try:
            from core.chat_sessions import get_session
            from ui.chat_display import (COMPACT_KEEP_RECENT,
                                         COMPACT_MAX_SOURCE_CHARS,
                                         COMPACT_MIN_UNCOVERED)
            sess = get_session(session_id)
            if sess is None:
                return
            msgs = sess.get("messages", [])
            covered = int(sess.get("digest_covered", 1) or 1)
            middle_end = len(msgs) - COMPACT_KEEP_RECENT
            if middle_end - covered < COMPACT_MIN_UNCOVERED:
                return
            mode = self._resolve_mode()
            if not mode or not mode.get("available"):
                return
            middle = msgs[covered:middle_end]
            middle_text = "\n\n".join(
                f"{m.get('role')}: {m.get('content', '')[:1200]}"
                for m in middle)[:COMPACT_MAX_SOURCE_CHARS]
            threading.Thread(
                target=self._compact_worker,
                args=(session_id, mode["model"], covered, middle_end,
                      sess.get("digest") or "", middle_text),
                daemon=True).start()
        except Exception:
            pass

    def _compact_worker(self, session_id, model, covered, middle_end,
                        prior_digest, middle_text):
        try:
            self._wait_for_idle()
            from core.chat_sessions import get_session, save_session
            chat_fn = self._dep("ollama_chat",
                                "core.ai_lab.ollama_chat")
            if chat_fn is None:
                from core.ai_lab import ollama_chat as chat_fn
            remember_fact = self._dep(
                "remember_fact", "core.ai_lab.remember_fact")
            if remember_fact is None:
                from core.ai_lab import remember_fact
            prompt = (
                "Vat dit deel van een gesprek samen in maximaal 120 "
                "woorden (Nederlands). Behoud feiten, namen, getallen, "
                "bestands- en code-beslissingen en open vragen. Wees "
                "bondig.\n\n"
                "Als de gebruiker in dit deel iets blijvends over "
                "zichzelf of voorkeuren deelt (studie, doelen, "
                "technische voorkeuren), zet die feiten onder een "
                "aparte regel 'FEITEN:' als streepjeslijst (max 5, elk "
                "max 15 woorden). Als er geen blijvende feiten zijn, "
                "zet 'GEEN' op die regel.\n\n")
            if prior_digest:
                prompt += f"Eerdere samenvatting:\n{prior_digest}\n\n"
            prompt += f"Gesprek:\n{middle_text}"
            raw_digest = chat_fn(model, [], prompt,
                                 check_intent=False)
            digest_part, sep, facts_part = raw_digest.partition("FEITEN:")
            digest = " ".join(digest_part.split())[:1500]
            if not digest:
                return
            if sep:
                for line in facts_part.splitlines():
                    fact = line.strip().lstrip("-*•").strip()
                    if fact and fact.upper() != "GEEN":
                        try:
                            remember_fact(fact[:200])
                        except Exception:
                            pass
            sess = get_session(session_id)
            if not sess:
                return
            if int(sess.get("digest_covered", 1) or 1) != covered:
                return
            sess["digest"] = digest
            sess["digest_covered"] = middle_end
            save_session(sess)
            self._session_updated(session_id)
        except Exception:
            pass

    # -- main worker --------------------------------------------------------
    def _run(self, gen: _Gen):
        sid = gen.session_id
        try:
            self._emit("stream.start", gen, {
                "user_text": gen.user_message,
                "attachments": list(gen.attachment_names)})
            message = gen.user_message

            # 1. slash commands — local, before everything (Tk order).
            if message.startswith("/"):
                reply = self._slash_reply(message)
                if reply is not None:
                    self._local_reply(gen, sid, message, reply)
                    self._emit_done(gen, local=True,
                                    diagnostics={
                                        "backend":
                                        tr("marwanai.engine.backend_local")})
                    return

            # 1b. ANIMATION_01 native animation workflow — vóór de
            #     les-workflow zodat "les met animatie" de animatie
            #     meeneemt (de les-content kent geen animation-item;
            #     dat wordt niet geveinsd). Les-ontwerpen zónder
            #     animatie-inbedding worden hier niet onderschept.
            try:
                if self._animation_step(gen, message):
                    return
            except Exception:
                pass

            # 2. G4.7 lesson workflow (deterministic, provider-independent).
            try:
                if self._lesson_step(gen, message):
                    return
            except Exception:
                pass

            # 3. B6-MS5 worksheet workflow (R4d port — same slot as Tk).
            try:
                if self._worksheet_step(gen, message):
                    return
            except Exception:
                pass

            # 4. session snapshot: clean + model history (Tk order).
            from core.chat_sessions import get_session
            sess = get_session(sid) or {}
            msgs = sess.get("messages", [])
            clean_history = [{"role": m["role"], "content": m["content"]}
                             for m in msgs
                             if m.get("role") in ("user", "assistant")
                             and isinstance(m.get("content"), str)]

            # 5. model history (digest-aware, parity with send()).
            covered = int(sess.get("digest_covered", 1) or 1)
            model_msgs = list(msgs[:1])
            if sess.get("digest"):
                model_msgs.append({
                    "role": "assistant",
                    "content": "[Samenvatting van het eerdere deel van "
                               "dit gesprek]\n" + sess["digest"]})
            model_msgs += msgs[covered:]
            history = [{
                "role": m["role"],
                "content": m.get("model_message") or m["content"]
            } for m in model_msgs
                if m.get("role") in ("user", "assistant")
                and isinstance(m.get("content"), str)]

            # 6. context prefix: attachment context + retrieval
            #    (R4d — identical composition to send()).
            attachment_context = self._build_attachment_context(
                gen.attachment_paths)
            retrieval = self._retrieval_context(message)
            context_prefix = attachment_context + retrieval
            full_message = gen.model_message_override or (
                context_prefix + message if context_prefix else message)
            from ui.chat_display import (_last_assistant_exists,
                                         _looks_like_correction)
            if not gen.model_message_override \
                    and _last_assistant_exists(msgs) \
                    and _looks_like_correction(message):
                full_message += (
                    "\n\n[Systeemnotitie: de gebruiker corrigeert of "
                    "betwijfelt je vorige antwoord. Controleer je "
                    "redenering of berekening zorgvuldig opnieuw "
                    "voordat je antwoordt.]")
            gen.record_model_message = full_message \
                if (context_prefix or gen.model_message_override) \
                else None

            # 7. mode label — regenerate may pin a different mode.
            mode_label = (gen.mode_override or self._mode_label())

            # 8. G4.2 intel + G4.5 math plan (advisory).
            try:
                from core import intelligent_routing as _intel
                gen.intel = _intel.analyze_request(
                    message, attachments=list(gen.attachment_names),
                    conversation=clean_history[-12:])
                from core.math_intelligence import plan_for_message
                gen.math_plan = plan_for_message(message, gen.intel)
            except Exception:
                gen.intel = gen.math_plan = None
            _viz = getattr(gen.math_plan, "visualization", None) \
                if gen.math_plan else None
            if _viz is not None:
                full_message += (
                    "\n\n[Systeemnotitie: voor deze vraag is een "
                    "geverifieerde visualisatie gegenereerd "
                    f"({getattr(_viz, 'visualization_type', 'grafiek')}: "
                    f"{getattr(_viz, 'title', '')}). Verwijs er kort "
                    "ernaar in je antwoord; beschrijf de grafiek niet "
                    "alsof hij er niet is.]")
                if re.search(r"whiteboard|bord", message, re.I):
                    try:
                        from core.math_visualizer import \
                            to_whiteboard_items
                        from apps.whiteboard import open_whiteboard
                        open_whiteboard(None,
                                        objects=to_whiteboard_items(_viz))
                    except Exception:
                        pass

            # 7. G4.6 tools — same executor/confirm path as Tk.
            gen.tool_results = []
            try:
                from core.ai_tools.chat_bridge import (
                    execute_plan, select_tools, summarize_results)
                executor = self._get_tool_executor()
                if executor is not None:
                    _plan = select_tools(message, executor)
                    if _plan.requests:
                        gen.tool_results = execute_plan(
                            _plan, executor,
                            on_confirm=lambda t, r: self._confirm_tool(
                                gen, t, r))
                        _note = summarize_results(gen.tool_results)
                        if _note:
                            full_message += ("\n\n[Systeemnotitie: "
                                             + _note + "]")
            except Exception:
                gen.tool_results = []

            # 10. vision path (R4d port of send()): image attachments are
            #     validated/prepared locally, routed through
            #     ai_model_router, and may select a cloud-vision plan —
            #     all existing consent/budget gates still apply.
            from core.ai_vision import VISION_EXTENSIONS, prepare_images
            image_paths = [fp for fp in gen.attachment_paths
                           if Path(fp).suffix.lower()
                           in VISION_EXTENSIONS]
            prepared_images = []
            mode = None
            vision_routed = False
            if image_paths:
                try:
                    prepared_images, image_errors = prepare_images(
                        [Path(p) for p in image_paths])
                except Exception as exc:  # noqa: BLE001
                    prepared_images, image_errors = [], [str(exc)]
                for err in image_errors:
                    self._emit("stream.status", gen,
                               {"text": str(err)[:200]})
                if not prepared_images:
                    self._emit("stream.error", gen, {
                        "code": "ATTACHMENT",
                        "message": (str(image_errors[0])
                                    if image_errors else
                                    tr("marwanai.engine.image_failed"))[:300],
                        "retryable": True})
                    self._finish_cleanup(gen)
                    return
                from core import ai_model_router
                try:
                    decision = ai_model_router.route(
                        message, prepared_images,
                        mode_label=mode_label,
                        config=self._load_config())
                except Exception:
                    decision = None
                if decision is not None and getattr(
                        decision, "error", None):
                    # G3.6: no local vision model — cloud vision may
                    # still serve, through the provider path only.
                    try:
                        from core.ai_providers import chat_bridge as _vb
                        cloud_ok = _vb.vision_cloud_possible(
                            self._load_config())
                    except Exception:
                        cloud_ok = False
                    if not cloud_ok:
                        self._emit("stream.error", gen, {
                            "code": "PROVIDER_OFFLINE",
                            "message": str(decision.error)[:300],
                            "retryable": True})
                        self._finish_cleanup(gen)
                        return
                    mode = None
                elif decision is not None:
                    vision_routed = True
                    if getattr(decision, "warning", None):
                        self._emit("stream.status", gen, {
                            "text": str(decision.warning)[:200]})
                    mode = self._resolve_mode(
                        getattr(decision, "mode_name", ""))
                    if mode is None or not mode.get("available"):
                        mode = {"model": getattr(
                                    decision, "model", ""),
                                "available": True,
                                "mode": getattr(
                                    decision, "mode_name", "")}
                # G2.5: uncertainty-aware math-vision instruction —
                # persisted as model_message so regenerates keep it.
                try:
                    from core import ai_math_vision
                    full_message = ai_math_vision \
                        .apply_vision_instruction(full_message)
                    gen.record_model_message = full_message
                except Exception:
                    pass
            gen.prepared_images = prepared_images

            # 11. social intent — local response, works offline.
            #     Image requests are always substantive (Tk parity).
            from core.intent_recognizer import classify_social_intent
            social = None if image_paths \
                else classify_social_intent(message, clean_history)
            if social is not None:
                self._local_reply(gen, sid, message, social.response)
                self._emit_done(gen, local=True, diagnostics={
                    "backend": tr("marwanai.engine.backend_local"),
                    "intent": getattr(social.intent, "value", "")})
                return

            # 12. G3.5 provider routing — identical gates to send(),
            #     images forwarded for vision-capable plans.
            provider_plan = None
            provider_active = False
            try:
                from core.ai_providers import chat_bridge as _b
                plan_fn = self._dep(
                    "plan_for_chat",
                    "core.ai_providers.chat_bridge.plan_for_chat")
                provider_plan, _consent = plan_fn(
                    message, images=prepared_images or None,
                    prefer_cloud=self.prefer_cloud,
                    ask_consent=lambda: self._ask_cloud_consent(
                        gen, has_images=bool(prepared_images)),
                    config=self._load_config())
                provider_active = bool(
                    provider_plan is not None and provider_plan.primary
                    and _b.plan_involves_cloud(provider_plan))
            except Exception:
                provider_plan = None
                provider_active = False

            if provider_plan is not None \
                    and provider_plan.primary is None:
                from core.ai_providers import chat_bridge as _b
                self._emit("stream.error", gen, {
                    "code": "PROVIDER_ROUTE",
                    "message": _b.route_error_text(provider_plan),
                    "retryable": False})
                self._finish_cleanup(gen)
                return

            if not vision_routed and mode is None:
                mode = self._resolve_mode(mode_label)
            if not provider_active \
                    and (not mode or not mode.get("available")):
                self._emit("stream.error", gen, {
                    "code": "PROVIDER_OFFLINE",
                    "message": tr("marwanai.engine.no_active_model"),
                    "retryable": True})
                self._finish_cleanup(gen)
                return

            # 13. stream — vision requests get the longer timeout.
            timeout = 900 if prepared_images else 180
            if provider_active:
                self._stream_provider(gen, provider_plan, history,
                                      full_message, mode,
                                      prepared_images, timeout)
            else:
                self._stream_local(gen, mode, history, full_message,
                                   prepared_images, timeout)
        except Exception as exc:  # noqa: BLE001
            self._emit("stream.error", gen, {
                "code": "INTERNAL",
                "message": f"{type(exc).__name__}: {exc}"[:300],
                "retryable": True})
            self._finish_cleanup(gen)
        finally:
            # Safety net: every path must terminate the request.
            if gen.request_id in self._active:
                self._finish_cleanup(gen)

    def _load_config(self):
        try:
            from core.config import load_config
            return load_config()
        except Exception:
            return {}

    def _emit_done(self, gen: _Gen, *, local: bool = False,
                   diagnostics: dict | None = None):
        payload = {"local": bool(local)}
        if diagnostics:
            payload["diagnostics"] = _safe_jsonable(diagnostics)
        self._emit("stream.done", gen, payload)

    def _finish_cleanup(self, gen: _Gen):
        # Regenerate failure safety: the popped exchange is restored
        # verbatim when nothing new was persisted for this request —
        # a failed/cancelled regen never loses the original answer.
        if gen.regen_tail and not gen.persisted:
            try:
                from core.chat_sessions import get_session, save_session
                sess = get_session(gen.session_id)
                if sess is not None:
                    sess.setdefault("messages", []).extend(
                        gen.regen_tail)
                    save_session(sess)
                    self._session_updated(gen.session_id)
            except Exception:
                pass
            gen.regen_tail = None
        with self._lock:
            self._active.pop(gen.request_id, None)
            if self._active_sid.get(gen.session_id) == gen.request_id:
                self._active_sid.pop(gen.session_id, None)
        self._bridge.unregister_canceller(gen.request_id)

    # -- local stream (ollama_chat_stream parity) --------------------------
    def _stream_local(self, gen: _Gen, mode, history, full_message,
                      images=None, timeout=180):
        from core.ai_lab import ollama_chat_stream
        answer_parts = []

        def _think_sink(fragment):
            try:
                self._note_think(gen, fragment)
            except Exception:
                pass

        try:
            stream_fn = self._dep(
                "ollama_chat_stream", "core.ai_lab.ollama_chat_stream",
                ollama_chat_stream)
            for fragment in stream_fn(
                    mode["model"], history, full_message,
                    gen.cancel_event, gen.diagnostics, mode,
                    check_intent=False,
                    images=images or None, timeout=timeout,
                    thinking_sink=_think_sink):
                if gen.cancelled():
                    self._emit("stream.cancelled", gen, {})
                    self._finish_cleanup(gen)
                    return
                answer_parts.append(fragment)
                self._emit("stream.chunk", gen, {"text": fragment})
        except Exception as error:
            self._emit("stream.error", gen, {
                "code": "PROVIDER_ERROR",
                "message": str(error)[:300], "retryable": True})
            self._finish_cleanup(gen)
            return
        if gen.cancelled():
            self._emit("stream.cancelled", gen, {})
            self._finish_cleanup(gen)
            return
        gen.answer = "".join(answer_parts)
        self._finish_success(gen)

    # -- provider stream (router.stream parity with _work_provider) --------
    def _stream_provider(self, gen: _Gen, plan, history, full_message,
                         mode, images=None, timeout=180):
        from core.ai_providers import router as _pr
        from core.ai_providers import chat_bridge as _b
        from core.ai_lab import chat_system_prompt
        try:
            inc_id = bool(self._load_config().get("ai", {}).get(
                "cloud_include_identity", True))
        except Exception:
            inc_id = True
        request = _b.build_provider_request(
            history, full_message, images=images or None,
            metadata={"cloud_consent": True},
            generation_options=mode, timeout=timeout,
            system=chat_system_prompt(full_message,
                                      include_identity=inc_id))
        target = plan.primary
        self._emit("stream.status", gen, {
            "text": _b.provider_label(target.provider, target.model)})
        terminal = False
        try:
            stream_fn = self._dep(
                "router_stream", "core.ai_providers.router.stream",
                _pr.stream)
            for kind, payload in stream_fn(
                    plan, request, cancel_event=gen.cancel_event):
                if gen.cancelled() and kind != "error":
                    self._emit("stream.cancelled", gen, {})
                    self._finish_cleanup(gen)
                    return
                if kind == "chunk":
                    gen.answer += payload or ""
                    self._emit("stream.chunk", gen, {"text": payload})
                elif kind == "think":
                    self._note_think(gen, payload)
                elif kind == "status":
                    self._emit("stream.status", gen,
                               {"text": str(payload)[:200]})
                elif kind == "fallback":
                    self._emit("stream.status", gen, {
                        "text": _b.fallback_label(payload)
                                or tr("marwanai.provider.switched")})
                elif kind == "done":
                    terminal = True
                    gen.provider_metrics = payload
                    break
                elif kind == "error":
                    terminal = True
                    msg = getattr(payload, "message", None) \
                        or str(payload)
                    self._emit("stream.error", gen, {
                        "code": "PROVIDER_ERROR",
                        "message": str(msg)[:300], "retryable": True})
                    self._finish_cleanup(gen)
                    return
        except Exception as error:
            self._emit("stream.error", gen, {
                "code": "PROVIDER_ERROR",
                "message": str(error)[:300], "retryable": True})
            self._finish_cleanup(gen)
            return
        if not terminal:
            if gen.cancelled():
                self._emit("stream.cancelled", gen, {})
            else:
                self._emit("stream.error", gen, {
                    "code": "PROVIDER_ERROR",
                    "message": tr("marwanai.provider.incomplete_response"),
                    "retryable": True})
            self._finish_cleanup(gen)
            return
        self._finish_success(gen)

    def _note_think(self, gen: _Gen, fragment):
        if gen.first_event_at is None:
            gen.first_event_at = time.time()
        if not gen.thinking_active:
            gen.thinking_active = True
            gen.think_start = time.time()
            gen.think_chars = 0
        gen.think_chars += len(fragment or "")

    # -- finish: verify + persist + emit (parity with finish()) -----------
    def _finish_success(self, gen: _Gen):
        sid = gen.session_id
        answer = gen.answer or ""
        # G3.6: cloud answers get the same independent math check the Tk
        # finish() runs — a Gemini answer is never assumed correct.
        try:
            pm0 = gen.provider_metrics or {}
            prov0 = (pm0.get("router") or {}).get("provider")
            if prov0 == "gemini" and answer:
                from core.ai_providers import chat_bridge as _b
                check = _b.verify_math_answer(
                    gen.user_message, answer, prov0)
                if check:
                    if check.get("badge"):
                        answer += check["badge"]
                        gen.answer = answer
                    gen.diagnostics["math_verifier"] = \
                        check.get("diagnostics", "")
                    gen.diagnostics["math_verifier_status"] = \
                        check.get("status", "")
        except Exception:
            pass
        if gen.thinking_active:
            gen.diagnostics["thinking_seconds"] = round(
                time.time() - gen.think_start, 1)
            gen.diagnostics["thinking_chars"] = gen.think_chars

        user_record = {"role": "user", "content": gen.user_message}
        if gen.record_model_message:
            user_record["model_message"] = gen.record_model_message
        if gen.attachment_names:
            user_record["attachments"] = list(gen.attachment_names)
        assistant_record = {"role": "assistant", "content": answer}
        # Regenerate parity (conversation.finish): earlier answers are
        # kept as flippable variants; the new answer is active.
        if gen.pending_variants:
            assistant_record["variants"] = \
                list(gen.pending_variants) + [answer]
            assistant_record["active_variant"] = \
                len(assistant_record["variants"]) - 1
        gen.pending_variants = []
        # G4.2 diagnostics merge (counts/labels only — parity finish()).
        diagnostics = dict(gen.diagnostics)
        pm = gen.provider_metrics
        if pm:
            rt = pm.get("router") or {}
            prov = rt.get("provider") or pm.get("provider")
            model = rt.get("model") or pm.get("model")
            if prov:
                diagnostics["provider"] = prov
                gen.actual_provider = {"provider": prov, "model": model}
            if model:
                diagnostics["provider_model"] = model
            if rt.get("fallback"):
                diagnostics["provider_fallback"] = True
            for key in ("prompt_tokens", "generation_tokens",
                        "total_tokens", "prompt_seconds",
                        "generation_seconds", "total_seconds",
                        "time_to_first_token_seconds",
                        "generation_tokens_per_second", "context_size",
                        "estimated_prompt_tokens", "backend",
                        "math_verifier", "math_verifier_status"):
                if key in pm and key not in diagnostics:
                    diagnostics[key] = pm[key]
        _intel = gen.intel
        if _intel is not None:
            _u = getattr(_intel, "understanding", None)
            _mp = getattr(_intel, "math_profile", None)
            if _u is not None and getattr(_u, "primary_task", None):
                diagnostics["task_type"] = _u.primary_task
            if _mp is not None and getattr(_mp, "math_task", None):
                diagnostics["math_task"] = _mp.math_task
            if getattr(_intel, "capabilities", None):
                diagnostics["task_capabilities"] = \
                    ",".join(_intel.capabilities)
            _ec = getattr(_intel, "educational_context", None)
            if _ec is not None:
                _parts = []
                for _k in ("education_level", "topic", "audience",
                           "lesson_phase"):
                    _v = getattr(_ec, _k, None)
                    if _v:
                        _parts.append(f"{_k}={_v}")
                if _parts:
                    diagnostics["edu_context"] = \
                        "; ".join(_parts)[:120]
            _mp2 = gen.math_plan
            if _mp2 is not None:
                if getattr(_mp2, "math_task", None):
                    diagnostics["math_task"] = _mp2.math_task
                if getattr(_mp2, "visualization", None) is not None:
                    diagnostics["visualization"] = \
                        _mp2.visualization.visualization_type
                if getattr(_mp2, "explanation_strategy", None):
                    diagnostics["explanation_strategy"] = \
                        _mp2.explanation_strategy
                if getattr(_mp2, "verification_targets", None):
                    diagnostics["verification_targets"] = \
                        ",".join(_mp2.verification_targets)
        _trs = gen.tool_results or []
        if _trs:
            diagnostics["tools"] = ",".join(
                f"{r.tool_id}:{r.status}" for r in _trs)[:160]

        gen.persisted = True
        self._append_and_save(sid, [user_record, assistant_record])
        self._chat_message(sid, assistant_record, gen)
        self._emit_done(gen, diagnostics=diagnostics)
        self._maybe_autotitle(sid, gen.user_message)
        self._maybe_compact(sid)
        self._finish_cleanup(gen)


__all__ = ["ChatEngine", "E_BUSY"]
