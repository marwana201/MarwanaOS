"""Rich-text, code syntax highlighting, and 2D mathematical rendering for MARWANA CHAT.

Pure Tkinter and CustomTkinter implementation using native Text tags.
No external LaTeX, webview, or browser dependencies required.
Supports:
- True 2D fractions, radicals, powers, integrals, matrices, limits, summations
- Inline math ($...$, \\(...\\)) and display math ($$...$$, \\[...\\])
- Lightweight syntax highlighting for Python, JS, SQL, HTML, CSS, Shell, JSON
- Code block line numbering, copy buttons, language badges
- Emoji and Unicode mathematical typography via Segoe UI / Cambria Math
"""
from __future__ import annotations

import os
import re
import tkinter as tk
import tkinter.font as tkfont
from tkinter import messagebox

from core.config import accent_color
from ui.design import BG, BG_ALT, BG_DEEPEST

CODE_BACKGROUND = BG_ALT
CODE_BORDER = "#1E2C3D"
TEXT = "#F0F0EC"
MUTED = "#8B97A2"
CHAMPAGNE = "#C6B895"
CYAN = accent_color()
USER_COLOR = "#8AC8FF"

_SUPERSCRIPT = str.maketrans(
    "0123456789+-=()nabcdefghijklmnoprstuvwxyzABDEGHIJKLMNOPRTUVW",
    "⁰¹²³⁴⁵⁶⁷⁸⁹⁺⁻⁼⁽⁾ⁿᵃᵇᶜᵈᵉᶠᵍʰⁱʲᵏˡᵐⁿᵒᵖʳˢᵗᵘᵛʷˣʸᶻᴬᴮᴰᴱᴳᴴᴵᴶᴷᴸᴹᴺᴼᴾᴿᵀᵁⱽᵂ"
)
_SUBSCRIPT = str.maketrans(
    "0123456789+-=()aehijklmnoprstuvx",
    "₀₁₂₃₄₅₆₇₈₉₊₋₌₍₎ₐₑₕᵢⱼₖₗₘₙₒₚᵣₛₜᵤᵥₓ"
)

_GREEK = {
    "alpha": "α", "beta": "β", "gamma": "γ", "delta": "δ", "epsilon": "ε", "varepsilon": "ε",
    "zeta": "ζ", "eta": "η", "theta": "θ", "vartheta": "ϑ", "iota": "ι", "kappa": "κ",
    "lambda": "λ", "mu": "μ", "nu": "ν", "xi": "ξ", "pi": "π", "varpi": "ϖ",
    "rho": "ρ", "varrho": "ϱ", "sigma": "σ", "varsigma": "ς", "tau": "τ", "upsilon": "υ",
    "phi": "φ", "varphi": "ϕ", "chi": "χ", "psi": "ψ", "omega": "ω",
    "Gamma": "Γ", "Delta": "Δ", "Theta": "Θ", "Lambda": "Λ", "Xi": "Ξ",
    "Pi": "Π", "Sigma": "Σ", "Upsilon": "Υ", "Phi": "Φ", "Psi": "Ψ", "Omega": "Ω",
}

_OPERATORS = {
    "pm": "±", "mp": "∓", "times": "×", "cdot": "·", "div": "÷", "ast": "*", "star": "⋆",
    "leq": "≤", "geq": "≥", "neq": "≠", "approx": "≈", "equiv": "≡", "sim": "∼", "propto": "∝",
    "le": "≤", "ge": "≥", "ne": "≠", "gg": "≫", "ll": "≪",
    "infty": "∞", "partial": "∂", "nabla": "∇",
    "forall": "∀", "exists": "∃", "nexists": "∄", "in": "∈", "notin": "∉",
    "subset": "⊂", "subseteq": "⊆", "supset": "⊃", "supseteq": "⊇", "cup": "∪", "cap": "∩",
    "emptyset": "∅", "varnothing": "∅",
    "leftarrow": "←", "rightarrow": "→", "to": "→", "gets": "←", "mapsto": "↦",
    "Leftarrow": "⇐", "Rightarrow": "⇒",
    "implies": "⇒", "iff": "⇔", "leftrightarrow": "↔",
    "angle": "∠", "perp": "⊥", "parallel": "∥", "triangle": "△", "degree": "°",
    "int": "∫", "iint": "∬", "iiint": "∭", "oint": "∮", "sum": "∑", "prod": "∏",
}

_PYTHON_KEYWORDS = {
    "and", "as", "assert", "async", "await", "break", "class", "continue", "def", "del",
    "elif", "else", "except", "finally", "for", "from", "global", "if", "import", "in",
    "is", "lambda", "nonlocal", "not", "or", "pass", "raise", "return", "try", "while",
    "with", "yield", "True", "False", "None"
}

_JS_KEYWORDS = {
    "break", "case", "catch", "class", "const", "continue", "debugger", "default", "delete",
    "do", "else", "export", "extends", "finally", "for", "function", "if", "import", "in",
    "instanceof", "let", "new", "return", "super", "switch", "this", "throw", "try",
    "typeof", "var", "void", "while", "with", "yield", "true", "false", "null", "undefined"
}

_SQL_KEYWORDS = {
    "select", "from", "where", "insert", "update", "delete", "create", "drop", "alter",
    "table", "into", "values", "join", "inner", "left", "right", "outer", "on", "group",
    "by", "order", "having", "limit", "and", "or", "not", "null", "as", "primary", "key"
}

# Deliberately conservative: a fraction is either a number, a single variable,
# or a parenthesised expression.  This keeps paths and URLs such as
# ``https://example.org/a/b`` out of the mathematical renderer.
_RAW_FRACTION = re.compile(
    r"(?<![\w/:])(?P<num>\([^()\n]+\)|\d+|[A-Za-z])\s*/\s*"
    r"(?P<den>\([^()\n]+\)|\d+|[A-Za-z])(?![\w/])"
)
_EMOJI = re.compile(
    r"[\U0001F000-\U0001FAFF\u2600-\u27BF]"
    r"(?:[\uFE0F\u200D\U0001F000-\U0001FAFF\u2600-\u27BF])*"
)


