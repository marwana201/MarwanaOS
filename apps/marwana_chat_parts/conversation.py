"""ChatConversationMixin — MarwanaChat-deelinterface.

Berichtverwerking, streaming/poll, afronding, annuleren en
stream-tail rendering.
Geëxtraheerd uit apps/marwana_chat.py (M6-2); methoden zijn
ongewijzigd verplaatst — alle state blijft op de MarwanaChat-
instantie (self.*).
"""

from __future__ import annotations

from __future__ import annotations
from core.i18n import tr

import re
import threading
import time
import unicodedata
from pathlib import Path
from queue import Empty, Queue
from tkinter import filedialog, messagebox, simpledialog
import tkinter as tk
import customtkinter as ctk

from core.ai_lab import (available_model_modes, latest_chat_diagnostics, ollama_chat_stream,
                         ollama_status, resolve_model_mode)
from core.chat_sessions import (archive_session, cleanup_empty_sessions, delete_session,
                                delete_sessions, duplicate_session, export_session_advanced,
                                get_session, import_session, new_session, pin_session,
                                save_session, session_preview, sessions)
from core.config import load_config, save_config
from core.window_manager import (clear_window_content, maximize_window,
                                 register_window)
from ui.chat_formatting import (clear_welcome, configure_tags,
                                render_messages, render_transcript)
from ui.design import BG, BG_ALT, BG_DEEPEST, CYAN, DANGER, DANGER_SOFT, MUTED, NAVY, PANEL, PANEL_ACTIVE, primary, TEXT

from ui.chat_display import (
    _looks_like_correction,
    _last_assistant_exists,
)


