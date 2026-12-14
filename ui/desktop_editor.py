"""Desktop 3.0 — edit-mode controller: toolbar + widget library panel."""
from __future__ import annotations

import customtkinter as ctk

from core.desktop_layout import (
    PRESET_LABELS, PRESET_NAMES, available_widgets, categories,
    widget_def,
)
from ui import a11y, glass
from core.i18n import tr
from ui.design import (
    ACCENT, BG_ALT, BORDER, BORDER_STRONG, MUTED, PANEL, PANEL_ACTIVE,
    PANEL_HOVER, TEXT, font, primary, section_label, style_entry,
    style_scroll,
)

_STATUS_LABEL = {"stable": "Stabiel", "experimental": "Experimenteel",
                 "planned": "Binnenkort"}
_STATUS_COLOR = {"stable": MUTED, "experimental": "#C9A227",
                 "planned": MUTED}

# Human-readable permission names for the catalog "requirements" line.
_PERMISSION_LABEL = {
    "local_data": "lokale data",
    "system_metrics": "systeemstatistieken",
    "app_launch": "app-start",
    "network": "netwerk",
}


class DesktopEditor:
    """Shown only while the desktop is in edit mode."""

    def __init__(self, surface):
        self.surface = surface
        self.frame = surface.frame
        self.panel = None
        self._win = None
        self._build_toolbar()
        self.toolbar.place_forget()

    # ------------------------------------------------------------ toolbar

    def _build_toolbar(self):
        bar = ctk.CTkFrame(self.frame, fg_color=BG_ALT, corner_radius=0,
                           border_width=1, border_color=BORDER_STRONG, height=44)
        self.toolbar = bar
        ctk.CTkLabel(bar, text="BUREAUBLAAD BEWERKEN",
                     font=font("micro", "bold", mono=True),
                     text_color=ACCENT).pack(side="left", padx=(16, 20), pady=10)
        primary(bar, "Widget toevoegen", self.toggle_library,
                height=30).pack(side="left", padx=4)
        # Layout presets — real validated layouts, one authority
        # (core.desktop_layout.preset_layout) shared with tests.
        ctk.CTkOptionMenu(
            bar, values=[PRESET_LABELS[n] for n in PRESET_NAMES],
            width=150, height=30, corner_radius=8, font=font("small"),
            fg_color=PANEL, button_color=PANEL_HOVER,
            button_hover_color=PANEL_ACTIVE, text_color=TEXT,
            dropdown_fg_color=BG_ALT, dropdown_text_color=TEXT,
            dropdown_hover_color=PANEL_HOVER,
            command=self._apply_preset_label,
        ).pack(side="left", padx=4)
        primary(bar, "Annuleren", lambda: self.surface.exit_edit(commit=False),
                height=30, fg_color=PANEL, hover_color=PANEL_HOVER,
                text_color=TEXT).pack(side="left", padx=4)
        primary(bar, "Klaar", lambda: self.surface.exit_edit(commit=True),
                height=30).pack(side="right", padx=(4, 16))
        # place(), not pack(): the desktop frame already manages its
        # children with place() and Tk forbids mixing managers.
        bar.place(relx=0, rely=0, relwidth=1)

    def show(self):
        if not self.toolbar.winfo_ismapped():
            self.toolbar.place(relx=0, rely=0, relwidth=1)
        self._raise_layer_below()

    def hide(self):
        try:
            self.toolbar.place_forget()
        except Exception:
            pass
        self._close_library()

    def _close_library(self):
        win = self._win
        self._win = None
        if win is not None:
            try:
                win.destroy()
            except Exception:
                pass
        self.panel = None

    def _raise_layer_below(self):
        # The widget "layer" is the desktop frame itself now — lowering
        # it would hide the whole desktop. Widgets were placed before
        # the toolbar, so the toolbar already stacks above them.
        return

    # ------------------------------------------------------------ library

    def toggle_library(self):
        if self.panel is not None and self.panel.winfo_exists():
            self._close_library()
            return
        self._build_library()

    def _build_library(self):
        self._win, panel = glass.popup_window(
            self.surface.layer, level="elevated", width=300,
            radius=14, highlight=False, border_color=BORDER_STRONG)
        self.panel = panel
        header = ctk.CTkFrame(panel, fg_color="transparent")
        header.pack(fill="x", padx=14, pady=(14, 8))
        ctk.CTkLabel(header, text="Widgets", font=font("body", "bold"),
                     text_color=TEXT).pack(side="left")
        _lib_close = ctk.CTkButton(header, text="✕", width=26, height=24, corner_radius=6,
                      fg_color="transparent", hover_color=PANEL_HOVER,
                      text_color=MUTED, font=font("small"),
                      command=self.toggle_library)
        a11y.label_icon_button(_lib_close, tr("a11y.close"), tr("a11y.close_tip"))
        _lib_close.pack(side="right")
        # Catalog toolbar: free-text search + category filter. Both only
        # rebuild the list rows — the desktop itself is untouched.
        tools = ctk.CTkFrame(panel, fg_color="transparent")
        tools.pack(fill="x", padx=14, pady=(0, 6))
        self._cat_var = ctk.StringVar(value="Alle")
        search = ctk.CTkEntry(
            tools, placeholder_text="Widgets zoeken…", height=30,
            font=font("small"))
        style_entry(search, font=font("small"))
        search.pack(side="left", fill="x", expand=True, padx=(0, 6))
        cats = ["Alle"] + categories()
        ctk.CTkOptionMenu(
            tools, values=cats, variable=self._cat_var, width=110,
            height=30, font=font("small"),
            fg_color=PANEL, button_color=PANEL_HOVER,
            button_hover_color=PANEL_ACTIVE, text_color=TEXT,
            dropdown_fg_color=BG_ALT, dropdown_text_color=TEXT,
            dropdown_hover_color=PANEL_HOVER,
            command=lambda _v: self._refill_library(scroll),
        ).pack(side="left")
        search.bind("<KeyRelease>",
                    lambda _e: self._refill_library(scroll))
        scroll = ctk.CTkScrollableFrame(panel, fg_color="transparent")
        style_scroll(scroll)
        scroll.pack(fill="both", expand=True, padx=10, pady=(0, 12))
        self._lib_scroll = scroll
        self._lib_search = search
        self._refill_library(scroll)

        # Top-right of the monitor, ~80% height, clamped inside bounds —
        # physical px via the shared floating-panel helper.
        try:
            desk = getattr(self.surface, "desktop", None)
            bounds = desk.panel_bounds() if desk is not None else None
            height = int(bounds[3] * 0.80) if bounds else None
            glass.position_floating_panel(
                self._win, panel, anchor="top_right",
                gap=10, margin=14, bounds=bounds,
                width=glass.ctk_px(panel, 300), height=height,
                radius=14)
        except Exception:
            pass

    def _refill_library(self, scroll):
        """Rebuild catalog rows from the current search/filter state."""
        for child in scroll.winfo_children():
            child.destroy()
        query = self._lib_search.get().strip().casefold()
        cat = self._cat_var.get()
        present = {i["wid"] for i in self.surface.instances}
        for category in categories():
            if cat != "Alle" and category != cat:
                continue
            defs = [d for d in available_widgets()
                    if d.category == category]
            if query:
                defs = [d for d in defs
                        if query in (d.name + " " + d.description
                                     + " " + d.category).casefold()]
            if not defs:
                continue
            section_label(scroll, category, text_color=MUTED).pack(
                anchor="w", padx=6, pady=(10, 4))
            for defn in defs:
                self._library_row(scroll, defn, defn.id in present)
        if not scroll.winfo_children():
            ctk.CTkLabel(scroll, text="Geen widgets gevonden",
                         font=font("small"), text_color=MUTED).pack(
                pady=20)

    def _library_row(self, parent, defn, present):
        row = ctk.CTkFrame(parent, fg_color=PANEL, corner_radius=10,
                           border_width=1, border_color=BORDER)
        row.pack(fill="x", pady=3, padx=2)
        inner = ctk.CTkFrame(row, fg_color="transparent")
        inner.pack(fill="x", padx=10, pady=8)
        col = ctk.CTkFrame(inner, fg_color="transparent")
        col.pack(side="left", fill="x", expand=True)
        head = ctk.CTkFrame(col, fg_color="transparent")
        head.pack(fill="x")
        ctk.CTkLabel(head, text=defn.name, font=font("small", "bold"),
                     text_color=TEXT, anchor="w").pack(side="left")
        status = _STATUS_LABEL.get(defn.status, defn.status)
        ctk.CTkLabel(head, text=f"  ·  {status}",
                     font=font("micro"),
                     text_color=_STATUS_COLOR.get(defn.status, MUTED)
                     ).pack(side="left", pady=(3, 0))
        ctk.CTkLabel(col, text=defn.description, font=font("micro"),
                     text_color=MUTED, anchor="w", wraplength=170,
                     justify="left").pack(anchor="w")
        if defn.permissions:
            needs = ", ".join(_PERMISSION_LABEL.get(p, p)
                              for p in defn.permissions)
            ctk.CTkLabel(col, text=f"Toegang: {needs}",
                         font=font("micro"), text_color=MUTED,
                         anchor="w").pack(anchor="w")
        if not defn.implemented:
            ctk.CTkLabel(inner, text="Binnenkort", font=font("micro"),
                         text_color=MUTED).pack(side="right", padx=6)
        elif present and not defn.allow_multiple:
            ctk.CTkLabel(inner, text="Toegevoegd", font=font("micro"),
                         text_color=MUTED).pack(side="right", padx=6)
        else:
            primary(inner, "Toevoegen", lambda d=defn: self._add(d.id),
                    height=26, width=84).pack(side="right", padx=4)

    def _restore_default(self):
        try:
            self.surface.restore_default()
        except Exception:
            pass

    def _apply_preset_label(self, label: str) -> None:
        name = next((n for n in PRESET_NAMES
                     if PRESET_LABELS[n] == label), None)
        if name is not None:
            self._apply_preset(name)

    def _apply_preset(self, name: str) -> None:
        try:
            self.surface.apply_preset(name)
        except Exception:
            pass

    def _add(self, widget_id):
        inst = self.surface.add(widget_id)
        if inst is not None:
            wf = self.surface.widgets.get(inst["iid"])
            if wf is not None:
                try:
                    wf.set_edit(True)
                except Exception:
                    pass
            self.toggle_library()  # close panel, refresh state next open
