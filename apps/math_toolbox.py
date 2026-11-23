import ast
import math
from fractions import Fraction
import customtkinter as ctk
from core.window_manager import register_window

SAFE = {name: getattr(math, name) for name in ("sin", "cos", "tan", "sqrt", "pi", "log", "radians")}

def open_math_toolbox(app):
    window = ctk.CTkToplevel(app); window.title("MarwanaOS // MATH TOOLBOX"); window.geometry("800x620"); window.configure(fg_color="#09111D"); register_window(window, "MATH TOOLBOX")
    ctk.CTkLabel(window, text="MATH TOOLBOX", font=("Segoe UI", 22, "bold")).pack(anchor="w", padx=24, pady=(20, 8))
    entry = ctk.CTkEntry(window, placeholder_text="Scientific expression, e.g. sqrt(144) + sin(radians(30))", height=38); entry.pack(fill="x", padx=24)
    result = ctk.CTkLabel(window, text="Ready", font=("Consolas", 15), text_color="#58D6E8"); result.pack(anchor="w", padx=24, pady=8)
    def calculate():
        try:
            tree = ast.parse(entry.get(), mode="eval")
            if any(isinstance(node, (ast.Attribute, ast.Subscript, ast.Import)) for node in ast.walk(tree)): raise ValueError("Unsupported expression")
            result.configure(text=f"= {eval(compile(tree, '<calculator>', 'eval'), {'__builtins__': {}}, SAFE)}")
        except Exception as error: result.configure(text=f"Check input: {error}", text_color="#FF8080")
    ctk.CTkButton(window, text="CALCULATE", command=calculate).pack(anchor="w", padx=24, pady=(0, 12))
    tools = ctk.CTkFrame(window, fg_color="#101B2A"); tools.pack(fill="both", expand=True, padx=24, pady=8)
    ctk.CTkLabel(tools, text="Quick tools — enter values separated by commas", font=("Segoe UI", 14, "bold")).pack(anchor="w", padx=16, pady=(14, 5))
    quick = ctk.CTkEntry(tools, placeholder_text="Examples: 12/18 · 25,200 · 3,4,5 · 10,20,30"); quick.pack(fill="x", padx=16, pady=5)
    quick_result = ctk.CTkLabel(tools, text="", justify="left"); quick_result.pack(anchor="w", padx=16, pady=8)
    def tool(kind):
        try:
            text = quick.get().strip()
            if kind == "fraction": value = f"Simplified: {Fraction(text)}   Decimal: {float(Fraction(text)):.6g}"
            elif kind == "percent": a,b = map(float,text.split(",")); value = f"{a}% of {b} = {a*b/100:g}"
            elif kind == "pythagoras": a,b = map(float,text.split(",")); value = f"Hypotenuse = {math.hypot(a,b):.4g}"
            else:
                values = list(map(float,text.split(","))); value = f"Average = {sum(values)/len(values):.4g}"
            quick_result.configure(text=value, text_color="#E8F3FF")
        except Exception: quick_result.configure(text="Use the shown input format with valid numbers.", text_color="#FF8080")
    row = ctk.CTkFrame(tools, fg_color="transparent"); row.pack(fill="x", padx=16, pady=6)
    for label, kind in (("FRACTION", "fraction"), ("PERCENT", "percent"), ("PYTHAGORAS", "pythagoras"), ("AVERAGE", "average")):
        ctk.CTkButton(row, text=label, width=130, command=lambda k=kind: tool(k)).pack(side="left", padx=3)