class ChatConversationMixin:

    def _gen_displayed(self) -> bool:
        """True when the chat on screen owns the running generation."""
        return bool(self.sending and self.session and self._gen_sid
                    and self.session.get("id") == self._gen_sid)

    def _sync_generation_ui(self):
        """Align input/send/stop buttons with where the generation lives."""
        here = self._gen_displayed()
        # Typen blijft tijdens generatie toegestaan — alleen Verzenden is
        # geblokkeerd (send() weigert sowieso zolang self.sending).
        self.input.configure(state="normal")
        self.send_button.configure(state="disabled" if here else "normal")
        self.stop_button.configure(state="normal" if self.sending else "disabled")

    def _restore_active_gen_tail(self):
        """Rebuild the in-progress exchange when the user returns to the
        chat that owns the running generation (transcript only holds saved
        messages; the streamed tail lives in _answer + the queue)."""
        if not self._gen_displayed():
            self._stream_start = None
            return
        raw = self.messages._textbox
        self.messages.configure(state="normal")
        configure_tags(raw, self._theme_config)
        self._stream_start = raw.index("end-1c")
        raw.insert("end", f"Jij\n{self._gen_user_message}\n", "user")
        if self._gen_attachments:
            raw.insert("end", "📎 " + ", ".join(self._gen_attachments) + "\n",
                       "user_stamp")
        raw.insert("end", "\n", "user")
        raw.insert("end", "MarwanAI\n", "assistant")
        if self._answer:
            raw.insert("end", self._answer)
        if self._theme_config.get("auto_scroll", True):
            self.messages.see("end")
        self.messages.configure(state="disabled")

    # ─── Send / Stream ────────────────────────────────────────────────────

    def send(self, model_message=None, mode_override=None):
        if self.sending:
            # A generation is running — possibly in another chat. Only one
            # stream is supported; tell the user instead of silently
            # swallowing the message.
            if self.session and self._gen_sid and self.session.get("id") != self._gen_sid:
                self.connection.configure(
                    text=tr("marwana_chat.other_chat_generating"),
                    text_color=MUTED)
            elif self.session and self._gen_sid:
                self.connection.configure(
                    text=tr("marwanai.chat.busy_typing"),
                    text_color=MUTED)
            return
        if not self.session:
            return
        message = self.input.get("1.0", "end-1c").strip()
        if not message:
            return
        try:
            from core import text_limits
            _chk = text_limits.validate_text(message, "ai_prompt")
            if not _chk.ok:
                self.connection.configure(
                    text=_chk.message, text_color=DANGER)
                return
        except Exception:
            pass

        # Prompt-geschiedenis (pijl-omhoog in de composer recalls
        # eerdere berichten; opeenvolgende duplicaten worden overgeslagen).
        hist = getattr(self, "_prompt_history", None)
        if hist is None:
            hist = self._prompt_history = []
        if not hist or hist[-1] != message:
            hist.append(message)
            del hist[:-100]
        self._history_idx = None

        # Slash commands (/onthoud, /vergeet, /geheugen, /help) are handled
        # locally — they manage the cross-session user memory, not the model.
        if message.startswith("/"):
            reply = self._handle_slash_command(message)
            if reply is not None:
                self.input.delete("1.0", "end")
                self._handle_local_response(message, reply, "commando")
                return

        # G4.7.5: lesworkflow — deterministische pipeline
        # (plan → content → preview → confirm → whiteboard.add_lesson).
        # Grepit VÓÓR social-intent en provider-routing: "ja" of
        # "annuleer" zijn conversație-reacties, geen modelvragen, en
        # de pipeline is provider-onafhankelijk (Ollama én Gemini
        # identiek, offline bruikbaar, geen betaalde calls).
        try:
            if self._lesson_workflow_step(message):
                return
        except Exception:
            pass

        # B6-MS5: worksheet-workflow — deterministische pipeline
        # (detect → build_worksheet → preview → confirm →
        # open_math_studio). Zelfde provider-onafhankelijke route als
        # de lesworkflow;_content wordt niet door een LLM verzonnen.
        try:
            if self._worksheet_workflow_step(message):
                return
        except Exception:
            pass

        # Check intent first — allow local response even without Ollama.
        # The classifier gets the clean display history: model_message can
        # contain attachment source code whose keywords would look "substantive".
        from core.intent_recognizer import classify_social_intent
        msgs = self.session.get("messages", [])
        clean_history = [{
            "role": item["role"], "content": item["content"]
        } for item in msgs]
        # Model history: opening message stays as topic anchor, the rolling
        # digest stands in for compacted middle turns, the uncovered tail is
        # sent verbatim (with attachment context via model_message).
        covered = int(self.session.get("digest_covered", 1) or 1)
        model_msgs = list(msgs[:1])
        if self.session.get("digest"):
            model_msgs.append({
                "role": "assistant",
                "content": "[Samenvatting van het eerdere deel van dit gesprek]\n"
                           + self.session["digest"],
            })
        model_msgs += msgs[covered:]
        history = [{
            "role": item["role"],
            "content": item.get("model_message") or item["content"]
        } for item in model_msgs]

        # Build full message with file attachments and retrieval context
        # (relevant snippets from the user's own question bank / library).
        attachment_context = self._build_attachment_context()
        retrieval_context = self._retrieval_context(message)
        context_prefix = attachment_context + retrieval_context
        full_message = model_message or (context_prefix + message if context_prefix else message)
        # If the user signals doubt or correction, nudge the model to
        # re-verify its previous answer instead of confidently repeating it.
        if not model_message and _last_assistant_exists(msgs) and _looks_like_correction(message):
            full_message += ("\n\n[Systeemnotitie: de gebruiker corrigeert of "
                             "betwijfelt je vorige antwoord. Controleer je "
                             "redenering of berekening zorgvuldig opnieuw "
                             "voordat je antwoordt.]")
        # Persist the exact model-facing text only when it differs from the
        # displayed message (i.e. attachments or a regenerate override were
        # involved) so Ctrl+R can resend identical context later.
        self._record_model_message = full_message if (context_prefix or model_message) else None

        mode_label = (mode_override or self.mode.get()).split(" ·")[0]
        mode = resolve_model_mode(mode_label)
        # Config is the single source of truth — refresh the badge so a
        # provider switch made in Settings is reflected immediately.
        self._update_provider_badge()

        # G4.2: deterministic task understanding + capability profile.
        # Advisory metadata only — the provider architecture below
        # (ai_model_router + chat_bridge.plan_for_chat) still decides
        # the actual route and all G3 gates apply unchanged.
        self._gen_intel = None
        self._gen_math_plan = None
        try:
            from core import intelligent_routing as _intel
            self._gen_intel = _intel.analyze_request(
                message,
                attachments=[p.name for p in self._attached_files],
                conversation=clean_history[-12:])
            # G4.5: math response plan (advisory) + eventuele
            # gevalideerde visualisatie-spec.
            from core.math_intelligence import plan_for_message
            self._gen_math_plan = plan_for_message(
                message, self._gen_intel)
        except Exception:
            self._gen_intel = None
            self._gen_math_plan = None

        # G4.5: als een gevalideerde visualisatie is gegenereerd,
        # laat de modeldat weten (compact, geen spec-dump) en bied
        # Whiteboard-export wanneer de gebruiker erom vraagt.
        _viz = getattr(self._gen_math_plan, "visualization", None) \
            if self._gen_math_plan else None
        if _viz is not None:
            full_message += (
                "\n\n[Systeemnotitie: voor deze vraag is een "
                f"geverifieerde visualisatie gegenereerd "
                f"({getattr(_viz, 'visualization_type', 'grafiek')}: "
                f"{getattr(_viz, 'title', '')}). Verwijs er "
                "kort naar in je antwoord; beschrijf de grafiek "
                "niet alsof hij er niet is.]")
            if re.search(r"whiteboard|bord", message, re.I):
                try:
                    from core.math_visualizer import \
                        to_whiteboard_items
                    from apps.whiteboard import open_whiteboard
                    open_whiteboard(None,
                                    objects=to_whiteboard_items(_viz))
                except Exception:
                    pass

        # G4.6: tool-laag — deterministische intentie→toolmapping.
        # Alle executie loopt via ToolExecutor (registry→schema→
        # policy→confirm); muterende tools tonen een dialog.
        self._tool_results = []
        try:
            from core.ai_tools.chat_bridge import (execute_plan,
                                                   select_tools,
                                                   summarize_results)
            from core.ai_tools.catalog import build_catalog
            from core.ai_tools.executor import ToolExecutor
            if self._tool_executor is None:
                self._tool_executor = ToolExecutor(build_catalog({
                    "app_registry":
                        getattr(getattr(self, "app", None),
                                "registry", None)}))
            _plan = select_tools(message, self._tool_executor)
            if _plan.requests:
                self._tool_results = execute_plan(
                    _plan, self._tool_executor,
                    on_confirm=self._confirm_tool_request)
                _note = summarize_results(self._tool_results)
                if _note:
                    full_message += ("\n\n[Systeemnotitie: "
                                     + _note + "]")
        except Exception:
            self._tool_results = []

        # Vision path: image attachments are validated/prepared locally and
        # routed to a vision-capable model. Preparation is fast (in-memory
        # decode + resize); inference itself stays on the worker thread.
        from core.ai_vision import VISION_EXTENSIONS, prepare_images
        image_paths = [fp for fp in self._attached_files
                       if fp.suffix.lower() in VISION_EXTENSIONS]
        prepared_images = []
        if image_paths:
            prepared_images, image_errors = prepare_images(image_paths)
            for err in image_errors:
                self.connection.configure(text=err, text_color="#D99A9A")
            if not prepared_images:
                return
            from core import ai_model_router
            decision = ai_model_router.route(
                message, prepared_images, mode_label=mode_label,
                config=load_config())
            if decision.error:
                # G3.6: no local vision model — cloud vision may still
                # serve this request, but only through the provider path
                # (consent/budget/key gates re-checked downstream).
                try:
                    from core.ai_providers import chat_bridge as _vb
                    cloud_ok = _vb.vision_cloud_possible(load_config())
                except Exception:
                    cloud_ok = False
                if not cloud_ok:
                    self.connection.configure(text=decision.error,
                                              text_color="#D99A9A")
                    return
                mode = None
            else:
                if decision.warning:
                    self.connection.configure(
                        text=decision.warning, text_color="#C6B895")
                mode = resolve_model_mode(decision.mode_name)
                if mode is None or not mode.get("available"):
                    # The router already verified installation via
                    # /api/tags; keep a minimal mode dict so the stream
                    # can proceed.
                    mode = {"model": decision.model, "available": True,
                            "mode": decision.mode_name}
            # G2.5: uncertainty-aware math-vision instruction on image
            # requests; persisted as model_message so regenerates keep it.
            # Applies to BOTH local and cloud vision paths (G3.6).
            from core import ai_math_vision
            full_message = ai_math_vision.apply_vision_instruction(full_message)
            self._record_model_message = full_message

        # Remember which files were attached so they stay visible in the transcript
        self._pending_attachments = [fp.name for fp in self._attached_files]

        # Try local intent first (works even if Ollama is offline). Image
        # requests are always substantive — never shortcut them socially.
        social = None if image_paths else classify_social_intent(message, clean_history)
        if social is not None:
            self._handle_local_response(message, social.response, social.intent.value)
            return

        # ── G3.5: provider routing ──────────────────────────────────────
        provider_plan = None
        provider_active = False
        try:
            from core.ai_providers import chat_bridge as _bridge
            provider_plan, _consent = _bridge.plan_for_chat(
                message, images=prepared_images or None,
                prefer_cloud=getattr(self, "_prefer_cloud", False),
                ask_consent=lambda: self._ask_cloud_consent(
                    has_images=bool(prepared_images)),
                config=load_config())
            provider_active = bool(
                provider_plan is not None and provider_plan.primary
                and _bridge.plan_involves_cloud(provider_plan))
        except Exception:
            provider_plan = None
            provider_active = False

        if provider_plan is not None and provider_plan.primary is None:
            from core.ai_providers import chat_bridge as _bridge
            self.connection.configure(
                text=_bridge.route_error_text(provider_plan),
                text_color="#D99A9A")
            return

        # Ollama required from here — unless the provider path handles it
        if not provider_active and (not mode or not mode["available"]):
            self.refresh_runtime()
            return

        # A new user message safely cancels any still-running quality check.
        if getattr(self, "_quality_cancel", None) is not None:
            self._quality_cancel.set()
        self.sending = True
        self.cancel_event = threading.Event()
        self.stream_queue = Queue()
        self._answer = ""
        self._diagnostics = {}
        self._provider_metrics = None
        self._actual_provider = None
        # Invoer leegmaken zodra de generatie start — de tekst staat al in
        # het transcript. Het vak blijft bewerkbaar zodat de gebruiker
        # vast het volgende bericht kan typen.
        self.input.delete("1.0", "end")
        self.send_button.configure(state="disabled")
        self.stop_button.configure(state="normal")
        # Bind this generation to the owning session — survives navigation.
        self._gen_sid = self.session["id"]
        self._gen_user_message = message
        self._gen_attachments = list(self._pending_attachments)
        self._gen_model_message = self._record_model_message
        self._gen_vision = bool(prepared_images)
        self._gen_started = time.time()
        self._first_event_at = None
        self._thinking_active = False
        self._think_start = 0.0
        self._think_chars = 0
        self._content_started = False
        self._last_progress = ""

        # Insert user message into display.  Remember where the raw streamed
        # tail begins so finish() can re-render only this exchange instead of
        # rebuilding the whole transcript.
        raw = self.messages._textbox
        self.messages.configure(state="normal")
        clear_welcome(raw)
        self._stream_start = raw.index("end-1c")
        configure_tags(raw, self._theme_config)
        raw.insert("end", f"Jij\n{message}\n", "user")
        if self._pending_attachments:
            raw.insert("end", "📎 " + ", ".join(self._pending_attachments) + "\n", "user_stamp")
        raw.insert("end", "\n", "user")
        raw.insert("end", "MarwanAI\n", "assistant")
        self.messages.see("end")
        self.messages.configure(state="disabled")

        # Clear attachments
        self._attached_files.clear()
        self._update_attachment_bar()

        def _think_sink(fragment):
            try:
                self.stream_queue.put(("think", fragment))
            except Exception:
                pass

        def work():
            try:
                if provider_active:
                    self._work_provider(
                        provider_plan, history, full_message,
                        prepared_images, mode)
                    return
                if prepared_images:
                    self.stream_queue.put(
                        ("status", tr("marwanai.chat.vision_loading")))
                for fragment in ollama_chat_stream(
                        mode["model"], history, full_message,
                        self.cancel_event, self._diagnostics, mode,
                        check_intent=False, images=prepared_images or None,
                        timeout=900 if prepared_images else 180,
                        thinking_sink=_think_sink):
                    if self.cancel_event.is_set():
                        self.stream_queue.put(("stopped", None))
                        return
                    self.stream_queue.put(("chunk", fragment))
            except Exception as error:
                self.stream_queue.put(("error", error))
            else:
                self.stream_queue.put(("stopped" if self.cancel_event.is_set() else "done", None))

        threading.Thread(target=work, daemon=True).start()
        self.poll(message)

    def _prompt_history_nav(self, event, direction: int):
        """Pijl-omhoog/-omlaag in de composer = prompt-geschiedenis.

        Omhoog recalled alleen vanaf de eerste regel (verder = normale
        cursorbeweging); omlaag herstelt het bewaarde concept zodra de
        geschiedenis is uitgerekt. Geeft "break" terug om de
        standaardcursorbeweging te onderdrukken."""
        try:
            insert_line = int(str(self.input.index("insert")).split(".")[0])
        except Exception:
            return None
        hist = getattr(self, "_prompt_history", None) or []
        if not hist:
            return None
        idx = getattr(self, "_history_idx", None)
        if direction < 0:
            if idx is None:
                if insert_line != 1:
                    return None
                cur = self.input.get("1.0", "end-1c")
                if cur.strip():
                    self._history_draft = cur
                idx = len(hist) - 1
            elif idx <= 0:
                return "break"  # oudste prompt bereikt
            else:
                idx -= 1
            self._history_idx = idx
            self.input.delete("1.0", "end")
            self.input.insert("1.0", hist[idx])
        else:
            if idx is None:
                return None
            self.input.delete("1.0", "end")
            if idx >= len(hist) - 1:
                self._history_idx = None
                draft = getattr(self, "_history_draft", "")
                if draft:
                    self.input.insert("1.0", draft)
            else:
                idx += 1
                self._history_idx = idx
                self.input.insert("1.0", hist[idx])
        try:
            self._schedule_input_autogrow()
        except Exception:
            pass
        return "break"

    def _handle_local_response(self, user_message: str, response: str,
                               intent: str, *, echo_user: bool = True):
        """Handle Conversation Intelligence responses without Ollama.

        ``echo_user=False`` (M6-4) post alleen het assistant-antwoord —
        voor follow-ups binnen een.async lopende workflow (lesplaatsing)
        waar het user-bericht al eerder is weergaven.
        """
        # Insert user message
        raw = self.messages._textbox
        self.messages.configure(state="normal")
        if echo_user:
            clear_welcome(raw)
        self._stream_start = raw.index("end-1c")
        configure_tags(raw, self._theme_config)
        records = []
        if echo_user:
            raw.insert("end", f"Jij\n{user_message}\n", "user")
            if self._pending_attachments:
                raw.insert("end", "📎 " + ", ".join(self._pending_attachments) + "\n", "user_stamp")
            raw.insert("end", "\n", "user")
            # Save to session
            user_record = {"role": "user", "content": user_message}
            if self._pending_attachments:
                user_record["attachments"] = list(self._pending_attachments)
            if self._record_model_message:
                user_record["model_message"] = self._record_model_message
            self._record_model_message = None
            records.append(user_record)
        raw.insert("end", "MarwanAI\n", "assistant")
        raw.insert("end", response + "\n\n")
        self.messages.see("end")
        self.messages.configure(state="disabled")

        assistant_record = {"role": "assistant", "content": response}
        if self._pending_variants:
            assistant_record["variants"] = self._pending_variants + [response]
            assistant_record["active_variant"] = len(assistant_record["variants"]) - 1
        self._pending_variants = []
        self.session["messages"].extend(records + [assistant_record])
        self.session = save_session(self.session)
        self._pending_attachments = []
        if echo_user:
            self._maybe_autotitle(user_message)
        self._maybe_compact()

        # Clear input
        self.input.delete("1.0", "end")
        self._attached_files.clear()
        self._update_attachment_bar()

        # Show local diagnostics
        self._diagnostics = {
            "prompt_tokens": 0,
            "backend": tr("marwanai.engine.backend_local"),
        }
        self.show_diagnostics()
        self._render_stream_tail()
        self._update_variant_nav()
        self._update_reaction_bar()
        self._update_quality_ui()
        self.refresh_sessions()

    def poll(self, user_message):
        parts = []
        terminal = None
        try:
            while len(parts) < 24:
                event, value = self.stream_queue.get_nowait()
                if event == "chunk":
                    parts.append(value)
                elif event == "think":
                    # Raw reasoning fragments: counted and timed only —
                    # never rendered (internal chain-of-thought).
                    if self._first_event_at is None:
                        self._first_event_at = time.time()
                    if not self._thinking_active:
                        self._thinking_active = True
                        self._think_start = time.time()
                        self._think_chars = 0
                    self._think_chars += len(value or "")
                elif event == "status":
                    try:
                        self.connection.configure(text=value,
                                                  text_color=MUTED)
                    except Exception:
                        pass
                else:
                    terminal = (event, value)
                    break
        except Empty:
            pass

        if parts:
            if not self._content_started:
                self._content_started = True
            self._answer += "".join(parts)
            # Streamed text may only be painted into the chat that owns the
            # generation — never into a different session the user opened.
            if self._gen_displayed():
                self.messages.configure(state="normal")
                self.messages._textbox.insert("end", "".join(parts))
                if self._theme_config.get("auto_scroll", True):
                    self.messages.see("end")
                self.messages.configure(state="disabled")

        if terminal:
            if terminal[0] == "done":
                if isinstance(terminal[1], dict):
                    self._provider_metrics = terminal[1]
                self.finish(user_message)
            elif terminal[0] == "stopped":
                self.finish_stopped()
            else:
                self.finish_error(terminal[1])
            return

        self._update_progress()
        self._poll_job = self.window.after(30, lambda: self.poll(user_message))

    def _live_progress_enabled(self):
        try:
            return bool(load_config().get("ai", {}).get("live_progress", True))
        except Exception:
            return True

    def _update_progress(self):
        """Refresh the header status line with the REAL current phase.

        Only backend-observed transitions are shown: waiting for the first
        event, thinking (measured from `thinking` stream fragments) and
        answer streaming. No fabricated steps or percentages.
        """
        if not self._live_progress_enabled() or self._gen_started <= 0:
            return
        now = time.time()
        if self._first_event_at is None:
            elapsed = int(now - self._gen_started)
            text = (tr("marwanai.chat.connecting_elapsed", elapsed=elapsed) if elapsed else tr("marwanai.chat.connecting"))
        elif self._thinking_active and not self._content_started:
            elapsed = int(now - self._think_start)
            text = tr("marwanai.chat.model_thinking", elapsed=elapsed)
        elif self._content_started:
            text = tr("marwana_chat.formulating")
        else:
            return
        if text != self._last_progress:
            self._last_progress = text
            try:
                self.connection.configure(text=text, text_color=MUTED)
            except Exception:
                pass

    def finish(self, user_message):
        # The answer belongs to the session that started the generation —
        # the user may be viewing a different chat right now.
        gen_sid = self._gen_sid or (self.session or {}).get("id")
        displayed = bool(self.session and gen_sid
                         and self.session.get("id") == gen_sid)
        owner = self.session if displayed else get_session(gen_sid)
        if owner is None:
            owner = {"id": gen_sid, "messages": []}
        # G3.6: cloud (Gemini) answers bypass the inline Math Verifier
        # inside ollama_chat_stream — run the SAME independent check
        # here, before the answer is persisted. A Gemini answer is never
        # assumed mathematically correct.
        try:
            pm0 = getattr(self, "_provider_metrics", None) or {}
            prov0 = (pm0.get("router") or {}).get("provider")
            if prov0 == "gemini" and self._answer:
                from core.ai_providers import chat_bridge as _bridge
                check = _bridge.verify_math_answer(
                    self._gen_user_message or user_message,
                    self._answer, prov0)
                if check:
                    if check.get("badge"):
                        self._answer += check["badge"]
                    self._diagnostics["math_verifier"] = \
                        check.get("diagnostics", "")
                    self._diagnostics["math_verifier_status"] = \
                        check.get("status", "")
        except Exception:
            pass
        user_record = {"role": "user", "content": user_message}
        if self._gen_attachments:
            user_record["attachments"] = list(self._gen_attachments)
        self._pending_attachments = []
        if self._gen_model_message:
            user_record["model_message"] = self._gen_model_message
        self._gen_model_message = None
        assistant_record = {"role": "assistant", "content": self._answer}
        if self._gen_vision:
            assistant_record["vision"] = True
            try:
                # G2.5: bounded structured record of what the model claimed
                # to see — observational metadata, never a verification.
                from core import ai_math_vision
                assistant_record["math_vision"] = \
                    ai_math_vision.analyze_response(self._answer).to_dict()
            except Exception:
                pass
        # G2.5 ext: measured thinking stats for diagnostics (counts only —
        # raw reasoning is never persisted).
        if self._thinking_active:
            self._diagnostics["thinking_seconds"] = round(
                time.time() - self._think_start, 1)
            self._diagnostics["thinking_chars"] = self._think_chars
        if self._pending_variants:
            assistant_record["variants"] = self._pending_variants + [self._answer]
            assistant_record["active_variant"] = len(assistant_record["variants"]) - 1
        self._pending_variants = []
        owner.setdefault("messages", []).extend([user_record, assistant_record])
        saved = save_session(owner)
        self._gen_sid = None
        self._gen_user_message = None
        self._gen_attachments = []
        self._gen_vision = False
        self._gen_started = 0.0
        self._first_event_at = None
        self._thinking_active = False
        self._think_start = 0.0
        self._think_chars = 0
        self._content_started = False
        self._last_progress = ""
        self._record_model_message = None
        # G3.5: merge provider-router metrics (provider/model/fallback +
        # token timings) into diagnostics — counts only, no content.
        pm = getattr(self, "_provider_metrics", None)
        if pm:
            rt = pm.get("router") or {}
            prov = rt.get("provider") or pm.get("provider")
            model = rt.get("model") or pm.get("model")
            if prov:
                self._diagnostics["provider"] = prov
            if model:
                self._diagnostics["provider_model"] = model
            # G3.5.2: badge shows the ACTUAL provider/model used.
            if prov:
                self._actual_provider = {"provider": prov,
                                         "model": model}
                self._update_provider_badge()
            if rt.get("fallback"):
                self._diagnostics["provider_fallback"] = True
            for key in ("prompt_tokens", "generation_tokens",
                        "total_tokens", "prompt_seconds",
                        "generation_seconds", "total_seconds",
                        "time_to_first_token_seconds",
                        "generation_tokens_per_second", "context_size",
                        "estimated_prompt_tokens", "backend",
                        "math_verifier", "math_verifier_status"):
                if key in pm and key not in self._diagnostics:
                    self._diagnostics[key] = pm[key]
            self._provider_metrics = None
        # G4.2: task-understanding metadata (counts/labels only —
        # never message content).
        _intel = getattr(self, "_gen_intel", None)
        if _intel is not None:
            _u = getattr(_intel, "understanding", None)
            _mp = getattr(_intel, "math_profile", None)
            if _u is not None and getattr(_u, "primary_task", None):
                self._diagnostics["task_type"] = _u.primary_task
            if _mp is not None and getattr(_mp, "math_task", None):
                self._diagnostics["math_task"] = _mp.math_task
            if getattr(_intel, "capabilities", None):
                self._diagnostics["task_capabilities"] = \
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
                    self._diagnostics["edu_context"] = \
                        "; ".join(_parts)[:120]
                if getattr(_ec, "clarification", None):
                    self._diagnostics["edu_clarification"] = "yes"
            _mp = getattr(self, "_gen_math_plan", None)
            if _mp is not None:
                if getattr(_mp, "math_task", None):
                    self._diagnostics["math_task"] = _mp.math_task
                if getattr(_mp, "visualization", None) is not None:
                    self._diagnostics["visualization"] = \
                        _mp.visualization.visualization_type
                if getattr(_mp, "explanation_strategy", None):
                    self._diagnostics["explanation_strategy"] = \
                        _mp.explanation_strategy
                if getattr(_mp, "verification_targets", None):
                    self._diagnostics["verification_targets"] = \
                        ",".join(_mp.verification_targets)
            # G4.6: toolresultaten in diagnostics (alleen statussen).
            _trs = getattr(self, "_tool_results", None) or []
            if _trs:
                self._diagnostics["tools"] = ",".join(
                    f"{r.tool_id}:{r.status}" for r in _trs)[:160]
            self._gen_intel = None
            self._gen_math_plan = None
            self._tool_results = []
        self.sending = False
        if displayed:
            self.session = saved
            self._maybe_autotitle(user_message)
            self._maybe_compact()
            self.input.configure(state="normal")
            # Geen input.delete hier — een tijdens de generatie getypt
            # concept voor het volgende bericht mag niet verloren gaan.
            self.send_button.configure(state="normal")
            self.stop_button.configure(state="disabled")
            self.show_diagnostics()
            self._render_stream_tail()
            self._update_variant_nav()
            self._update_reaction_bar()
            self._update_quality_ui()
            self._maybe_quality_check(user_message)
        else:
            # Generation ended while another chat is on screen: persist was
            # done above; just free the UI for the current chat.
            self._sync_generation_ui()
        self.refresh_sessions()

    def _render_stream_tail(self):
        """Replace the raw streamed tail with formatted messages — only the
        last exchange is re-rendered, not the whole transcript."""
        raw = self.messages._textbox
        start = getattr(self, "_stream_start", None)
        self.messages.configure(state="normal")
        if start:
            try:
                raw.delete(start, "end")
            except Exception:
                pass
        configure_tags(raw, self._theme_config)
        tail = self.session["messages"][-2:] if self.session else []
        render_messages(raw, tail, self._theme_config)
        if self._theme_config.get("auto_scroll", True):
            self.messages.see("end")
        self.messages.configure(state="disabled")
        self._stream_start = None

    def _clear_stream_tail(self):
        """Remove the raw streamed tail when the exchange was never saved."""
        raw = self.messages._textbox
        start = getattr(self, "_stream_start", None)
        if not start:
            render_transcript(raw, self.session.get("messages", []) if self.session else [],
                              self._theme_config)
            return
        self.messages.configure(state="normal")
        try:
            raw.delete(start, "end")
        except Exception:
            pass
        self.messages.configure(state="disabled")
        self._stream_start = None

    def finish_stopped(self):
        displayed = self._gen_displayed()
        gen_msg = self._gen_user_message
        self._pending_variants = []
        self.sending = False
        self._gen_sid = None
        self._gen_user_message = None
        self._gen_attachments = []
        self._gen_model_message = None
        self._gen_vision = False
        self._gen_started = 0.0
        self._first_event_at = None
        self._thinking_active = False
        self._think_start = 0.0
        self._think_chars = 0
        self._content_started = False
        self._last_progress = ""
        self.connection.configure(text=tr("marwana_chat.generation_stopped"), text_color=MUTED)
        if displayed:
            self.input.configure(state="normal")
            self.send_button.configure(state="normal")
            self.stop_button.configure(state="disabled")
            self._restore_unsent(gen_msg)
            # The streamed exchange was never persisted — remove the raw
            # tail so the phantom bubbles disappear.
            self._clear_stream_tail()
        else:
            self._sync_generation_ui()

    def _restore_unsent(self, text):
        """Zet een geannuleerd/afgebroken vraag terug in de invoer —
        maar alleen als de gebruiker er nog niets nieuws typte."""
        try:
            if text and not self.input.get("1.0", "end-1c").strip():
                self.input.insert("end", text)
        except Exception:
            pass

    def finish_error(self, error):
        displayed = self._gen_displayed()
        gen_msg = self._gen_user_message
        self._pending_variants = []
        self.sending = False
        self._gen_sid = None
        self._gen_user_message = None
        self._gen_attachments = []
        self._gen_model_message = None
        self._gen_vision = False
        self._gen_started = 0.0
        self._first_event_at = None
        self._thinking_active = False
        self._think_start = 0.0
        self._think_chars = 0
        self._content_started = False
        self._last_progress = ""
        self.connection.configure(text=tr("marwanai.chat.ai_unreachable", error=error), text_color="#D99A9A")
        if displayed:
            self.input.configure(state="normal")
            self.send_button.configure(state="normal")
            self.stop_button.configure(state="disabled")
            self._restore_unsent(gen_msg)
            self._clear_stream_tail()
        else:
            self._sync_generation_ui()
        self.refresh_runtime()

    def stop(self):
        if self.cancel_event:
            self.cancel_event.set()
            self.connection.configure(text=tr("marwana_chat.generation_stopping"), text_color=MUTED)