def configure_tags(text: tk.Text, theme_config: dict | None = None) -> None:
    """Configure text styling tags with optional theme customization."""
    cfg = theme_config or {}
    font_family = cfg.get("font_family", "Segoe UI")
    font_size = int(cfg.get("font_size", 13))
    code_font_size = int(cfg.get("code_font_size", max(10, font_size - 2)))
    compact = bool(cfg.get("compact_messages", False))
    # _insert_emoji_aware reads this flag to honour the "emoji_display" setting.
    text._emoji_enabled = bool(cfg.get("emoji_display", True))
    # _insert_inline reads this to honour the "math_rendering" setting.
    text._math_enabled = bool(cfg.get("math_rendering", True))

    msg_gap1, msg_gap3 = (8, 6) if compact else (11, 8)
    body_gap1, body_gap3 = (1, 4) if compact else (2, 8)

    # Base message tags.  Text tags cannot provide CSS-style padding, but the
    # matching backgrounds, margins and spacing create calm, distinct message
    # surfaces without rebuilding the entire transcript for every stream part.
    user_background = cfg.get("user_msg_bg", "#0E1A27")
    assistant_background = cfg.get("ai_msg_bg", "#0A1420")
    text.tag_configure("user", foreground=USER_COLOR, background=user_background,
                       font=(font_family, font_size, "bold"), spacing1=msg_gap1,
                       lmargin1=26, lmargin2=26, rmargin=80)
    text.tag_configure("user_stamp", foreground=MUTED, font=(font_family, max(9, font_size - 3)))
    text.tag_configure("user_body", foreground=TEXT, background=user_background,
                       font=(font_family, font_size), lmargin1=26, lmargin2=26, rmargin=80,
                       spacing1=body_gap1, spacing3=body_gap3)
    text.tag_configure("assistant", foreground=CHAMPAGNE, background=assistant_background,
                       font=(font_family, font_size, "bold"), spacing1=msg_gap1,
                       lmargin1=18, lmargin2=18, rmargin=28)
    text.tag_configure("assistant_stamp", foreground=MUTED, font=(font_family, max(9, font_size - 3)))
    text.tag_configure("assistant_body", foreground=TEXT, background=assistant_background,
                       font=(font_family, font_size), lmargin1=18, lmargin2=18, rmargin=28,
                       spacing1=body_gap1, spacing3=4)
    text.tag_configure("body", foreground=TEXT, font=(font_family, font_size), spacing1=2, spacing3=2)
    text.tag_configure("emoji", font=("Segoe UI Emoji", font_size), spacing1=1, spacing3=1)

    # Markdown styles
    text.tag_configure("heading", foreground=TEXT, font=(font_family, font_size + 3, "bold"), spacing1=8, spacing3=4)
    text.tag_configure("subheading", foreground=CYAN, font=(font_family, font_size + 1, "bold"), spacing1=6, spacing3=3)
    text.tag_configure("bold", font=(font_family, font_size, "bold"))
    text.tag_configure("italic", font=(font_family, font_size, "italic"))
    text.tag_configure("quote", foreground=MUTED, lmargin1=18, lmargin2=18, rmargin=12, spacing1=4, spacing3=4)
    text.tag_configure("rule", foreground="#354657", justify="center", spacing1=8, spacing3=8)
    text.tag_configure("inline_code", foreground="#E9D9B5", background=BG, font=("Cascadia Mono", font_size - 1))

    # Mathematics tags (Cambria Math handles complex OpenType mathematical glyphs)
    text.tag_configure("math", foreground="#E2EDF4", background=BG_DEEPEST, font=("Cambria Math", font_size + 1))
    text.tag_configure("math_pending", foreground=MUTED, background="#0E1620",
                       font=("Cambria Math", font_size), overstrike=False)
    text.tag_configure("display_math", foreground="#F0F0EC", background=BG_DEEPEST,
                       font=("Cambria Math", font_size + 2), justify="center", spacing1=8, spacing3=8)

    # Code tags
    text.tag_configure("code_box", foreground=TEXT, background=CODE_BACKGROUND,
                       font=("Cascadia Mono", code_font_size), lmargin1=14, lmargin2=14, rmargin=14, spacing1=3, spacing3=3)
    text.tag_configure("code_kw", foreground="#E5C07B", font=("Cascadia Mono", code_font_size, "bold"))
    text.tag_configure("code_str", foreground="#98C379", font=("Cascadia Mono", code_font_size))
    text.tag_configure("code_com", foreground="#637282", font=("Cascadia Mono", code_font_size, "italic"))
    text.tag_configure("code_num", foreground="#D19A66", font=("Cascadia Mono", code_font_size))
    text.tag_configure("code_fn", foreground="#61AFEF", font=("Cascadia Mono", code_font_size))
    text.tag_configure("code_lineno", foreground="#4B5663", font=("Cascadia Mono", max(9, code_font_size - 1)))
    text.tag_configure("badge", foreground=CYAN, background="#12202F", font=("Segoe UI", 9, "bold"))

    # Welcome/empty-state — getagd blok dat bij het eerste echte
    # bericht wordt gewist (zie clear_welcome).
    text.tag_configure("welcome_title", foreground=TEXT,
                       font=(font_family, font_size + 6, "bold"),
                       justify="center", spacing1=48, spacing3=10)
    text.tag_configure("welcome_sub", foreground=MUTED,
                       font=(font_family, font_size),
                       justify="center", spacing1=0, spacing3=18)
    text.tag_configure("welcome_hint", foreground=MUTED,
                       font=(font_family, max(9, font_size - 2)),
                       justify="center", spacing1=0, spacing3=4)
    text.tag_configure("welcome_sugg", foreground=CYAN,
                       font=(font_family, font_size),
                       justify="center", underline=True,
                       spacing1=0, spacing3=2)


