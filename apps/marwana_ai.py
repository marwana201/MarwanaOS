"""MarwanAI Lab: reviewed public discovery with no automatic execution."""
from __future__ import annotations

import threading
from queue import Empty, Queue
import customtkinter as ctk
from tkinter import messagebox

from core.ai_lab import (approve_candidate, catalog, clear_chat_history, evaluation_results,
                         github_readme, github_releases, host_profile, initialize,
                         latest_chat_diagnostics, load_chat_history, ollama_chat_stream, ollama_models, ollama_status,
                         save_chat_history, search_github, stage_download)
from core.ai_lab import unload_ollama_model
from core.window_manager import register_window
from ui.design import (BG,
    BG_DEEPEST,
    BORDER,
    CYAN,
    DANGER,
    DANGER_SOFT,
    MUTED,
    PANEL,
    PANEL_HOVER,
    TEXT,
    font,
    primary,
    style_entry,
    style_scroll)
from ui.chat_formatting import render_transcript


class MarwanaAI:
    def __init__(self, app):
        initialize()
        self.window = ctk.CTkToplevel(app); self.window.title("MarwanaOS // MARWANAI LAB")
        self.window.geometry("1120x720"); self.window.minsize(930, 580); self.window.configure(fg_color=BG)
        register_window(self.window, "MarwanAI")
        self.selected = None
        self._build(); self.render_catalog(); self.refresh_local_models()

    def _build(self):
        heading = ctk.CTkFrame(self.window, fg_color=BG_DEEPEST, height=60, corner_radius=0); heading.pack(fill="x")
        ctk.CTkFrame(heading, height=1, fg_color=BORDER, corner_radius=0).pack(fill="x", side="bottom")
        ctk.CTkLabel(heading, text="◈", font=font("heading", "bold"), text_color=CYAN).pack(side="left", padx=(18, 8), pady=13)
        ctk.CTkLabel(heading, text="MarwanAI Lab", font=font("title", "bold"), text_color=TEXT).pack(side="left")
        ctk.CTkLabel(heading, text="Onderzoek • vergelijk • keur handmatig goed", font=font("small"), text_color=MUTED).pack(side="left", padx=14)
        primary(heading, "Open lokale chat", self.open_chat, width=145).pack(side="right", padx=18, pady=12)
        body = ctk.CTkFrame(self.window, fg_color="transparent"); body.pack(fill="both", expand=True, padx=14, pady=14)
        left = ctk.CTkFrame(body, width=290, fg_color=PANEL, corner_radius=12); left.pack(side="left", fill="y", padx=(0, 10)); left.pack_propagate(False)
        center = ctk.CTkFrame(body, fg_color=BG_DEEPEST, corner_radius=12); center.pack(side="left", fill="both", expand=True, padx=(0, 10))
        right = ctk.CTkFrame(body, width=255, fg_color=PANEL, corner_radius=12); right.pack(side="left", fill="y"); right.pack_propagate(False)

        ctk.CTkLabel(left, text="PUBLIEKE GITHUB-ONDERZOEKEN", font=font("micro", "bold", mono=True), text_color=CYAN).pack(anchor="w", padx=14, pady=(16, 6))
        self.query = ctk.CTkEntry(left, placeholder_text="Zoek publieke repositories", height=38)
        from core import text_limits
        text_limits.guard_paste(self.query, "search")
        style_entry(self.query, font=font("small"))
        self.query.pack(fill="x", padx=12, pady=4); self.query.bind("<Return>", lambda _e: self.search())
        primary(left, "GitHub doorzoeken", self.search).pack(fill="x", padx=12, pady=4)
        self.catalog_frame = ctk.CTkScrollableFrame(left, fg_color="transparent"); style_scroll(self.catalog_frame); self.catalog_frame.pack(fill="both", expand=True, padx=8, pady=(8, 10))

        self.title = ctk.CTkLabel(center, text="Selecteer een kandidaat", font=font("title", "bold"), text_color=TEXT)
        self.title.pack(anchor="w", padx=22, pady=(20, 6))
        self.details = ctk.CTkTextbox(center, fg_color=BG_DEEPEST, font=font("small", mono=True), corner_radius=10, border_width=1, border_color=BORDER); self.details.pack(fill="both", expand=True, padx=18, pady=(0, 14)); self.details.configure(state="disabled")
        actions = ctk.CTkFrame(center, fg_color="transparent"); actions.pack(fill="x", padx=18, pady=(0, 16))
        primary(actions, "README beoordelen", self.readme).pack(side="left", padx=(0, 6))
        primary(actions, "Releases bekijken", self.releases).pack(side="left", padx=6)
        primary(actions, "Goedkeuren / intrekken", self.toggle_approval).pack(side="left", padx=6)
        primary(actions, "Download klaarzetten", self.stage).pack(side="right")

        ctk.CTkLabel(right, text="VEILIGE OMGEVING", font=font("micro", "bold", mono=True), text_color=CYAN).pack(anchor="w", padx=14, pady=(16, 8))
        self.host = ctk.CTkLabel(right, text="", justify="left", wraplength=225, text_color=TEXT); self.host.pack(anchor="w", padx=14)
        ctk.CTkLabel(right, text="LOKALE OLLAMA-MODELLEN", font=font("micro", "bold", mono=True), text_color=CYAN).pack(anchor="w", padx=14, pady=(22, 6))
        self.ollama = ctk.CTkLabel(right, text="", justify="left", wraplength=225, text_color=MUTED); self.ollama.pack(anchor="w", padx=14)
        primary(right, "Lokale modellen verversen", self.refresh_local_models).pack(fill="x", padx=14, pady=10)
        ctk.CTkLabel(right, text="EVALUATIES", font=font("micro", "bold", mono=True), text_color=CYAN).pack(anchor="w", padx=14, pady=(16, 6))
        self.evaluations = ctk.CTkLabel(right, text="", justify="left", wraplength=225, text_color=MUTED); self.evaluations.pack(anchor="w", padx=14)
        self.status = ctk.CTkLabel(right, text="Geen externe code wordt uitgevoerd.", justify="left", wraplength=225, text_color="#C6B895"); self.status.pack(anchor="w", padx=14, pady=(18, 0))

    def background(self, task, done):
        self.status.configure(text="Onderzoek loopt…", text_color=CYAN)
        def _post(callback):
            # The window may be closed while the worker runs; scheduling on a
            # destroyed widget raises TclError inside this daemon thread.
            try:
                if self.window.winfo_exists():
                    self.window.after(0, callback)
            except Exception:
                pass
        def run():
            try: value = task()
            except Exception as error: _post(lambda: self.status.configure(text=f"Onderzoek mislukt: {error}", text_color=DANGER))
            else: _post(lambda: done(value))
        threading.Thread(target=run, daemon=True).start()

    def refresh_local_models(self):
        info = host_profile(); self.host.configure(text=f"Architectuur: {info['architecture']}\nBeschikbaar RAM: {info['available_ram_mb']} MB\nVrije opslag: {info['available_storage_mb']} MB\nFormats: {', '.join(info['formats'])}")
        models = ollama_models(); self.ollama.configure(text="\n".join(f"• {x['name']}" for x in models) if models else "Geen lokale Ollama-service of modellen aangetroffen.")
        results = evaluation_results(); self.evaluations.configure(text=f"{len(results)} opgeslagen vergelijking(en).")

    def open_chat(self):
        from apps.marwana_chat import open_marwana_chat
        return open_marwana_chat(self.window)

    def render_catalog(self):
        for child in self.catalog_frame.winfo_children(): child.destroy()
        for item in catalog():
            suffix = " ✓" if item.get("approved") else ""
            ctk.CTkButton(self.catalog_frame, text=item.get("name", item.get("identifier")) + suffix, anchor="w", height=36, corner_radius=9, fg_color=PANEL, hover_color=PANEL_HOVER, border_width=1, border_color=BORDER, text_color=TEXT, font=font("small"), command=lambda candidate=item: self.select(candidate)).pack(fill="x", pady=2)

    def select(self, candidate):
        self.selected = candidate; self.title.configure(text=candidate.get("name", "Kandidaat"))
        information = [f"Repository: {candidate.get('identifier')}", f"Bron: {candidate.get('source')}", f"Licentie: {candidate.get('license')}", f"Bijgewerkt: {candidate.get('updated_at') or 'onbekend'}", f"Stars: {candidate.get('stars', 0)}", f"Gearchiveerd: {'ja' if candidate.get('archived') else 'nee'}", f"Status: {'GOEDGEKEURD' if candidate.get('approved') else 'alleen onderzocht'}", "", candidate.get("description") or "Geen beschrijving beschikbaar.", "", "Beveiligingsgrens: metadata en README kunnen worden bekeken. Download, installatie, uitvoering en integratie gebeuren niet automatisch."]
        self.details.configure(state="normal"); self.details.delete("1.0", "end"); self.details.insert("1.0", "\n".join(information)); self.details.configure(state="disabled")

    def search(self):
        query = self.query.get().strip()
        if not query: self.status.configure(text="Voer een zoekterm in.", text_color=DANGER); return
        self.background(lambda: search_github(query), lambda items: (self.render_catalog(), self.status.configure(text=f"{len(items)} publieke projecten onderzocht.", text_color=CYAN)))

    def require_selection(self):
        if not self.selected: self.status.configure(text="Selecteer eerst een kandidaat.", text_color=DANGER); return False
        return True

    def readme(self):
        if not self.require_selection(): return
        identifier = self.selected["identifier"]
        def show(text):
            dialog = ctk.CTkToplevel(self.window); dialog.title(f"README — {identifier}"); dialog.geometry("780x620"); dialog.configure(fg_color=BG)
            from ui.motion import animate_popup; animate_popup(dialog)
            content = ctk.CTkTextbox(dialog, fg_color=BG_DEEPEST, font=font("small", mono=True), corner_radius=10, border_width=1, border_color=BORDER); content.pack(fill="both", expand=True, padx=12, pady=12); content.insert("1.0", text); content.configure(state="disabled")
            self.status.configure(text="README is alleen ter beoordeling geladen.", text_color=CYAN)
        self.background(lambda: github_readme(identifier, self.selected.get("default_branch", "")), show)

    def releases(self):
        if not self.require_selection(): return
        identifier = self.selected["identifier"]
        def show(items):
            dialog = ctk.CTkToplevel(self.window); dialog.title(f"Releases — {identifier}"); dialog.geometry("620x480"); dialog.configure(fg_color=BG)
            from ui.motion import animate_popup; animate_popup(dialog)
            content = ctk.CTkTextbox(dialog, fg_color=BG_DEEPEST, font=font("small", mono=True), corner_radius=10, border_width=1, border_color=BORDER); content.pack(fill="both", expand=True, padx=12, pady=12)
            for item in items: content.insert("end", f"{item['tag']} — {item['name']}\n{item['published_at']}\n" + "\n".join(f"  • {a['name']} ({a['size']} bytes)" for a in item['assets']) + "\n\n")
            content.configure(state="disabled"); self.status.configure(text=f"{len(items)} release(s) alleen ter beoordeling geladen.", text_color=CYAN)
        self.background(lambda: github_releases(identifier), show)

    def toggle_approval(self):
        if not self.require_selection(): return
        approved = not self.selected.get("approved", False); approve_candidate(self.selected["identifier"], approved); self.selected["approved"] = approved; self.render_catalog(); self.select(self.selected); self.status.configure(text="Kandidaat handmatig goedgekeurd." if approved else "Goedkeuring ingetrokken.", text_color=CYAN)

    def stage(self):
        if not self.require_selection(): return
        if not self.selected.get("approved"): self.status.configure(text="Eerst handmatig goedkeuren; daarna wordt alleen een downloadmanifest klaargezet.", text_color=DANGER); return
        try: path = stage_download(self.selected["identifier"], self.selected["url"])
        except (PermissionError, OSError) as error: self.status.configure(text=str(error), text_color=DANGER); return
        self.status.configure(text=f"Downloadmanifest veilig klaargezet: {path.name}. Er is niets gedownload of uitgevoerd.", text_color=CYAN)


