"""MarwanaOS Whiteboard 1.0 — UI Shell v2 (GeoGebra Notes Ergonomics).
Implements the modern mathematical workspace layout:
- Left Vertical Floating Toolbar (Select, Pen, Highlighter, Eraser, Shapes, Geometry, Text, Formula, Insert)
- Top Minimal Bar (Menu, Title, Undo/Redo, Zoom controls, Settings)
- Right Pages Sidebar (Cards list, Page reordering/switching, Add Page floating button)
- Contextual Property Bar (Color swatches, Stroke width, Opacity)
- Infinite Mathematical Canvas Viewport
"""
from __future__ import annotations
import copy
import hashlib
import json
import math
from pathlib import Path
import sys
import tkinter as tk
from tkinter import Canvas, filedialog, messagebox
from typing import Any, Callable
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import customtkinter as ctk
from core.whiteboard.algebra_engine import AlgebraEngine, SolveResult
from core.whiteboard.document import PageBackground, WhiteboardDocument, WhiteboardPage
from core.whiteboard.geometry_solver import GeometryDependencyGraph, GeometrySolver
from core.whiteboard.history import (
    AddObjectCommand,
    AddObjectsCommand,
    AddPageCommand,
    ChangeBackgroundCommand,
    ChangePropertiesCommand,
    CompositeCommand,
    RemoveObjectCommand,
    RemoveObjectsCommand,
    RemovePageCommand,
    ReorderPagesCommand,
    TransformObjectsCommand,
    WhiteboardHistory,
)
from core.whiteboard.math_parser import SafeFunctionParser
from core.whiteboard.models import (
    AlgebraBlockObject,
    EllipseObject,
    FunctionPlotObject,
    GeometryObject,
    LineObject,
    MathFormulaObject,
    PointObject,
    PolygonObject,
    RectangleObject,
    StrokeObject,
    TextObject,
)
from core.whiteboard.persistence import DocumentStatus, WhiteboardPersistence
from core.whiteboard.renderer import CanvasRenderer
try:
    from core.window_manager import register_window
except ImportError:
    register_window = None
from core.whiteboard.selection import SelectionManager
from core.whiteboard.viewport import ViewportController
# -----------------------------------------------------------------------------
# Color Palette: Clean Light Scientific (GeoGebra Notes Aesthetic)
# -----------------------------------------------------------------------------
# Global tooltip helper
# ------------------------------------------------------------
# Creates a single shared tooltip window that can be attached to any widget.
# The tooltip appears after a short hover delay (default 500 ms) and hides
# when the mouse leaves, the widget is clicked, or the widget is destroyed.
# It uses `widget.bind(..., add="+")` so existing bindings are preserved.
# ------------------------------------------------------------
_tooltip_window: tk.Toplevel | None = None
_tooltip_after_id: str | None = None


def add_tooltip(widget: tk.Widget, message: str, delay: int = 500) -> None:
    """Attach a tooltip to *widget*.
    Args:
        widget: The Tkinter widget that should display a tooltip on hover.
        message: Text shown inside the tooltip.
        delay: Hover time in milliseconds before the tooltip appears.
    """
    global _tooltip_window, _tooltip_after_id

    def show_tooltip(event: tk.Event | None = None) -> None:
        global _tooltip_window
        # Create tooltip window if it doesn't exist
        if _tooltip_window is None or not _tooltip_window.winfo_exists():
            _tooltip_window = tk.Toplevel(widget)
            _tooltip_window.wm_overrideredirect(True)
            _tooltip_window.attributes('-topmost', True)
            label = tk.Label(_tooltip_window, text=message,
                             background="#333333", foreground="#FFFFFF",
                             relief="solid", borderwidth=1,
                             font=("Segoe UI", 9))
            label.pack(ipadx=4, ipady=2)
        # Position near the mouse cursor, clamp to screen bounds
        x = widget.winfo_rootx() + widget.winfo_width() // 2
        y = widget.winfo_rooty() + widget.winfo_height() + 4
        screen_w = widget.winfo_screenwidth()
        screen_h = widget.winfo_screenheight()
        # Ensure tooltip stays within screen
        tip_w = _tooltip_window.winfo_reqwidth()
        tip_h = _tooltip_window.winfo_reqheight()
        if x + tip_w > screen_w:
            x = screen_w - tip_w - 2
        if y + tip_h > screen_h:
            y = widget.winfo_rooty() - tip_h - 2
        _tooltip_window.geometry(f"+{x}+{y}")

    def schedule(event: tk.Event | None = None) -> None:
        global _tooltip_after_id
        hide_tooltip()
        _tooltip_after_id = widget.after(delay, show_tooltip)

    def hide_tooltip(event: tk.Event | None = None) -> None:
        global _tooltip_after_id, _tooltip_window
        if _tooltip_after_id:
            widget.after_cancel(_tooltip_after_id)
            _tooltip_after_id = None
        if _tooltip_window and _tooltip_window.winfo_exists():
            _tooltip_window.destroy()
            _tooltip_window = None
    # Bind events without overwriting existing ones
    widget.bind("<Enter>", schedule, add="+")
    widget.bind("<Leave>", hide_tooltip, add="+")
    widget.bind("<ButtonPress>", hide_tooltip, add="+")
    widget.bind("<Destroy>", hide_tooltip, add="+")
PALETTE = {
    "bg_window": "#F8F9FB",        # Soft light gray background
    "top_bar": "#FFFFFF",          # Pure white header bar
    "sidebar": "#FAFAFB",          # Light gray sidebar
    "toolbar": "#FFFFFF",          # White floating toolbar background
    "card_bg": "#FFFFFF",          # Page card background
    "card_active": "#F5F3FF",      # Soft lavender active card fill
    "card_border_active": "#7C3AED", # Purple active card border
    "card_border_idle": "#E5E7EB", # Light border
    "accent": "#7C3AED",           # Primary accent
    "accent_hover": "#6D28D9",     # Darker accent on hover
    "btn_bg": "#F3F4F6",           # Neutral button background
    "btn_hover": "#E5E7EB",        # Light hover background
    "text_main": "#1F2937",        # Dark main text
    "text_muted": "#6B7280",       # Muted secondary text
    "canvas_bg": "#FFFFFF",        # Canvas background
}


def build_initial_notebook() -> WhiteboardDocument:
    """Build initial single-page notebook with a clean blank canvas."""
    doc = WhiteboardDocument(title="MarwanaOS Wiskunde Notities")
    p1 = doc.pages[0]
    p1.name = "Pagina 1"
    p1.background = PageBackground(bg_type="blank", show_axes=False)
    doc.active_page_index = 0
    return doc