class FractionWidget(tk.Canvas):
    """Small embedded Canvas that draws a genuine stacked inline fraction."""

    def __init__(self, master: tk.Misc, numerator: str, denominator: str, *,
                 foreground: str = TEXT, background: str = BG_DEEPEST, font_size: int = 13):
        font = tkfont.Font(root=master, family="Cambria Math", size=max(10, font_size))
        numerator = numerator.strip()
        denominator = denominator.strip()
        content_width = max(font.measure(numerator), font.measure(denominator), 12)
        width = content_width + 12
        line_y = font.metrics("linespace") + 3
        height = line_y + font.metrics("linespace") + 6
        super().__init__(master, width=width, height=height, bg=background,
                         highlightthickness=0, bd=0, takefocus=0)
        self.create_text(width / 2, 2, text=numerator, anchor="n", fill=foreground, font=font)
        self.create_line(4, line_y, width - 4, line_y, fill=foreground, width=1)
        self.create_text(width / 2, line_y + 2, text=denominator, anchor="n", fill=foreground, font=font)


def _tag_font_size(text: tk.Text, tag: str, fallback: int = 13) -> int:
    """Extract the point size from a Tk font spec without crashing on style suffixes."""
    spec = text.tag_cget(tag, "font")
    if not spec:
        return fallback
    for token in reversed(spec.split()):
        try:
            return int(token)
        except ValueError:
            continue
    return fallback


def _insert_fraction(text: tk.Text, numerator: str, denominator: str, tag: str = "body") -> None:
    """Embed a fraction while keeping the original source in session storage."""
    background = text.tag_cget(tag, "background") or text.cget("background")
    foreground = text.tag_cget(tag, "foreground") or TEXT
    size = _tag_font_size(text, tag, fallback=13)
    widget = FractionWidget(text, numerator, denominator, foreground=foreground,
                            background=background, font_size=size)
    text.window_create("end", window=widget, padx=1, pady=1)


def _insert_plain_with_fractions(text: tk.Text, value: str, tag: str = "body") -> None:
    """Insert prose with emoji styling and safe, real inline fractions."""
    position = 0
    for match in _RAW_FRACTION.finditer(value):
        if match.start() > position:
            _insert_emoji_aware(text, value[position:match.start()], tag)
        _insert_fraction(text, match.group("num"), match.group("den"), tag)
        position = match.end()
    if position < len(value):
        _insert_emoji_aware(text, value[position:], tag)


def find_inline_fractions(value: str) -> list[tuple[str, str]]:
    """Return only prose fractions that are eligible for the visual renderer.

    Kept separate from rendering so the recognition rules can be tested without
    creating a GUI window.
    """
    return [(match.group("num"), match.group("den")) for match in _RAW_FRACTION.finditer(value)]


def _insert_emoji_aware(text: tk.Text, value: str, tag: str) -> None:
    if not getattr(text, "_emoji_enabled", True):
        text.insert("end", value, tag)
        return
    position = 0
    for match in _EMOJI.finditer(value):
        if match.start() > position:
            text.insert("end", value[position:match.start()], tag)
        text.insert("end", match.group(0), (tag, "emoji"))
        position = match.end()
    if position < len(value):
        text.insert("end", value[position:], tag)


