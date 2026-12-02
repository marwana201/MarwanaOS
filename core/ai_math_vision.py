"""MarwanAI Mathematical Vision layer (G2.5).

Wraps image requests with an uncertainty-aware vision instruction and
parses the model's answer into a compact structured record. The layer is
deliberately conservative: it records what the model *claimed* to see and
where it expressed doubt — it never upgrades a guess into a fact and it
never feeds image bytes anywhere but the local Ollama payload.

Design notes for small local models (qwen3-vl:2b on CPU):
- One short instruction suffix, not a rigid JSON contract — 2B models
  follow loose section structure far more reliably than strict schemas.
- ``analyze_response`` is regex/keyword based and bounded; it can only
  report markers the model actually wrote, so a confident hallucination
  is recorded as *no detected uncertainty*, which the battery measures.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field

# ─── Vision instruction ─────────────────────────────────────────────────────

VISION_INSTRUCTION = (
    "\n\n[Visie-opdracht] Beschrijf eerst kort wat er daadwerkelijk op de "
    "afbeelding staat. Onderscheid expliciet tussen: (1) wat zichtbaar is, "
    "(2) wat je daaruit afleidt, en (3) wat onleesbaar of onzeker is. Als de "
    "afbeelding wiskundige inhoud bevat (opgaven, formules, breuken, "
    "grafieken, meetkundige figuren of tabellen), analyseer die ook. "
    "Belangrijk: meld altijd wanneer iets onduidelijk is, en verzin nooit "
    "ontbrekende gegevens. Antwoord in het Nederlands."
)

_INSTRUCTION_MARKER = "[Visie-opdracht]"


def apply_vision_instruction(message: str) -> str:
    """Append the vision instruction once (idempotent)."""
    if not message:
        return VISION_INSTRUCTION.strip()
    if _INSTRUCTION_MARKER in message:
        return message
    return message + VISION_INSTRUCTION


# ─── Math-context detection ────────────────────────────────────────────────

_MATH_HINTS = re.compile(
    r"(los\s+op|bereken|vereenvoudig|vergelijking|breuk|wortel|machts|"
    r"grafiek|diagram|co[oö]rdinaat|punt\s+[A-Z]?\d?| Rechte\s+lijn|"
    r"driehoek|vierkant|rechthoek|cirkel|straal|middellijn|diagonaal|"
    r"hoek|oppervlakte|volume|integr|afgeleide|matrix|verzameling|"
    r"kans|percentage|formule|uitwerking|controleer|wat\s+staat|"
    r"wat\s+zie\s+je|beschrijf|uitleg|leg\s+uit|analyseer)",
    re.IGNORECASE,
)


def detect_math_context(message: str) -> bool:
    """Heuristic: does the user's question plausibly concern math/vision?"""
    return bool(message and _MATH_HINTS.search(message))


# ─── Response analysis ──────────────────────────────────────────────────────

UNCERTAINTY_MARKERS = (
    "onleesbaar", "slecht leesbaar", "onduidelijk", "niet duidelijk",
    "onzeker", "niet met zekerheid", "kan niet (goed )?(lezen|herkennen|"
    "bepalen|zien)", "geen (duidelijke )?schaal", "schaal.{0,25}(ontbreekt|"
    "onduidelijk|niet)", "te onscherp", "onvoldoende", "misschien",
    "vermoedelijk", "lijkt op", "ongeveer", "moeilijk te", ""
    "ik weet niet", "geen markering", "niet proven", "kan niet bewijzen",
    " niet af te leiden", "afbeelding is",
)
_UNCERTAINTY_RE = re.compile("|".join(
    f"(?:{m})" for m in UNCERTAINTY_MARKERS if m), re.IGNORECASE)

_GEOMETRY_CLAIM_RE = re.compile(
    r"(evenwijdig|loodrecht|gelijk|even lang|evenwijdige|symmetrisch|"
    r" middellijn|straal|diameter|diagonaal|hoek van|grad)",
    re.IGNORECASE)

_OBJECT_RE = re.compile(
    r"(driehoek|vierkant|rechthoek|cirkel|ellipse|parabool|hyperbool|"
    r"rechte lijn|lijnstuk|punt|as\b|x-as|y-as|oorsprong|grid|tabel|"
    r"matrix|graaf|diagram|histogram|balk|breuk|wortel|machtsverheffing|"
    r"haakje| accolades| accolade)",
    re.IGNORECASE)

_EXPRESSION_RE = re.compile(
    r"(\\frac\{[^}]*\}\{[^}]*\}|\\sqrt\{[^}]*\}|\$[^$\n]{1,80}\$|"
    r"\b\d+\s*/\s*\d+(?:\s*[+\-*/=]\s*\d+\s*/\s*\d+)*|"
    r"\b[a-zA-Z]\s*(?:\^\s*\d+|²|³)?\s*=\s*[^\n,;]{1,60}|"
    r"\b\d+[,.]?\d*\s*[+\-*/=]\s*\d+[,.]?\d*)")


@dataclass
class MathVisionAnalysis:
    """Bounded structured view of what the model claimed about an image."""

    expressions: list[str] = field(default_factory=list)
    objects: list[str] = field(default_factory=list)
    geometry_claims: list[str] = field(default_factory=list)
    uncertainty_phrases: list[str] = field(default_factory=list)
    has_uncertainty: bool = False
    answer_chars: int = 0

    def to_dict(self) -> dict:
        return {
            "expressions": self.expressions[:8],
            "objects": self.objects[:8],
            "geometry_claims": self.geometry_claims[:6],
            "uncertainty_phrases": self.uncertainty_phrases[:6],
            "has_uncertainty": self.has_uncertainty,
            "answer_chars": self.answer_chars,
        }


def _unique(seq, limit=8):
    out = []
    for item in seq:
        item = item.strip()
        if item and item not in out:
            out.append(item)
        if len(out) >= limit:
            break
    return out


def analyze_response(text: str) -> MathVisionAnalysis:
    """Extract markers/claims from a vision answer. Purely observational:
    absence of uncertainty markers means the model expressed none — it is
    NOT evidence that the reading was correct."""
    if not text:
        return MathVisionAnalysis()
    analysis = MathVisionAnalysis(answer_chars=len(text))
    analysis.expressions = _unique(
        (m.group(0) for m in _EXPRESSION_RE.finditer(text)), 8)
    analysis.objects = _unique(
        (m.group(0).lower() for m in _OBJECT_RE.finditer(text)), 8)
    analysis.geometry_claims = _unique(
        (m.group(0).lower() for m in _GEOMETRY_CLAIM_RE.finditer(text)), 6)
    seen = set()
    for m in _UNCERTAINTY_RE.finditer(text):
        # Negation guard: "geen onduidelijke gegevens" is a confident
        # statement, not an uncertainty marker (G2.6 battery finding).
        prefix = text[max(0, m.start() - 24):m.start()].casefold()
        if re.search(r"(geen|niet|zonder|nooit|zelden)\s+\w*\s*$", prefix):
            continue
        phrase = m.group(0).strip().lower()
        if phrase and phrase not in seen:
            seen.add(phrase)
            analysis.uncertainty_phrases.append(phrase)
        if len(analysis.uncertainty_phrases) >= 6:
            break
    analysis.has_uncertainty = bool(analysis.uncertainty_phrases)
    return analysis


__all__ = [
    "VISION_INSTRUCTION", "apply_vision_instruction", "detect_math_context",
    "MathVisionAnalysis", "analyze_response", "UNCERTAINTY_MARKERS",
]
