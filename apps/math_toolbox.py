from core.i18n import tr
import ast
import math
from fractions import Fraction

import customtkinter as ctk

from core.window_manager import register_window
from ui import a11y
from ui.design import (ACCENT,
    BG,
    BG_DEEPEST,
    BORDER,
    DANGER,
    MUTED,
    PANEL,
    PANEL_HOVER,
    TEXT,
    card,
    font,
    icon_button,
    primary,
    resolve,
    section_label,
    style_entry)

SAFE = {name: getattr(math, name) for name in ("sin", "cos", "tan", "sqrt", "pi", "log", "radians")}


def open_math_toolbox(app, *, container=None, compact=None):
    """Build the Math Toolbox.

    ``container`` (WP-U-5I): when a frame is passed, the full UI is
    built inside it — no toplevel, window registration or chrome —
    for the Focus Pane host. The standalone window path is unchanged.
    The app is stateless (no storage, no threads, no dialogs), so no
    ``_pane_flush``/``_surface_reload`` hooks are needed: pane content
    is simply rebuilt fresh on every show.
    """
    is_pane = container is not None
    compact = is_pane if compact is None else compact
    # Theme-resolved surfaces (WP-U-5I): dark values identical to the
    # legacy constants; light mode gets the shared light ramp.
    BG = resolve("background_secondary")
    BG_DEEPEST = resolve("background")
    PANEL = resolve("surface")
    PANEL_HOVER = resolve("surface_hover")
    BORDER = resolve("border")
    TEXT = resolve("text_primary")
    MUTED = resolve("text_secondary")

    w = container if is_pane else ctk.CTkToplevel(app)
    if not is_pane:
        w.title("MarwanaOS // " + tr("math_toolbox.title"))
        w.geometry("820x640")
        w.minsize(680, 560)
        w.configure(fg_color=BG)
        register_window(w, "MATH-TOOLS")

    pad = 14 if compact else 24
    header = ctk.CTkFrame(w, fg_color="transparent")
    header.pack(fill="x", padx=pad, pady=(10 if compact else 20, 6))
    ctk.CTkLabel(header, text="∑", font=font("title", "bold"), text_color=ACCENT).pack(side="left", padx=(0, 10))
    ctk.CTkLabel(header, text=tr("math_toolbox.title"), font=font("heading", "bold"), text_color=TEXT).pack(side="left")

    def _open_in_pane():
        try:
            from core.app_navigation import activate_app
            activate_app(app, "Math Toolbox", surface="pane")
        except Exception:
            pass

    # Window mode only: "show in Focus Pane" affordance when the
    # desktop shell provides a pane host (WP-U-5I).
    if not is_pane:
        try:
            _desk = getattr(app, "desktop", None)
            if getattr(_desk, "focus_pane", None) is not None:
                _pb = icon_button(header, "⧉", command=_open_in_pane,
                                  size=26, kind="ghost")
                a11y.label_icon_button(_pb, tr("focus_pane.open_pane"))
                _pb.pack(side="right", padx=(0, 10))
        except Exception:
            pass
    section_label(header, "Scientific", text_color=MUTED).pack(side="right", pady=8)

    entry_card = card(w, fg_color=BG_DEEPEST)
    entry_card.pack(fill="x", padx=pad, pady=(4, 0))
    entry = ctk.CTkEntry(entry_card, placeholder_text=tr("math_toolbox.expr_placeholder"),
                         height=44, border_width=0, fg_color="transparent", text_color=TEXT,
                         font=font("body", mono=True))
    entry.pack(fill="x", padx=16, pady=8)
    from core import text_limits
    text_limits.guard_paste(entry, "formula")
    result = ctk.CTkLabel(entry_card, text=tr("math_toolbox.ready"), font=font("body", mono=True),
                          text_color=ACCENT, anchor="w")
    result.pack(fill="x", padx=16, pady=(0, 10))

    def calculate():
        try:
            tree = ast.parse(entry.get(), mode="eval")
            if any(isinstance(node, (ast.Attribute, ast.Subscript, ast.Import)) for node in ast.walk(tree)):
                raise ValueError(tr("math_toolbox.unsupported_expr"))
            result.configure(text=f"= {eval(compile(tree, '<calculator>', 'eval'), {'__builtins__': {}}, SAFE)}",
                             text_color=ACCENT)
        except Exception as error:
            result.configure(text=f"{tr('math_toolbox.check_input')}: {error}", text_color=DANGER)

    entry.bind("<Return>", lambda _e: (calculate(), "break"))
    primary(w, tr("math_toolbox.calculate"), calculate, kind="accent", height=38, width=140,
            font=font("small", "bold")).pack(anchor="w", padx=pad, pady=(8, 0))

    tools = card(w)
    tools.pack(fill="both", expand=True, padx=pad, pady=12)
    ctk.CTkLabel(tools, text=tr("math_toolbox.quick_tools"), font=font("body", "bold"),
                 text_color=TEXT).pack(anchor="w", padx=16, pady=(14, 2))
    section_label(tools, tr("math_toolbox.values_hint"), text_color=MUTED).pack(anchor="w", padx=16)

    quick = ctk.CTkEntry(tools, placeholder_text=tr("math_toolbox.quick_placeholder"), height=40)
    style_entry(quick)
    quick.pack(fill="x", padx=16, pady=(8, 4))
    text_limits.guard_paste(quick, "formula")
    quick_result = ctk.CTkLabel(tools, text="", justify="left", font=font("body", mono=True),
                                text_color=TEXT, anchor="w")
    quick_result.pack(anchor="w", padx=16, pady=8)

    def tool(kind):
        try:
            text = quick.get().strip()
            if kind == "fraction":
                value = f"{tr('math_toolbox.simplified')}: {Fraction(text)}   {tr('math_toolbox.decimal')}: {float(Fraction(text)):.6g}"
            elif kind == "percent":
                a, b = map(float, text.split(","))
                value = f"{a}% {tr('math_toolbox.of')} {b} = {a*b/100:g}"
            elif kind == "pythagoras":
                a, b = map(float, text.split(","))
                value = f"{tr('math_toolbox.hypotenuse')} = {math.hypot(a,b):.4g}"
            else:
                values = list(map(float, text.split(",")))
                value = f"{tr('math_toolbox.average_label')} = {sum(values)/len(values):.4g}"
            quick_result.configure(text=value, text_color=TEXT)
        except Exception:
            quick_result.configure(text=tr("math_toolbox.invalid_format"),
                                   text_color=DANGER)

    row = ctk.CTkFrame(tools, fg_color="transparent")
    row.pack(fill="x", padx=16, pady=(0, 14))
    # Compact pane (~460 px) cannot fit four 140 px buttons — shrink them.
    btn_w = 96 if compact else 140
    for label, kind in ((tr("math_toolbox.btn_fraction"), "fraction"), (tr("math_toolbox.btn_percent"), "percent"),
                        (tr("math_toolbox.btn_pythagoras"), "pythagoras"), (tr("math_toolbox.btn_average"), "average")):
        primary(row, label, lambda k=kind: tool(k), height=36, width=btn_w,
                fg_color=PANEL, hover_color=PANEL_HOVER, border_width=1,
                border_color=BORDER, text_color=TEXT,
                font=font("micro", "bold", mono=True)).pack(side="left", padx=3)

    # Tutorial targets (Phase 9) — registration only, no behavior change.
    try:
        from ui.tutorials.widget_targets import tag as _ttag
        _ttag(entry, "math_toolbox.entry", app_id="Math Toolbox",
              role="expression-entry")
        _ttag(result, "math_toolbox.result", app_id="Math Toolbox",
              role="result")
        _ttag(quick, "math_toolbox.quick", app_id="Math Toolbox",
              role="quick-tools-entry")
        _ttag(tools, "math_toolbox.tools", app_id="Math Toolbox",
              role="quick-tools")
    except Exception:
        pass
    return w
