"""Unified Mathematical Content Model (Fase 1).

Gecentreerde, versieerbare representatie van wiskundige content voor
Math Studio. De content-bronnen blijven strikt gescheiden:

- ``text``  — gewone tekst (altijd toegestaan, nooit als formule gezien)
- ``latex`` — presentatielaag voor wiskundige weergave
- ``expr``  — expliciete engine-expressie voor berekening/verificatie
- ``ref``   — verwijzing naar een andere block (bv. "zie figuur 2")

Regels:
- Geen automatische formule-detectie in vrije tekst.
- ``expr``-segmenten worden alleen opgeslagen als ze expliciet zijn
  vastgelegd en (soft) gevalideerd via ``core.math_visualizer.Expr``.
- Everything is immutable (frozen dataclasses); serialisatie naar
  dicts gebeurt in ``serialize.py``.
"""
from __future__ import annotations

from dataclasses import dataclass, field

SCHEMA_VERSION = 2

BLOCK_TYPES = ("text", "question", "graph", "geometry", "stats", "animation",
               "steps", "hint")
SEGMENT_TYPES = ("text", "latex", "expr", "ref")
ROLES = ("instruction", "example", "exercise", "challenge", "solution")
LEVELS = ("Basis", "Standaard", "Uitdaging")
DOCUMENT_KINDS = ("worksheet", "assessment", "scratchpad")
CONTENT_FORMATS = ("inline", "display")

DEFAULT_ROLE = {
    "text": "instruction",
    "question": "exercise",
    "graph": "exercise",
    "geometry": "example",
    "stats": "exercise",
    "animation": "example",
    "steps": "solution",
    "hint": "instruction",
}


@dataclass(frozen=True)
class Segment:
    """Eén content-deeltje. ``t`` is het type, ``v`` de waarde."""
    t: str
    v: str
    extra: dict = field(default_factory=dict)

    def to_dict(self) -> dict:
        d = dict(self.extra)
        d.update({"t": self.t, "v": self.v})
        return d


@dataclass(frozen=True)
class ContentNode:
    """Gestructureerde content: format + segmenten."""
    format: str = "inline"
    segments: tuple = ()

    def to_dict(self) -> dict:
        return {
            "format": self.format,
            "segments": [s.to_dict() if isinstance(s, Segment) else s
                         for s in self.segments],
        }

    def text(self) -> str:
        """Platte tekst van alle segmenten (voor UI/PDF-compat)."""
        parts = []
        for s in self.segments:
            if isinstance(s, Segment):
                parts.append(str(s.v))
            elif isinstance(s, dict):
                parts.append(str(s.get("v", "")))
        return "".join(parts)


@dataclass(frozen=True)
class StepNode:
    """Eén stap in een uitwerking."""
    expr: str = ""
    explanation: str = ""
    verified_by: str = "manual"

    def to_dict(self) -> dict:
        return {"expr": self.expr, "explanation": self.explanation,
                "verified_by": self.verified_by}


@dataclass(frozen=True)
class AnswerNode:
    """Antwoord + uitwerking van een block.

    ``explanation`` is een optionele ContentNode voor vrije
    prose-uitwerking (overgenomen uit v1 ``explanation``); ``steps``
    is voor formele stapketens met expr/explanation/verified_by.
    """
    final: ContentNode | None = None
    steps: tuple = ()
    accepted_forms: tuple = ()
    explanation: ContentNode | None = None

    def to_dict(self) -> dict:
        d = {"steps": [s.to_dict() if isinstance(s, StepNode) else s
                       for s in self.steps],
             "accepted_forms": list(self.accepted_forms)}
        if self.final is not None:
            d["final"] = self.final.to_dict() \
                if isinstance(self.final, ContentNode) else self.final
        if self.explanation is not None:
            d["explanation"] = self.explanation.to_dict() \
                if isinstance(self.explanation, ContentNode) \
                else self.explanation
        return d


@dataclass(frozen=True)
class MathBlock:
    id: str
    type: str
    role: str = "exercise"
    content: ContentNode = field(default_factory=ContentNode)
    answer: AnswerNode | None = None
    points: int = 1
    level: str | None = None
    tags: tuple = ()
    provenance: dict = field(default_factory=dict)
    extra: dict = field(default_factory=dict)

    # -- leeshelpers (werken op het gemodelleerde object) --
    def prompt_text(self) -> str:
        return self.content.text() if self.content else ""

    def answer_text(self) -> str:
        if self.answer and self.answer.final:
            return self.answer.final.text()
        return ""

    def explanation_text(self) -> str:
        if self.answer and self.answer.explanation:
            return self.answer.explanation.text()
        return ""


@dataclass(frozen=True)
class MathDocument:
    schema_version: int = SCHEMA_VERSION
    id: str = ""
    kind: str = "worksheet"
    title: str = ""
    subtitle: str = ""
    level: str = "Standaard"
    curriculum: dict = field(default_factory=dict)
    blocks: tuple = ()
    meta: dict = field(default_factory=dict)
    extra: dict = field(default_factory=dict)


# ---------------------------------------------------------------------------
# Dict-niveau leeshelpers — tolerant voor v1 én v2 dicts.
# Dit zijn de canonieke accessors voor UI/bridge/search/chat.
# ---------------------------------------------------------------------------

def _as_dict(node):
    if isinstance(node, dict):
        return node
    to_dict = getattr(node, "to_dict", None)
    return to_dict() if callable(to_dict) else {}


def _node_text(node) -> str:
    if node is None:
        return ""
    if isinstance(node, ContentNode):
        return node.text()
    d = _as_dict(node)
    segments = d.get("segments") or []
    return "".join(str(s.get("v", "")) for s in segments
                   if isinstance(s, dict))


def block_type(block) -> str:
    """Type van een block (v2 ``type`` of v1 ``kind``)."""
    if not isinstance(block, dict):
        return "text"
    t = block.get("type") or block.get("kind") or "question"
    return str(t)


def block_prompt_text(block) -> str:
    """Platte prompttekst van een block (v1 ``prompt`` of v2 content)."""
    if not isinstance(block, dict):
        return ""
    content = block.get("content")
    if isinstance(content, dict) and content.get("segments"):
        return _node_text(content)
    return str(block.get("prompt") or "")


def block_answer_text(block) -> str:
    """Platte antwoordsstring (v1 ``answer`` of v2 answer.final)."""
    if not isinstance(block, dict):
        return ""
    answer = block.get("answer")
    if isinstance(answer, dict):
        final = answer.get("final")
        if final is not None:
            return _node_text(final)
        return ""
    return str(answer or "")


def block_explanation_text(block) -> str:
    """Platte explanationtekst (v1 ``explanation`` of v2 answer.explanation)."""
    if not isinstance(block, dict):
        return ""
    answer = block.get("answer")
    if isinstance(answer, dict):
        expl = answer.get("explanation")
        if expl is not None:
            return _node_text(expl)
        return ""
    return str(block.get("explanation") or "")


def block_points(block) -> int:
    if not isinstance(block, dict):
        return 1
    try:
        return max(0, int(block.get("points", 1)))
    except (TypeError, ValueError):
        return 1