def latex_to_readable(source: str, is_display: bool = False) -> str:
    """Render LaTeX expressions into high-fidelity Unicode and 2D math layout."""
    val = source.strip()
    if not val:
        return ""

    val = re.sub(r"\\boxed\{([^{}]*)\}", r"\1", val)
    val = val.replace(r"\left", "").replace(r"\right", "")
    # Big-delimiter commands: \bigl( \Biggl] \big \Bigg etc. — the size hint
    # is noise. Pattern requires 'big'/'Big' + optional g + optional l/r/m;
    # a bare \b (as in \begin, \beta, \bar) must NOT match.
    val = re.sub(r"\\[bB]i[gG]{1,2}[lrm]?", "", val)
    # Plain-TeX fraction: {a} \over {b} -> \frac{a}{b}
    val = re.sub(r"\{([^{}]*)\}\s*\\over\s*\{([^{}]*)\}", r"\\frac{\1}{\2}", val)
    # Fraction variants all render identically.
    val = val.replace(r"\dfrac", r"\frac").replace(r"\tfrac", r"\frac")
    # Spacing commands — the (?<!\\) lookbehind keeps LaTeX row separators
    # ('\\\\ ', two backslashes + space) intact for matrix/cases splitting.
    val = re.sub(r"(?<!\\)\\[,;!]|(?<!\\)\\ |\\quad|\\qquad", " ", val)
    # Escaped punctuation stays literal.
    val = re.sub(r"\\([%$&#_{}])", r"\1", val)

    # Alignment/array environments: keep the math, drop the LaTeX scaffolding
    # the renderer cannot draw (models emit these constantly).
    val = re.sub(r"\\begin\{(aligned|gathered|split|multline|align\*?|equation\*?)\*?\}", "", val)
    val = re.sub(r"\\end\{(aligned|gathered|split|multline|align\*?|equation\*?)\*?\}", "", val)
    val = re.sub(r"\\begin\{array\}\{[^}]*\}", "", val)
    val = re.sub(r"\\end\{array\}", "", val)

    # Matrices: \begin{pmatrix} ... \end{pmatrix} or bmatrix / matrix
    matrix_match = re.search(r"\\begin\{(pmatrix|bmatrix|matrix|vmatrix)\}([\s\S]*?)\\end\{\1\}", val)
    if matrix_match:
        mtype, mbody = matrix_match.group(1), matrix_match.group(2)
        raw_rows = [r.strip() for r in mbody.strip().split(r"\\") if r.strip()]
        rows = [[c.strip() for c in r.split("&")] for r in raw_rows]
        if rows:
            col_widths = [max(len(latex_to_readable(row[c])) for row in rows if c < len(row)) for c in range(max(len(r) for r in rows))]
            formatted_rows = []
            for r in rows:
                row_str = "  ".join(latex_to_readable(r[c]).center(col_widths[c]) if c < len(r) else "" for c in range(len(col_widths)))
                formatted_rows.append(row_str)
            n = len(formatted_rows)
            res = []
            left_delim = "⎡" if mtype == "bmatrix" else ("⎛" if mtype == "pmatrix" else "│")
            mid_delim = "⎢" if mtype == "bmatrix" else ("⎜" if mtype == "pmatrix" else "│")
            right_delim = "⎤" if mtype == "bmatrix" else ("⎞" if mtype == "pmatrix" else "│")
            right_mid = "⎥" if mtype == "bmatrix" else ("⎟" if mtype == "pmatrix" else "│")
            left_bot = "⎣" if mtype == "bmatrix" else ("⎝" if mtype == "pmatrix" else "│")
            right_bot = "⎦" if mtype == "bmatrix" else ("⎠" if mtype == "pmatrix" else "│")
            if n == 1:
                res.append(f"[{formatted_rows[0]}]")
            else:
                for i, r in enumerate(formatted_rows):
                    if i == 0:
                        res.append(f"{left_delim}  {r}  {right_delim}")
                    elif i == n - 1:
                        res.append(f"{left_bot}  {r}  {right_bot}")
                    else:
                        res.append(f"{mid_delim}  {r}  {right_mid}")
            val = val[:matrix_match.start()] + "\n" + "\n".join(res) + "\n" + val[matrix_match.end():]

    # Cases (systems of equations): \begin{cases} ... \end{cases}
    cases_match = re.search(r"\\begin\{cases\}([\s\S]*?)\\end\{cases\}", val)
    if cases_match:
        cbody = cases_match.group(1)
        raw_rows = [r.strip() for r in cbody.strip().split(r"\\") if r.strip()]
        rows = []
        for r in raw_rows:
            # Piecewise: 'expr & cond' — de voorwaarde blijft leesbaar
            # als "expr  als  cond" i.p.v. wegvallende alignment.
            if "&" in r:
                left, _, cond = r.partition("&")
                rows.append(f"{latex_to_readable(left)}  als  "
                            f"{latex_to_readable(cond)}")
            else:
                rows.append(latex_to_readable(r))
        n = len(rows)
        res = []
        if n == 1:
            res.append(f"⎧ {rows[0]}")
        else:
            for i, r in enumerate(rows):
                prefix = "⎧ " if i == 0 else ("⎩ " if i == n - 1 else "⎪ ")
                res.append(f"{prefix}{r}")
        val = val[:cases_match.start()] + "\n" + "\n".join(res) + "\n" + val[cases_match.end():]

    # LaTeX line break \\ becomes a real newline and & (alignment tab)
    # collapses to spacing — AFTER matrix/cases processing, which uses
    # \\ as its row separator.
    val = val.replace("&", "  ")
    if is_display:
        val = re.sub(r"\\\\", "\n", val)

    # Limits: \lim_{x \to 0}
    val = re.sub(r"\\lim_\{([^}]+)\}", lambda m: f"lim[{latex_to_readable(m.group(1))}]", val)

    # Integrals, summations, products with limits
    val = re.sub(r"\\int_\{([^}]+)\}\^\{([^}]+)\}", lambda m: f"∫[{latex_to_readable(m.group(1))} → {latex_to_readable(m.group(2))}] ", val)
    val = re.sub(r"\\int_([0-9a-zA-Z])\^([0-9a-zA-Z])", lambda m: f"∫[{m.group(1)} → {m.group(2)}] ", val)
    val = re.sub(r"\\sum_\{([^}]+)\}\^\{([^}]+)\}", lambda m: f"∑[{latex_to_readable(m.group(1))} → {latex_to_readable(m.group(2))}] ", val)
    val = re.sub(r"\\prod_\{([^}]+)\}\^\{([^}]+)\}", lambda m: f"∏[{latex_to_readable(m.group(1))} → {latex_to_readable(m.group(2))}] ", val)

    # Roots: \sqrt[n]{x} and \sqrt{x}
    val = re.sub(r"\\sqrt\[([^\]]+)\]\{([^{}]*)\}", lambda m: f"{m.group(1).translate(_SUPERSCRIPT)}√({latex_to_readable(m.group(2))})", val)
    val = re.sub(r"\\sqrt\{([^{}]*)\}", lambda m: f"√({latex_to_readable(m.group(1))})", val)

    # Binomial: \binom{n}{k}
    val = re.sub(r"\\binom\{([^}]+)\}\{([^}]+)\}", lambda m: f"({latex_to_readable(m.group(1))} over {latex_to_readable(m.group(2))})", val)

    # Fractions: \frac{num}{den}
    def repl_frac(m):
        num = latex_to_readable(m.group(1))
        den = latex_to_readable(m.group(2))
        vulgar = {
            ("1", "2"): "½", ("1", "3"): "⅓", ("2", "3"): "⅔", ("1", "4"): "¼", ("3", "4"): "¾",
            ("1", "5"): "⅕", ("2", "5"): "⅖", ("3", "5"): "⅗", ("4", "5"): "⅘", ("1", "6"): "⅙",
            ("5", "6"): "⅚", ("1", "8"): "⅛", ("3", "8"): "⅜", ("5", "8"): "⅝", ("7", "8"): "⅞"
        }
        if (num.strip(), den.strip()) in vulgar:
            return vulgar[(num.strip(), den.strip())]
        if is_display and len(num) < 36 and len(den) < 36 and "\n" not in num and "\n" not in den:
            width = max(len(num), len(den)) + 4
            bar = "─" * width
            return f"\n{num.center(width)}\n{bar}\n{den.center(width)}\n"
        return f"({num})⁄({den})"

    # Handle nested fractions by running multiple passes
    for _ in range(3):
        if r"\frac" in val:
            val = re.sub(r"\\frac\{([^{}]*)\}\{([^{}]*)\}", repl_frac, val)

    # Greek letters and operators
    val = re.sub(r"\\([A-Za-z]+)", lambda m: _GREEK.get(m.group(1), _OPERATORS.get(m.group(1), m.group(0))), val)

    # Standard functions: \sin, \cos, \tan, etc.
    val = re.sub(r"\\(sin|cos|tan|cot|sec|csc|arcsin|arccos|arctan|sinh|cosh|tanh|ln|log|exp|det|deg|gcd|min|max|inf|sup)\b", r"\1", val)
    # Number sets: \mathbb{R} -> ℝ etc.
    _MATHBB = {"R": "ℝ", "N": "ℕ", "Z": "ℤ", "Q": "ℚ", "C": "ℂ", "H": "ℍ", "P": "ℙ"}
    val = re.sub(r"\\mathbb\{(.)\}", lambda m: _MATHBB.get(m.group(1), m.group(0)), val)
    # Accents: \hat{x} \bar{x} \vec{x} \dot{x} \tilde{x} -> combining marks
    val = re.sub(r"\\(?:hat|widehat)\{([^{}]+)\}", r"\1̂", val)
    val = re.sub(r"\\(?:bar|overline)\{([^{}]+)\}", r"\1̄", val)
    val = re.sub(r"\\(?:tilde|widetilde)\{([^{}]+)\}", r"\1̃", val)
    val = re.sub(r"\\dot\{([^{}]+)\}", r"\1̇", val)
    val = re.sub(r"\\ddot\{([^{}]+)\}", r"\1̈", val)
    # Text tags: \text{...}, \mathrm{...}
    val = re.sub(r"\\(?:text|mathrm|mathbf|mathit|mathsf|mathtt|operatorname|mathrm|boldsymbol|mathcal)\{([^{}]*)\}", r"\1", val)

    # Exponents: ^{...} and ^x
    val = re.sub(r"\^\{([^{}]+)\}", lambda m: m.group(1).translate(_SUPERSCRIPT), val)
    val = re.sub(r"\^([0-9a-zA-Z\+\-\=])", lambda m: m.group(1).translate(_SUPERSCRIPT), val)
    # Subscripts: _{...} and _x
    val = re.sub(r"_\{([^{}]+)\}", lambda m: m.group(1).translate(_SUBSCRIPT), val)
    val = re.sub(r"_([0-9a-zA-Z\+\-\=])", lambda m: m.group(1).translate(_SUBSCRIPT), val)

    # Vectors: \vec{x}
    val = re.sub(r"\\vec\{([^{}]+)\}", r"\1⃗", val)

    # Safe fallback (eis 3): unknown LaTeX commands are dropped explicitly,
    # their braced argument kept as plain content — never raw \cmd visible.
    val = re.sub(r"\\[a-zA-Z]+\*?", "", val)
    # Leftover grouping braces carry no meaning once commands are resolved.
    val = val.replace("{", "").replace("}", "")

    return val.strip()