class ModernWhiteboardApp:
    """Complete Whiteboard UI Shell v2 matching GeoGebra Notes ergonomic design."""

    def __init__(self, parent: ctk.CTk | ctk.CTkToplevel | None = None) -> None:
        self.doc = build_initial_notebook()
        self.selection_mgr = SelectionManager()
        self.viewport = ViewportController(zoom=1.0, offset_x=0.0, offset_y=0.0)
        # Per-page viewport state (Whiteboard 2.0): one ViewportController per page ID,
        # with serializable snapshots stored on WhiteboardPage.viewport_state.
        self._viewports: dict[str, ViewportController] = {}
        self._viewport_page_id: str | None = None
        self._view_version: int = 0
        # Autosave / recovery state
        self._autosave_job: str | None = None
        self.AUTOSAVE_DELAY_MS: int = 2000
        self._autosaved_sig: tuple | None = None
        self._fp_version: int = -1
        self._fp_hash: str | None = None
        self._direct_mutation_version: int = 0
        self.history = WhiteboardHistory(max_depth=50)
        self.doc_status = DocumentStatus.NEW
        self.save_path: Path | None = None
        self.current_tool: str = "select"  # select, pen, highlighter, eraser, shapes, geometry, text, math
        self.pen_color: str = "#1E293B"     # Elegant dark charcoal default pen
        self.pen_width: float = 2.5
        self.highlighter_color: str = "#FDE047" # Bright highlighter yellow
        self.highlighter_width: float = 20.0
        self.eraser_radius: float = 16.0  # screen pixels
        self._eraser_cursor_id: int | None = None
        self._erased_objects_in_action: list[tuple[WhiteboardObject, int]] = []
        self._erased_new_strokes_in_action: list[WhiteboardObject] = []
        # Shape tool properties
        self.active_shape: str = "rect"  # "line", "arrow", "rect", "circle", "triangle"
        self.shape_stroke_color: str = "#7C3AED"
        self.shape_fill_color: str = ""   # empty string = no fill
        self.shape_stroke_width: float = 2.0
        # Transient shape creation state
        self._shape_drag_start: tuple[float, float] | None = None  # (wx, wy)
        self._shape_preview_item_id: int | None = None
        # Selection transform state
        self._selection_drag_mode: str | None = None  # "move", "box_select", "handle"
        self._selection_drag_start: tuple[float, float] | None = None  # (wx, wy)
        self._selection_active_handle: Any = None
        self._transform_initial_states: list[tuple[str, dict[str, Any]]] = []
        # Geometry Construction Engine & Dependency Graph
        self.geo_graph = GeometryDependencyGraph()
        self.active_geo_tool: str = "point"  # "point", "segment", "line", "midpoint", "perpendicular", "parallel", "pbisector", "bisector", "angle", "circle"
        self._geo_collected_anchors: list[PointObject] = []
        self._rebuild_geometry_graph()
        # Dynamic Function Parameters & Slider Animation State
        self.active_parameters: dict[str, float] = {}
        self.param_ranges: dict[str, tuple[float, float, float]] = {}  # name -> (min_val, max_val, step)
        self.animating_params: set[str] = set()
        self.param_anim_directions: dict[str, float] = {}  # name -> 1.0 or -1.0
        self._param_anim_job: str | None = None
        self.slider_widgets: dict[str, dict[str, Any]] = {}
        # In-progress stroke capturing
        self._current_stroke_points: list[tuple[float, float]] = []
        self._current_stroke_screen_pts: list[tuple[float, float]] = []
        self._current_preview_item_id: int | None = None
        self._pan_drag_start: tuple[float, float] | None = None
        self._space_down: bool = False
        self._page_sidebar_visible: bool = True
        # Initialize window
        if parent is None:
            ctk.set_appearance_mode("light")
            self.root = ctk.CTk()
            self.root.title("MarwanaOS // Wiskunde Notities")
            self.root.geometry("1440x900")
            self.root.minsize(1100, 700)
            self.root.configure(fg_color=PALETTE["bg_window"])
        else:
            self.root = ctk.CTkToplevel(parent)
            self.root.title("MarwanaOS // Wiskunde Notities")
            self.root.geometry("1440x900")
            self.root.minsize(1100, 700)
            self.root.configure(fg_color=PALETTE["bg_window"])
            if register_window is not None:
                register_window(self.root, "WHITEBOARD")
        self._build_top_bar()
        self._build_main_layout()
        self._build_left_toolbar()
        self._build_context_ribbon()
        self._build_slider_panel()
        self._build_algebra_panel()
        self._build_pages_sidebar()
        self.renderer = CanvasRenderer(canvas=self.canvas, is_dark_mode=False)
        self.root.update_idletasks()
        self.viewport.reset(
            target_zoom=1.0,
            center_wx=300.0,
            center_wy=250.0,
            screen_w=self.canvas.winfo_width() or 1000,
            screen_h=self.canvas.winfo_height() or 700,
        )
        self._setup_keybindings()
        self.root.protocol("WM_DELETE_WINDOW", self._on_window_close)
        self._sync_viewport()
        self._refresh_page_cards()
        self.redraw()
        self._check_draft_recovery()

    # -------------------------------------------------------------------------
    # Top Bar (Clean & Minimal)

    # -------------------------------------------------------------------------

    def _build_top_bar(self) -> None:
        self.top_bar = ctk.CTkFrame(self.root, fg_color=PALETTE["top_bar"], height=52, corner_radius=0)
        self.top_bar.pack(fill="x", side="top")
        # Left section: Hamburger menu & Title
        self.btn_menu = ctk.CTkButton(
            self.top_bar, text="☰", width=36, height=36, fg_color="transparent",
            hover_color=PALETTE["btn_hover"], text_color=PALETTE["text_main"],
            font=ctk.CTkFont(size=18), command=self._show_document_menu,
        )
        self.btn_menu.pack(side="left", padx=(12, 6), pady=8)
        self.lbl_title = ctk.CTkLabel(
            self.top_bar, text="MarwanaOS  Wiskunde Notities",
            font=ctk.CTkFont(family="Segoe UI", size=15, weight="bold"),
            text_color=PALETTE["accent"],
        )
        self.lbl_title.pack(side="left", padx=6, pady=8)
        # Center/Controls: Undo / Redo
        ctk.CTkLabel(self.top_bar, text="│", text_color="#E5E7EB").pack(side="left", padx=8)
        self.btn_undo = ctk.CTkButton(
            self.top_bar, text="↩", width=36, height=32, fg_color="transparent",
            hover_color=PALETTE["btn_hover"], text_color=PALETTE["text_main"],
            font=ctk.CTkFont(size=16), command=self._on_undo,
        )
        self.btn_undo.pack(side="left", padx=2)
        self.btn_redo = ctk.CTkButton(
            self.top_bar, text="↪", width=36, height=32, fg_color="transparent",
            hover_color=PALETTE["btn_hover"], text_color=PALETTE["text_main"],
            font=ctk.CTkFont(size=16), command=self._on_redo,
        )
        self.btn_redo.pack(side="left", padx=2)
        # Center Zoom Controls ( -, 100%, +, Reset, Fit )
        ctk.CTkLabel(self.top_bar, text="│", text_color="#E5E7EB").pack(side="left", padx=8)
        self.btn_zoom_out = ctk.CTkButton(
            self.top_bar, text="−", width=32, height=32, fg_color="transparent",
            hover_color=PALETTE["btn_hover"], text_color=PALETTE["text_main"],
            font=ctk.CTkFont(size=16, weight="bold"), command=lambda: self._zoom_step(1.0 / 1.15),
        )
        self.btn_zoom_out.pack(side="left", padx=2)
        self.lbl_zoom = ctk.CTkLabel(
            self.top_bar, text="100%", width=46,
            font=ctk.CTkFont(family="Segoe UI", size=12, weight="bold"),
            text_color=PALETTE["text_main"],
        )
        self.lbl_zoom.pack(side="left", padx=2)
        self.btn_zoom_in = ctk.CTkButton(
            self.top_bar, text="+", width=32, height=32, fg_color="transparent",
            hover_color=PALETTE["btn_hover"], text_color=PALETTE["text_main"],
            font=ctk.CTkFont(size=16, weight="bold"), command=lambda: self._zoom_step(1.15),
        )
        self.btn_zoom_in.pack(side="left", padx=2)
        self.btn_zoom_fit = ctk.CTkButton(
            self.top_bar, text="⛶ Passend", width=80, height=32, fg_color=PALETTE["btn_bg"],
            hover_color=PALETTE["btn_hover"], text_color=PALETTE["text_main"],
            font=ctk.CTkFont(size=12), command=self._on_zoom_fit,
        )
        self.btn_zoom_fit.pack(side="left", padx=6)
        # Gear Settings button (Weergave-instellingen)
        self.btn_canvas_settings = ctk.CTkButton(
            self.top_bar, text="⚙", width=36, height=32, corner_radius=6,
            fg_color=PALETTE["btn_bg"],
            hover_color=PALETTE["btn_hover"], text_color=PALETTE["text_main"],
            font=ctk.CTkFont(size=16), command=self._show_canvas_settings_menu,
        )
        self.btn_canvas_settings.pack(side="left", padx=4)
        add_tooltip(self.btn_canvas_settings, "Weergave-instellingen (Rooster & Assenstelsel)")
        # Right Section: Save, Settings & Sidebar toggle
        self.btn_toggle_sidebar = ctk.CTkButton(
            self.top_bar, text="⊞ Pagina's", width=85, height=32, fg_color=PALETTE["btn_bg"],
            hover_color=PALETTE["btn_hover"], text_color=PALETTE["accent"],
            font=ctk.CTkFont(size=12, weight="bold"), command=self._toggle_page_sidebar,
        )
        self.btn_toggle_sidebar.pack(side="right", padx=(6, 14))
        self.btn_save = ctk.CTkButton(
            self.top_bar, text="Opslaan", width=80, height=32, fg_color=PALETTE["btn_bg"],
            hover_color=PALETTE["btn_hover"], text_color=PALETTE["text_main"],
            font=ctk.CTkFont(size=12), command=self._on_save,
        )
        self.btn_save.pack(side="right", padx=6)

    # -------------------------------------------------------------------------
    # Main Central Canvas & Layout Container

    # -------------------------------------------------------------------------

    def _build_main_layout(self) -> None:
        self.main_container = ctk.CTkFrame(self.root, fg_color="transparent")
        self.main_container.pack(fill="both", expand=True)
        # Center canvas area
        self.canvas_frame = ctk.CTkFrame(self.main_container, fg_color="transparent")
        self.canvas_frame.pack(side="left", fill="both", expand=True)
        self.canvas = Canvas(self.canvas_frame, bg=PALETTE["canvas_bg"], highlightthickness=0, cursor="crosshair")
        self.canvas.pack(fill="both", expand=True)
        # Canvas events
        self.canvas.bind("<Configure>", lambda e: self.redraw() if getattr(self, "renderer", None) is not None else None)
        self.canvas.bind("<Motion>", self._on_mouse_move)
        self.canvas.bind("<MouseWheel>", self._on_mouse_wheel)
        self.canvas.bind("<Button-2>", self._on_pan_start)
        self.canvas.bind("<B2-Motion>", self._on_pan_drag)
        self.canvas.bind("<ButtonRelease-2>", self._on_pan_end)
        self.canvas.bind("<Button-1>", self._on_canvas_press)
        self.canvas.bind("<B1-Motion>", self._on_canvas_drag)
        self.canvas.bind("<ButtonRelease-1>", self._on_canvas_release)

    # -------------------------------------------------------------------------
    # Floating Vertical Toolbar (Left) — Exact GeoGebra Notes Style

    # -------------------------------------------------------------------------

    def _build_left_toolbar(self) -> None:
        """Build the compact, GeoGebra Notes inspired vertical pill toolbar."""
        # Floating pill-shaped panel: moved down (y=65) with fully rounded top & bottom (corner_radius=26, width=52)
        self.toolbar = ctk.CTkFrame(
            self.canvas_frame,
            fg_color=PALETTE["toolbar"],
            width=52,
            corner_radius=26,
            border_width=1,
            border_color="#E5E7EB",
        )
        self.toolbar.place(x=16, y=65)

        from collections import OrderedDict
        # Clean mathematical tool groups with single, crisp icons
        groups: "OrderedDict[str, list[tuple[str, str, str]]]" = OrderedDict([
            (
                "Selectie",
                [
                    ("select", "↖", "Selecteren (V)"),
                    ("move", "✥", "Verplaatsen / Pannen (M)"),
                ],
            ),
            (
                "Tekenen",
                [
                    ("pen", "✎", "Pen & Handschrift (P)"),
                    ("highlighter", "🖍", "Markeerstift (H)"),
                    ("eraser", "🩹", "Wisser (E)"),
                ],
            ),
            (
                "Vormen & Meetkunde",
                [
                    ("shapes", "△", "Vormen (S)"),
                    ("geometry", "∠", "Meetkunde (G)"),
                ],
            ),
            (
                "Wiskunde & Algebra",
                [
                    ("formula", "∑", "Functies & Formules (F)"),
                    ("algebra", "🧮", "Algebra Workspace (A)"),
                ],
            ),
            (
                "Invoegen",
                [
                    ("insert", "🔗", "Invoegen (I)"),
                ],
            ),
        ])

        self.tool_buttons: dict[str, ctk.CTkButton] = {}

        def _add_separator():
            sep = ctk.CTkFrame(self.toolbar, height=1, width=32, fg_color="#E5E7EB", corner_radius=0)
            sep.pack(padx=8, pady=3)

        group_keys = list(groups.keys())
        for idx, (group_name, items) in enumerate(groups.items()):
            for tool_id, icon, tooltip in items:
                is_active = (tool_id == self.current_tool)
                btn = ctk.CTkButton(
                    self.toolbar,
                    text=icon,
                    width=38,
                    height=38,
                    corner_radius=19,
                    fg_color="#EDE9FE" if is_active else "transparent",
                    hover_color=PALETTE["btn_hover"],
                    text_color="#7C3AED" if is_active else "#4B5563",
                    font=ctk.CTkFont(family="Segoe UI Symbol", size=16, weight="bold"),
                    command=lambda tid=tool_id: self._on_toolbar_button_click(tid),
                )
                btn.pack(padx=7, pady=(6 if idx == 0 and tool_id == items[0][0] else 2))
                self.tool_buttons[tool_id] = btn
                add_tooltip(btn, tooltip)
            if idx < len(group_keys) - 1:
                _add_separator()

        # Add extra bottom padding so the bottom curve of the pill is beautiful and symmetric
        spacer = ctk.CTkFrame(self.toolbar, width=38, height=4, fg_color="transparent")
        spacer.pack(pady=(0, 4))

        self.more_popover: ctk.CTkToplevel | None = None

    def _build_context_ribbon(self) -> None:
        """Contextual floating toolbar positioned directly beside active tool."""
        self.context_ribbon = ctk.CTkFrame(
            self.canvas_frame,
            fg_color=PALETTE["toolbar"],
            height=38,
            corner_radius=19,
            border_width=1,
            border_color="#E5E7EB",
        )
        self.context_ribbon.place(x=16, y=14)

        self.ribbon_controls = ctk.CTkFrame(self.context_ribbon, fg_color="transparent")
        self.ribbon_controls.pack(fill="both", expand=True, padx=6, pady=2)

    def _build_slider_panel(self) -> None:
        """Card containing interactive sliders for dynamic function parameters."""
        self.slider_card = ctk.CTkFrame(
            self.canvas_frame,
            width=280,
            fg_color="#FFFFFF",
            corner_radius=12,
            border_width=1,
            border_color="#E5E7EB",
        )
        # Hidden initially; placed at top right of canvas when functions have parameters
        self._slider_panel_visible = False
        # Header with title and collapse toggle
        header = ctk.CTkFrame(self.slider_card, fg_color="transparent", height=30)
        header.pack(fill="x", padx=12, pady=(8, 4))
        lbl = ctk.CTkLabel(
            header,
            text="🎚 Parameters & Schuifregelaars",
            font=ctk.CTkFont(family="Segoe UI", size=11, weight="bold"),
            text_color="#7C3AED",
        )
        lbl.pack(side="left")
        btn_close = ctk.CTkButton(
            header,
            text="✕",
            width=20,
            height=20,
            corner_radius=10,
            fg_color="transparent",
            hover_color="#F3F4F6",
            text_color="#9CA3AF",
            command=self._hide_slider_panel,
        )
        btn_close.pack(side="right")
        # Container for parameter rows
        self.slider_container = ctk.CTkFrame(self.slider_card, fg_color="transparent")
        self.slider_container.pack(fill="both", expand=True, padx=10, pady=(0, 8))

    # -------------------------------------------------------------------------
    # Floating Algebra Workspace Panel (Dedicated Interactive Window)

    # -------------------------------------------------------------------------

    def _build_algebra_panel(self) -> None:
        """Card containing the full Algebra Workspace, Equation Solver and Step Explorer."""
        self.algebra_card = ctk.CTkFrame(
            self.canvas_frame,
            width=360,
            fg_color="#FFFFFF",
            corner_radius=12,
            border_width=1,
            border_color="#E5E7EB",
        )
        self._algebra_panel_visible = False
        # Header
        header = ctk.CTkFrame(self.algebra_card, fg_color="transparent", height=32)
        header.pack(fill="x", padx=12, pady=(10, 4))
        lbl = ctk.CTkLabel(
            header,
            text="🧮 Algebra & Vergelijkingen",
            font=ctk.CTkFont(family="Segoe UI", size=13, weight="bold"),
            text_color="#7C3AED",
        )
        lbl.pack(side="left")
        btn_close = ctk.CTkButton(
            header,
            text="✕",
            width=20,
            height=20,
            corner_radius=10,
            fg_color="transparent",
            hover_color="#F3F4F6",
            text_color="#9CA3AF",
            command=self._hide_algebra_panel,
        )
        btn_close.pack(side="right")
        # Scrollable body
        body = ctk.CTkScrollableFrame(self.algebra_card, fg_color="transparent", height=380)
        body.pack(fill="both", expand=True, padx=10, pady=(0, 8))
        # Mode Selector: Vergelijking, Ongelijkheid, Stelsel, Vereenvoudigen
        ctk.CTkLabel(body, text="Modus:", font=ctk.CTkFont(size=11, weight="bold"), text_color="#4B5563").pack(anchor="w", padx=2, pady=(4, 2))
        self.seg_algebra_mode = ctk.CTkSegmentedButton(
            body,
            values=["Vergelijking", "Ongelijkheid", "Stelsel", "Vereenvoudig"],
            selected_color="#7C3AED",
            selected_hover_color="#6D28D9",
            command=self._on_algebra_mode_changed,
        )
        self.seg_algebra_mode.set("Vergelijking")
        self.seg_algebra_mode.pack(fill="x", pady=(0, 8))
        # Input box
        ctk.CTkLabel(body, text="Wiskundige expressie(s):", font=ctk.CTkFont(size=11, weight="bold"), text_color="#4B5563").pack(anchor="w", padx=2, pady=(2, 2))
        self.txt_algebra_input = ctk.CTkTextbox(body, height=60, corner_radius=6, border_width=1, border_color="#D1D5DB", fg_color="#F9FAFB")
        self.txt_algebra_input.pack(fill="x", pady=(0, 6))
        self.txt_algebra_input.insert("1.0", "2x + 5 = 13")
        # Action Buttons
        btn_row = ctk.CTkFrame(body, fg_color="transparent")
        btn_row.pack(fill="x", pady=4)
        ctk.CTkButton(
            btn_row, text="= Bereken & Los Op", height=28, corner_radius=6,
            fg_color="#7C3AED", hover_color="#6D28D9", text_color="#FFFFFF",
            font=ctk.CTkFont(size=11, weight="bold"),
            command=self._on_solve_algebra_full,
        ).pack(side="left", fill="x", expand=True, padx=(0, 4))
        ctk.CTkButton(
            btn_row, text="📌 Naar Canvas", height=28, corner_radius=6,
            fg_color="#F3F4F6", hover_color="#E5E7EB", text_color="#374151",
            font=ctk.CTkFont(size=11),
            command=self._on_insert_algebra_to_canvas,
        ).pack(side="right", padx=(4, 0))
        # Results area
        ctk.CTkLabel(body, text="Oplossing:", font=ctk.CTkFont(size=11, weight="bold"), text_color="#4B5563").pack(anchor="w", padx=2, pady=(8, 2))
        self.lbl_algebra_result = ctk.CTkLabel(
            body, text="Voer een vergelijking in en klik op 'Bereken & Los Op'",
            font=ctk.CTkFont(family="Segoe UI", size=11, weight="bold"),
            text_color="#5B21B6",
            fg_color="#EDE9FE",
            corner_radius=6,
            padx=8, pady=6,
            justify="left",
            wraplength=310,
        )
        self.lbl_algebra_result.pack(fill="x", pady=(0, 6))
        # Steps details
        ctk.CTkLabel(body, text="Stapsgewijze uitwerking:", font=ctk.CTkFont(size=11, weight="bold"), text_color="#4B5563").pack(anchor="w", padx=2, pady=(4, 2))
        self.txt_algebra_steps = ctk.CTkTextbox(body, height=130, corner_radius=6, border_width=1, border_color="#E5E7EB", fg_color="#FAFAFA", font=ctk.CTkFont(family="Consolas", size=10))
        self.txt_algebra_steps.pack(fill="x", pady=(0, 4))
        self._last_algebra_result: SolveResult | None = None
        self._update_ribbon_ui()

    def _update_ribbon_ui(self) -> None:
        """Dynamically populate context ribbon controls depending on current_tool."""
        for child in self.ribbon_controls.winfo_children():
            child.destroy()

        tool_names = {
            "select": "Selecteren", "move": "Verplaatsen", "pen": "Pen", "highlighter": "Markeerstift",
            "eraser": "Wisser", "shapes": "Vormen", "geometry": "Meetkunde",
            "text": "Tekst", "formula": "Functie Plot", "algebra": "Algebra", "insert": "Invoegen",
        }
        lbl = ctk.CTkLabel(
            self.ribbon_controls,
            text=tool_names.get(self.current_tool, self.current_tool),
            font=ctk.CTkFont(family="Segoe UI", size=11, weight="bold"),
            text_color="#7C3AED",
        )
        lbl.pack(side="left", padx=(6, 8), pady=3)

        # Subtle vertical separator
        def _add_ribbon_sep():
            sep = ctk.CTkFrame(self.ribbon_controls, width=1, height=18, fg_color="#E5E7EB", corner_radius=0)
            sep.pack(side="left", padx=6, pady=6)

        if self.current_tool == "pen":
            _add_ribbon_sep()
            swatches = ["#1E293B", "#7C3AED", "#2563EB", "#16A34A", "#DC2626", "#EAB308"]
            for col in swatches:
                is_sel = (self.pen_color == col)
                ctk.CTkButton(
                    self.ribbon_controls, text="", width=18, height=18, corner_radius=9,
                    fg_color=col, hover_color=col,
                    border_width=2 if is_sel else 0,
                    border_color="#7C3AED" if is_sel else "#E5E7EB",
                    command=lambda c=col: self._set_pen_color(c),
                ).pack(side="left", padx=2, pady=5)

            _add_ribbon_sep()
            for w_label, w_val in [("Fijn", 1.8), ("Normaal", 3.0), ("Dik", 5.5)]:
                is_sel = (abs(self.pen_width - w_val) < 0.2)
                ctk.CTkButton(
                    self.ribbon_controls, text=w_label, width=46, height=24, corner_radius=12,
                    fg_color="#EDE9FE" if is_sel else "#F3F4F6",
                    hover_color="#DDD6FE" if is_sel else "#E5E7EB",
                    text_color="#7C3AED" if is_sel else "#374151",
                    font=ctk.CTkFont(size=10, weight="bold" if is_sel else "normal"),
                    command=lambda val=w_val: self._set_pen_width(val),
                ).pack(side="left", padx=2, pady=5)

        elif self.current_tool == "highlighter":
            _add_ribbon_sep()
            h_swatches = ["#FDE047", "#86EFAC", "#93C5FD", "#F472B6", "#FDBA74"]
            for col in h_swatches:
                is_sel = (self.highlighter_color == col)
                ctk.CTkButton(
                    self.ribbon_controls, text="", width=18, height=18, corner_radius=9,
                    fg_color=col, hover_color=col,
                    border_width=2 if is_sel else 0,
                    border_color="#7C3AED" if is_sel else "#E5E7EB",
                    command=lambda c=col: self._set_highlighter_color(c),
                ).pack(side="left", padx=2, pady=5)

            _add_ribbon_sep()
            for w_label, w_val in [("Smal", 12.0), ("Middel", 20.0), ("Breed", 32.0)]:
                is_sel = (abs(self.highlighter_width - w_val) < 0.5)
                ctk.CTkButton(
                    self.ribbon_controls, text=w_label, width=46, height=24, corner_radius=12,
                    fg_color="#EDE9FE" if is_sel else "#F3F4F6",
                    hover_color="#DDD6FE" if is_sel else "#E5E7EB",
                    text_color="#7C3AED" if is_sel else "#374151",
                    font=ctk.CTkFont(size=10, weight="bold" if is_sel else "normal"),
                    command=lambda val=w_val: self._set_highlighter_width(val),
                ).pack(side="left", padx=2, pady=5)

        elif self.current_tool == "shapes":
            _add_ribbon_sep()
            shape_items = [("rect", "▭ Rechthoek"), ("circle", "◯ Cirkel"), ("line", "╱ Lijn"), ("arrow", "→ Pijl"), ("triangle", "△ Driehoek")]
            for s_id, s_name in shape_items:
                is_sel = (self.active_shape == s_id)
                ctk.CTkButton(
                    self.ribbon_controls, text=s_name, height=24, corner_radius=12,
                    fg_color="#EDE9FE" if is_sel else "#F3F4F6",
                    hover_color="#DDD6FE" if is_sel else "#E5E7EB",
                    text_color="#7C3AED" if is_sel else "#374151",
                    font=ctk.CTkFont(size=10, weight="bold" if is_sel else "normal"),
                    command=lambda sid=s_id: self._set_active_shape(sid),
                ).pack(side="left", padx=2, pady=5)

            _add_ribbon_sep()
            shape_strokes = ["#7C3AED", "#1F2937", "#2563EB", "#DC2626", "#16A34A"]
            for col in shape_strokes:
                is_sel = (self.shape_stroke_color == col)
                ctk.CTkButton(
                    self.ribbon_controls, text="", width=16, height=16, corner_radius=8,
                    fg_color=col, hover_color=col,
                    border_width=2 if is_sel else 0,
                    border_color="#7C3AED" if is_sel else "#E5E7EB",
                    command=lambda c=col: self._set_shape_stroke(c),
                ).pack(side="left", padx=2, pady=6)

            _add_ribbon_sep()
            shape_fills = [("", "Geen"), ("#EDE9FE", "Paars"), ("#DBEAFE", "Blauw"), ("#FEF3C7", "Geel")]
            for f_val, f_lbl in shape_fills:
                is_sel = (self.shape_fill_color == f_val)
                ctk.CTkButton(
                    self.ribbon_controls, text=f_lbl, width=38, height=22, corner_radius=11,
                    fg_color="#EDE9FE" if is_sel else "#F3F4F6",
                    hover_color="#DDD6FE" if is_sel else "#E5E7EB",
                    text_color="#7C3AED" if is_sel else "#374151",
                    font=ctk.CTkFont(size=9, weight="bold" if is_sel else "normal"),
                    command=lambda fv=f_val: self._set_shape_fill(fv),
                ).pack(side="left", padx=1, pady=6)

        elif self.current_tool == "geometry":
            _add_ribbon_sep()
            geo_items = [
                ("point", "• Punt"), ("segment", "— Lijnstuk"), ("line", "⟷ Lijn"),
                ("midpoint", "M Midden"), ("perpendicular", "⟂ Loodlijn"),
                ("parallel", "∥ Parallel"), ("circle", "◯ Cirkel"), ("angle", "∡ Hoek")
            ]
            for gid, gname in geo_items:
                is_sel = (self.active_geo_tool == gid)
                ctk.CTkButton(
                    self.ribbon_controls, text=gname, height=24, corner_radius=12,
                    fg_color="#EDE9FE" if is_sel else "#F3F4F6",
                    hover_color="#DDD6FE" if is_sel else "#E5E7EB",
                    text_color="#7C3AED" if is_sel else "#374151",
                    font=ctk.CTkFont(size=10, weight="bold" if is_sel else "normal"),
                    command=lambda i=gid: self._set_active_geo_tool(i),
                ).pack(side="left", padx=1, pady=5)

        elif self.current_tool == "formula":
            _add_ribbon_sep()
            ctk.CTkLabel(self.ribbon_controls, text="f(x) =", font=ctk.CTkFont(family="Segoe UI", size=11, weight="bold"), text_color="#7C3AED").pack(side="left", padx=(2, 2))
            self.entry_function = ctk.CTkEntry(
                self.ribbon_controls, width=150, height=26, corner_radius=6,
                fg_color="#FFFFFF", border_color="#D1D5DB",
                text_color=PALETTE["text_main"], placeholder_text="bijv. a*x^2 + b",
                font=ctk.CTkFont(size=11)
            )
            self.entry_function.pack(side="left", padx=2, pady=5)
            self.entry_function.bind("<Return>", lambda e: self._on_add_function_plot())

            ctk.CTkButton(
                self.ribbon_controls, text="+ Plot", width=50, height=24, corner_radius=12,
                fg_color="#7C3AED", hover_color="#6D28D9",
                text_color="#FFFFFF", font=ctk.CTkFont(size=10, weight="bold"),
                command=self._on_add_function_plot,
            ).pack(side="left", padx=2, pady=5)

            ctk.CTkButton(
                self.ribbon_controls, text="📊 Analyse", width=62, height=24, corner_radius=12,
                fg_color="#F3F4F6", hover_color="#E5E7EB",
                text_color="#374151", font=ctk.CTkFont(size=10),
                command=self._on_analyze_functions,
            ).pack(side="left", padx=2, pady=5)

            ctk.CTkButton(
                self.ribbon_controls, text="📐 Assen", width=56, height=24, corner_radius=12,
                fg_color="#EDE9FE" if self.doc.active_page.background.show_axes else "#F3F4F6",
                hover_color="#DDD6FE" if self.doc.active_page.background.show_axes else "#E5E7EB",
                text_color="#7C3AED" if self.doc.active_page.background.show_axes else "#374151",
                font=ctk.CTkFont(size=10),
                command=self._toggle_axes,
            ).pack(side="left", padx=2, pady=5)

        elif self.current_tool == "algebra":
            _add_ribbon_sep()
            self.entry_algebra = ctk.CTkEntry(
                self.ribbon_controls, width=160, height=26, corner_radius=6,
                fg_color="#FFFFFF", border_color="#D1D5DB",
                text_color=PALETTE["text_main"], placeholder_text="bijv. 2x + 5 = 13",
                font=ctk.CTkFont(size=11)
            )
            self.entry_algebra.pack(side="left", padx=2, pady=5)
            self.entry_algebra.bind("<Return>", lambda e: self._on_solve_algebra_quick())

            ctk.CTkButton(
                self.ribbon_controls, text="= Los Op", width=58, height=24, corner_radius=12,
                fg_color="#7C3AED", hover_color="#6D28D9",
                text_color="#FFFFFF", font=ctk.CTkFont(size=10, weight="bold"),
                command=self._on_solve_algebra_quick,
            ).pack(side="left", padx=2, pady=5)

            ctk.CTkButton(
                self.ribbon_controls, text="📋 Werkruimte", width=78, height=24, corner_radius=12,
                fg_color="#F3F4F6", hover_color="#E5E7EB",
                text_color="#374151", font=ctk.CTkFont(size=10),
                command=self._toggle_algebra_panel,
            ).pack(side="left", padx=2, pady=5)

        elif self.current_tool == "select" and self.selection_mgr.has_selection:
            _add_ribbon_sep()
            sel_objs = self.selection_mgr.get_selected_objects(self.doc.active_page)
            ctk.CTkLabel(self.ribbon_controls, text=f"{len(sel_objs)} geselecteerd", font=ctk.CTkFont(size=10, weight="bold"), text_color="#7C3AED").pack(side="left", padx=(2, 4))

            for col in ["#7C3AED", "#1F2937", "#2563EB", "#DC2626", "#16A34A"]:
                ctk.CTkButton(
                    self.ribbon_controls, text="", width=16, height=16, corner_radius=8,
                    fg_color=col, hover_color=col,
                    command=lambda c=col: self._apply_color_to_selection(c),
                ).pack(side="left", padx=1, pady=6)

            ctk.CTkButton(
                self.ribbon_controls, text="🗑 Verwijder", width=68, height=24, corner_radius=12,
                fg_color="#FEE2E2", hover_color="#FECACA", text_color="#DC2626",
                font=ctk.CTkFont(size=10, weight="bold"),
                command=self._delete_selected_objects,
            ).pack(side="left", padx=(4, 2), pady=5)

        _add_ribbon_sep()
        self.combo_bg = ctk.CTkComboBox(
            self.ribbon_controls, values=["Raster", "Fijn", "Gelijnd", "Stippen", "Isometrisch", "Blanco"],
            command=self._on_change_background, width=90, height=24, fg_color="#F3F4F6",
            border_color="#D1D5DB", text_color=PALETTE["text_main"],
            font=ctk.CTkFont(size=10),
        )
        self.combo_bg.pack(side="left", padx=(2, 4), pady=5)
        self._sync_bg_combo()

    def _build_pages_sidebar(self) -> None:
        self.sidebar_frame = ctk.CTkFrame(self.main_container, fg_color=PALETTE["sidebar"], width=220, corner_radius=0)
        self.sidebar_frame.pack(side="right", fill="y")
        self.sidebar_frame.pack_propagate(False)
        # Sidebar Header
        top_sidebar = ctk.CTkFrame(self.sidebar_frame, fg_color="transparent", height=40)
        top_sidebar.pack(fill="x", padx=12, pady=(10, 4))
        lbl_pages = ctk.CTkLabel(
            top_sidebar, text="PAGINA'S",
            font=ctk.CTkFont(family="Segoe UI", size=12, weight="bold"),
            text_color=PALETTE["text_muted"],
        )
        lbl_pages.pack(side="left")
        # Scrollable list of page cards
        self.pages_scroll = ctk.CTkScrollableFrame(
            self.sidebar_frame, fg_color="transparent",
            scrollbar_button_color=PALETTE["btn_bg"],
            scrollbar_button_hover_color=PALETTE["btn_hover"],
        )
        self.pages_scroll.pack(fill="both", expand=True, padx=6, pady=6)
        # Floating Bottom "Add Page" Button
        self.btn_add_page = ctk.CTkButton(
            self.sidebar_frame, text="+ Pagina Toevoegen", height=38, corner_radius=8,
            fg_color=PALETTE["accent"], hover_color=PALETTE["accent_hover"],
            text_color=PALETTE["bg_window"], font=ctk.CTkFont(size=13, weight="bold"),
            command=self._on_add_page,
        )
        self.btn_add_page.pack(fill="x", padx=12, pady=12, side="bottom")

    def _refresh_page_cards(self) -> None:
        """Rebuild clean, modern page thumbnail cards in the right sidebar."""
        for child in self.pages_scroll.winfo_children():
            child.destroy()

        active_idx = self.doc.active_page_index
        for idx, page in enumerate(self.doc.pages):
            is_active = (idx == active_idx)
            card = ctk.CTkFrame(
                self.pages_scroll,
                fg_color="#F5F3FF" if is_active else "#FFFFFF",
                border_width=2 if is_active else 1,
                border_color="#7C3AED" if is_active else "#E5E7EB",
                corner_radius=8,
                height=76,
            )
            card.pack(fill="x", pady=4, padx=4)
            card.pack_propagate(False)

            # Header row: Page number pill + Title + More menu
            header = ctk.CTkFrame(card, fg_color="transparent", height=24)
            header.pack(fill="x", padx=8, pady=(6, 2))

            # Number badge
            num_badge = ctk.CTkLabel(
                header,
                text=str(idx + 1),
                width=20,
                height=20,
                corner_radius=10,
                fg_color="#EDE9FE" if is_active else "#F3F4F6",
                text_color="#7C3AED" if is_active else "#6B7280",
                font=ctk.CTkFont(family="Segoe UI", size=10, weight="bold"),
            )
            num_badge.pack(side="left")

            display_name = page.name if len(page.name) <= 16 else page.name[:14] + "…"
            lbl_name = ctk.CTkLabel(
                header,
                text=display_name,
                font=ctk.CTkFont(family="Segoe UI", size=11, weight="bold" if is_active else "normal"),
                text_color="#1F2937",
                anchor="w",
            )
            lbl_name.pack(side="left", padx=6, fill="x", expand=True)

            btn_page_menu = ctk.CTkButton(
                header,
                text="⋮",
                width=20,
                height=20,
                corner_radius=10,
                fg_color="transparent",
                hover_color="#E5E7EB",
                text_color="#6B7280",
                font=ctk.CTkFont(size=12, weight="bold"),
                command=lambda i=idx: self._show_page_context_menu(i),
            )
            btn_page_menu.pack(side="right")

            # Footer info: object count + background type
            bg_name_map = {"grid": "Raster", "fine_grid": "Fijn", "lined": "Gelijnd", "dotted": "Stippen", "isometric": "Isometrisch", "blank": "Blanco"}
            bg_label = bg_name_map.get(page.background.bg_type, page.background.bg_type)
            info_lbl = ctk.CTkLabel(
                card,
                text=f"{len(page.objects)} items • {bg_label}",
                font=ctk.CTkFont(family="Segoe UI", size=9),
                text_color="#6B7280",
                anchor="w",
            )
            info_lbl.pack(anchor="w", padx=10, pady=(2, 6))

            # Click bindings to activate page
            for wgt in (card, header, num_badge, lbl_name, info_lbl):
                wgt.bind("<Button-1>", lambda e, i=idx: self._set_active_page(i))

    def _on_toolbar_button_click(self, tool_id: str) -> None:
        """Handle clicks on the vertical toolbar buttons."""
        if tool_id == "fit":
            self._on_zoom_fit()
            return
        elif tool_id == "ruler":
            messagebox.showinfo("Liniaal & Passer", "Liniaal en passer modus geactiveerd.", parent=self.root)
            return
        elif tool_id == "more":
            self._show_tools_more_menu()
            return
        self._select_tool(tool_id)

    def _show_tools_more_menu(self) -> None:
        """Dropdown menu for more tools."""
        menu = tk.Menu(self.root, tearoff=0)
        menu.add_command(label="✎ Pen", command=lambda: self._select_tool("pen"))
        menu.add_command(label="🖍 Markeerstift", command=lambda: self._select_tool("highlighter"))
        menu.add_command(label="🩹 Wisser", command=lambda: self._select_tool("eraser"))
        menu.add_separator()
        menu.add_command(label="∠ Meetkundige Constructies", command=lambda: self._select_tool("geometry"))
        menu.add_command(label="∑ Wiskundige Formules & Plots", command=lambda: self._select_tool("formula"))
        menu.tk_popup(self.root.winfo_pointerx(), self.root.winfo_pointery())

    def _select_tool(self, tool_id: str) -> None:
        self.current_tool = tool_id
        for tid, btn in self.tool_buttons.items():
            is_cur = (tid == tool_id)
            btn.configure(
                fg_color="#EDE9FE" if is_cur else "transparent",
                text_color="#7C3AED" if is_cur else "#6B7280",
            )
        self._update_ribbon_ui()
        if tool_id == "move":
            self.canvas.configure(cursor="fleur")
        elif tool_id == "select":
            self.canvas.configure(cursor="arrow")
        else:
            self.canvas.configure(cursor="crosshair")

        if tool_id != "eraser":
            self.canvas.delete("eraser_cursor")
            self._eraser_cursor_id = None

    def _set_pen_color(self, color: str) -> None:
        self.pen_color = color
        self._update_ribbon_ui()

    def _set_pen_width(self, width: float) -> None:
        self.pen_width = width
        self._update_ribbon_ui()

    def _set_highlighter_color(self, color: str) -> None:
        self.highlighter_color = color
        self._update_ribbon_ui()

    def _set_highlighter_width(self, width: float) -> None:
        self.highlighter_width = width
        self._update_ribbon_ui()

    def _set_active_geo_tool(self, tool_id: str) -> None:
        self.active_geo_tool = tool_id
        self._geo_collected_anchors.clear()
        self._update_ribbon_ui()

    def _rebuild_geometry_graph(self) -> None:
        """Scan active page and reconstruct dependency graph between points and constructions."""
        self.geo_graph.clear()
        page = self.doc.active_page
        for obj in page.objects:
            if isinstance(obj, GeometryObject) and obj.anchor_ids:
                self.geo_graph.register_dependency(obj.id, obj.anchor_ids)

    def _recalculate_geometry_dependencies(self, modified_ids: list[str]) -> None:
        """Topologically recalculate all dependent constructions when root points move."""
        if not modified_ids:
            return
        page = self.doc.active_page
        dependents = self.geo_graph.get_dependents_topological(modified_ids)
        if not dependents:
            return
        lookup = {o.id: o for o in page.objects}
        for d_id in dependents:
            d_obj = lookup.get(d_id)
            if isinstance(d_obj, GeometryObject):
                GeometrySolver.solve_object(d_obj, lookup)

    def _handle_geometry_click(self, event: tk.Event) -> None:
        """Interactive geometry construction logic based on clicks."""
        wx, wy = self.viewport.screen_to_world(float(event.x), float(event.y))
        page = self.doc.active_page
        # Check if clicked an existing point object
        hit_pt: PointObject | None = None
        for obj in reversed(page.objects):
            if isinstance(obj, PointObject) and obj.hit_test(wx, wy, tolerance=8.0 / self.viewport.zoom):
                hit_pt = obj
                break
        if self.active_geo_tool == "point":
            # Create a new free geometric point
            existing_labels = {o.label for o in page.objects if isinstance(o, PointObject) and o.label}
            for code in range(ord('A'), ord('Z') + 1):
                lbl = chr(code)
                if lbl not in existing_labels:
                    break
            else:
                lbl = f"P{len(page.objects) + 1}"
            new_pt = PointObject(
                x=round(wx, 1),
                y=round(wy, 1),
                label=lbl,
                stroke="#7C3AED",
                radius=4.5,
            )
            cmd = AddObjectCommand(page_id=page.id, obj=new_pt, description=f"Punt {lbl}")
            self.history.execute(cmd, self.doc)
            self._refresh_page_cards()
            self.redraw()
            return
        # For multi-step constructions, require clicking existing points or auto-create anchor
        if hit_pt is None:
            # Auto-create point at click location to facilitate fast construction
            existing_labels = {o.label for o in page.objects if isinstance(o, PointObject) and o.label}
            for code in range(ord('A'), ord('Z') + 1):
                lbl = chr(code)
                if lbl not in existing_labels:
                    break
            else:
                lbl = f"P{len(page.objects) + 1}"
            hit_pt = PointObject(x=round(wx, 1), y=round(wy, 1), label=lbl, stroke="#7C3AED")
            self.history.execute(AddObjectCommand(page_id=page.id, obj=hit_pt, description=f"Punt {lbl}"), self.doc)
        self._geo_collected_anchors.append(hit_pt)
        self._update_ribbon_ui()
        # Check completion condition
        target_counts = {
            "segment": 2, "line": 2, "midpoint": 2, "circle": 2,
            "pbisector": 2, "perpendicular": 3, "parallel": 3,
            "bisector": 3, "angle": 3,
        }
        needed = target_counts.get(self.active_geo_tool, 2)
        if len(self._geo_collected_anchors) >= needed:
            anchors = list(self._geo_collected_anchors[:needed])
            self._geo_collected_anchors.clear()
            self._update_ribbon_ui()
            # Map UI tool to GeometryObject geo_type
            type_mapping = {
                "segment": "segment",
                "line": "line",
                "midpoint": "midpoint",
                "circle": "circle",
                "perpendicular": "perpendicular_line",
                "parallel": "parallel_line",
                "pbisector": "perpendicular_bisector",
                "bisector": "angle_bisector",
                "angle": "angle",
            }
            g_type = type_mapping.get(self.active_geo_tool, "segment")
            geo_obj = GeometryObject(
                geo_type=g_type,
                anchor_ids=[p.id for p in anchors],
                stroke="#7C3AED",
                stroke_width=2.0,
            )
            # Solve initial coords
            lookup = {o.id: o for o in page.objects}
            lookup[geo_obj.id] = geo_obj
            GeometrySolver.solve_object(geo_obj, lookup)
            # Register in dependency graph and history
            self.geo_graph.register_dependency(geo_obj.id, geo_obj.anchor_ids)
            cmd = AddObjectCommand(
                page_id=page.id,
                obj=geo_obj,
                description=f"Geometrie: {self.active_geo_tool}",
            )
            self.history.execute(cmd, self.doc)
            self._refresh_page_cards()
            self.redraw()

    def _toggle_axes(self) -> None:
        """Toggle coordinate system axes on active page."""
        page = self.doc.active_page
        old_bg = copy.deepcopy(page.background)
        new_bg = copy.deepcopy(page.background)
        new_bg.show_axes = not new_bg.show_axes
        cmd = ChangeBackgroundCommand(page.id, old_bg, new_bg, description="Assenstelsel schakelen")
        self.history.execute(cmd, self.doc)
        self._update_ribbon_ui()
        self.redraw()

    def _show_canvas_settings_menu(self) -> None:
        """Dropdown menu for view and canvas settings (Weergave-instellingen)."""
        menu = tk.Menu(self.root, tearoff=0, font=("Segoe UI", 10), bg="#FFFFFF", fg="#1F2937", activebackground="#EDE9FE", activeforeground="#7C3AED")
        
        # Menu Title Header (disabled label)
        menu.add_command(label="── Weergave-instellingen ──", state="disabled")
        menu.add_separator()

        page = self.doc.active_page
        cur_bg = page.background.bg_type.lower()
        has_axes = page.background.show_axes and cur_bg not in ("blank", "none", "white")

        # Roostertype options
        grid_options = [
            ("Raster (standaard)", "Raster", cur_bg in ("grid", "standard")),
            ("Fijn", "Fijn", cur_bg == "fine_grid"),
            ("Stippen", "Stippen", cur_bg == "dotted"),
            ("Isometrisch", "Isometrisch", cur_bg == "isometric"),
            ("Blanco", "Blanco", cur_bg in ("blank", "none", "white")),
        ]

        for display_name, internal_name, is_active in grid_options:
            prefix = "✓  " if is_active else "    "
            menu.add_command(
                label=f"{prefix}{display_name}",
                command=lambda b=internal_name: self._on_change_background(b),
            )

        menu.add_separator()

        # Assenstelsel toggle
        axes_label = "✓  Assenstelsel tonen" if has_axes else "    Assenstelsel tonen"
        menu.add_command(label=axes_label, command=self._toggle_axes)

        # Coordinate labels toggle
        if hasattr(self, "_toggle_axis_labels"):
            lbl_active = getattr(page.background, "show_axis_labels", True) and has_axes
            lbl_text = "✓  Coördinatenlabels" if lbl_active else "    Coördinatenlabels"
            menu.add_command(label=lbl_text, command=self._toggle_axis_labels)

        # Calculate popup position beneath the button
        try:
            x = self.btn_canvas_settings.winfo_rootx()
            y = self.btn_canvas_settings.winfo_rooty() + self.btn_canvas_settings.winfo_height() + 4
        except Exception:
            x = self.root.winfo_pointerx()
            y = self.root.winfo_pointery()

        menu.tk_popup(x, y)

    def _toggle_axis_labels(self) -> None:
        page = self.doc.active_page
        old_bg = copy.deepcopy(page.background)
        new_bg = copy.deepcopy(page.background)
        new_bg.show_axis_labels = not new_bg.show_axis_labels
        cmd = ChangeBackgroundCommand(page.id, old_bg, new_bg, description="Coördinatenlabels schakelen")
        self.history.execute(cmd, self.doc)
        self.redraw()

    def _on_add_function_plot(self) -> None:
        """Parse formula input, extract parameters, and plot function on active page."""
        raw_expr = self.entry_function.get().strip() if hasattr(self, "entry_function") else ""
        if not raw_expr:
            raw_expr = "a*x^2 + b*x + c"
        # Detect any free parameters in expression
        detected_params = SafeFunctionParser.extract_parameters(raw_expr)
        initial_param_vals: dict[str, float] = {}
        for p in detected_params:
            if p not in self.active_parameters:
                self.active_parameters[p] = 1.0
                self.param_ranges[p] = (-10.0, 10.0, 0.1)
            initial_param_vals[p] = self.active_parameters[p]
        try:
            # Test compile with active parameters
            SafeFunctionParser.parse_to_callable(raw_expr, parameters=initial_param_vals)
        except Exception as e:
            messagebox.showerror("Wiskundige Fout", f"Kan functie niet plotten:\n{e}", parent=self.root)
            return
        page = self.doc.active_page
        func_count = sum(1 for o in page.objects if isinstance(o, FunctionPlotObject))
        name_letter = chr(ord('f') + func_count) if func_count < 20 else f"f{func_count+1}"
        colors = ["#7C3AED", "#2563EB", "#DC2626", "#16A34A", "#D97706"]
        plot_color = colors[func_count % len(colors)]
        plot_obj = FunctionPlotObject(
            expression=raw_expr,
            name=name_letter,
            color=plot_color,
            stroke_width=2.5,
            parameters=dict(initial_param_vals),
        )
        cmd = AddObjectCommand(page_id=page.id, obj=plot_obj, description=f"Functie {name_letter}(x) = {raw_expr}")
        self.history.execute(cmd, self.doc)
        # Refresh slider panel if parameters exist
        self._refresh_sliders_ui()
        self._refresh_page_cards()
        self.redraw()

    # -------------------------------------------------------------------------
    # Interactive Slider & Parameter Panel Management

    # -------------------------------------------------------------------------

    def _refresh_sliders_ui(self) -> None:
        """Update or show the slider panel for all parameters across functions in the active page."""
        page = self.doc.active_page
        funcs = [o for o in page.objects if isinstance(o, FunctionPlotObject)]
        # Collect all parameters used across all function plots
        all_params = set()
        for f in funcs:
            extracted = SafeFunctionParser.extract_parameters(f.expression)
            all_params.update(extracted)
        if not all_params:
            self._hide_slider_panel()
            return
        # Ensure parameters are in dictionary
        for p in all_params:
            if p not in self.active_parameters:
                self.active_parameters[p] = 1.0
            if p not in self.param_ranges:
                self.param_ranges[p] = (-10.0, 10.0, 0.1)
        # Build / re-render slider rows
        for child in self.slider_container.winfo_children():
            child.destroy()
        self.slider_widgets.clear()
        sorted_params = sorted(all_params)
        for param in sorted_params:
            self._create_slider_row(param)
        self._show_slider_panel()

    def _create_slider_row(self, param: str) -> None:
        """Create a dedicated slider row for a parameter with manual input, play/pause and reset."""
        row = ctk.CTkFrame(self.slider_container, fg_color="#F9FAFB", corner_radius=8)
        row.pack(fill="x", pady=4, padx=2)
        min_val, max_val, step = self.param_ranges[param]
        curr_val = self.active_parameters[param]
        # Top row: Parameter name, value label, play button, reset button
        header_row = ctk.CTkFrame(row, fg_color="transparent")
        header_row.pack(fill="x", padx=8, pady=(4, 2))
        lbl_name = ctk.CTkLabel(
            header_row,
            text=f"{param} =",
            font=ctk.CTkFont(family="Segoe UI", size=13, weight="bold"),
            text_color="#7C3AED",
            width=25,
            anchor="w",
        )
        lbl_name.pack(side="left")
        # Value entry
        entry_val = ctk.CTkEntry(
            header_row,
            width=55,
            height=24,
            corner_radius=4,
            font=ctk.CTkFont(size=11),
            fg_color="#FFFFFF",
            border_color="#D1D5DB",
        )
        entry_val.insert(0, f"{curr_val:.2f}")
        entry_val.pack(side="left", padx=4)
        # Animation Play/Pause button
        is_playing = (param in self.animating_params)
        btn_anim = ctk.CTkButton(
            header_row,
            text="⏸" if is_playing else "▶",
            width=24,
            height=24,
            corner_radius=4,
            fg_color="#EDE9FE" if is_playing else "#F3F4F6",
            hover_color="#DDD6FE",
            text_color="#7C3AED",
            font=ctk.CTkFont(size=11),
            command=lambda p=param: self._toggle_param_animation(p),
        )
        btn_anim.pack(side="left", padx=2)
        # Reset button (back to 1.0)
        btn_reset = ctk.CTkButton(
            header_row,
            text="↺",
            width=24,
            height=24,
            corner_radius=4,
            fg_color="#F3F4F6",
            hover_color="#E5E7EB",
            text_color="#6B7280",
            font=ctk.CTkFont(size=12),
            command=lambda p=param: self._set_param_value(p, 1.0),
        )
        btn_reset.pack(side="left", padx=2)
        # Slider bar row
        slider_row = ctk.CTkFrame(row, fg_color="transparent")
        slider_row.pack(fill="x", padx=8, pady=(0, 6))
        lbl_min = ctk.CTkLabel(slider_row, text=f"{min_val:g}", font=ctk.CTkFont(size=9), text_color="#9CA3AF")
        lbl_min.pack(side="left")
        slider = ctk.CTkSlider(
            slider_row,
            from_=min_val,
            to=max_val,
            number_of_steps=int((max_val - min_val) / step),
            height=16,
            progress_color="#7C3AED",
            button_color="#7C3AED",
            button_hover_color="#6D28D9",
            command=lambda val, p=param: self._on_slider_moved(p, val),
        )
        slider.set(curr_val)
        slider.pack(side="left", fill="x", expand=True, padx=6)
        lbl_max = ctk.CTkLabel(slider_row, text=f"{max_val:g}", font=ctk.CTkFont(size=9), text_color="#9CA3AF")
        lbl_max.pack(side="left")
        # Entry return event
        entry_val.bind("<Return>", lambda e, p=param, ent=entry_val: self._on_entry_param_commit(p, ent))
        # Store widget references for live updates
        self.slider_widgets[param] = {
            "slider": slider,
            "entry": entry_val,
            "btn_anim": btn_anim,
        }

    def _show_slider_panel(self) -> None:
        """Place slider panel neatly on top-right of canvas."""
        self.slider_card.place(relx=1.0, y=20, x=-20, anchor="ne")
        self._slider_panel_visible = True

    def _hide_slider_panel(self) -> None:
        self.slider_card.place_forget()
        self._slider_panel_visible = False
        self._stop_all_param_animations()

    def _on_slider_moved(self, param: str, val: float) -> None:
        """Real-time slider drag handler."""
        val = round(val, 2)
        self._set_param_value(param, val, update_slider=False)

    def _on_entry_param_commit(self, param: str, entry: ctk.CTkEntry) -> None:
        try:
            val = float(entry.get().strip().replace(",", "."))
            self._set_param_value(param, val, update_slider=True)
        except ValueError:
            entry.delete(0, "end")
            entry.insert(0, f"{self.active_parameters[param]:.2f}")

    def _set_param_value(self, param: str, value: float, update_slider: bool = True) -> None:
        """Update parameter value across all functions on page and trigger canvas redraw."""
        self.active_parameters[param] = value
        # Sync widgets
        if param in self.slider_widgets:
            widgets = self.slider_widgets[param]
            if update_slider:
                widgets["slider"].set(value)
            widgets["entry"].delete(0, "end")
            widgets["entry"].insert(0, f"{value:.2f}")
        # Update all function plot objects on active page that use this parameter
        page = self.doc.active_page
        changed = False
        for obj in page.objects:
            if isinstance(obj, FunctionPlotObject):
                if param in obj.parameters or param in SafeFunctionParser.extract_parameters(obj.expression):
                    obj.set_parameter(param, value)
                    changed = True
        if changed:
            # Direct document mutation outside WhiteboardHistory: invalidate
            # the cached content fingerprint so autosave detects the change.
            self._direct_mutation_version += 1
        self.redraw()

    def _toggle_param_animation(self, param: str) -> None:
        """Start or stop smooth animation loop for parameter."""
        if param in self.animating_params:
            self.animating_params.remove(param)
            if param in self.slider_widgets:
                self.slider_widgets[param]["btn_anim"].configure(text="▶", fg_color="#F3F4F6")
            if not self.animating_params and self._param_anim_job:
                self.root.after_cancel(self._param_anim_job)
                self._param_anim_job = None
        else:
            self.animating_params.add(param)
            if param not in self.param_anim_directions:
                self.param_anim_directions[param] = 1.0
            if param in self.slider_widgets:
                self.slider_widgets[param]["btn_anim"].configure(text="⏸", fg_color="#EDE9FE")
            if not self._param_anim_job:
                self._run_param_animation_step()

    def _run_param_animation_step(self) -> None:
        """Smooth non-blocking step for all animating parameters."""
        if not self.animating_params:
            self._param_anim_job = None
            return
        for p in list(self.animating_params):
            min_val, max_val, step = self.param_ranges.get(p, (-10.0, 10.0, 0.1))
            current = self.active_parameters.get(p, 1.0)
            direction = self.param_anim_directions.get(p, 1.0)
            anim_step = step * 1.5
            new_val = current + direction * anim_step
            # Bounce at boundaries
            if new_val >= max_val:
                new_val = max_val
                self.param_anim_directions[p] = -1.0
            elif new_val <= min_val:
                new_val = min_val
                self.param_anim_directions[p] = 1.0
            self._set_param_value(p, round(new_val, 2), update_slider=True)
        # Schedule next tick (~30 fps = 33ms)
        self._param_anim_job = self.root.after(33, self._run_param_animation_step)

    def _stop_all_param_animations(self) -> None:
        if self._param_anim_job:
            self.root.after_cancel(self._param_anim_job)
            self._param_anim_job = None
        self.animating_params.clear()

    # -------------------------------------------------------------------------
    # Algebra Workspace Event Handlers & Canvas Integration

    # -------------------------------------------------------------------------

    def _toggle_algebra_panel(self) -> None:
        if self._algebra_panel_visible:
            self._hide_algebra_panel()
        else:
            self._show_algebra_panel()

    def _show_algebra_panel(self) -> None:
        self.algebra_card.place(relx=1.0, y=20, x=-20, anchor="ne")
        self._algebra_panel_visible = True

    def _hide_algebra_panel(self) -> None:
        self.algebra_card.place_forget()
        self._algebra_panel_visible = False

    def _on_algebra_mode_changed(self, mode: str) -> None:
        sample_map = {
            "Vergelijking": "x^2 - 5x + 6 = 0",
            "Ongelijkheid": "2x - 4 <= 10",
            "Stelsel": "2x + y = 7\nx - y = 2",
            "Vereenvoudig": "(x + 2)*(x - 2)",
        }
        if mode in sample_map:
            self.txt_algebra_input.delete("1.0", "end")
            self.txt_algebra_input.insert("1.0", sample_map[mode])

    def _on_solve_algebra_quick(self) -> None:
        """Solve equation typed into the top ribbon entry."""
        raw = self.entry_algebra.get().strip() if hasattr(self, "entry_algebra") else ""
        if not raw:
            raw = "2x + 5 = 13"
        if any(op in raw for op in ["<=", ">=", "≤", "≥", "<", ">"]):
            res = AlgebraEngine.solve_inequality(raw)
        elif "=" in raw:
            res = AlgebraEngine.solve_equation(raw)
        else:
            res = AlgebraEngine.simplify_expression(raw)
        self._last_algebra_result = res
        # Also sync to algebra card
        self.txt_algebra_input.delete("1.0", "end")
        self.txt_algebra_input.insert("1.0", raw)
        self._display_algebra_result(res)
        self._show_algebra_panel()

    def _on_simplify_algebra_quick(self) -> None:
        raw = self.entry_algebra.get().strip() if hasattr(self, "entry_algebra") else ""
        if not raw:
            raw = "(x + 2)*(x - 2)"
        res = AlgebraEngine.simplify_expression(raw)
        self._last_algebra_result = res
        self.txt_algebra_input.delete("1.0", "end")
        self.txt_algebra_input.insert("1.0", raw)
        self._display_algebra_result(res)
        self._show_algebra_panel()

    def _on_solve_algebra_full(self) -> None:
        """Full solver trigger from the Algebra Workspace panel."""
        raw = self.txt_algebra_input.get("1.0", "end").strip()
        if not raw:
            return
        mode = self.seg_algebra_mode.get()
        if mode == "Stelsel" or "\n" in raw:
            lines = [l.strip() for l in raw.splitlines() if l.strip()]
            res = AlgebraEngine.solve_system(lines)
        elif mode == "Ongelijkheid" or any(op in raw for op in ["<=", ">=", "≤", "≥", "<", ">"]):
            res = AlgebraEngine.solve_inequality(raw)
        elif mode == "Vereenvoudig":
            res = AlgebraEngine.simplify_expression(raw)
        else:
            res = AlgebraEngine.solve_equation(raw)
        self._last_algebra_result = res
        self._display_algebra_result(res)

    def _display_algebra_result(self, res: SolveResult) -> None:
        self.lbl_algebra_result.configure(text=res.summary())
        self.txt_algebra_steps.delete("1.0", "end")
        for i, step in enumerate(res.steps, 1):
            line = f"Stap {i}: {step.expression}\n  → {step.explanation}\n\n"
            self.txt_algebra_steps.insert("end", line)
        if res.verified:
            self.txt_algebra_steps.insert("end", "✓ Oplossing gecontroleerd via substitutie.\n")

    def _on_insert_algebra_to_canvas(self) -> None:
        """Insert the algebraic solve result onto the canvas as an interactive AlgebraBlockObject."""
        if not self._last_algebra_result:
            self._on_solve_algebra_full()
        res = self._last_algebra_result
        if not res or res.error:
            messagebox.showwarning("Algebra", "Geen geldige oplossing om in te voegen.", parent=self.root)
            return
        page = self.doc.active_page
        # Determine center world coordinates
        sw = float(self.canvas.winfo_width() or 1000)
        sh = float(self.canvas.winfo_height() or 700)
        center_wx, center_wy = self.viewport.screen_to_world(sw / 2.0, sh / 2.0)
        step_dicts = [s.to_dict() for s in res.steps]
        blk = AlgebraBlockObject(
            x=center_wx - 150.0,
            y=center_wy - 80.0,
            title=f"Algebra ({res.kind})",
            original_expression=res.original,
            solutions=res.solutions,
            steps=step_dicts,
            interval_notation=res.interval_notation,
        )
        cmd = AddObjectCommand(page_id=page.id, obj=blk, description=f"Algebra {res.original}")
        self.history.execute(cmd, self.doc)
        self._refresh_page_cards()
        self.redraw()

    def add_objects(self, objects: list, description: str = "Inhoud invoegen") -> int:
        """Insert externally created objects (e.g. from Math Studio) on the active page.

        The batch is centred on the current viewport so it is immediately visible
        regardless of pan/zoom, and added as a single undoable history step.
        Returns the number of objects inserted.
        """
        if not objects:
            return 0
        page = self.doc.active_page
        # Function plots are expression-based and span the viewport, so they are
        # excluded from the batch-centering calculation.
        positioned = [o for o in objects if not isinstance(o, FunctionPlotObject)]
        if positioned:
            b_list = [o.bounds() for o in positioned]
            min_x = min(b[0] for b in b_list)
            min_y = min(b[1] for b in b_list)
            max_x = max(b[2] for b in b_list)
            max_y = max(b[3] for b in b_list)
            sw = float(self.canvas.winfo_width() or 1000)
            sh = float(self.canvas.winfo_height() or 700)
            wx, wy = self.viewport.screen_to_world(sw / 2.0, sh / 2.0)
            dx = wx - (min_x + max_x) / 2.0
            dy = wy - (min_y + max_y) / 2.0
            if dx or dy:
                for obj in positioned:
                    obj.translate(dx, dy)
        cmd = AddObjectsCommand(page_id=page.id, objects=list(objects), description=description)
        self.history.execute(cmd, self.doc)
        self._refresh_sliders_ui()
        self._refresh_page_cards()
        self.redraw()
        return len(objects)

    def _on_analyze_functions(self) -> None:
        """Open mathematical analysis window showing roots, extrema, tangents and value tables."""
        page = self.doc.active_page
        funcs = [o for o in page.objects if isinstance(o, FunctionPlotObject)]
        if not funcs:
            messagebox.showinfo("Functie Analyse", "Voeg eerst minimaal één functie toe met '+ Plot'.", parent=self.root)
            return
        from core.whiteboard.function_plot import FunctionAnalyzer
        # Analyze first function
        f_target = funcs[0]
        roots = FunctionAnalyzer.find_roots(f_target.evaluate, -10.0, 10.0)
        table = FunctionAnalyzer.generate_value_table(f_target.evaluate, -3.0, 3.0, step=1.0)
        # Build clean modal window
        dlg = ctk.CTkToplevel(self.root)
        dlg.title(f"MarwanaOS // Analyse van {f_target.name}(x) = {f_target.expression}")
        dlg.geometry("520x420")
        dlg.configure(fg_color=PALETTE["bg_window"])
        from ui.motion import animate_popup; animate_popup(dlg)
        ctk.CTkLabel(dlg, text=f"Functie: {f_target.name}(x) = {f_target.expression}", font=ctk.CTkFont(size=14, weight="bold"), text_color=PALETTE["accent"]).pack(padx=16, pady=(16, 8), anchor="w")
        # Roots section
        roots_str = ", ".join(f"x = {r}" for r in roots) if roots else "Geen reële nulpunten gevonden in [-10, 10]"
        ctk.CTkLabel(dlg, text=f"• Nulpunten in [-10, 10]:  {roots_str}", font=ctk.CTkFont(size=12), text_color=PALETTE["text_main"]).pack(padx=16, pady=4, anchor="w")
        # Tangent at x=0 or x=1
        tangent = FunctionAnalyzer.calculate_tangent(f_target.evaluate, 1.0)
        if tangent:
            m, b = tangent
            b_str = f"+ {b}" if b >= 0 else f"- {abs(b)}"
            ctk.CTkLabel(dlg, text=f"• Raaklijn bij x = 1:  y = {m}x {b_str}  (helling = {m})", font=ctk.CTkFont(size=12), text_color=PALETTE["text_main"]).pack(padx=16, pady=4, anchor="w")
        # Value Table Section
        ctk.CTkLabel(dlg, text="Waardentabel:", font=ctk.CTkFont(size=12, weight="bold"), text_color=PALETTE["text_muted"]).pack(padx=16, pady=(10, 4), anchor="w")
        table_frame = ctk.CTkScrollableFrame(dlg, height=180, fg_color=PALETTE["card_bg"], corner_radius=8)
        table_frame.pack(fill="both", expand=True, padx=16, pady=(0, 16))
        for x_val, y_val in table:
            row = ctk.CTkFrame(table_frame, fg_color="transparent")
            row.pack(fill="x", pady=2)
            ctk.CTkLabel(row, text=f"x = {x_val:g}", width=90, anchor="w", text_color=PALETTE["text_main"]).pack(side="left")
            ctk.CTkLabel(row, text=f"→  {f_target.name}({x_val:g}) = {y_val}", anchor="w", font=ctk.CTkFont(weight="bold"), text_color=PALETTE["accent"]).pack(side="left", padx=10)

    def _set_active_shape(self, shape_id: str) -> None:
        self.active_shape = shape_id
        self._update_ribbon_ui()

    def _set_shape_stroke(self, color: str) -> None:
        self.shape_stroke_color = color
        self._update_ribbon_ui()

    def _set_shape_fill(self, color: str) -> None:
        self.shape_fill_color = color
        self._update_ribbon_ui()

    def _apply_color_to_selection(self, color: str) -> None:
        page = self.doc.active_page
        sel_objs = self.selection_mgr.get_selected_objects(page)
        if not sel_objs:
            return
        before_states = [(o.id, {"stroke": o.stroke}) for o in sel_objs]
        after_states = [(o.id, {"stroke": color}) for o in sel_objs]
        for o in sel_objs:
            o.stroke = color
        cmd = ChangePropertiesCommand(
            page_id=page.id,
            before_states=before_states,
            after_states=after_states,
            description="Kleur wijzigen",
        )
        self.history.record(cmd)
        self.redraw()

    def _delete_selected_objects(self) -> None:
        page = self.doc.active_page
        items_to_remove: list[tuple[WhiteboardObject, int]] = []
        for idx in range(len(page.objects) - 1, -1, -1):
            obj = page.objects[idx]
            if self.selection_mgr.is_selected(obj.id):
                items_to_remove.append((obj, idx))
                page.objects.pop(idx)
        if items_to_remove:
            cmd = RemoveObjectsCommand(
                page_id=page.id,
                items=items_to_remove,
                description=f"{len(items_to_remove)} objecten verwijderd",
            )
            self.history.record(cmd)
            self.selection_mgr.clear()
            self._update_ribbon_ui()
            self._refresh_page_cards()
            self.redraw()

    # -------------------------------------------------------------------------
    # Per-Page Viewport Management (Whiteboard 2.0)
    # -------------------------------------------------------------------------

    def _save_viewport_state(self) -> None:
        """Persist the active viewport snapshot onto its owning page."""
        if self._viewport_page_id:
            page = self.doc.get_page(self._viewport_page_id)
            if page is not None:
                page.set_viewport_state(self.viewport.to_dict())

    def _activate_viewport(self, page: WhiteboardPage) -> None:
        """Switch self.viewport to the controller belonging to the given page."""
        self._save_viewport_state()
        vp = self._viewports.get(page.id)
        if vp is None:
            vp = ViewportController()
            if page.viewport_state:
                vp.from_dict(page.viewport_state)
            else:
                sw = float(self.canvas.winfo_width() or 1000)
                sh = float(self.canvas.winfo_height() or 700)
                vp.reset(target_zoom=1.0, center_wx=300.0, center_wy=250.0,
                        screen_w=sw, screen_h=sh)
            self._viewports[page.id] = vp
        self.viewport = vp
        self._viewport_page_id = page.id
        self._view_version += 1

    def _sync_viewport(self) -> None:
        """Ensure self.viewport belongs to the document's active page.

        Safe to call after any operation that may change the active page
        (page switch, add/remove/reorder, undo/redo, document load).
        """
        page = self.doc.active_page
        if self._viewport_page_id != page.id or self.viewport is not self._viewports.get(page.id):
            self._activate_viewport(page)

    # -------------------------------------------------------------------------
    # Autosave & Recovery (Whiteboard 2.0)
    # -------------------------------------------------------------------------

    def _content_version(self) -> int:
        """Monotone content-mutation counter (history + direct page mutations)."""
        return self.history.mutation_version + self._direct_mutation_version

    def _content_fingerprint(self) -> str:
        """SHA-256 of the serialized document, cached per content version.

        Recomputed only when the monotone mutation counter changes, so per-frame
        redraws during pan/zoom do not re-serialize the document. Returns a
        unique-per-version fallback if serialization fails (never silently clean).
        """
        cv = self._content_version()
        if cv != self._fp_version:
            self._fp_version = cv
            try:
                doc_dict = self.doc.to_dict()
                # updated_at is bumped by every save; exclude it so identical
                # content keeps an identical fingerprint across save cycles.
                meta = doc_dict.get("metadata")
                if isinstance(meta, dict):
                    meta["updated_at"] = ""
                payload = json.dumps(
                    doc_dict, sort_keys=True,
                    separators=(",", ":"), ensure_ascii=False)
                self._fp_hash = hashlib.sha256(payload.encode("utf-8")).hexdigest()
            except Exception:
                self._fp_hash = f"fp-error-{cv}"
        return self._fp_hash or f"fp-error-{cv}"

    def _view_fingerprint(self) -> tuple:
        """Fingerprint of all pages' persisted viewport states (zoom/offsets)."""
        return tuple(
            (p.id,
             p.viewport_state.get("zoom"),
             p.viewport_state.get("offset_x"),
             p.viewport_state.get("offset_y"))
            for p in self.doc.pages
        )

    def _autosave_signature(self) -> tuple:
        """Change signature: (content hash, viewport fingerprint).

        Content hash is cached by the monotone mutation version, so an
        execute→undo→execute sequence always produces a fresh hash while an
        undo that restores the exact autosaved content reproduces it.
        """
        self._save_viewport_state()
        return (self._content_fingerprint(), self._view_fingerprint())

    def _autosaved_signature(self) -> tuple | None:
        return self._autosaved_sig

    def _schedule_autosave(self) -> None:
        """(Re)schedule a debounced autosave snapshot."""
        if self._autosave_job is not None:
            try:
                self.root.after_cancel(self._autosave_job)
            except Exception:
                pass
        self._autosave_job = self.root.after(self.AUTOSAVE_DELAY_MS, self._perform_autosave)

    def _maybe_schedule_autosave(self) -> None:
        """Schedule autosave only when persisted state actually changed."""
        if self._autosave_signature() == self._autosaved_signature():
            return
        if self.doc_status == DocumentStatus.SAVED:
            self.doc_status = DocumentStatus.MODIFIED
        self._schedule_autosave()

    def _perform_autosave(self) -> None:
        self._autosave_job = None
        sig = self._autosave_signature()
        if sig == self._autosaved_signature():
            return
        self._save_viewport_state()
        path = WhiteboardPersistence.save_autosave(self.doc, self.save_path)
        if path is not None:
            self._autosaved_sig = sig
            if self.doc_status in (DocumentStatus.NEW, DocumentStatus.MODIFIED):
                self.doc_status = DocumentStatus.AUTOSAVED

    def _mark_autosaved_state(self) -> None:
        """Record current signature as persisted (after manual save)."""
        self._autosaved_sig = self._autosave_signature()

    def _cancel_autosave_timer(self) -> None:
        if self._autosave_job is not None:
            try:
                self.root.after_cancel(self._autosave_job)
            except Exception:
                pass
            self._autosave_job = None

    def _on_window_close(self) -> None:
        self._cancel_autosave_timer()
        # Flush the final viewport state, then write one last autosave only if
        # persisted state still differs from the last written snapshot.
        self._save_viewport_state()
        if self._autosave_signature() != self._autosaved_signature():
            self._perform_autosave()
        self.root.destroy()

    # -------------------------------------------------------------------------
    # Declined-recovery memory (per autosave file, invalidated on change)
    # -------------------------------------------------------------------------

    @staticmethod
    def _decline_marker_path(autosave_path: Path) -> Path:
        return autosave_path.with_name(autosave_path.name + ".declined")

    def _is_recovery_declined(self, autosave_path: Path) -> bool:
        """True if the user declined THIS exact autosave revision before.

        The marker stores the file's mtime+size; a changed or new autosave
        file produces a different signature and is offered again.
        """
        try:
            st = autosave_path.stat()
            marker = self._decline_marker_path(autosave_path)
            if not marker.is_file():
                return False
            return marker.read_text(encoding="utf-8").strip() == f"{st.st_mtime_ns}:{st.st_size}"
        except OSError:
            return False

    def _mark_recovery_declined(self, autosave_path: Path) -> None:
        try:
            st = autosave_path.stat()
            self._decline_marker_path(autosave_path).write_text(
                f"{st.st_mtime_ns}:{st.st_size}", encoding="utf-8")
        except OSError:
            pass

    def _cleanup_decline_markers(self) -> None:
        """Remove decline markers whose autosave file no longer exists."""
        autosave_dir = WhiteboardPersistence.get_autosave_dir()
        try:
            for marker in autosave_dir.glob("*.autosave.mwb.declined"):
                if not marker.with_name(marker.name[: -len(".declined")]).exists():
                    marker.unlink(missing_ok=True)
        except OSError:
            pass

    def _check_draft_recovery(self) -> None:
        """Offer recovery of an unsaved draft autosave on application start."""
        autosave_dir = WhiteboardPersistence.get_autosave_dir()
        if not autosave_dir.exists():
            return
        try:
            drafts = sorted(
                autosave_dir.glob("draft_*.autosave.mwb"),
                key=lambda p: p.stat().st_mtime,
                reverse=True,
            )
        except OSError:
            return
        newest = next((p for p in drafts if not self._is_recovery_declined(p)), None)
        if newest is None:
            return
        meta = WhiteboardPersistence.get_document_metadata(newest)
        title = (meta or {}).get("title") or newest.stem
        if messagebox.askyesno(
            "Herstel Concept",
            f"Er is een niet-opgeslagen concept van '{title}' gevonden.\n\nHerstellen?",
            parent=self.root,
        ):
            doc, _msg = WhiteboardPersistence.load_document(newest)
            if doc is not None:
                self._set_document(doc, None)
        else:
            self._mark_recovery_declined(newest)

    def _set_document(self, doc: WhiteboardDocument, save_path: Path | None,
                      modified: bool = False) -> None:
        """Install a document into the shell: reset history, viewports and autosave state.

        ``modified=True`` marks content restored from a newer autosave that has
        not yet been written back to ``save_path`` (status MODIFIED, not SAVED).
        """
        self._stop_all_param_animations()
        self.doc = doc
        self.save_path = save_path
        self.history.clear()
        self._viewports.clear()
        self._viewport_page_id = None
        self._view_version = 0
        self._direct_mutation_version = 0
        self._cancel_autosave_timer()
        self.selection_mgr.clear()
        self._sync_viewport()
        self._mark_autosaved_state()
        if modified:
            self.doc_status = DocumentStatus.MODIFIED
        else:
            self.doc_status = DocumentStatus.SAVED if save_path else DocumentStatus.NEW
        self._refresh_page_cards()
        self._sync_bg_combo()
        self._refresh_sliders_ui()
        self.redraw()

    def _set_active_page(self, index: int) -> None:
        self._stop_all_param_animations()
        self.doc.set_active_page(index)
        self._sync_viewport()
        self.selection_mgr.clear()
        self._refresh_page_cards()
        self._sync_bg_combo()
        self._refresh_sliders_ui()
        self.redraw()

    def _on_add_page(self) -> None:
        new_name = f"Pagina {len(self.doc.pages) + 1}"
        new_bg = copy.deepcopy(self.doc.active_page.background)
        new_page = WhiteboardPage(name=new_name, background=new_bg)
        cmd = AddPageCommand(page=new_page, index=len(self.doc.pages), description="Pagina toevoegen")
        self.history.execute(cmd, self.doc)
        self.doc.active_page_index = len(self.doc.pages) - 1
        self._sync_viewport()
        self._refresh_page_cards()
        self._sync_bg_combo()
        self.redraw()

    def _show_page_context_menu(self, page_index: int) -> None:
        menu = tk.Menu(self.root, tearoff=0)
        menu.add_command(label="Dupliceren", command=lambda: self._duplicate_page(page_index))
        menu.add_command(label="Omhoog verplaatsen", command=lambda: self._move_page_up(page_index))
        menu.add_command(label="Omlaag verplaatsen", command=lambda: self._move_page_down(page_index))
        menu.add_separator()
        menu.add_command(label="Verwijderen", command=lambda: self._remove_page(page_index))
        menu.tk_popup(self.root.winfo_pointerx(), self.root.winfo_pointery())

    def _duplicate_page(self, page_index: int) -> None:
        self.doc.duplicate_page(page_index)
        self._direct_mutation_version += 1
        self._sync_viewport()
        self._refresh_page_cards()
        self.redraw()

    def _move_page_up(self, page_index: int) -> None:
        if page_index > 0:
            self.doc.move_page(page_index, page_index - 1)
            self._direct_mutation_version += 1
            self._sync_viewport()
            self._refresh_page_cards()
            self.redraw()

    def _move_page_down(self, page_index: int) -> None:
        if page_index < len(self.doc.pages) - 1:
            self.doc.move_page(page_index, page_index + 1)
            self._direct_mutation_version += 1
            self._sync_viewport()
            self._refresh_page_cards()
            self.redraw()

    def _remove_page(self, page_index: int) -> None:
        if len(self.doc.pages) <= 1:
            messagebox.showinfo("Informatie", "Het document moet minimaal één pagina bevatten.", parent=self.root)
            return
        target_page = self.doc.pages[page_index]
        cmd = RemovePageCommand(page=target_page, index=page_index, description=f"Pagina {target_page.name} verwijderen")
        self.history.execute(cmd, self.doc)
        self._sync_viewport()
        self._refresh_page_cards()
        self._sync_bg_combo()
        self.redraw()

    def _toggle_page_sidebar(self) -> None:
        if self._page_sidebar_visible:
            self.sidebar_frame.pack_forget()
            self._page_sidebar_visible = False
            self.btn_toggle_sidebar.configure(fg_color=PALETTE["btn_bg"])
        else:
            self.sidebar_frame.pack(side="right", fill="y")
            self._page_sidebar_visible = True
            self.btn_toggle_sidebar.configure(fg_color=PALETTE["btn_hover"])

    def _show_document_menu(self) -> None:
        menu = tk.Menu(self.root, tearoff=0)
        menu.add_command(label="Nieuw notitieblok (Ctrl+N)", command=self._on_new)
        menu.add_command(label="Openen... (Ctrl+O)", command=self._on_open)
        menu.add_command(label="Opslaan (Ctrl+S)", command=self._on_save)
        menu.add_command(label="Opslaan als...", command=self._on_save_as)
        menu.add_separator()
        menu.add_command(label="Afsluiten", command=self.root.quit)
        menu.tk_popup(self.root.winfo_pointerx(), self.root.winfo_pointery())

    def _on_new(self) -> None:
        self._set_document(build_initial_notebook(), None)

    def _on_open(self) -> None:
        wb_dir = WhiteboardPersistence.get_whiteboards_dir()
        path = filedialog.askopenfilename(parent=self.root, initialdir=str(wb_dir),
                                           filetypes=[("MarwanaOS Whiteboard", "*.mwb"), ("All files", "*.*")])
        if not path:
            return
        # Recovery check: prefer a newer autosave snapshot over the saved file
        load_target = path
        restored_from_autosave = False
        auto_path, _meta = WhiteboardPersistence.get_recoverable_autosave(source_path=path)
        if auto_path is not None and not self._is_recovery_declined(auto_path):
            if messagebox.askyesno(
                "Herstelbare versie",
                f"Er is een recentere autosave van '{Path(path).name}' gevonden.\n\nHerstellen?",
                parent=self.root,
            ):
                load_target = str(auto_path)
                restored_from_autosave = True
            else:
                self._mark_recovery_declined(auto_path)
        loaded_doc, msg = WhiteboardPersistence.load_document(load_target)
        if loaded_doc:
            # Restored autosave content differs from the file on disk: keep the
            # original save_path but mark MODIFIED so Ctrl+S writes it back.
            self._set_document(loaded_doc, Path(path), modified=restored_from_autosave)

    def _on_save(self) -> None:
        if self.save_path:
            self._save_viewport_state()
            ok, _msg = WhiteboardPersistence.save_document(self.doc, self.save_path)
            if ok:
                WhiteboardPersistence.discard_autosave(self.save_path, self.doc.id)
                self._cleanup_decline_markers()
                self.doc_status = DocumentStatus.SAVED
                self.history.mark_saved()
                self._mark_autosaved_state()
        else:
            self._on_save_as()

    def _on_save_as(self) -> None:
        wb_dir = WhiteboardPersistence.get_whiteboards_dir()
        path = filedialog.asksaveasfilename(parent=self.root, initialdir=str(wb_dir),
                                             defaultextension=".mwb",
                                             filetypes=[("MarwanaOS Whiteboard", "*.mwb")])
        if path:
            self.save_path = Path(path)
            self._save_viewport_state()
            ok, _msg = WhiteboardPersistence.save_document(self.doc, self.save_path)
            if ok:
                WhiteboardPersistence.discard_autosave(self.save_path, self.doc.id)
                self._cleanup_decline_markers()
                self.doc_status = DocumentStatus.SAVED
                self.history.mark_saved()
                self._mark_autosaved_state()

    def _on_undo(self) -> None:
        self.history.undo(self.doc)
        self._sync_viewport()
        self._refresh_page_cards()
        self._refresh_sliders_ui()
        self.redraw()

    def _on_redo(self) -> None:
        self.history.redo(self.doc)
        self._sync_viewport()
        self._refresh_page_cards()
        self._refresh_sliders_ui()
        self.redraw()

    def _zoom_step(self, factor: float) -> None:
        sw = float(self.canvas.winfo_width() or 1000)
        sh = float(self.canvas.winfo_height() or 700)
        self.viewport.zoom_at(factor, sw / 2.0, sh / 2.0)
        self._view_version += 1
        self.redraw()

    def _on_zoom_fit(self) -> None:
        sw = float(self.canvas.winfo_width() or 1000)
        sh = float(self.canvas.winfo_height() or 700)
        bounds = self.doc.active_page.bounds()
        self.viewport.zoom_to_fit(bounds, screen_w=sw, screen_h=sh, padding=50.0)
        self._view_version += 1
        self.redraw()

    def _on_change_background(self, choice: str) -> None:
        mapping = {"Raster": "grid", "Fijn": "fine_grid", "Gelijnd": "lined", "Stippen": "dotted", "Isometrisch": "isometric", "Blanco": "blank"}
        page = self.doc.active_page
        old_bg = copy.deepcopy(page.background)
        new_bg = copy.deepcopy(page.background)
        new_bg.bg_type = mapping.get(choice, "grid")
        if choice == "Blanco":
            new_bg.show_axes = False
        cmd = ChangeBackgroundCommand(page.id, old_bg, new_bg, description=f"Achtergrond → {choice}")
        self.history.execute(cmd, self.doc)
        self._refresh_page_cards()
        self.redraw()

    def _sync_bg_combo(self) -> None:
        inv = {"grid": "Raster", "fine_grid": "Fijn", "lined": "Gelijnd", "dotted": "Stippen", "isometric": "Isometrisch", "blank": "Blanco"}
        self.combo_bg.set(inv.get(self.doc.active_page.background.bg_type, "Raster"))

    def redraw(self) -> None:
        sw = float(self.canvas.winfo_width() or 1000)
        sh = float(self.canvas.winfo_height() or 700)
        page = self.doc.active_page
        self.renderer.render_page(page=page, viewport=self.viewport, screen_w=sw, screen_h=sh, selection_mgr=self.selection_mgr)
        self.lbl_zoom.configure(text=f"{int(round(self.viewport.zoom * 100))}%")
        self._maybe_schedule_autosave()

    def _on_mouse_move(self, event: tk.Event) -> None:
        if self.current_tool == "eraser":
            self._update_eraser_cursor(event.x, event.y)
        else:
            self.canvas.delete("eraser_cursor")

    def _update_eraser_cursor(self, sx: float, sy: float) -> None:
        self.canvas.delete("eraser_cursor")
        r = self.eraser_radius
        self.canvas.create_oval(
            sx - r, sy - r, sx + r, sy + r,
            outline=PALETTE["accent"],
            width=1.5,
            dash=(3, 2),
            tags="eraser_cursor",
        )

    def _on_mouse_wheel(self, event: tk.Event) -> None:
        factor = 1.15 if event.delta > 0 else (1.0 / 1.15)
        self.viewport.zoom_at(factor, float(event.x), float(event.y))
        self._view_version += 1
        self.redraw()

    def _on_pan_start(self, event: tk.Event) -> None:
        self._pan_drag_start = (float(event.x), float(event.y))

    def _on_pan_drag(self, event: tk.Event) -> None:
        if self._pan_drag_start:
            dx = float(event.x) - self._pan_drag_start[0]
            dy = float(event.y) - self._pan_drag_start[1]
            self.viewport.pan(dx, dy)
            self._view_version += 1
            self._pan_drag_start = (float(event.x), float(event.y))
            self.redraw()

    def _on_pan_end(self, event: tk.Event) -> None:
        self._pan_drag_start = None

    def _on_canvas_press(self, event: tk.Event) -> None:
        if self.current_tool in ("move", "pan"):
            self._on_pan_start(event)
        elif self.current_tool == "select":
            self._start_selection_interaction(event)
        elif self.current_tool in ("pen", "highlighter"):
            self._start_stroke(event)
        elif self.current_tool == "eraser":
            self._start_erase(event)
        elif self.current_tool == "shapes":
            self._start_shape(event)
        elif self.current_tool == "geometry":
            self._handle_geometry_click(event)

    def _on_canvas_drag(self, event: tk.Event) -> None:
        if self.current_tool in ("move", "pan"):
            self._on_pan_drag(event)
        elif self.current_tool == "select":
            self._drag_selection_interaction(event)
        elif self.current_tool in ("pen", "highlighter"):
            self._extend_stroke(event)
        elif self.current_tool == "eraser":
            self._extend_erase(event)
        elif self.current_tool == "shapes":
            self._extend_shape(event)

    def _on_canvas_release(self, event: tk.Event) -> None:
        if self.current_tool in ("move", "pan"):
            self._on_pan_end(event)
        elif self.current_tool == "select":
            self._finish_selection_interaction(event)
        elif self.current_tool in ("pen", "highlighter"):
            self._finish_stroke(event)
        elif self.current_tool == "eraser":
            self._finish_erase(event)
        elif self.current_tool == "shapes":
            self._finish_shape(event)

    # -------------------------------------------------------------------------
    # Selection, Box Select & Transformation Engine

    # -------------------------------------------------------------------------

    def _start_selection_interaction(self, event: tk.Event) -> None:
        wx, wy = self.viewport.screen_to_world(float(event.x), float(event.y))
        page = self.doc.active_page
        is_shift = bool(getattr(event, "state", 0) & 0x0001)
        # 1. First check if clicking on a transformation handle
        if self.selection_mgr.has_selection:
            handle = self.selection_mgr.hit_test_handle(wx, wy, page, tolerance=8.0 / self.viewport.zoom)
            if handle is not None:
                self._selection_drag_mode = "handle"
                self._selection_active_handle = handle
                self._selection_drag_start = (wx, wy)
                self._record_transform_initial_states()
                return
        # 2. Check if clicking on an already selected object (to begin moving selection)
        hit_obj = self.selection_mgr.hit_test_page(wx, wy, page, tolerance=8.0 / self.viewport.zoom)
        if hit_obj and self.selection_mgr.is_selected(hit_obj.id):
            self._selection_drag_mode = "move"
            self._selection_drag_start = (wx, wy)
            self._record_transform_initial_states()
            return
        # 3. Clicking on an unselected object
        if hit_obj:
            self.selection_mgr.select(hit_obj.id, additive=is_shift)
            self._selection_drag_mode = "move"
            self._selection_drag_start = (wx, wy)
            self._record_transform_initial_states()
            self._update_ribbon_ui()
            self.redraw()
            return
        # 4. Clicking empty canvas space -> start marquee box select
        if not is_shift:
            self.selection_mgr.clear()
            self._update_ribbon_ui()
            self.redraw()
        self._selection_drag_mode = "box_select"
        self._selection_drag_start = (wx, wy)

    def _record_transform_initial_states(self) -> None:
        page = self.doc.active_page
        sel_objs = self.selection_mgr.get_selected_objects(page)
        self._transform_initial_states = [
            (o.id, copy.deepcopy(o.to_dict())) for o in sel_objs
        ]

    def _drag_selection_interaction(self, event: tk.Event) -> None:
        if not self._selection_drag_mode or not self._selection_drag_start:
            return
        wx, wy = self.viewport.screen_to_world(float(event.x), float(event.y))
        page = self.doc.active_page
        if self._selection_drag_mode == "box_select":
            # Draw marquee rectangle on canvas
            sx1, sy1 = self.viewport.world_to_screen(self._selection_drag_start[0], self._selection_drag_start[1])
            sx2, sy2 = float(event.x), float(event.y)
            self.canvas.delete("marquee_box")
            self.canvas.create_rectangle(
                sx1, sy1, sx2, sy2,
                outline=PALETTE["accent"],
                dash=(3, 2),
                fill="#EDE9FE",
                stipple="gray25",
                tags="marquee_box",
            )
        elif self._selection_drag_mode == "move":
            dx = wx - self._selection_drag_start[0]
            dy = wy - self._selection_drag_start[1]
            if abs(dx) < 1e-4 and abs(dy) < 1e-4:
                return
            sel_objs = self.selection_mgr.get_selected_objects(page)
            moved_ids = []
            for o in sel_objs:
                o.translate(dx, dy)
                moved_ids.append(o.id)
            self._recalculate_geometry_dependencies(moved_ids)
            self._selection_drag_start = (wx, wy)
            self.redraw()
        elif self._selection_drag_mode == "handle":
            # Scale or resize objects relative to selection center
            bounds = self.selection_mgr.selection_bounds(page)
            if not bounds:
                return
            cx = (bounds[0] + bounds[2]) / 2.0
            cy = (bounds[1] + bounds[3]) / 2.0
            orig_w = max(1.0, bounds[2] - bounds[0])
            orig_h = max(1.0, bounds[3] - bounds[1])
            dx = wx - self._selection_drag_start[0]
            dy = wy - self._selection_drag_start[1]
            scale_x = 1.0 + (dx / orig_w)
            scale_y = 1.0 + (dy / orig_h)
            if abs(scale_x - 1.0) > 0.01 or abs(scale_y - 1.0) > 0.01:
                sel_objs = self.selection_mgr.get_selected_objects(page)
                for o in sel_objs:
                    o.scale(scale_x, scale_y, cx, cy)
                self._selection_drag_start = (wx, wy)
                self.redraw()

    def _finish_selection_interaction(self, event: tk.Event) -> None:
        page = self.doc.active_page
        self.canvas.delete("marquee_box")
        if self._selection_drag_mode == "box_select" and self._selection_drag_start:
            wx, wy = self.viewport.screen_to_world(float(event.x), float(event.y))
            x1, x2 = min(self._selection_drag_start[0], wx), max(self._selection_drag_start[0], wx)
            y1, y2 = min(self._selection_drag_start[1], wy), max(self._selection_drag_start[1], wy)
            is_shift = bool(getattr(event, "state", 0) & 0x0001)
            if abs(x2 - x1) > 5.0 or abs(y2 - y1) > 5.0:
                self.selection_mgr.select_in_rect((x1, y1, x2, y2), page, additive=is_shift)
        elif self._selection_drag_mode in ("move", "handle") and self._transform_initial_states:
            # Build undo command for completed transformation
            sel_objs = self.selection_mgr.get_selected_objects(page)
            after_states = [(o.id, copy.deepcopy(o.to_dict())) for o in sel_objs]
            cmd = TransformObjectsCommand(
                page_id=page.id,
                before_states=self._transform_initial_states,
                after_states=after_states,
                description="Object verplaatsen / schalen",
            )
            self.history.record(cmd)
        self._selection_drag_mode = None
        self._selection_drag_start = None
        self._selection_active_handle = None
        self._transform_initial_states = []
        self._update_ribbon_ui()
        self.redraw()

    # -------------------------------------------------------------------------
    # Shape Creation Engine (Live Drag Preview + Shift-Constraint)

    # -------------------------------------------------------------------------

    def _start_shape(self, event: tk.Event) -> None:
        wx, wy = self.viewport.screen_to_world(float(event.x), float(event.y))
        self._shape_drag_start = (wx, wy)

    def _extend_shape(self, event: tk.Event) -> None:
        if not self._shape_drag_start:
            return
        wx, wy = self.viewport.screen_to_world(float(event.x), float(event.y))
        sx1, sy1 = self.viewport.world_to_screen(self._shape_drag_start[0], self._shape_drag_start[1])
        sx2, sy2 = float(event.x), float(event.y)
        # Shift modifier: keep aspect ratio 1:1 (square, circle)
        is_shift = bool(getattr(event, "state", 0) & 0x0001)
        if is_shift and self.active_shape in ("rect", "circle"):
            dx = sx2 - sx1
            dy = sy2 - sy1
            side = max(abs(dx), abs(dy))
            sx2 = sx1 + (side if dx >= 0 else -side)
            sy2 = sy1 + (side if dy >= 0 else -side)
        self.canvas.delete("shape_preview")
        width = max(1.0, self.shape_stroke_width * self.viewport.zoom)
        fill_col = self.shape_fill_color or ""
        if self.active_shape == "rect":
            self.canvas.create_rectangle(
                sx1, sy1, sx2, sy2,
                outline=self.shape_stroke_color,
                fill=fill_col,
                width=width,
                tags="shape_preview",
            )
        elif self.active_shape == "circle":
            self.canvas.create_oval(
                sx1, sy1, sx2, sy2,
                outline=self.shape_stroke_color,
                fill=fill_col,
                width=width,
                tags="shape_preview",
            )
        elif self.active_shape == "line":
            self.canvas.create_line(
                sx1, sy1, sx2, sy2,
                fill=self.shape_stroke_color,
                width=width,
                capstyle="round",
                tags="shape_preview",
            )
        elif self.active_shape == "arrow":
            self.canvas.create_line(
                sx1, sy1, sx2, sy2,
                fill=self.shape_stroke_color,
                width=width,
                arrow="last",
                arrowshape=(12, 14, 5),
                capstyle="round",
                tags="shape_preview",
            )
        elif self.active_shape == "triangle":
            # Right or isosceles triangle preview
            mid_x = (sx1 + sx2) / 2.0
            self.canvas.create_polygon(
                mid_x, sy1, sx2, sy2, sx1, sy2,
                outline=self.shape_stroke_color,
                fill=fill_col,
                width=width,
                tags="shape_preview",
            )

    def _finish_shape(self, event: tk.Event) -> None:
        if not self._shape_drag_start:
            return
        wx, wy = self.viewport.screen_to_world(float(event.x), float(event.y))
        start_wx, start_wy = self._shape_drag_start
        self._shape_drag_start = None
        self.canvas.delete("shape_preview")
        # Discard zero-size clicks
        if math.hypot(wx - start_wx, wy - start_wy) < 4.0:
            return
        is_shift = bool(getattr(event, "state", 0) & 0x0001)
        page = self.doc.active_page
        created_obj: WhiteboardObject | None = None
        if self.active_shape == "rect":
            min_x, max_x = min(start_wx, wx), max(start_wx, wx)
            min_y, max_y = min(start_wy, wy), max(start_wy, wy)
            w = max_x - min_x
            h = max_y - min_y
            if is_shift:
                side = max(w, h)
                w, h = side, side
            created_obj = RectangleObject(
                x=min_x, y=min_y, width=w, height=h,
                stroke=self.shape_stroke_color,
                fill=self.shape_fill_color or "transparent",
                stroke_width=self.shape_stroke_width,
            )
        elif self.active_shape == "circle":
            min_x, max_x = min(start_wx, wx), max(start_wx, wx)
            min_y, max_y = min(start_wy, wy), max(start_wy, wy)
            rx = (max_x - min_x) / 2.0
            ry = (max_y - min_y) / 2.0
            if is_shift:
                r_max = max(rx, ry)
                rx, ry = r_max, r_max
            created_obj = EllipseObject(
                cx=min_x + rx, cy=min_y + ry, rx=rx, ry=ry,
                stroke=self.shape_stroke_color,
                fill=self.shape_fill_color or "transparent",
                stroke_width=self.shape_stroke_width,
            )
        elif self.active_shape == "line":
            created_obj = LineObject(
                start=(start_wx, start_wy),
                end=(wx, wy),
                stroke=self.shape_stroke_color,
                stroke_width=self.shape_stroke_width,
            )
        elif self.active_shape == "arrow":
            created_obj = LineObject(
                start=(start_wx, start_wy),
                end=(wx, wy),
                arrow_end=True,
                stroke=self.shape_stroke_color,
                stroke_width=self.shape_stroke_width,
            )
        elif self.active_shape == "triangle":
            min_x, max_x = min(start_wx, wx), max(start_wx, wx)
            min_y, max_y = min(start_wy, wy), max(start_wy, wy)
            mid_x = (min_x + max_x) / 2.0
            pts = [(mid_x, min_y), (max_x, max_y), (min_x, max_y)]
            created_obj = PolygonObject(
                points=pts,
                closed=True,
                stroke=self.shape_stroke_color,
                fill=self.shape_fill_color or "transparent",
                stroke_width=self.shape_stroke_width,
            )
        if created_obj:
            cmd = AddObjectCommand(
                page_id=page.id,
                obj=created_obj,
                description=f"Vorm {self.active_shape}",
            )
            self.history.execute(cmd, self.doc)
            self._refresh_page_cards()
            self.redraw()

    def _start_stroke(self, event: tk.Event) -> None:
        sx, sy = float(event.x), float(event.y)
        wx, wy = self.viewport.screen_to_world(sx, sy)
        self._current_stroke_points = [(wx, wy)]
        self._current_stroke_screen_pts = [(sx, sy)]
        is_hl = (self.current_tool == "highlighter")
        col = self.highlighter_color if is_hl else self.pen_color
        base_w = self.highlighter_width if is_hl else self.pen_width
        # Immediate visual feedback: draw tiny dot at click location
        self._clear_transient_stroke()
        r = max(2.0, (base_w * self.viewport.zoom) / 2.0)
        self._current_preview_item_id = self.canvas.create_oval(
            sx - r, sy - r, sx + r, sy + r,
            fill=col, outline="", tags="transient_stroke"
        )

    def _extend_stroke(self, event: tk.Event) -> None:
        if not self._current_stroke_points:
            return
        sx, sy = float(event.x), float(event.y)
        last_sx, last_sy = self._current_stroke_screen_pts[-1]
        # Minimum distance threshold to filter micro-jitter and keep data concise
        if math.hypot(sx - last_sx, sy - last_sy) < 2.5:
            return
        wx, wy = self.viewport.screen_to_world(sx, sy)
        self._current_stroke_points.append((wx, wy))
        self._current_stroke_screen_pts.append((sx, sy))
        # Update transient visual stroke on canvas without full page redraw
        flat_coords: list[float] = []
        for pt in self._current_stroke_screen_pts:
            flat_coords.extend(pt)
        self._clear_transient_stroke()
        is_hl = (self.current_tool == "highlighter")
        col = self.highlighter_color if is_hl else self.pen_color
        base_w = self.highlighter_width if is_hl else self.pen_width
        width = max(1.0, base_w * self.viewport.zoom)
        kwargs: dict[str, Any] = {
            "fill": col,
            "width": width,
            "capstyle": "round" if not is_hl else "projecting",
            "joinstyle": "round",
            "smooth": True,
            "tags": "transient_stroke",
        }
        if is_hl:
            kwargs["stipple"] = "gray50"
        self._current_preview_item_id = self.canvas.create_line(
            *flat_coords,
            **kwargs,
        )

    def _finish_stroke(self, event: tk.Event) -> None:
        if not self._current_stroke_points:
            return
        pts = list(self._current_stroke_points)
        self._current_stroke_points.clear()
        self._current_stroke_screen_pts.clear()
        self._clear_transient_stroke()
        # Discard empty strokes
        if len(pts) == 0:
            return
        is_hl = (self.current_tool == "highlighter")
        col = self.highlighter_color if is_hl else self.pen_color
        base_w = self.highlighter_width if is_hl else self.pen_width
        # Create production StrokeObject
        stroke = StrokeObject(
            points=pts,
            stroke=col,
            stroke_width=base_w,
            is_highlighter=is_hl,
        )
        active_page = self.doc.active_page
        cmd = AddObjectCommand(
            page_id=active_page.id,
            obj=stroke,
            description="Markeerstift" if is_hl else "Pen stroke",
        )
        self.history.execute(cmd, self.doc)
        self._refresh_page_cards()
        self.redraw()

    # -------------------------------------------------------------------------
    # Eraser Implementation (Point-precise partial stroke erase + object hit)

    # -------------------------------------------------------------------------

    def _start_erase(self, event: tk.Event) -> None:
        self._erased_objects_in_action = []
        self._erased_new_strokes_in_action = []
        self._update_eraser_cursor(event.x, event.y)
        self._erase_at(event.x, event.y)

    def _extend_erase(self, event: tk.Event) -> None:
        self._update_eraser_cursor(event.x, event.y)
        self._erase_at(event.x, event.y)

    def _finish_erase(self, event: tk.Event) -> None:
        if not self._erased_objects_in_action:
            return
        active_page = self.doc.active_page
        commands = []
        # 1. Remove all affected original objects
        commands.append(RemoveObjectsCommand(
            page_id=active_page.id,
            items=list(self._erased_objects_in_action),
            description=f"{len(self._erased_objects_in_action)} gewiste objecten",
        ))
        # 2. Add replacement split stroke segments
        for new_st in self._erased_new_strokes_in_action:
            commands.append(AddObjectCommand(
                page_id=active_page.id,
                obj=new_st,
                description="Overgebleven stroke-segment",
            ))
        composite = CompositeCommand(commands=commands, description="Wisser actie")
        # Commit to undo/redo history without re-executing (already modified in place)
        self.history.record(composite)
        self._erased_objects_in_action = []
        self._erased_new_strokes_in_action = []
        self._refresh_page_cards()
        self.redraw()

    def _erase_at(self, sx: float, sy: float) -> None:
        """Erase objects or partial stroke points at screen coordinate (sx, sy)."""
        wx, wy = self.viewport.screen_to_world(sx, sy)
        eraser_world_r = self.eraser_radius / self.viewport.zoom
        r_sq = eraser_world_r * eraser_world_r
        page = self.doc.active_page
        modified = False
        # Iterate in reverse order so we test top-most objects first
        for idx in range(len(page.objects) - 1, -1, -1):
            obj = page.objects[idx]
            if not obj.visible:
                continue
            if isinstance(obj, StrokeObject):
                # Test if any point of stroke is inside eraser circle
                hit_indices = [
                    i for i, (px, py) in enumerate(obj.points)
                    if (px - wx) ** 2 + (py - wy) ** 2 <= r_sq
                ]
                if not hit_indices:
                    continue
                # Remove original stroke from page and record for undo
                removed_obj = page.objects.pop(idx)
                self._erased_objects_in_action.append((removed_obj, idx))
                modified = True
                # Split stroke into contiguous surviving sub-strokes
                hit_set = set(hit_indices)
                sub_segments: list[list[tuple[float, float]]] = []
                current_sub: list[tuple[float, float]] = []
                for i, pt in enumerate(removed_obj.points):
                    if i in hit_set:
                        if current_sub:
                            sub_segments.append(current_sub)
                            current_sub = []
                    else:
                        current_sub.append(pt)
                if current_sub:
                    sub_segments.append(current_sub)
                # Add replacement sub-strokes back to page
                for seg in sub_segments:
                    if len(seg) >= 1:
                        sub_stroke = StrokeObject(
                            points=seg,
                            stroke=removed_obj.stroke,
                            stroke_width=removed_obj.stroke_width,
                            is_highlighter=removed_obj.is_highlighter,
                            z_index=removed_obj.z_index,
                        )
                        page.objects.insert(idx, sub_stroke)
                        self._erased_new_strokes_in_action.append(sub_stroke)
            else:
                # Other geometric/text objects: remove whole object if hit
                bounds = obj.bounds()
                # AABB intersection check with eraser circle
                if (bounds[0] - eraser_world_r <= wx <= bounds[2] + eraser_world_r and
                        bounds[1] - eraser_world_r <= wy <= bounds[3] + eraser_world_r):
                    removed_obj = page.objects.pop(idx)
                    self._erased_objects_in_action.append((removed_obj, idx))
                    modified = True
        if modified:
            self.redraw()

    def _clear_transient_stroke(self) -> None:
        self.canvas.delete("transient_stroke")
        self._current_preview_item_id = None

    def _setup_keybindings(self) -> None:
        self.root.bind("<Control-s>", lambda e: self._on_save())
        self.root.bind("<Control-o>", lambda e: self._on_open())
        self.root.bind("<Control-n>", lambda e: self._on_new())
        self.root.bind("<Control-z>", lambda e: self._on_undo())
        self.root.bind("<Control-y>", lambda e: self._on_redo())


def main():
    app = ModernWhiteboardApp()
    app.root.mainloop()
if __name__ == "__main__":
    main()
