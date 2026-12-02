"""Deterministische validatie voor het Unified Content Model.

Retourneert een lijst ``Issue(path, severity, message)``. Validatie is
altijd **non-blocking**: bestaande documenten mogen niet onnodig
worden geblokkeerd; ``severity`` ``"error"`` markeert structurele
problemen, ``"warning"`` softere runnable issues.

Expr-segmenten worden geparseerd met de bestaande parser
(``core.math_visualizer.Expr``); een parsefout is een warning, geen
hard blokkerend error.
"""
from __future__ import annotations

from dataclasses import dataclass

from .model import (BLOCK_TYPES, CONTENT_FORMATS, DOCUMENT_KINDS,
                    LEVELS, ROLES, SCHEMA_VERSION, SEGMENT_TYPES,
                    block_type)
from .serialize import is_v2_block


@dataclass(frozen=True)
class Issue:
    path: str
    severity: str      # "error" | "warning"
    message: str

    def to_dict(self) -> dict:
        return {"path": self.path, "severity": self.severity,
                "message": self.message}


def _expr_parseable(expr: str) -> bool:
    """Soft-check via de bestaande Expr-parser; nooit eval()."""
    try:
        from core.math_visualizer import parse_expr
        parse_expr(expr)
        return True
    except Exception:
        return False


def validate_block(block, path: str = "blocks[]") -> list:
    issues = []
    if not isinstance(block, dict):
        issues.append(Issue(path, "error",
                            "block is geen dict"))
        return issues

    btype = block.get("type") or block.get("kind")
    if btype is None:
        issues.append(Issue(f"{path}.type", "error",
                            "block mist 'type'/'kind'"))
    elif str(btype) not in BLOCK_TYPES:
        issues.append(Issue(f"{path}.type", "warning",
                            f"onbekend blocktype '{btype}'"))

    # content: verplicht voor elk type in dit model
    content = block.get("content")
    if content is None and "prompt" not in block:
        issues.append(Issue(f"{path}.content", "error",
                            "block mist content/prompt"))
    elif isinstance(content, dict):
        fmt = content.get("format", "inline")
        if fmt not in CONTENT_FORMATS:
            issues.append(Issue(f"{path}.content.format", "warning",
                                f"onbekend format '{fmt}'"))
        segments = content.get("segments") or []
        if not segments:
            issues.append(Issue(f"{path}.content.segments", "warning",
                                "content heeft geen segmenten"))
        for i, seg in enumerate(segments):
            spath = f"{path}.content.segments[{i}]"
            if not isinstance(seg, dict):
                issues.append(Issue(spath, "error",
                                    "segment is geen dict"))
                continue
            t = seg.get("t")
            if t not in SEGMENT_TYPES:
                issues.append(Issue(f"{spath}.t", "error",
                                    f"onbekend segmenttype '{t}' "
                                    "(segment blijft bewaard)"))
                continue
            v = str(seg.get("v", ""))
            if t == "expr" and v and not _expr_parseable(v):
                issues.append(Issue(f"{spath}.v", "warning",
                                    f"expr niet parseerbaar: {v[:60]!r}"))
            if t == "ref" and not v.strip():
                issues.append(Issue(f"{spath}.v", "warning",
                                    "lege ref-segment"))

    # rol / level / points
    role = block.get("role")
    if role is not None and str(role) not in ROLES:
        issues.append(Issue(f"{path}.role", "warning",
                            f"onbekende rol '{role}'"))
    level = block.get("level")
    if level is not None and str(level) not in LEVELS:
        issues.append(Issue(f"{path}.level", "warning",
                            f"onbekend niveau '{level}'"))
    points = block.get("points", 1)
    if not isinstance(points, int) or isinstance(points, bool) \
            or points < 0:
        issues.append(Issue(f"{path}.points", "warning",
                            f"ongeldige puntenwaarde {points!r}"))

    # answer-structuur (indien aanwezig)
    answer = block.get("answer")
    if answer is not None:
        if isinstance(answer, str):
            # v1-vorm: acceptabel als legacy, geen error
            pass
        elif isinstance(answer, dict):
            for key in ("final", "steps", "accepted_forms", "explanation"):
                if key in answer and answer[key] is None and key != "final":
                    pass  # None is toegestaan
        else:
            issues.append(Issue(f"{path}.answer", "warning",
                                "onverwacht answer-type"))

    # type-specifieke hints (warning, niet blocking)
    btype_str = str(btype or "")
    if btype_str == "graph":
        if block.get("slope") is None and block.get("intercept") is None \
                and not block.get("exprs"):
            issues.append(Issue(f"{path}.graph", "warning",
                                "graph-block zonder slope/intercept/exprs"))
    if btype_str == "geometry" or block.get("figure"):
        fig = block.get("figure") or (block.get("params") or {}).get("figure")
        if fig and str(fig) not in {"rectangle", "triangle", "circle",
                                    "cuboid"}:
            issues.append(Issue(f"{path}.figure", "warning",
                                f"onbekende figuur '{fig}'"))
    return issues


def validate_document(raw) -> list:
    """Valideer een documentdict (v1 of v2) of MathDocument."""
    issues = []
    if not isinstance(raw, dict):
        return [Issue("document", "error", "document is geen dict")]

    sv = raw.get("schema_version")
    if sv is None:
        issues.append(Issue("schema_version", "warning",
                            "schema_version ontbreekt (v1-document)"))
    else:
        try:
            sv_int = int(sv)
        except (TypeError, ValueError):
            sv_int = None
        if sv_int != SCHEMA_VERSION:
            issues.append(Issue("schema_version", "error",
                                f"onbekende schema_version {sv!r}"))

    kind = raw.get("kind")
    if kind is not None and str(kind) not in DOCUMENT_KINDS:
        issues.append(Issue("kind", "warning",
                            f"onbekend documentkind '{kind}'"))

    blocks = raw.get("blocks") or []
    if not isinstance(blocks, list):
        issues.append(Issue("blocks", "error", "blocks is geen lijst"))
        return issues
    for i, block in enumerate(blocks):
        issues.extend(validate_block(block, path=f"blocks[{i}]"))
        # Onbekende segment-/blocktypes mogen nooit stilvallen:
        # blokken zonder herkenbare content worden als warning gemarkeerd.
        if isinstance(block, dict) and not is_v2_block(block) \
                and "content" not in block and "prompt" not in block:
            issues.append(Issue(f"blocks[{i}]", "warning",
                                "block zonder herkenbare content"))
    return issues


def has_errors(issues) -> bool:
    return any(i.severity == "error" for i in issues)