def _is_math_token(s: str) -> bool:
    """Determine reliably whether a dollar-delimited string is true math."""
    if s.startswith("$$") or s.startswith("\\[") or s.startswith("\\("):
        return True
    if s.startswith("$") and s.endswith("$") and len(s) >= 3:
        inner = s[1:-1].strip()
        if any(c in inner for c in "\\^_=+-*/()<>≤≥±∫∑√"):
            return True
        if re.search(r"\b[a-zA-Z]\b", inner):
            return True
    return False


def _copy_to_clipboard(text: tk.Text, content: str, notice: str = "Gekopieerd!") -> None:
    text.clipboard_clear()
    text.clipboard_append(content)


def _highlight_code_syntax(text: tk.Text, code: str, language: str, show_line_numbers: bool = True) -> None:
    """Apply lightweight, non-blocking syntax highlighting for standard languages."""
    lang = language.lower().strip()
    keywords = _PYTHON_KEYWORDS if lang in {"python", "py"} else (
        _JS_KEYWORDS if lang in {"javascript", "js", "typescript", "ts"} else (
            _SQL_KEYWORDS if lang == "sql" else _PYTHON_KEYWORDS
        )
    )

    lines = code.splitlines()
    total_lines = len(lines)
    lineno_width = max(2, len(str(total_lines)))

    for i, line in enumerate(lines, 1):
        if show_line_numbers:
            text.insert("end", f"{str(i).rjust(lineno_width)} │ ", "code_lineno")

        # Line-by-line syntax tokenization
        comment_pos = -1
        if lang in {"python", "py", "bash", "sh", "powershell", "ps1"} and "#" in line:
            comment_pos = line.find("#")
        elif lang in {"javascript", "js", "typescript", "ts", "c", "cpp"} and "//" in line:
            comment_pos = line.find("//")
        elif lang == "sql" and "--" in line:
            comment_pos = line.find("--")

        code_part = line if comment_pos == -1 else line[:comment_pos]
        comment_part = "" if comment_pos == -1 else line[comment_pos:]

        # Tokenize code_part
        token_regex = re.compile(r"(\"[^\"]*\"|'[^']*'|\b\d+(\.\d+)?\b|\b[a-zA-Z_]\w*\b|[^\s\w]+|\s+)")
        for m in token_regex.finditer(code_part):
            tok = m.group(0)
            if tok.startswith('"') or tok.startswith("'"):
                text.insert("end", tok, "code_str")
            elif tok in keywords:
                text.insert("end", tok, "code_kw")
            elif tok.isdigit() or re.match(r"^\d+(\.\d+)?$", tok):
                text.insert("end", tok, "code_num")
            elif tok.isidentifier() and m.end() < len(code_part) and code_part[m.end():].lstrip().startswith("("):
                text.insert("end", tok, "code_fn")
            else:
                text.insert("end", tok, "code_box")

        if comment_part:
            text.insert("end", comment_part, "code_com")

        text.insert("end", "\n")


