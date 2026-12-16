"""Safe scientific calculator with persisted local history."""
import ast
import math

import customtkinter as ctk
from core.i18n import tr

from core.data_store import read_json, write_json
from core.window_manager import register_window
from ui.design import (ACCENT,
    ACCENT_SOFT,
    BG,
    BG_DEEPEST,
    DANGER,
    DANGER_SOFT,
    MUTED,
    PANEL,
    PANEL_ACTIVE,
    PANEL_HOVER,
    TEXT,
    card,
    font,
    section_label,
    DANGER_HOVER,
    PANEL_ACTIVE_HOVER,
    accent_soft_hover,)

SAFE = {key: getattr(math, key) for key in ("sin", "cos", "tan", "sqrt", "log", "log10", "pi", "e", "radians")}


def open_calculator(app):
    w = ctk.CTkToplevel(app)
    w.title("MarwanaOS // " + tr("calc.title"))
    w.geometry("470x660")
    w.minsize(430, 600)
    w.configure(fg_color=BG)
    register_window(w, "REKENMACHINE")
    history = read_json("calculator_history.json", [])

    header = ctk.CTkFrame(w, fg_color="transparent")
    header.pack(fill="x", padx=20, pady=(18, 6))
    ctk.CTkLabel(header, text="∑", font=font("title", "bold"), text_color=ACCENT).pack(side="left", padx=(0, 10))
    ctk.CTkLabel(header, text="Rekenmachine", font=font("heading", "bold"), text_color=TEXT).pack(side="left")
    section_label(header, "Scientific", text_color=MUTED).pack(side="right", pady=8)

    display_card = card(w, fg_color=BG_DEEPEST)
    display_card.pack(fill="x", padx=20, pady=(6, 4))
    display = ctk.CTkEntry(display_card, height=56, font=font("title", mono=True),
                           justify="right", border_width=0, fg_color="transparent",
                           text_color=TEXT)
    display.pack(fill="x", padx=14, pady=(10, 0))
    from core import text_limits
    text_limits.guard_paste(display, "formula")
    result = ctk.CTkLabel(display_card, text="", font=font("body", mono=True),
                          text_color=ACCENT, anchor="e")
    result.pack(fill="x", padx=14, pady=(0, 4))
    history_lbl = ctk.CTkLabel(display_card, text="", font=font("micro", mono=True),
                               text_color=MUTED, anchor="e")
    history_lbl.pack(fill="x", padx=14, pady=(0, 10))

    def _paint_history():
        recent = history[:3]
        history_lbl.configure(
            text="  ·  ".join(f"{h['expression']} = {h['result']}" for h in recent))

    def calculate():
        text = display.get().replace("^", "**")
        try:
            tree = ast.parse(text, mode="eval")
            if any(isinstance(n, (ast.Attribute, ast.Subscript, ast.Import, ast.Lambda)) for n in ast.walk(tree)):
                raise ValueError(tr("calc.unsupported"))
            value = eval(compile(tree, "<calculator>", "eval"), {"__builtins__": {}}, SAFE)
            result.configure(text=f"= {value}", text_color=ACCENT)
            history.insert(0, {"expression": display.get(), "result": str(value)})
            write_json("calculator_history.json", history[:50])
            _paint_history()
        except Exception as e:
            result.configure(text=f"Fout: {e}", text_color=DANGER)

    grid = ctk.CTkFrame(w, fg_color="transparent")
    grid.pack(fill="both", expand=True, padx=20, pady=12)
    # Standaard rekenmachine-indeling: functieblok bovenaan, dan
    # 123 / 456 / 789 met de bewerkingsknoppen (/ * - + =) keurig
    # in de rechterkolom, 0 op de onderste rij.
    keys = ("sqrt(", "sin(", "cos(", "^", "pi",
            "log(", "1", "2", "3", "/",
            "(", "4", "5", "6", "*",
            ")", "7", "8", "9", "-",
            "C", "0", ".", "+", "=")
    for i, key in enumerate(keys):
        r, c = divmod(i, 5)
        if key == "=":
            btn = ctk.CTkButton(grid, text="=", height=48, corner_radius=10,
                                fg_color=ACCENT_SOFT, hover_color=accent_soft_hover(),
                                text_color=ACCENT, font=font("body", "bold"),
                                command=calculate)
        elif key == "C":
            btn = ctk.CTkButton(grid, text="C", height=48, corner_radius=10,
                                fg_color=DANGER_SOFT, hover_color=DANGER_HOVER,
                                text_color=DANGER, font=font("body", "bold"),
                                command=lambda: (display.delete(0, "end"), result.configure(text="")))
        elif key in "/*-+(":
            btn = ctk.CTkButton(grid, text=key, height=48, corner_radius=10,
                                fg_color=PANEL_ACTIVE, hover_color=PANEL_ACTIVE_HOVER,
                                text_color=ACCENT, font=font("body", "bold"),
                                command=lambda x=key: display.insert("end", x))
        elif key in ("sqrt(", "sin(", "cos(", "^", "pi", "log(", ")"):
            btn = ctk.CTkButton(grid, text=key, height=48, corner_radius=10,
                                fg_color=PANEL, hover_color=PANEL_HOVER,
                                text_color=MUTED, font=font("small", mono=True),
                                command=lambda x=key: display.insert("end", x))
        else:
            btn = ctk.CTkButton(grid, text=key, height=48, corner_radius=10,
                                fg_color=PANEL, hover_color=PANEL_HOVER,
                                text_color=TEXT, font=font("body"),
                                command=lambda x=key: display.insert("end", x))
        btn.grid(row=r, column=c, sticky="nsew", padx=3, pady=3)
    for i in range(5):
        grid.grid_columnconfigure(i, weight=1)
        grid.grid_rowconfigure(i, weight=1)

    # Tutorial targets (Phase 7) — registration only, no behavior change.
    try:
        from ui.tutorials.widget_targets import tag as _ttag
        _ttag(display, "calculator.display", app_id="Calculator",
              role="calc-display")
        _ttag(result, "calculator.result", app_id="Calculator",
              role="calc-result")
        _ttag(grid, "calculator.keypad", app_id="Calculator",
              role="calc-keypad")
    except Exception:
        pass

    w.bind("<Return>", lambda e: (calculate(), "break"))
    _paint_history()
    display.focus_set()
    return w
