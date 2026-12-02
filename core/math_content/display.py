"""Presentatie-laag voor het Unified Content Model (Fase 2.2).

Rendering is strikt gescheiden van de opgeslagen content: deze module
zet ``ContentNode``/segmentdicts om naar leesbare platte tekst voor UI
en PDF. LaTeX-segmenten worden via ``latex_to_text`` omgezet naar een
leesbare tussenweergave — de opgeslagen ``v`` (LaTeX-bron) blijft de
bron van waarheid.

Beperking (gedocumenteerd): er is geen native LaTeX-renderer in de
desktopbuild (geen matplotlib/reportlab). ``latex_to_text`` is dus een
deterministische leesbare approximatie, geen echte formuletypesetting.
"""
from __future__ import annotations

import re

# Superscript/subscript-tekens als unicode.
_SUP = str.maketrans(
    "0123456789+-=()xXij",
    "⁰¹²³⁴⁵⁶⁷⁸⁹⁺⁻⁼⁽⁾ˣˣⁱʲ")
_SUB = str.maketrans(
    "0123456789+-=()aehijklmnoprstuvx",
    "₀₁₂₃₄₅₆₇₈₉₊₋₌₍₎ₐₑₕᵢⱼₖₗₘₙₒₚᵣₛₜᵤᵥₓ")



def latex_to_text(latex: str) -> str:
    r"""Deterministische LaTeX→leesbare-tekst conversie.

    Dekking: \frac, \sqrt, ^{}, _{}, \cdot/\times, \pi, \le, \ge,
    \neq, \approx, \infty, \alpha..\omega (griekse letters), accolades,
    \, \; \! spaties. Onbekende commando's worden conservatief
    gestript tot hun argument of weggelaten als ze geen argument hebben.
    """
    s = str(latex or "")
    if not s.strip():
        return ""
    # grekse letters
    greek = {
        "alpha": "α", "beta": "β", "gamma": "γ", "delta": "δ",
        "epsilon": "ε", "varepsilon": "ε", "zeta": "ζ", "eta": "η",
        "theta": "θ", "vartheta": "ϑ", "iota": "ι", "kappa": "κ",
        "lambda": "λ", "mu": "μ", "nu": "ν", "xi": "ξ", "pi": "π",
        "rho": "ρ", "sigma": "σ", "tau": "τ", "upsilon": "υ",
        "phi": "φ", "varphi": "φ", "chi": "χ", "psi": "ψ", "omega": "ω",
        "Gamma": "Γ", "Delta": "Δ", "Theta": "Θ", "Lambda": "Λ",
        "Xi": "Ξ", "Pi": "Π", "Sigma": "Σ", "Phi": "Φ", "Psi": "Ψ",
        "Omega": "Ω",
    }
    for name, glyph in greek.items():
        s = re.sub(r"\\" + name + r"\b", glyph, s)
    # argumentpatroon met één niveau accolades-nesting
    arg = r"\{((?:[^{}]|\{[^{}]*\})*)\}"
    # \frac{a}{b} → (a)/(b)
    def _frac(m):
        return f"({m.group(1)})/({m.group(2)})"
    prev = None
    while prev != s:
        prev = s
        s = re.sub(r"\\[dt]?frac" + arg + arg, _frac, s)
        s = re.sub(r"\\frac" + arg + arg, _frac, s)
    # \sqrt{x} → √(x); \sqrt[n]{x} → ⁿ√(x)
    s = re.sub(r"\\sqrt\[([^\]]*)\]" + arg,
               lambda m: f"{m.group(1)}√({m.group(2)})", s)
    s = re.sub(r"\\sqrt" + arg, lambda m: f"√({m.group(1)})", s)
    s = re.sub(r"\\sqrt\s+([A-Za-z0-9])", r"√(\1)", s)
    # symbolen
    s = s.replace("\\cdot", "·").replace("\\times", "×")
    s = s.replace("\\div", "÷").replace("\\pm", "±")
    s = s.replace("\\le", "≤").replace("\\leq", "≤")
    s = s.replace("\\ge", "≥").replace("\\geq", "≥")
    s = s.replace("\\neq", "≠").replace("\\ne", "≠")
    s = s.replace("\\approx", "≈").replace("\\equiv", "≡")
    s = s.replace("\\infty", "∞").replace("\\ldots", "…")
    s = s.replace("\\sum", "Σ").replace("\\prod", "Π")
    s = s.replace("\\int", "∫").replace("\\lim", "lim")
    s = s.replace("\\to", "→").replace("\\rightarrow", "→")
    s = s.replace("\\left", "").replace("\\right", "")
    s = s.replace("\\,", " ").replace("\\;", " ").replace("\\!", "")
    s = s.replace("\\ ", " ")
    s = s.replace("\\%", "%").replace("\\&", "&").replace("\\#", "#")
    s = s.replace("\\{", "{").replace("\\}", "}")
    s = s.replace("\\ldots", "…")
    # exponenten: x^{2} → x², x^2 → x², a_{i} → aᵢ
    s = re.sub(r"\^\{([^{}]*)\}", lambda m: m.group(1).translate(_SUP), s)
    s = re.sub(r"\^([0-9A-Za-z+\-])", lambda m: m.group(1).translate(_SUP), s)
    s = re.sub(r"_\{([^{}]*)\}", lambda m: m.group(1).translate(_SUB), s)
    s = re.sub(r"_([0-9A-Za-z])", lambda m: m.group(1).translate(_SUB), s)
    # resterende \commando's: strip backslash, behoud leesbaar argument
    s = re.sub(r"\\([a-zA-Z]+)" + arg, r"\2", s)
    s = re.sub(r"\\([a-zA-Z]+)", "", s)
    s = s.replace("{", "").replace("}", "")
    return re.sub(r"\s+", " ", s).strip()


def _segments_of(content):
    """Normaliseer content (dict of ContentNode) naar segmentdicts."""
    if content is None:
        return []
    if isinstance(content, dict):
        return [s for s in (content.get("segments") or [])
                if isinstance(s, dict)]
    segments = getattr(content, "segments", None)
    if segments:
        out = []
        for s in segments:
            d = s.to_dict() if hasattr(s, "to_dict") else (
                s if isinstance(s, dict) else None)
            if isinstance(d, dict):
                out.append(d)
        return out
    return []


def content_display_text(content) -> str:
    """Leesbare platte tekst van een ContentNode (dict of object).

    ``text``-segmenten → ``v``; ``latex``-segmenten → latex_to_text(v);
    ``expr``/``ref`` → hun ``v`` (fallback).
    """
    parts = []
    for seg in _segments_of(content):
        v = str(seg.get("v", ""))
        if seg.get("t") == "latex":
            parts.append(latex_to_text(v) or v)
        else:
            parts.append(v)
    return "".join(parts)


def block_field_display(block, field: str) -> str:
    """Display-tekst voor een editorveld van een blockdict.

    ``field`` ∈ {"prompt", "answer", "explanation"}; lint-attributen
    zoals legacy ``prompt`` worden als text-segment behandeld.
    """
    if not isinstance(block, dict):
        return ""
    if field == "prompt":
        content = block.get("content")
        if isinstance(content, dict) and content.get("segments"):
            return content_display_text(content)
        return str(block.get("prompt") or "")
    answer = block.get("answer")
    if isinstance(answer, dict):
        if field == "answer":
            return content_display_text(answer.get("final"))
        return content_display_text(answer.get("explanation"))
    if field == "answer":
        return str(answer or "")
    return str(block.get("explanation") or "")