def _insert_code_block(text: tk.Text, code: str, language: str, show_line_numbers: bool = True) -> None:
    label = language.upper() if language else "CODE"
    line_count = len(code.splitlines())

    # Header bar inside Text widget
    header_frame = tk.Frame(text, bg="#101C2B", bd=0, padx=6, pady=3)
    tk.Label(header_frame, text=f" {label} · {line_count} regels ", bg="#17273A", fg=CYAN,
             font=("Segoe UI", 9, "bold")).pack(side="left", padx=4)

    def do_copy():
        _copy_to_clipboard(text, code)
        btn.config(text="✓ Gekopieerd!")
        header_frame.after(1500, lambda: btn.config(text="📋 Kopiëren"))

    btn = tk.Button(header_frame, text="📋 Kopiëren", command=do_copy, bg="#1E2F43", fg=TEXT,
                    activebackground="#29405B", activeforeground=TEXT, relief="flat", padx=8, pady=1, font=("Segoe UI", 9))
    btn.pack(side="right", padx=4)

    text.insert("end", "\n")
    text.window_create("end", window=header_frame)
    text.insert("end", "\n")

    _highlight_code_syntax(text, code.rstrip(), language, show_line_numbers=show_line_numbers)
    text.insert("end", "\n")


def _tag_math_span(text: tk.Text, start: str, source: str) -> None:
    """Markeer een gerenderde formule als mathsrc_N en bewaar de
    LaTeX-bron — voor per-formule kopiëren/bewerken via contextmenu."""
    try:
        seq = int(getattr(text, "_math_seq", 0) or 0)
        text._math_seq = seq + 1
        end = text.index("end-1c")
        if text.compare(end, "<=", start):
            return
        tag = f"mathsrc_{seq}"
        text.tag_add(tag, start, end)
        srcs = getattr(text, "_math_sources", None)
        if srcs is None:
            srcs = []
            text._math_sources = srcs
        srcs.append(source)
    except Exception:
        pass


# ─── M6-6 Fase 4: async HQ-rendering (core.math_render) ─────────────
# De chat-app registreert hier twee hooks: een notify die de
# render-poller armed, en een click-handler voor rechtermuisklik op
# een formule-afbeelding (zelfde menu als op de mathsrc-tag).
_RENDER_NOTIFY = None
_VISUAL_CLICK = None


def set_render_hook(fn) -> None:
    global _RENDER_NOTIFY
    _RENDER_NOTIFY = fn


def set_visual_click_hook(fn) -> None:
    global _VISUAL_CLICK
    _VISUAL_CLICK = fn


def apply_math_image(widget, path) -> None:
    """Vervang een placeholder-label door de gerenderde PNG."""
    try:
        if not widget.winfo_exists():
            return
        img = tk.PhotoImage(file=str(path))
        widget._math_photo = img          # GC zou de image anders opslokken
        widget.configure(image=img, text="")
    except Exception:
        pass                            # placeholder-tekst blijft staan


def _insert_math_visual(text: tk.Text, raw_math: str, is_display: bool,
                        body_tag: str = "body") -> None:
    """Formule als async HQ-PNG; placeholder is de leesbare fallback.

    De placeholder is een tk.Label met de ``latex_to_readable``-tekst:
    is de render niet beschikbaar (Edge weg, timeout, ongeldige LaTeX)
    dan blijft dit simplesmente de bruikbare weergave. De exacte
    LaTeX-bron blijft via mathsrc_N + ``_math_sources`` beschikbaar.
    """
    readable = latex_to_readable(raw_math, is_display=is_display)
    # MARWANA_MATH_RENDER=off: pure tekst-pad (headless tests, no-edge
    # omgevingen). Zelfde output als Fase 3 — geen window-widgets.
    if os.environ.get("MARWANA_MATH_RENDER", "on").lower() in \
            ("off", "0", "false", "no"):
        start = text.index("end-1c")
        if is_display:
            text.insert("end", "\n" + readable + "\n", "display_math")
        else:
            _insert_emoji_aware(text, readable, "math")
        _tag_math_span(text, start, raw_math.strip())
        return
    background = text.tag_cget(body_tag, "background") or \
        text.cget("background")
    foreground = text.tag_cget(body_tag, "foreground") or TEXT
    size = _tag_font_size(text, body_tag, fallback=13)
    label = tk.Label(
        text, text=readable, bg=background, fg=foreground,
        font=("Cambria Math", size), justify="left", padx=1, pady=0)
    label._math_latex = raw_math.strip()
    label._math_readable = readable
    if _VISUAL_CLICK is not None:
        try:
            label.bind("<Button-3>",
                       lambda e, w=label: _visual_click_safe(e, w))
        except Exception:
            pass
    if is_display:
        text.insert("end", "\n")
    start = text.index("end-1c")
    text.window_create("end", window=label, padx=1, pady=1)
    if is_display:
        text.insert("end", "\n")
    _tag_math_span(text, start, raw_math.strip())

    try:
        from core import math_render
    except Exception:
        return
    try:
        req_id, cached = math_render.request(raw_math.strip(), is_display)
        if cached is not None:
            apply_math_image(label, cached)      # cache-hit: direct
            return
        label._math_req = req_id
        math_render.register_visual(req_id, label)
        if _RENDER_NOTIFY is not None:
            _RENDER_NOTIFY()
    except Exception:
        pass


def _visual_click_safe(event, widget) -> None:
    try:
        latex = getattr(widget, "_math_latex", "") or ""
        if _VISUAL_CLICK is not None and latex:
            _VISUAL_CLICK(event, latex)
    except Exception:
        pass


def _insert_display_math(text: tk.Text, raw_math: str,
                         body_tag: str = "body") -> None:
    """Display-formule als eigen blok; tagged met mathsrc voor interactie."""
    _insert_math_visual(text, raw_math, is_display=True, body_tag=body_tag)


