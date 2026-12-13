"""ChatProvidersMixin — MarwanaChat-deelinterface.

G3 provider-/modelselectie, consent, badge, provider-worker.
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
from ui.chat_formatting import configure_tags, render_messages, render_transcript
from ui.design import BG, BG_ALT, BG_DEEPEST, CYAN, DANGER, DANGER_SOFT, MUTED, NAVY, PANEL, PANEL_ACTIVE, primary, TEXT



class ChatProvidersMixin:

    # ─── G3.5: provider consent & execution ─────────────────────────────

    # ─── G3.5.2: provider & model selection ────────────────────────────

    def _provider_choice_label(self):
        try:
            from core.ai_providers import chat_bridge as _b
            return _b.provider_choice_label(
                load_config().get("ai", {}).get("provider_mode"))
        except Exception:
            return "Automatisch"

    def _on_provider_pick(self, label):
        """Persist the provider choice — affects the NEXT request only;
        a running generation keeps its plan snapshot."""
        try:
            from core.ai_providers import chat_bridge as _b
            from core.config import save_config
            save_config(_b.apply_provider_choice(label))
        except Exception:
            pass
        self._actual_provider = None
        self._sync_selector_state()
        self._update_provider_badge()
        hint = {
            "Lokaal": tr("marwanai.provider.desc_local"),
            "Cloud": tr("marwanai.provider.desc_cloud"),
            "Automatisch": tr("marwanai.provider.desc_auto"),
        }.get(label, "")
        self.connection.configure(text=hint, text_color=MUTED)

    def _sync_selector_state(self):
        """G3.5.3: toolbar follows the provider choice — the cloud-model
        picker is HIDDEN under Lokaal (not just disabled) and shown for
        Cloud/Automatisch. A running request keeps its plan snapshot."""
        try:
            from core.ai_providers import chat_bridge as _b
            show = _b.cloud_picker_visible(self.provider_var.get())
        except Exception:
            show = self.provider_var.get() != "Lokaal"
        try:
            if show:
                self.cloud_model_menu.pack(side="left", padx=(0, 4))
                self._refresh_cloud_model_menu()
            else:
                self.cloud_model_menu.pack_forget()
        except Exception:
            pass
        # Cloud selected but no model → explicit hint + catalog access.
        try:
            if self.provider_var.get() == "Cloud":
                ai = load_config().get("ai", {})
                if not (ai.get("cloud_model") or "").strip():
                    self.connection.configure(
                        text=tr("marwanai.provider.cloud_pick_model"),
                        text_color=MUTED)
        except Exception:
            pass

    def _refresh_cloud_model_menu(self):
        try:
            from core.ai_providers import chat_bridge as _b
            ai = load_config().get("ai", {})
            values, names = _b.cloud_model_menu_values(
                ai, discovered=self._cloud_discovered,
                names=self._cloud_model_names)
            self._cloud_model_names = names
            self.cloud_model_menu.configure(values=values)
            stored = (ai.get("cloud_model_display")
                      or ai.get("cloud_model") or "")
            cur = self.cloud_model_var.get()
            if cur not in values:
                self.cloud_model_var.set(
                    stored if stored in values else values[0])
            self._maybe_fetch_cloud_models()
        except Exception:
            pass

    def _maybe_fetch_cloud_models(self):
        """Lazy discovery — only once, only when cloud may be used."""
        if self._cloud_models_requested:
            return
        self._cloud_models_requested = True

        def work():
            try:
                from core.ai_providers.gemini import GeminiProvider
                models = GeminiProvider().list_models()
                self._cloud_discovered = models
                caps = {m.name: {
                    "vision": bool(m.supports_vision),
                    "streaming": bool(m.supports_streaming)}
                    for m in models}
                cfg = load_config()
                cfg.setdefault("ai", {})["cloud_model_caps"] = caps
                save_config(cfg)
            except Exception:
                self._cloud_discovered = []
            try:
                self.window.after(0, self._refresh_cloud_model_menu)
            except Exception:
                pass

        threading.Thread(target=work, daemon=True,
                         name="chat-cloud-models").start()

    def _on_cloud_model_pick(self, display):
        if display == "Meer modellen…":
            try:
                from apps.model_catalog import open_model_catalog
                open_model_catalog(self.window)
            except Exception:
                pass
            ai = load_config().get("ai", {})
            stored = (ai.get("cloud_model_display")
                      or ai.get("cloud_model") or "— geen —")
            self.cloud_model_var.set(stored or "— geen —")
            return
        try:
            from core import ai_catalog
            api, disp = ai_catalog.cloud_model_choice(
                display, self._cloud_model_names,
                empty_labels=("— geen —", "Automatisch"))
            cfg = load_config()
            a = cfg.setdefault("ai", {})
            a["cloud_model"] = api
            a["cloud_model_display"] = disp
            save_config(cfg)
            self._actual_provider = None
            self._update_provider_badge()
        except Exception:
            pass

    def _update_provider_badge(self):
        """Refresh the compact provider indicator. Shows the CONFIGURED
        route, or — after a finished generation — the ACTUAL provider
        and model the router really used (G3.5.2)."""
        try:
            from core.ai_catalog import provider_status_snapshot
            ai = load_config().get("ai", {})
            snap = provider_status_snapshot(ai)
            mode_lbl = {"local_only": tr("marwanai.provider.mode_local"), "cloud_only": tr("marwanai.provider.mode_cloud"),
                        "hybrid_auto": tr("marwanai.provider.mode_auto")}.get(
                snap["mode"], tr("marwanai.provider.mode_auto"))
            actual = getattr(self, "_actual_provider", None)
            if actual:
                prov = ("Ollama" if actual.get("provider") == "ollama"
                        else "Gemini")
                model = actual.get("model") or ""
                txt = f"{mode_lbl} · {prov}" + (
                    f" · {model}" if model else "")
            elif snap["mode"] == "local_only":
                txt = f"{tr('marwanai.provider.mode_local')} · Ollama · {snap['local_mode'] or 'auto'}"
            elif snap["mode"] == "cloud_only":
                m = snap["cloud_model_display"] or snap["cloud_model"]
                txt = (f"{tr('marwanai.provider.mode_cloud')} · Gemini · {m}" if m
                       else tr("marwanai.provider.cloud_no_model"))
            else:
                txt = tr("marwanai.provider.status_auto")
                if getattr(self, "_prefer_cloud", False):
                    txt += " · ☁"
            self.provider_badge.configure(text=txt)
        except Exception:
            pass

    def _toggle_prefer_cloud(self):
        self._prefer_cloud = not getattr(self, "_prefer_cloud", False)
        self._update_provider_badge()
        try:
            self.cloud_btn.configure(
                text_color=CYAN if self._prefer_cloud else MUTED)
        except Exception:
            pass
        self.connection.configure(
            text=(tr("marwanai.provider.cloud_requested")
                  if self._prefer_cloud else ""),
            text_color=MUTED)

    def _ask_cloud_consent(self, has_images=False):
        """Modal per-request consent before data may reach Gemini.
        ``has_images`` makes the dialog state explicitly that attached
        images will be uploaded (G3.6)."""
        result = {"ok": False}
        try:
            dlg = ctk.CTkToplevel(self.window)
        except Exception:
            return False
        dlg.title(tr("marwanai.provider.consent_title"))
        dlg.geometry("460x260")
        dlg.configure(fg_color=self._theme_config.get("sidebar", BG))
        try:
            dlg.transient(self.window)
            dlg.grab_set()
        except Exception:
            pass
        try:
            from core.ai_providers import chat_bridge as _bridge
            body = _bridge.cloud_consent_text(has_images=has_images)
        except Exception:
            body = tr("marwanai.provider.consent_body")
        ctk.CTkLabel(
            dlg, text=body,
            justify="left", wraplength=400,
            font=("Segoe UI", 12)).pack(anchor="w", padx=18, pady=(16, 10))
        # G3.5.3: explicit opt-in for STANDING consent — one click per
        # request otherwise. Revocable via Settings → AI Providers.
        remember = ctk.CTkCheckBox(
            dlg, text=tr("marwana_chat.remember_choice"),
            font=("Segoe UI", 11))
        remember.pack(anchor="w", padx=18)
        btns = ctk.CTkFrame(dlg, fg_color="transparent")
        btns.pack(pady=10)

        def _yes():
            result["ok"] = True
            if remember.get():
                try:
                    cfg = load_config()
                    cfg.setdefault("ai", {})[
                        "cloud_consent_persistent"] = True
                    save_config(cfg)
                except Exception:
                    pass
            dlg.destroy()

        def _no():
            dlg.destroy()

        ctk.CTkButton(btns, text=tr("marwana_chat.allow_gemini"), width=180,
                      command=_yes).pack(side="left", padx=8)
        ctk.CTkButton(btns, text=tr("marwana_chat.local_only"), width=140,
                      fg_color="transparent",
                      hover_color=self._theme_config.get("selected", PANEL),
                      command=_no).pack(side="left", padx=8)
        try:
            self.window.wait_window(dlg)
        except Exception:
            pass
        return result["ok"]

    def _work_provider(self, plan, history, full_message,
                       prepared_images, mode):
        """Run the provider router stream and translate events into the
        existing stream_queue contract (chunk/think/status/done/error)."""
        from core.ai_providers import router as _pr
        from core.ai_providers import chat_bridge as _bridge
        from core.ai_lab import chat_system_prompt
        # Zelfde systemprompt als het lokale pad (identiteit + quality +
        # didactiek/niveau). cloud_include_identity governing of het
        # identiteits-/geheugenblok meegestuurd wordt.
        try:
            _inc_id = bool(load_config().get("ai", {}).get(
                "cloud_include_identity", True))
        except Exception:
            _inc_id = True
        request = _bridge.build_provider_request(
            history, full_message,
            images=prepared_images or None,
            metadata={"cloud_consent": True},
            generation_options=mode,
            timeout=900 if prepared_images else 180,
            system=chat_system_prompt(full_message,
                                      include_identity=_inc_id))
        target = plan.primary
        try:
            self.stream_queue.put(("status", _bridge.provider_label(
                target.provider, target.model)))
        except Exception:
            pass
        terminal = False
        try:
            for kind, payload in _pr.stream(
                    plan, request, cancel_event=self.cancel_event):
                if self.cancel_event.is_set() and kind != "error":
                    self.stream_queue.put(("stopped", None))
                    return
                if kind == "chunk":
                    self.stream_queue.put(("chunk", payload))
                elif kind == "think":
                    self.stream_queue.put(("think", payload))
                elif kind == "status":
                    self.stream_queue.put(("status", payload))
                elif kind == "fallback":
                    self.stream_queue.put(("status",
                                           _bridge.fallback_label(payload)
                                           or tr("marwanai.provider.switched")))
                elif kind == "done":
                    terminal = True
                    self._provider_metrics = payload
                    self.stream_queue.put(("done", payload))
                    return
                elif kind == "error":
                    terminal = True
                    msg = getattr(payload, "message", None) or str(payload)
                    self.stream_queue.put(("error", msg))
                    return
        except Exception as error:
            self.stream_queue.put(("error", str(error)))
            return
        if not terminal:
            if self.cancel_event.is_set():
                self.stream_queue.put(("stopped", None))
            else:
                self.stream_queue.put(
                    ("error", tr("marwanai.provider.incomplete_response")))
