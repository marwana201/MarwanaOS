import ast
import math
from fractions import Fraction

import customtkinter as ctk

from core.window_manager import register_window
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
    primary,
    section_label,
    style_entry)

SAFE = {name: getattr(math, name) for name in ("sin", "cos", "tan", "sqrt", "pi", "log", "radians")}


def open_math_toolbox(app):
    window = ctk.CTkToplevel(app)
    window.title("MarwanaOS // WISKUNDE-TOOLS")
    window.geometry("820x640")
    window.minsize(680, 560)
    window.configure(fg_color=BG)
    register_window(window, "WISKUNDE-TOOLS")

    header = ctk.CTkFrame(window, fg_color="transparent")
    header.pack(fill="x", padx=24, pady=(20, 6))
    ctk.CTkLabel(header, text="∑", font=font("title", "bold"), text_color=ACCENT).pack(side="left", padx=(0, 10))
    ctk.CTkLabel(header, text="Wiskunde-tools", font=font("heading", "bold"), text_color=TEXT).pack(side="left")
    section_label(header, "Scientific", text_color=MUTED).pack(side="right", pady=8)

    entry_card = card(window, fg_color=BG_DEEPEST)
    entry_card.pack(fill="x", padx=24, pady=(4, 0))
    entry = ctk.CTkEntry(entry_card, placeholder_text="Wetenschappelijke uitdrukking, bijv. sqrt(144) + sin(radians(30))",
                         height=44, border_width=0, fg_color="transparent", text_color=TEXT,
                         font=font("body", mono=True))
    entry.pack(fill="x", padx=16, pady=8)
    from core import text_limits
    text_limits.guard_paste(entry, "formula")
    result = ctk.CTkLabel(entry_card, text="Gereed", font=font("body", mono=True),
                          text_color=ACCENT, anchor="w")
    result.pack(fill="x", padx=16, pady=(0, 10))

    def calculate():
        try:
            tree = ast.parse(entry.get(), mode="eval")
            if any(isinstance(node, (ast.Attribute, ast.Subscript, ast.Import)) for node in ast.walk(tree)):
                raise ValueError("Niet-ondersteunde uitdrukking")
            result.configure(text=f"= {eval(compile(tree, '<calculator>', 'eval'), {'__builtins__': {}}, SAFE)}",
                             text_color=ACCENT)
        except Exception as error:
            result.configure(text=f"Controleer invoer: {error}", text_color=DANGER)

    entry.bind("<Return>", lambda _e: (calculate(), "break"))
    primary(window, "BEREKENEN", calculate, kind="accent", height=38, width=140,
            font=font("small", "bold")).pack(anchor="w", padx=24, pady=(8, 0))

    tools = card(window)
    tools.pack(fill="both", expand=True, padx=24, pady=12)
    ctk.CTkLabel(tools, text="Snelle tools", font=font("body", "bold"),
                 text_color=TEXT).pack(anchor="w", padx=16, pady=(14, 2))
    section_label(tools, "Voer waarden in, gescheiden door komma's", text_color=MUTED).pack(anchor="w", padx=16)

    quick = ctk.CTkEntry(tools, placeholder_text="Bijv. 12/18 · 25,200 · 3,4,5 · 10,20,30", height=40)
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
                value = f"Vereenvoudigd: {Fraction(text)}   Decimaal: {float(Fraction(text)):.6g}"
            elif kind == "percent":
                a, b = map(float, text.split(","))
                value = f"{a}% van {b} = {a*b/100:g}"
            elif kind == "pythagoras":
                a, b = map(float, text.split(","))
                value = f"Hypotenusa = {math.hypot(a,b):.4g}"
            else:
                values = list(map(float, text.split(",")))
                value = f"Gemiddelde = {sum(values)/len(values):.4g}"
            quick_result.configure(text=value, text_color=TEXT)
        except Exception:
            quick_result.configure(text="Gebruik het getoonde invoerformaat met geldige getallen.",
                                   text_color=DANGER)

    row = ctk.CTkFrame(tools, fg_color="transparent")
    row.pack(fill="x", padx=16, pady=(0, 14))
    for label, kind in (("BREUK", "fraction"), ("PROCENT", "percent"),
                        ("PYTHAGORAS", "pythagoras"), ("GEMIDDELDE", "average")):
        primary(row, label, lambda k=kind: tool(k), height=36, width=140,
                fg_color=PANEL, hover_color=PANEL_HOVER, border_width=1,
                border_color=BORDER, text_color=TEXT,
                font=font("micro", "bold", mono=True)).pack(side="left", padx=3)
    return window