def _unclosed_math_start(value: str) -> int | None:
    """Return the index where an unclosed math delimiter begins, else None.

    Used during streaming: a formula split across chunks must not flash raw
    LaTeX — the tail is styled as pending math until the delimiter closes.
    """
    # Display $$...$$: $$-posities alterneren open/dicht. Een oneven
    # aantal betekent dat de LAATSTE $$ opent (de eerdere zijn gepaard).
    # rfind alleen is fout: de sluitende $$ zou als opener gelden.
    positions = [m.start() for m in re.finditer(r"\$\$", value)]
    if len(positions) % 2 == 1:
        idx = positions[-1]
        if len(value) - (idx + 2) <= 4000:
            return idx
    for opener, closer in (("\\[", "\\]"), ("\\(", "\\)")):
        idx = value.rfind(opener)
        while idx >= 0:
            if closer not in value[idx + len(opener):]:
                return idx
            idx = value.rfind(opener, 0, idx)
    # Inline $...$: an odd count of unescaped '$' means the last one opens
    # math that has not closed yet. Guard against currency-like text by
    # requiring math-ish content in the tail.
    dollars = [m.start() for m in re.finditer(r"(?<!\\)\$", value)]
    if dollars and len(dollars) % 2 == 1:
        idx = dollars[-1]
        tail = value[idx + 1:]
        if len(tail) <= 4000 and re.search(
                r"[\\^_=+\-*/<>()\[\]]|\d[a-zA-Z]|[a-zA-Z]\d", tail):
            return idx
    return None


def _insert_inline(text: tk.Text, value: str, body_tag: str = "body") -> None:
    """Insert common inline Markdown, bold/italic, code, and LaTeX math into Tk Text widget."""
    math_on = getattr(text, "_math_enabled", True)
    if math_on:
        pending = _unclosed_math_start(value)
        if pending is not None:
            head, tail = value[:pending], value[pending:]
            if head:
                _insert_inline(text, head, body_tag)
            text.insert("end", tail, "math_pending")
            return
    token = re.compile(
        r"(\$\$[\s\S]*?\$\$|\\\[[\s\S]*?\\\]|\\\([\s\S]*?\\\)|\$(?!\s)(?:\\\$|[^\$\n])+?(?<!\s)\$|`[^`]+`|\*\*[^*]+\*\*|(?<!\*)\*[^*]+\*(?!\*))"
    )
    position = 0
    for match in token.finditer(value):
        if match.start() > position:
            _insert_plain_with_fractions(text, value[position:match.start()], body_tag)
        item = match.group(0)

        # Display math ($$...$$ or \[...\])
        if (item.startswith("$$") or item.startswith("\\[")) and math_on:
            raw_math = item[2:-2].strip()
            _insert_display_math(text, raw_math, body_tag)

        # Inline math (\(...\) or $...$)
        elif (item.startswith("\\(") or (item.startswith("$") and _is_math_token(item))) and math_on:
            raw_math = item[2:-2] if item.startswith("\\(") else item[1:-1]
            simple_fraction = re.fullmatch(r"\\frac\{([^{}]+)\}\{([^{}]+)\}", raw_math.strip())
            if simple_fraction:
                start = text.index("end-1c")
                _insert_fraction(text, simple_fraction.group(1), simple_fraction.group(2), "math")
                _tag_math_span(text, start, raw_math.strip())
            else:
                # M6-6 Fase 4: async HQ-PNG met leesbare placeholder
                _insert_math_visual(text, raw_math, is_display=False,
                                    body_tag=body_tag)

        elif item.startswith("`"):
            text.insert("end", item[1:-1], "inline_code")
        elif item.startswith("**"):
            text.insert("end", item[2:-2], "bold")
        elif item.startswith("*"):
            text.insert("end", item[1:-1], "italic")
        else:
            _insert_plain_with_fractions(text, item, body_tag)

        position = match.end()

    if position < len(value):
        _insert_plain_with_fractions(text, value[position:], body_tag)


def _display_math_unclosed(line: str):
    """Return (prefix, opener, closer, rest) als ``line`` een display-
    wiskunde-blok opent dat op deze regel NIET sluit, anders None.

    $$-posities alterneren open/dicht: een $$ op oneven index is een
    sluiting, geen opener (voorkomt dat '$$x$$' als opener geldt)."""
    positions = [m.start() for m in re.finditer(r"\$\$", line)]
    for i, pos in enumerate(positions):
        if i % 2 == 1:
            continue  # sluitende $$
        rest = line[pos + 2:]
        if "$$" in rest:
            continue  # zelfde-regel gesloten → normale route
        return line[:pos], "$$", "$$", rest
    for m in re.finditer(r"\\\[", line):
        rest = line[m.end():]
        if "\\]" in rest:
            continue
        return line[:m.start()], "\\[", "\\]", rest
    return None


