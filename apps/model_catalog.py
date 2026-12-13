"""G3.5.1/G3.5.2 — shared model catalog browser.

Used by Settings → AI Providers and by the in-chat "Meer modellen"
entry point. Pure UI shell around ``core.ai_catalog`` logic; all data
comes from live discovery (Ollama /api/tags, Gemini /models) — nothing
is hardcoded or invented.
"""
from __future__ import annotations

import threading

import customtkinter as ctk

from core import ai_catalog
from core.config import load_config, save_config
from core.i18n import tr
from ui.design import BG, DANGER, MUTED, PANEL, PANEL_HOVER, SUCCESS, TEXT
from ui.dialogs import open_dialog


def T(key, **values):
    return tr("settings." + key, **values)


def open_model_catalog(parent):
    """Open the catalog dialog as a transient of ``parent``."""
    dlg = open_dialog(parent, title=T("catalog_title"),
                      geometry="820x560", modal=False,
                      escape_closes=True, resizable=True,
                      minsize=(640, 480))
    dlg.configure(fg_color=BG)

    state = {"entries": [], "cloud_loaded": False}
    cat_labels = {c: T("cat_" + c) for c in ai_catalog.CATEGORIES}
    # G3.5.2-EXTRA: Gemini functional categories (agents/media entries
    # stay in "alle" for diagnostics but get no dedicated filter —
    # the app has no agent/media functionality to select them for).
    for slug in ("chat", "experimenteel", "gemma"):
        cat_labels[slug] = T("cat_" + slug)
    cat_labels["alle"] = T("filter_all")

    top = ctk.CTkFrame(dlg, fg_color="transparent")
    top.pack(fill="x", padx=14, pady=(12, 4))
    search_var = ctk.StringVar()
    prov_var = ctk.StringVar(value="alle")
    cat_var = ctk.StringVar(value="alle")
    vis_var = ctk.BooleanVar(value=False)
    sort_var = ctk.StringVar(value="name")

    ctk.CTkEntry(
        top, textvariable=search_var, width=200,
        placeholder_text=T("catalog_search")
    ).pack(side="left", padx=(0, 8))
    ctk.CTkOptionMenu(
        top, values=["alle", "ollama", "gemini"],
        variable=prov_var, width=100,
        command=lambda _v: render()
    ).pack(side="left", padx=(0, 8))
    ctk.CTkOptionMenu(
        top, values=list(cat_labels), variable=cat_var,
        width=120, command=lambda _v: render()
    ).pack(side="left", padx=(0, 8))
    ctk.CTkCheckBox(
        top, text=T("filter_vision"), variable=vis_var,
        command=lambda: render()
    ).pack(side="left", padx=(0, 8))
    ctk.CTkOptionMenu(
        top, values=["name", "size"], variable=sort_var,
        width=90, command=lambda _v: render()
    ).pack(side="left")
    search_var.trace_add("write", lambda *_a: render())

    label_to_cat = {v: k for k, v in cat_labels.items()}

    list_frame = ctk.CTkScrollableFrame(dlg, fg_color="transparent")
    list_frame.pack(fill="both", expand=True, padx=14, pady=6)
    status_lbl = ctk.CTkLabel(
        dlg, text="", font=("Segoe UI", 10), text_color=MUTED,
        anchor="w")
    status_lbl.pack(anchor="w", padx=14, pady=(0, 8))

    def _entry_line(e):
        bits = [e["provider"]]
        if e.get("size_gb"):
            bits.append(f"{e['size_gb']} GB")
        caps = [c for c in ("vision", "streaming", "thinking")
                if c in (e.get("capabilities") or [])]
        if caps:
            bits.append(", ".join(caps))
        if e.get("context_tokens"):
            bits.append(f"ctx {e['context_tokens']}")
        tier = e.get("free_tier")
        if e["provider"] == "gemini" and tier:
            bits.append(T("catalog_tier_" + tier))
        if e.get("ram_warning"):
            bits.append(T("catalog_ram_warning"))
        return " · ".join(bits)

    def render():
        for w in list_frame.winfo_children():
            w.destroy()
        ai = load_config().get("ai", {})
        cat_slug = label_to_cat.get(cat_var.get())
        entries = ai_catalog.filter_catalog(
            state["entries"],
            query=search_var.get(),
            provider=None if prov_var.get() == "alle"
            else prov_var.get(),
            category=None if cat_slug in (None, "alle")
            else cat_slug,
            vision_only=vis_var.get(),
            sort=sort_var.get())
        if not entries:
            ctk.CTkLabel(
                list_frame, text=T("catalog_empty"),
                text_color=MUTED).pack(anchor="w", pady=8)
            return
        for e in entries[:200]:
            row = ctk.CTkFrame(list_frame, fg_color="transparent")
            row.pack(fill="x", pady=1)
            fav = ai_catalog.is_favorite(
                ai, e["provider"], e["name"])
            star = "★" if fav else "☆"

            def _toggle(ev=e):
                cfg = load_config()
                a = cfg.setdefault("ai", {})
                ai_catalog.toggle_favorite(a, ev["provider"], ev["name"])
                save_config(cfg)
                render()

            ctk.CTkButton(
                row, text=star, width=30, height=24,
                fg_color="transparent", hover_color=PANEL_HOVER,
                text_color=SUCCESS if fav else MUTED,
                command=_toggle
            ).pack(side="left", padx=(0, 6))
            ctk.CTkLabel(
                row,
                text=f"{e['display'] or e['name']}  —  "
                     f"{_entry_line(e)}",
                font=("Segoe UI", 11), text_color=TEXT,
                anchor="w"
            ).pack(side="left", fill="x", expand=True)
            # G3.5.2-EXTRA: only chat-compatible Gemini models are
            # selectable — agents/media/non-streaming stay visible for
            # diagnostics but cannot be chosen for chat.
            if e["provider"] == "gemini" and \
                    "chat" in (e.get("categories") or []):
                def _select(ev=e):
                    cfg = load_config()
                    a = cfg.setdefault("ai", {})
                    a["cloud_model"] = ev["name"]
                    a["cloud_model_display"] = ev["display"]
                    save_config(cfg)
                    status_lbl.configure(
                        text=T("catalog_selected",
                               name=ev["display"] or ev["name"]),
                        text_color=SUCCESS)
                ctk.CTkButton(
                    row, text=T("catalog_use"), width=80,
                    height=24, fg_color=PANEL,
                    hover_color=PANEL_HOVER,
                    command=_select
                ).pack(side="right", padx=(6, 0))

    def load_local():
        status_lbl.configure(text=T("models_loading"), text_color=MUTED)

        def work():
            try:
                from core.ai_lab import ollama_models_detailed
                detailed = ollama_models_detailed()
                entries = ([] if detailed is None
                           else ai_catalog.local_catalog(detailed))
            except Exception:
                entries = []

            def _merge():
                state["entries"] = [
                    e for e in state["entries"]
                    if e["provider"] != "ollama"] + entries
                render()
                status_lbl.configure(
                    text=T("catalog_loaded",
                           local=len(entries),
                           cloud=len([e for e in state["entries"]
                                      if e["provider"] == "gemini"])),
                    text_color=MUTED)
            try:
                if dlg.winfo_exists():
                    dlg.after(0, _merge)
            except Exception:
                pass

        threading.Thread(target=work, daemon=True,
                         name="catalog-local").start()

    def load_cloud():
        status_lbl.configure(text=T("models_loading"), text_color=MUTED)

        def work():
            try:
                from core.ai_providers.gemini import GeminiProvider
                models = GeminiProvider().list_models()
                entries = ai_catalog.classify_gemini(models)["all"]
                caps = {m.name: {
                    "vision": bool(m.supports_vision),
                    "streaming": bool(m.supports_streaming)}
                    for m in models}
                cfg = load_config()
                cfg.setdefault("ai", {})["cloud_model_caps"] = caps
                save_config(cfg)
            except Exception:
                entries = []

            def _merge():
                state["cloud_loaded"] = True
                state["entries"] = [
                    e for e in state["entries"]
                    if e["provider"] != "gemini"] + entries
                render()
                status_lbl.configure(
                    text=T("catalog_loaded",
                           local=len([e for e in state["entries"]
                                      if e["provider"] == "ollama"]),
                           cloud=len(entries)),
                    text_color=MUTED)
            try:
                if dlg.winfo_exists():
                    dlg.after(0, _merge)
            except Exception:
                pass

        threading.Thread(target=work, daemon=True,
                         name="catalog-cloud").start()

    btns = ctk.CTkFrame(dlg, fg_color="transparent")
    btns.pack(fill="x", padx=14, pady=(0, 12))
    ctk.CTkButton(
        btns, text=T("catalog_refresh_local"), width=160,
        fg_color=PANEL, hover_color=PANEL_HOVER,
        command=load_local).pack(side="left", padx=(0, 8))
    ctk.CTkButton(
        btns, text=T("catalog_refresh_cloud"), width=160,
        fg_color=PANEL, hover_color=PANEL_HOVER,
        command=load_cloud).pack(side="left")

    load_local()
    return dlg