def open_marwana_ai(app): return MarwanaAI(app)


class MarwanaAIChat:
    """Responsive chat UI for a pre-existing local Ollama installation."""
    def __init__(self, parent):
        self.window = ctk.CTkToplevel(parent)
        self.window.title("MarwanAI // Lokale chat")
        self.window.geometry("820x660")
        self.window.minsize(650, 500)
        self.window.configure(fg_color=BG)
        from ui.motion import fade_in; fade_in(self.window, steps=8)
        self.history = load_chat_history()
        self.sending = False
        self.cancel_event = None
        self.stream_queue = None
        self._poll_job = None
        self._closing = False
        self._active_model = None
        self._build()
        self.refresh_models()
        self.render_history()
        self.window.protocol("WM_DELETE_WINDOW", self._close)

    def _build(self):
        header = ctk.CTkFrame(self.window, fg_color=BG_DEEPEST, height=60, corner_radius=0)
        header.pack(fill="x")
        ctk.CTkFrame(header, height=1, fg_color=BORDER, corner_radius=0).pack(fill="x", side="bottom")
        ctk.CTkLabel(header, text="◉", font=font("heading", "bold"), text_color=CYAN).pack(side="left", padx=(16, 8), pady=14)
        ctk.CTkLabel(header, text="MarwanAI — Lokale Ollama-chat", font=font("heading", "bold"), text_color=TEXT).pack(side="left")
        primary(header, "Geschiedenis wissen", self.clear_history, width=135).pack(side="right", padx=16, pady=11)
        top = ctk.CTkFrame(self.window, fg_color="transparent")
        top.pack(fill="x", padx=16, pady=(14, 6))
        ctk.CTkLabel(top, text="Model", text_color=MUTED).pack(side="left")
        self.model = ctk.CTkOptionMenu(top, values=["Geen model beschikbaar"], width=240, height=34,
                                          fg_color=PANEL, button_color=PANEL_HOVER, text_color=TEXT, font=font("small"))
        self.model.pack(side="left", padx=8); self.model.configure(command=self._model_changed)
        primary(top, "Modellen verversen", self.refresh_models, width=140).pack(side="left")
        self.status = ctk.CTkLabel(self.window, text="Lokale Ollama-status wordt gecontroleerd…", text_color=MUTED, anchor="w")
        self.status.pack(fill="x", padx=18, pady=(0, 6))
        self.diagnostics = ctk.CTkLabel(self.window, text="Diagnostiek: nog geen lokale meting.", text_color=MUTED,
                                        anchor="w", justify="left", font=font("micro"))
        self.diagnostics.pack(fill="x", padx=18, pady=(0, 6))
        # Segoe UI provides a reliable Windows fallback chain for common emoji.
        self.messages = ctk.CTkTextbox(self.window, fg_color=BG_DEEPEST, text_color=TEXT, font=font("body"), wrap="word", corner_radius=12, border_width=1, border_color=BORDER)
        self.messages.pack(fill="both", expand=True, padx=16, pady=(0, 10)); self.messages.configure(state="disabled")
        compose = ctk.CTkFrame(self.window, fg_color="transparent")
        compose.pack(fill="x", padx=16, pady=(0, 16))
        self.input = ctk.CTkTextbox(compose, height=76, fg_color=PANEL, text_color=TEXT, wrap="word", corner_radius=10, border_width=1, border_color=BORDER)
        self.input.pack(side="left", fill="both", expand=True, padx=(0, 8)); self.input.bind("<Control-Return>", lambda _event: self.send())
        from core import text_limits
        text_limits.guard_paste(self.input, "ai_prompt")
        ai_counter = ctk.CTkLabel(compose, text="", font=font("micro"), text_color=MUTED, anchor="e")
        ai_counter.pack(side="right", padx=(4, 0))
        text_limits.attach_counter(self.input, ai_counter, "ai_prompt")
        self.send_button = primary(compose, "Versturen", self.send, width=105)
        self.send_button.pack(side="left", fill="y")
        self.stop_button = ctk.CTkButton(compose, text="Stop", width=70, fg_color=DANGER_SOFT,
                                          hover_color=DANGER_SOFT, command=self.stop, state="disabled")
        self.stop_button.pack(side="left", fill="y", padx=(6, 0))
        ctk.CTkLabel(self.window, text="Ctrl+Enter verstuurt. Gesprekken blijven lokaal op deze computer.", text_color=MUTED, font=font("micro")).pack(anchor="w", padx=18, pady=(0, 10))

    def refresh_models(self):
        available, models, message = ollama_status()
        names = [item["name"] for item in models]
        self.model.configure(values=names or ["Geen model beschikbaar"])
        self.model.set(names[0] if names else "Geen model beschikbaar")
        self._active_model = names[0] if names else None
        self.status.configure(text=message, text_color=CYAN if names else "#C6B895")
        self.send_button.configure(state="normal" if names else "disabled")

    def _model_changed(self, selected):
        previous = self._active_model
        self._active_model = selected
        if previous and previous != selected and not self.sending:
            # Releasing is a local memory action only, done off the UI thread.
            threading.Thread(target=lambda: unload_ollama_model(previous), daemon=True).start()
        metrics = latest_chat_diagnostics(selected)
        if metrics:
            self._show_diagnostics(metrics)

    def render_history(self):
        render_transcript(self.messages._textbox, self.history)

    def clear_history(self):
        self.history = []
        clear_chat_history()
        self.render_history()
        self.status.configure(text="Lokale gespreksgeschiedenis is gewist.", text_color=CYAN)

    def send(self):
        if self.sending:
            return
        text = self.input.get("1.0", "end-1c").strip()
        if not text:
            self.status.configure(text="Typ eerst een bericht.", text_color=DANGER)
            return
        from core import text_limits
        _chk = text_limits.validate_text(text, "ai_prompt")
        if not _chk.ok:
            self.status.configure(text=_chk.message, text_color=DANGER)
            return
        model = self.model.get()
        if model == "Geen model beschikbaar":
            self.refresh_models()
            return
        self.sending = True
        self._streamed_answer = ""
        self._stream_diagnostics = {}
        self.cancel_event = threading.Event()
        self.stream_queue = Queue()
        self.send_button.configure(state="disabled")
        self.stop_button.configure(state="normal")
        self.input.configure(state="disabled")
        self.status.configure(text=f"{model} genereert een antwoord…", text_color=CYAN)
        prior_history = list(self.history)
        self.messages.configure(state="normal")
        raw = self.messages._textbox
        raw.insert("end", f"Jij\n{text}\n\n", "user")
        raw.insert("end", "MarwanAI\n", "assistant")
        self.messages.see("end")
        self.messages.configure(state="disabled")

        def run():
            try:
                for fragment in ollama_chat_stream(model, prior_history, text, self.cancel_event, self._stream_diagnostics):
                    if self.cancel_event.is_set():
                        self.stream_queue.put(("stopped", None))
                        return
                    self.stream_queue.put(("chunk", fragment))
            except Exception as error:
                self.stream_queue.put(("error", error))
            else:
                self.stream_queue.put(("stopped" if self.cancel_event.is_set() else "done", None))
        threading.Thread(target=run, daemon=True).start()
        self._poll_stream(text)

    def _poll_stream(self, user_text):
        """Drain queued Ollama fragments on Tk's UI thread in small batches."""
        if not self.sending or self.stream_queue is None:
            return
        fragments, terminal = [], None
        try:
            while len(fragments) < 24:
                event, value = self.stream_queue.get_nowait()
                if event == "chunk":
                    fragments.append(value)
                else:
                    terminal = (event, value)
                    break
        except Empty:
            pass
        if fragments:
            text = "".join(fragments)
            self.messages.configure(state="normal")
            # During generation, append raw fragments only.  The completed
            # message is formatted once, preventing visual jumps and rebuilds.
            self.messages._textbox.insert("end", text)
            self.messages.see("end")
            self.messages.configure(state="disabled")
            self._streamed_answer = getattr(self, "_streamed_answer", "") + text
        if terminal:
            event, value = terminal
            if event == "done": self.finish_answer(user_text, getattr(self, "_streamed_answer", ""))
            elif event == "stopped": self.finish_stopped()
            else: self.finish_error(value)
            return
        try:
            self._poll_job = self.window.after(30, lambda: self._poll_stream(user_text))
        except Exception:
            # The managed window has been closed; the daemon worker owns no UI.
            self.stop()

    def stop(self):
        """Cancel reception of the live Ollama response; partial text is not saved."""
        if not self.sending:
            return
        if self.cancel_event:
            self.cancel_event.set()
        if not self._closing:
            self.status.configure(text="Generatie wordt gestopt…", text_color=MUTED)

    def _close(self):
        """Cancel UI polling first, so a closing chat never receives stale work."""
        self._closing = True
        if self.cancel_event:
            self.cancel_event.set()
        if self._poll_job:
            try:
                self.window.after_cancel(self._poll_job)
            except Exception:
                pass
            self._poll_job = None
        self.sending = False
        self.window.destroy()

    def finish_stopped(self):
        self.sending = False
        self.input.configure(state="normal")
        self.send_button.configure(state="normal")
        self.stop_button.configure(state="disabled")
        self.status.configure(text="Generatie gestopt. Het onvolledige antwoord is niet opgeslagen.", text_color=MUTED)
        self.messages.configure(state="normal")
        self.messages.insert("end", "\n[Generatie gestopt]\n\n")
        self.messages.configure(state="disabled")

    def finish_answer(self, user_text, answer):
        if not answer.strip():
            self.finish_error(RuntimeError("Ollama gaf geen tekstueel antwoord terug."))
            return
        self.history.extend(({"role": "user", "content": user_text}, {"role": "assistant", "content": answer}))
        save_chat_history(self.history)
        self.input.configure(state="normal")
        self.input.delete("1.0", "end")
        self.sending = False
        self.send_button.configure(state="normal")
        self.stop_button.configure(state="disabled")
        self.status.configure(text="Antwoord ontvangen van het lokale model.", text_color=CYAN)
        self._show_diagnostics(self._stream_diagnostics)
        # Render rich Markdown/LaTex only once the stream is complete.
        self.render_history()

    def _show_diagnostics(self, metrics):
        if not metrics:
            return
        if metrics.get("prompt_tokens") == 0 and metrics.get("backend") == "Conversation Intelligence (geen model)":
            self.diagnostics.configure(text="Diagnostiek · MarwanAI (Lokaal) · sociaal antwoord · 0 prompttokens · <0.01s (geen model)")
            return
        prompt = metrics.get("prompt_tokens") or f"~{metrics.get('estimated_prompt_tokens', '?')}"
        speed = metrics.get("generation_tokens_per_second")
        speed_text = f"{speed} tok/s" if speed is not None else "niet gerapporteerd"
        first = metrics.get("time_to_first_token_seconds")
        first_text = f"{first}s" if first is not None else "niet gerapporteerd"
        load = metrics.get("load_seconds")
        load_text = f"{load}s" if load is not None else "niet gerapporteerd"
        diag_text = (f"Diagnostiek · {metrics.get('model', '?')} · {metrics.get('backend', 'onbekend')} · "
                     f"context {metrics.get('context_size', '?')} · prompt {prompt} tokens · "
                     f"eerste token {first_text} · generatie {speed_text} · laden {load_text}")
        if metrics.get("math_verifier"):
            diag_text += f" · {metrics.get('math_verifier')}"
        self.diagnostics.configure(text=diag_text)

    def finish_error(self, error):
        self.sending = False
        self.input.configure(state="normal")
        available, models, message = ollama_status()
        self.send_button.configure(state="normal" if models else "disabled")
        self.stop_button.configure(state="disabled")
        detail = str(error) or message
        self.status.configure(text=f"AI niet beschikbaar: {detail}", text_color=DANGER)