def insert_markdown(text: tk.Text, content: str, show_line_numbers: bool = True,
                    body_tag: str = "body") -> None:
    """Insert a completed markdown response into the configured Tk Text widget."""
    in_code = False
    language = ""
    code_lines: list[str] = []
    math_state = None  # {"closer": str, "parts": [str]}

    def flush_math():
        nonlocal math_state
        if math_state is None:
            return
        raw = "\n".join(math_state["parts"]).strip()
        math_state = None
        if raw:
            _insert_display_math(text, raw, body_tag)

    for line in content.splitlines():
        # Lopend display-wiskundeblok: regels accumuleren tot de
        # sluitende delimiter — multi-line $$...$$ / \[...\] werkt.
        if math_state is not None:
            cl = math_state["closer"]
            idx = line.find(cl)
            if idx < 0:
                math_state["parts"].append(line)
                continue
            math_state["parts"].append(line[:idx])
            flush_math()
            rest = line[idx + len(cl):]
            if rest.strip():
                _insert_inline(text, rest, body_tag)
                text.insert("end", "\n")
            continue

        if line.strip().startswith("```"):
            if in_code:
                _insert_code_block(text, "\n".join(code_lines), language, show_line_numbers=show_line_numbers)
                code_lines = []
                in_code = False
            else:
                in_code = True
                language = line.strip()[3:].strip()
            continue
        if in_code:
            code_lines.append(line)
            continue

        # Ongesloten display-delimiter → begin math-buffer
        um = _display_math_unclosed(line)
        if um is not None:
            prefix, _op, closer, rest = um
            if prefix.strip():
                _insert_inline(text, prefix, body_tag)
                text.insert("end", "\n")
            math_state = {"closer": closer, "parts": [rest]}
            continue

        if re.fullmatch(r"\s{0,3}([-*_])(?:\s*\1){2,}\s*", line):
            text.insert("end", "────────────────────────────────────────\n", "rule")
        elif match := re.match(r"^(#{1,3})\s+(.+)$", line):
            text.insert("end", match.group(2) + "\n", "heading" if len(match.group(1)) == 1 else "subheading")
        elif line.startswith(">"):
            text.insert("end", line[1:].lstrip() + "\n", "quote")
        elif re.match(r"^\s*[-*+]\s+", line):
            _insert_inline(text, "• " + re.sub(r"^\s*[-*+]\s+", "", line), body_tag)
            text.insert("end", "\n")
        elif re.match(r"^\s*\d+[.)]\s+", line):
            _insert_inline(text, line, body_tag)
            text.insert("end", "\n")
        else:
            _insert_inline(text, line, body_tag)
            text.insert("end", "\n")

    if in_code:
        _insert_code_block(text, "\n".join(code_lines), language, show_line_numbers=show_line_numbers)
    # Ongesloten math aan einde van bericht: toch renderen als display —
    # de bron blijft behouden en latex_to_readable is fail-safe.
    flush_math()


def render_messages(text: tk.Text, history: list[dict], theme_config: dict | None = None) -> None:
    """Render message dicts into the textbox; caller manages delete/state."""
    cfg = theme_config or {}
    show_timestamps = cfg.get("show_timestamps", True)
    show_line_numbers = cfg.get("code_line_numbers", True)

    # M6-6: per-bericht tags + inhoudsmap voor context-acties
    # (rechtermuisklik → kopiëren / LaTeX extraheren).
    msg_contents: list = []
    try:
        text._msg_contents = msg_contents
    except Exception:
        pass

    for item in history:
        role = item.get("role")
        stamp = (item.get("at", "")[:19]).replace("T", " ") if show_timestamps else ""

        if role == "user":
            start = text.index("end-1c")
            text.insert("end", "Jij", "user")
            if stamp:
                text.insert("end", f" · {stamp}\n", "user_stamp")
            else:
                text.insert("end", "\n")
            _insert_inline(text, item.get("content", ""), "user_body")
            attachments = item.get("attachments") or []
            if attachments:
                text.insert("end", "📎 " + ", ".join(attachments) + "\n", "user_stamp")
            text.insert("end", "\n\n")
            try:
                text.tag_add(f"msguser_{len(msg_contents)}", start, "end-1c")
            except Exception:
                pass
            msg_contents.append(item.get("content", ""))
        else:
            start = text.index("end-1c")
            text.insert("end", "MarwanAI", "assistant")
            if stamp:
                text.insert("end", f" · {stamp}\n", "assistant_stamp")
            else:
                text.insert("end", "\n")
            content = item.get("content", "")
            insert_markdown(text, content, show_line_numbers=show_line_numbers,
                            body_tag="assistant_body")

            # Show reactions if any
            reactions = item.get("reactions", [])
            if reactions:
                text.insert("end", "  ".join(reactions) + "\n", "badge")

            text.insert("end", "\n")
            try:
                text.tag_add(f"msgasst_{len(msg_contents)}", start, "end-1c")
            except Exception:
                pass
            msg_contents.append(content)


_WELCOME_SUGGESTIONS = (
    "Help me een samenvatting te maken van mijn examenstof",
    "Maak een werkblad over [onderwerp]",
    "Bereid een les voor over [onderwerp]",
)


def clear_welcome(text: tk.Text) -> None:
    """Verwijder het welcome-blok als die in een leeg transcript
    staat — aangeroepen vlak voor de eerste echte invoeging."""
    try:
        ranges = text.tag_ranges("welcome_block")
        if not ranges:
            return
        prev = text.cget("state")
        text.configure(state="normal")
        try:
            text.delete(ranges[0], ranges[1])
        finally:
            text.configure(state=prev)
    except Exception:
        pass


def render_transcript(text: tk.Text, history: list[dict], theme_config: dict | None = None) -> None:
    """Render the full conversation transcript cleanly with theme and rich elements."""
    text.configure(state="normal")
    text.delete("1.0", "end")
    configure_tags(text, theme_config)

    if not history:
        start = text.index("end-1c")
        text.insert("end", "MarwanAI\n", "welcome_title")
        text.insert("end", "Jouw private studie-assistant\n\n",
                    "welcome_sub")
        text.insert("end",
                    "• Stel een vraag of plak examenstof — MarwanAI helpt je "
                    "gestructureerd te leren\n"
                    "• Vraag om een les, werkblad of toets — MarwanAI denkt "
                    "eerst na, dan pas het voorstel\n"
                    "• Wiskundeformules via fx — de MathLive-editor\n\n",
                    "welcome_hint")
        text.insert("end",
                    "Ctrl+N nieuw gesprek   ·   Ctrl+F zoeken   ·   "
                    "Ctrl+. stoppen\n\n", "welcome_hint")
        text.insert("end", "Probeer:\n", "welcome_hint")
        try:
            text._welcome_phrases = _WELCOME_SUGGESTIONS
        except Exception:
            pass
        for i, phrase in enumerate(_WELCOME_SUGGESTIONS):
            s = text.index("end-1c")
            text.insert("end", f"▸ {phrase}\n", "welcome_sugg")
            try:
                text.tag_add(f"welcome_s{i}", s, "end-1c")
            except Exception:
                pass
        try:
            text.tag_add("welcome_block", start, "end-1c")
        except Exception:
            pass
        text.configure(state="disabled")
        return

    render_messages(text, history, theme_config)
    text.see("end")
    text.configure(state="disabled")
